"""
backend/app/services/inventory_simulator.py

Core inventory simulation service managing:
- Per-store persistent simulation state
- Single-day and multi-day simulation stepping
- Purchase order lifecycles (placement, pending, lead-time arrival)
- Daily demand deduction based on XGBoost forecasts
- Single source of truth for Current Stock, Incoming Stock, and Stock Position = Current Stock + Incoming Stock
- Persistent audit logs in PostgreSQL
"""
import logging
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig
from backend.app.models.simulation import (
    InventorySimulationState,
    PurchaseOrder,
    InventoryHistory,
)
from backend.app.services.ml_client import ml_client
from ml.src.inventory_optimizer import optimize_inventory

logger = logging.getLogger(__name__)


def get_simulation_state(db: Session, store_id: int) -> Optional[InventorySimulationState]:
    """Retrieve existing simulation state for a store from database."""
    return (
        db.query(InventorySimulationState)
        .filter(InventorySimulationState.store_id == store_id)
        .first()
    )


def initialize_store_simulation(
    db: Session,
    store_id: int,
    coverage_days: float = 5.0,
    force_reinit: bool = False,
) -> InventorySimulationState:
    """
    Initialize inventory simulation state for a store using XGBoost forecast demand.
    Generates starting stock ONLY ONCE per store unless force_reinit=True.
    Stock Position = Current Stock + Incoming Stock (Incoming = 0 at start).
    """
    # 1. Verify store exists
    store = db.query(Store).filter(Store.store_id == store_id).first()
    if not store:
        raise LookupError(f"Store {store_id} not found.")

    # 2. Check if already initialized
    existing_state = get_simulation_state(db, store_id)
    if existing_state and not force_reinit:
        logger.info(f"Store {store_id} simulation already initialized at Day {existing_state.simulated_day}.")
        return existing_state

    # 3. Generate forecast daily demand & demand std from XGBoost model
    forecast_daily_demand, demand_std = ml_client.predict_demand_and_std(store_id)

    # 4. Load or create inventory configuration
    inv_config = (
        db.query(InventoryConfig).filter(InventoryConfig.store_id == store_id).first()
    )
    lead_time_days = float(inv_config.lead_time_days if inv_config else 7.0)
    service_level = float(inv_config.service_level if inv_config else 0.95)
    review_period_days = float(inv_config.review_period_days if inv_config else 7.0)

    # 5. Calculate starting stock: Use saved inventory settings if available, else coverage * forecast + safety stock
    opt_initial = optimize_inventory(
        current_inventory=1000.0,
        on_order_inventory=0.0,
        lead_time_days=lead_time_days,
        service_level=service_level,
        review_period_days=review_period_days,
        forecast_daily_demand=float(forecast_daily_demand),
        demand_std=float(demand_std),
        store_id=int(store_id),
    )

    safety_stock = float(opt_initial.safety_stock)
    if inv_config and inv_config.current_inventory is not None and inv_config.current_inventory > 0:
        starting_stock = int(round(float(inv_config.current_inventory)))
    else:
        starting_stock = int(round(max(100.0, coverage_days * forecast_daily_demand + safety_stock)))
    
    incoming_stock = 0
    stock_position = starting_stock + incoming_stock

    # Calculate actual starting optimization state using the exact stock position
    opt_result = optimize_inventory(
        current_inventory=starting_stock,
        on_order_inventory=incoming_stock,
        lead_time_days=lead_time_days,
        service_level=service_level,
        review_period_days=review_period_days,
        forecast_daily_demand=float(forecast_daily_demand),
        demand_std=float(demand_std),
        store_id=int(store_id),
    )

    # If force_reinit, remove existing orders and history for clean restart
    if existing_state:
        db.query(PurchaseOrder).filter(PurchaseOrder.store_id == store_id).delete()
        db.query(InventoryHistory).filter(InventoryHistory.store_id == store_id).delete()
        db.delete(existing_state)
        db.flush()

    # 6. Create simulation state in DB
    new_state = InventorySimulationState(
        store_id=int(store_id),
        simulated_day=1,
        current_stock=starting_stock,
        incoming_stock=incoming_stock,
        daily_demand=float(round(forecast_daily_demand, 2)),
        inventory_position=stock_position,
        reorder_point=float(round(opt_result.reorder_point, 2)),
        safety_stock=float(round(opt_result.safety_stock, 2)),
        target_stock=float(round(opt_result.target_stock, 2)),
        decision=str(opt_result.decision.value),
        last_order_units=0.0,
        is_initialized=True,
    )
    db.add(new_state)

    # 7. Record Day 1 starting history
    day1_history = InventoryHistory(
        store_id=int(store_id),
        simulated_day=1,
        starting_stock=starting_stock,
        daily_demand=0.0,
        received_stock=0.0,
        ending_stock=starting_stock,
        incoming_stock=incoming_stock,
        inventory_position=stock_position,
        reorder_point=float(round(opt_result.reorder_point, 2)),
        target_stock=float(round(opt_result.target_stock, 2)),
        decision=str(opt_result.decision.value),
        order_placed_units=0.0,
    )
    db.add(day1_history)

    # 8. Sync InventoryConfig with the simulated starting stock
    if inv_config:
        inv_config.current_inventory = starting_stock
        inv_config.on_order_inventory = incoming_stock
    else:
        inv_config = InventoryConfig(
            store_id=store_id,
            current_inventory=starting_stock,
            on_order_inventory=incoming_stock,
            lead_time_days=lead_time_days,
            service_level=service_level,
            review_period_days=review_period_days,
        )
        db.add(inv_config)

    db.commit()
    db.refresh(new_state)
    logger.info(f"Initialized Store {store_id} simulation: Day=1, Stock={starting_stock}, Position={stock_position}")
    return new_state


def advance_store_simulation(
    db: Session,
    store_id: int,
    days: int = 1,
    today_sales: Optional[float] = None,
) -> InventorySimulationState:
    """
    Advance the inventory simulation for a store by N days (default 1).
    Rules:
    - If today_sales is provided by user, use it as today's actual sales deduction
    - Otherwise use the XGBoost model's predicted daily sales
    - Process arriving orders
    - Deduct sales from Current Stock
    - Update Incoming Stock from remaining pending purchase orders
    - Recalculate Stock Position = Current Stock + Incoming Stock
    - Check Reorder Level and place order if needed
    - Record predicted and actual sales for comparison
    - Advance simulation day
    """
    state = get_simulation_state(db, store_id)
    if not state:
        # Auto-initialize if not yet created
        state = initialize_store_simulation(db, store_id)

    inv_config = (
        db.query(InventoryConfig).filter(InventoryConfig.store_id == store_id).first()
    )
    lead_time_days = float(inv_config.lead_time_days if inv_config else 7.0)
    service_level = float(inv_config.service_level if inv_config else 0.95)
    review_period_days = float(inv_config.review_period_days if inv_config else 7.0)

    for day_step in range(days):
        current_day = state.simulated_day
        next_day = current_day + 1

        # 1. Get forecasted daily demand and std from XGBoost model
        forecast_daily_demand, demand_std = ml_client.predict_demand_and_std(store_id)
        predicted_demand = float(round(forecast_daily_demand, 2))

        # Use user-entered actual sales if provided for single-day step, else predicted demand
        is_user_entry = False
        if today_sales is not None and day_step == 0:
            effective_daily_sales = int(round(max(0.0, today_sales)))
            is_user_entry = True
            actual_sales_val = effective_daily_sales
        else:
            effective_daily_sales = int(round(predicted_demand))
            actual_sales_val = None  # None indicates user accepted prediction rather than entering actuals

        # 2. Process arriving purchase orders (status=PENDING, expected_delivery_day <= next_day)
        arriving_orders = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.status == "PENDING",
                PurchaseOrder.expected_delivery_day <= next_day,
            )
            .all()
        )

        received_stock = 0
        for po in arriving_orders:
            received_stock += int(round(float(po.order_quantity)))
            po.status = "DELIVERED"
            po.delivered_at_day = next_day

        # 3. Update Current Stock:
        # - Add delivered orders to Current Stock
        # - Deduct today's sales from Current Stock
        starting_stock = int(round(float(state.current_stock)))
        stock_with_deliveries = starting_stock + received_stock
        ending_current_stock = int(round(max(0.0, stock_with_deliveries - effective_daily_sales)))

        # 4. Calculate remaining pending orders for Incoming Stock
        pending_orders_query = (
            db.query(func.coalesce(func.sum(PurchaseOrder.order_quantity), 0.0))
            .filter(
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.status == "PENDING",
            )
            .scalar()
        )
        remaining_incoming_stock = int(round(float(pending_orders_query)))

        # 5. Stock Position = Current Stock + Incoming Stock
        inventory_position = ending_current_stock + remaining_incoming_stock

        # 6. Run Phase 4 Inventory Optimizer with updated Stock Position and standard model forecast
        opt_res = optimize_inventory(
            current_inventory=ending_current_stock,
            on_order_inventory=remaining_incoming_stock,
            lead_time_days=lead_time_days,
            service_level=service_level,
            review_period_days=review_period_days,
            forecast_daily_demand=predicted_demand,
            demand_std=float(demand_std),
            store_id=int(store_id),
        )

        decision = str(opt_res.decision.value)
        order_placed_units = 0.0

        # 7. Trigger reorder when Stock Position <= Reorder Level
        if decision == "REORDER" and opt_res.recommended_order_qty > 0:
            order_qty = int(round(opt_res.recommended_order_qty))
            delivery_day = next_day + int(round(lead_time_days))

            # Create purchase order
            po = PurchaseOrder(
                store_id=int(store_id),
                order_quantity=order_qty,
                order_day=next_day,
                expected_delivery_day=delivery_day,
                status="PENDING",
            )
            db.add(po)
            order_placed_units = order_qty

            # Add new orders to Incoming Stock and recalculate Stock Position
            remaining_incoming_stock = remaining_incoming_stock + order_qty
            inventory_position = ending_current_stock + remaining_incoming_stock

        # 8. Update persistent simulation state in PostgreSQL
        state.simulated_day = next_day
        state.current_stock = ending_current_stock
        state.incoming_stock = remaining_incoming_stock
        state.daily_demand = predicted_demand
        state.inventory_position = inventory_position
        state.reorder_point = float(round(opt_res.reorder_point, 2))
        state.safety_stock = float(round(opt_res.safety_stock, 2))
        state.target_stock = float(round(opt_res.target_stock, 2))
        state.decision = decision
        state.last_order_units = order_placed_units

        # 9. Insert daily history record with sales tracking
        history_record = InventoryHistory(
            store_id=int(store_id),
            simulated_day=next_day,
            starting_stock=starting_stock,
            daily_demand=effective_daily_sales,
            predicted_sales=int(round(predicted_demand)),
            actual_sales=actual_sales_val,
            is_user_actual=is_user_entry,
            received_stock=received_stock,
            ending_stock=ending_current_stock,
            incoming_stock=remaining_incoming_stock,
            inventory_position=inventory_position,
            reorder_point=float(round(opt_res.reorder_point, 2)),
            target_stock=float(round(opt_res.target_stock, 2)),
            decision=decision,
            order_placed_units=order_placed_units,
        )
        db.add(history_record)

        # 10. Sync with inventory config table
        if inv_config:
            inv_config.current_inventory = ending_current_stock
            inv_config.on_order_inventory = remaining_incoming_stock

    db.commit()
    db.refresh(state)
    logger.info(
        f"Advanced Store {store_id} to Day {state.simulated_day}: "
        f"Stock={state.current_stock}, Incoming={state.incoming_stock}, "
        f"Position={state.inventory_position}, Decision={state.decision}"
    )
    return state


def initialize_all_stores_simulation(
    db: Session,
    coverage_days: float = 5.0,
) -> int:
    """Initialize simulation for all stores in the database. Returns count initialized."""
    stores = db.query(Store.store_id).all()
    count = 0
    for (s_id,) in stores:
        initialize_store_simulation(db, s_id, coverage_days=coverage_days)
        count += 1
    return count


def advance_all_stores_simulation(
    db: Session,
    days: int = 1,
) -> int:
    """Advance simulation for all registered stores by N days. Returns count advanced."""
    stores = db.query(Store.store_id).all()
    count = 0
    for (s_id,) in stores:
        advance_store_simulation(db, s_id, days=days)
        count += 1
    return count


def reset_simulation(db: Session, store_id: Optional[int] = None) -> int:
    """
    Reset simulation state, purchase orders, and daily inventory history.
    Restores store to clean starting simulation state.
    Does NOT delete stores, models, or recommendation history.
    """
    if store_id is not None:
        db.query(PurchaseOrder).filter(PurchaseOrder.store_id == store_id).delete()
        db.query(InventoryHistory).filter(InventoryHistory.store_id == store_id).delete()
        deleted = (
            db.query(InventorySimulationState)
            .filter(InventorySimulationState.store_id == store_id)
            .delete()
        )
        db.commit()
        # Restore clean initial starting values
        initialize_store_simulation(db, store_id=store_id, coverage_days=5.0, force_reinit=True)
        logger.info(f"Reset and re-initialized simulation for store {store_id}.")
        return deleted
    else:
        db.query(PurchaseOrder).delete()
        db.query(InventoryHistory).delete()
        deleted = db.query(InventorySimulationState).delete()
        db.commit()
        logger.info("Reset global simulation across all stores.")
        return deleted


def get_store_pending_orders(db: Session, store_id: int) -> List[PurchaseOrder]:
    """Retrieve active pending purchase orders for a store."""
    return (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.store_id == store_id, PurchaseOrder.status == "PENDING")
        .order_by(PurchaseOrder.expected_delivery_day.asc())
        .all()
    )


def get_store_inventory_history_records(
    db: Session,
    store_id: int,
    limit: int = 100,
) -> List[InventoryHistory]:
    """Retrieve simulated daily inventory transition log for a store."""
    return (
        db.query(InventoryHistory)
        .filter(InventoryHistory.store_id == store_id)
        .order_by(InventoryHistory.simulated_day.asc())
        .limit(limit)
        .all()
    )


def get_simulation_summary(db: Session) -> Dict[str, Any]:
    """Retrieve global simulation summary metrics across all stores."""
    total_stores = db.query(Store).count()
    states = db.query(InventorySimulationState).all()
    initialized_count = len(states)

    if not states:
        return {
            "initialized_stores_count": 0,
            "total_stores_count": total_stores,
            "current_simulated_day": 1,
            "total_current_stock": 0.0,
            "total_incoming_stock": 0.0,
            "total_pending_orders_count": 0,
            "stores_needing_reorder_count": 0,
            "total_units_ordered": 0.0,
            "store_states": [],
        }

    max_day = max((s.simulated_day for s in states), default=1)
    total_stock = sum(s.current_stock for s in states)
    total_incoming = sum(s.incoming_stock for s in states)
    reorder_count = sum(1 for s in states if s.decision == "REORDER")

    pending_orders_count = (
        db.query(PurchaseOrder).filter(PurchaseOrder.status == "PENDING").count()
    )
    total_units_ordered = (
        db.query(func.coalesce(func.sum(PurchaseOrder.order_quantity), 0.0))
        .scalar()
    )

    return {
        "initialized_stores_count": initialized_count,
        "total_stores_count": total_stores,
        "current_simulated_day": max_day,
        "total_current_stock": int(round(total_stock)),
        "total_incoming_stock": int(round(total_incoming)),
        "total_pending_orders_count": pending_orders_count,
        "stores_needing_reorder_count": reorder_count,
        "total_units_ordered": int(round(float(total_units_ordered))),
        "store_states": states,
    }
