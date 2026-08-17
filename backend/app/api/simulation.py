"""
backend/app/api/simulation.py

API endpoints for the inventory simulation layer:
- Initialize simulation state with XGBoost forecast starting stock
- Advance simulation by one or multiple days
- Reset simulation without affecting models, dataset, or configuration
- Real-time simulation status and audit history
"""
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.schemas.simulation import (
    SimulationStateResponse,
    PurchaseOrderResponse,
    InventoryHistoryPoint,
    SimulationInitializeRequest,
    SimulationAdvanceRequest,
    SimulationResetRequest,
    SimulationStatusSummary,
    StoreInventoryHistoryResponse,
)
from backend.app.services.inventory_simulator import (
    get_simulation_state,
    initialize_store_simulation,
    advance_store_simulation,
    initialize_all_stores_simulation,
    advance_all_stores_simulation,
    reset_simulation,
    get_store_pending_orders,
    get_store_inventory_history_records,
    get_simulation_summary,
)
from backend.app.services.store_service import get_store_by_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/simulation", tags=["Simulation"])


def _build_state_response(db: Session, state) -> SimulationStateResponse:
    """Helper to attach pending purchase orders to a simulation state response."""
    pending_orders = get_store_pending_orders(db, state.store_id)
    po_responses = []
    for po in pending_orders:
        lead_time = max(1, po.expected_delivery_day - po.order_day)
        po_responses.append(
            PurchaseOrderResponse(
                id=po.id,
                store_id=po.store_id,
                order_quantity=po.order_quantity,
                order_day=po.order_day,
                expected_delivery_day=po.expected_delivery_day,
                lead_time_days=lead_time,
                status=po.status,
                delivered_at_day=po.delivered_at_day,
                created_at=po.created_at,
            )
        )
    return SimulationStateResponse(
        store_id=state.store_id,
        simulated_day=state.simulated_day,
        current_stock=state.current_stock,
        incoming_stock=state.incoming_stock,
        daily_demand=state.daily_demand,
        inventory_position=state.inventory_position,
        reorder_point=state.reorder_point,
        safety_stock=state.safety_stock,
        target_stock=state.target_stock,
        decision=state.decision,
        last_order_units=state.last_order_units,
        is_initialized=state.is_initialized,
        pending_orders_count=len(pending_orders),
        pending_orders=po_responses,
        created_at=state.created_at,
        updated_at=state.updated_at,
    )


@router.post("/initialize", response_model=List[SimulationStateResponse])
def initialize_simulation_endpoint(
    payload: SimulationInitializeRequest,
    db: Session = Depends(get_db),
) -> List[SimulationStateResponse]:
    """
    Initialize inventory simulation state for one or all stores using XGBoost forecast demand.
    Generates starting stock ONLY ONCE per store.
    """
    results = []
    if payload.all_stores or (payload.store_id is None and not payload.all_stores):
        # Initialize all stores
        initialize_all_stores_simulation(db, coverage_days=payload.coverage_days)
        summary = get_simulation_summary(db)
        for st in summary["store_states"][:50]:
            results.append(_build_state_response(db, st))
    elif payload.store_id:
        try:
            state = initialize_store_simulation(
                db,
                store_id=payload.store_id,
                coverage_days=payload.coverage_days,
            )
            results.append(_build_state_response(db, state))
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            )
    return results


@router.post("/advance", response_model=List[SimulationStateResponse])
def advance_simulation_endpoint(
    payload: SimulationAdvanceRequest,
    db: Session = Depends(get_db),
) -> List[SimulationStateResponse]:
    """
    Advance the inventory simulation by N days (default 1).
    Processes daily demand, order arrivals, and reorder checks.
    """
    results = []
    if payload.all_stores or (payload.store_id is None and payload.all_stores):
        advance_all_stores_simulation(db, days=payload.days)
        summary = get_simulation_summary(db)
        for st in summary["store_states"][:50]:
            results.append(_build_state_response(db, st))
    elif payload.store_id:
        try:
            state = advance_store_simulation(
                db,
                payload.store_id,
                days=payload.days,
                today_sales=payload.today_sales,
            )
            results.append(_build_state_response(db, state))
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            )
    return results


@router.post("/reset", status_code=status.HTTP_200_OK)
def reset_simulation_endpoint(
    payload: SimulationResetRequest,
    db: Session = Depends(get_db),
):
    """
    Reset simulation state, purchase orders, and simulation history.
    Preserves stores, inventory configs, models, and recommendation history.
    """
    deleted_count = reset_simulation(db, store_id=payload.store_id)
    return {
        "status": "success",
        "message": f"Simulation reset successfully. Deleted {deleted_count} simulation state record(s).",
        "store_id": payload.store_id,
        "all_stores": payload.all_stores,
    }


@router.get("/status", response_model=SimulationStatusSummary)
def get_simulation_status_endpoint(
    store_id: Optional[int] = Query(None, description="Optional store ID to filter"),
    db: Session = Depends(get_db),
) -> SimulationStatusSummary:
    """
    Retrieve global simulation summary metrics across all stores.
    """
    summary = get_simulation_summary(db)
    store_responses = []
    if store_id:
        state = get_simulation_state(db, store_id)
        if state:
            store_responses.append(_build_state_response(db, state))
    else:
        for st in summary["store_states"][:100]:
            store_responses.append(_build_state_response(db, st))

    return SimulationStatusSummary(
        initialized_stores_count=summary["initialized_stores_count"],
        total_stores_count=summary["total_stores_count"],
        current_simulated_day=summary["current_simulated_day"],
        total_current_stock=summary["total_current_stock"],
        total_incoming_stock=summary["total_incoming_stock"],
        total_pending_orders_count=summary["total_pending_orders_count"],
        stores_needing_reorder_count=summary["stores_needing_reorder_count"],
        total_units_ordered=summary["total_units_ordered"],
        store_states=store_responses,
    )


@router.get("/store/{store_id}", response_model=SimulationStateResponse)
def get_store_simulation_state_endpoint(
    store_id: int,
    db: Session = Depends(get_db),
) -> SimulationStateResponse:
    """
    Retrieve simulation state and active pending orders for a single store.
    """
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )
    state = get_simulation_state(db, store_id)
    if not state:
        # Auto-initialize store simulation if not yet created
        state = initialize_store_simulation(db, store_id)

    return _build_state_response(db, state)


@router.get("/store/{store_id}/history", response_model=StoreInventoryHistoryResponse)
def get_store_simulation_history_endpoint(
    store_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> StoreInventoryHistoryResponse:
    """
    Retrieve simulated daily inventory transition log for a store.
    """
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )
    records = get_store_inventory_history_records(db, store_id, limit=limit)
    return StoreInventoryHistoryResponse(
        store_id=store_id,
        total_days=len(records),
        history=[InventoryHistoryPoint.model_validate(r) for r in records],
    )
