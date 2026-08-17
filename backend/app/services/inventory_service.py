"""
backend/app/services/inventory_service.py

Inventory configuration management service.
Ensures synchronized single source of truth with simulation state.
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session

from backend.app.models.inventory import InventoryConfig
from backend.app.models.store import Store
from backend.app.models.simulation import InventorySimulationState
from backend.app.schemas.inventory import InventoryConfigCreate, InventoryConfigUpdate
from ml.src.inventory_optimizer import validate_inventory_inputs, optimize_inventory
from backend.app.services.ml_client import ml_client

logger = logging.getLogger(__name__)


def get_inventory_config(db: Session, store_id: int) -> Optional[InventoryConfig]:
    """Retrieve current inventory configuration for a store."""
    return db.query(InventoryConfig).filter(InventoryConfig.store_id == store_id).first()


def upsert_inventory_config(
    db: Session,
    store_id: int,
    config_in: InventoryConfigCreate,
) -> InventoryConfig:
    """
    Create or update application-level inventory configuration for a store.
    Synchronizes with InventorySimulationState so Stock Position = Current Stock + Incoming Stock.
    """
    # Verify store exists
    store = db.query(Store).filter(Store.store_id == store_id).first()
    if not store:
        raise ValueError(f"Store with ID {store_id} does not exist.")

    # Validate inventory inputs against Phase 4 validation constraints
    validate_inventory_inputs(
        current_inventory=config_in.current_inventory,
        on_order_inventory=config_in.on_order_inventory,
        lead_time_days=config_in.lead_time_days,
        service_level=config_in.service_level,
        review_period_days=config_in.review_period_days,
        forecast_daily_demand=100.0,
        demand_std=10.0,
    )

    inv_config = get_inventory_config(db, store_id)
    now_utc = datetime.now(timezone.utc)
    if inv_config:
        inv_config.current_inventory = int(round(float(config_in.current_inventory)))
        inv_config.on_order_inventory = int(round(float(config_in.on_order_inventory)))
        inv_config.lead_time_days = float(config_in.lead_time_days)
        inv_config.service_level = float(config_in.service_level)
        inv_config.review_period_days = float(config_in.review_period_days)
        inv_config.is_customized = 1
        inv_config.updated_at = now_utc
    else:
        inv_config = InventoryConfig(
            store_id=store_id,
            current_inventory=int(round(float(config_in.current_inventory))),
            on_order_inventory=int(round(float(config_in.on_order_inventory))),
            lead_time_days=float(config_in.lead_time_days),
            service_level=float(config_in.service_level),
            review_period_days=float(config_in.review_period_days),
            is_customized=1,
            updated_at=now_utc,
        )
        db.add(inv_config)

    # Sync or create simulation state
    sim_state = (
        db.query(InventorySimulationState)
        .filter(InventorySimulationState.store_id == store_id)
        .first()
    )
    stock_pos = int(round(float(config_in.current_inventory) + float(config_in.on_order_inventory)))
    forecast, demand_std = ml_client.predict_demand_and_std(store_id)
    opt_res = optimize_inventory(
        current_inventory=float(config_in.current_inventory),
        on_order_inventory=float(config_in.on_order_inventory),
        lead_time_days=float(config_in.lead_time_days),
        service_level=float(config_in.service_level),
        review_period_days=float(config_in.review_period_days),
        forecast_daily_demand=float(forecast),
        demand_std=float(demand_std),
        store_id=int(store_id),
    )

    if sim_state:
        sim_state.current_stock = int(round(float(config_in.current_inventory)))
        sim_state.incoming_stock = int(round(float(config_in.on_order_inventory)))
        sim_state.inventory_position = stock_pos
        sim_state.reorder_point = float(round(opt_res.reorder_point, 2))
        sim_state.safety_stock = float(round(opt_res.safety_stock, 2))
        sim_state.target_stock = float(round(opt_res.target_stock, 2))
        sim_state.decision = str(opt_res.decision.value)
    else:
        from backend.app.models.simulation import InventoryHistory
        cur_int = int(round(float(config_in.current_inventory)))
        inc_int = int(round(float(config_in.on_order_inventory)))
        sim_state = InventorySimulationState(
            store_id=int(store_id),
            simulated_day=1,
            current_stock=cur_int,
            incoming_stock=inc_int,
            daily_demand=float(round(forecast, 4)),
            inventory_position=stock_pos,
            reorder_point=float(round(opt_res.reorder_point, 2)),
            safety_stock=float(round(opt_res.safety_stock, 2)),
            target_stock=float(round(opt_res.target_stock, 2)),
            decision=str(opt_res.decision.value),
            last_order_units=0,
            is_initialized=True,
        )
        db.add(sim_state)

        # Also add initial history entry
        day1_history = InventoryHistory(
            store_id=int(store_id),
            simulated_day=1,
            starting_stock=cur_int,
            daily_demand=0,
            received_stock=0,
            ending_stock=cur_int,
            incoming_stock=inc_int,
            inventory_position=stock_pos,
            reorder_point=float(round(opt_res.reorder_point, 2)),
            target_stock=float(round(opt_res.target_stock, 2)),
            decision=str(opt_res.decision.value),
            order_placed_units=0,
        )
        db.add(day1_history)

    db.commit()
    db.refresh(inv_config)
    logger.info(f"Inventory configuration and simulation state updated for store {store_id}.")
    return inv_config
