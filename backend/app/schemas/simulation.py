"""
backend/app/schemas/simulation.py

Pydantic schemas for the inventory simulation endpoints.
Physical inventory quantities (stock units, order quantities) are integers.
ML demand forecasts and optimizer ratios remain float.
"""
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class PurchaseOrderResponse(BaseModel):
    """Schema for purchase order details."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    order_quantity: int          # whole units
    order_day: int
    expected_delivery_day: int
    lead_time_days: Optional[int] = None
    status: str
    delivered_at_day: Optional[int] = None
    created_at: datetime


class InventoryHistoryPoint(BaseModel):
    """Schema for a single day's simulated inventory transition."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    simulated_day: int
    starting_stock: int          # whole units
    daily_demand: int            # whole units consumed
    predicted_sales: Optional[int] = None   # model-predicted whole units
    actual_sales: Optional[int] = None      # user-entered whole units (if overridden)
    is_user_actual: bool = False
    received_stock: int          # whole units received from orders
    ending_stock: int            # whole units remaining
    incoming_stock: int          # whole units on order
    inventory_position: int      # current + incoming (whole units)
    reorder_point: float         # optimizer threshold — stays float
    target_stock: float          # optimizer target — stays float
    decision: str
    order_placed_units: int      # whole units ordered today
    created_at: datetime


class SimulationStateResponse(BaseModel):
    """Schema for current store simulation state."""
    model_config = ConfigDict(from_attributes=True)

    store_id: int
    simulated_day: int
    current_stock: int           # whole units on hand
    incoming_stock: int          # whole units on order
    daily_demand: float          # ML-predicted demand rate (kept float for accuracy)
    inventory_position: int      # current + incoming (whole units)
    reorder_point: float         # optimizer threshold
    safety_stock: float          # optimizer safety buffer
    target_stock: float          # optimizer target level
    decision: str
    last_order_units: int        # whole units in last order
    is_initialized: bool
    pending_orders_count: int = 0
    pending_orders: List[PurchaseOrderResponse] = []
    created_at: datetime
    updated_at: datetime


class SimulationInitializeRequest(BaseModel):
    """Request payload to initialize simulation."""
    store_id: Optional[int] = None
    all_stores: bool = False
    coverage_days: float = Field(default=5.0, ge=1.0, le=30.0)


class SimulationAdvanceRequest(BaseModel):
    """Request payload to advance simulation."""
    store_id: Optional[int] = None
    all_stores: bool = False
    days: int = Field(default=1, ge=1, le=365)
    today_sales: Optional[float] = Field(default=None, ge=0.0, description="Optional custom actual sales for today")


class SimulationResetRequest(BaseModel):
    """Request payload to reset simulation."""
    store_id: Optional[int] = None
    all_stores: bool = False


class SimulationStatusSummary(BaseModel):
    """Summary of global simulation metrics across all stores."""
    initialized_stores_count: int
    total_stores_count: int
    current_simulated_day: int
    total_current_stock: int         # whole units
    total_incoming_stock: int        # whole units
    total_pending_orders_count: int
    stores_needing_reorder_count: int
    total_units_ordered: int         # whole units
    store_states: List[SimulationStateResponse] = []


class StoreInventoryHistoryResponse(BaseModel):
    """Schema for store inventory history list."""
    store_id: int
    total_days: int
    history: List[InventoryHistoryPoint]
