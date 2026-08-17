"""
backend/app/models/simulation.py

SQLAlchemy models for the inventory simulation layer:
- InventorySimulationState: Persistent per-store simulation state
- PurchaseOrder: Pending and delivered replenishment purchase orders
- InventoryHistory: Day-by-day simulated inventory audit log
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship

from backend.app.core.database import Base


class InventorySimulationState(Base):
    """Current simulated inventory state for a store."""

    __tablename__ = "inventory_simulation_states"

    store_id = Column(
        Integer,
        ForeignKey("stores.store_id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    simulated_day = Column(Integer, nullable=False, default=1)
    current_stock = Column(Float, nullable=False)
    incoming_stock = Column(Float, nullable=False, default=0.0)
    daily_demand = Column(Float, nullable=False)
    inventory_position = Column(Float, nullable=False)
    reorder_point = Column(Float, nullable=False)
    safety_stock = Column(Float, nullable=False)
    target_stock = Column(Float, nullable=False)
    decision = Column(String(20), nullable=False, default="NO_REORDER")
    last_order_units = Column(Float, nullable=False, default=0.0)
    is_initialized = Column(Boolean, nullable=False, default=True)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationship to store
    store = relationship("Store", backref="simulation_state")


class PurchaseOrder(Base):
    """Simulated purchase orders placed during the replenishment simulation."""

    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    store_id = Column(
        Integer,
        ForeignKey("stores.store_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_quantity = Column(Float, nullable=False)
    order_day = Column(Integer, nullable=False)
    expected_delivery_day = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="PENDING")  # PENDING | DELIVERED | CANCELLED
    delivered_at_day = Column(Integer, nullable=True)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_po_store_status", "store_id", "status"),
    )


class InventoryHistory(Base):
    """Day-by-day simulated inventory log tracking stock transitions, demand, and orders."""

    __tablename__ = "inventory_history"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    store_id = Column(
        Integer,
        ForeignKey("stores.store_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    simulated_day = Column(Integer, nullable=False)
    starting_stock = Column(Float, nullable=False)
    daily_demand = Column(Float, nullable=False)
    predicted_sales = Column(Float, nullable=True)
    actual_sales = Column(Float, nullable=True)
    is_user_actual = Column(Boolean, nullable=False, default=False)
    received_stock = Column(Float, nullable=False, default=0.0)
    ending_stock = Column(Float, nullable=False)
    incoming_stock = Column(Float, nullable=False, default=0.0)
    inventory_position = Column(Float, nullable=False)
    reorder_point = Column(Float, nullable=False)
    target_stock = Column(Float, nullable=False)
    decision = Column(String(20), nullable=False)
    order_placed_units = Column(Float, nullable=False, default=0.0)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_inv_hist_store_day", "store_id", "simulated_day"),
    )
