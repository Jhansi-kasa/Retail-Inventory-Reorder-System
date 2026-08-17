"""
backend/app/models/recommendation.py

SQLAlchemy model for recorded reorder recommendations.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, Float, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from backend.app.core.database import Base


class ReorderRecommendation(Base):
    """Historical record of an inventory reorder optimization calculation."""

    __tablename__ = "reorder_recommendations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    store_id = Column(
        Integer,
        ForeignKey("stores.store_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    forecast_daily_demand = Column(Float, nullable=False)
    demand_std = Column(Float, nullable=False)
    lead_time_demand = Column(Float, nullable=False)
    safety_stock = Column(Float, nullable=False)
    reorder_point = Column(Float, nullable=False)
    inventory_position = Column(Float, nullable=False)
    target_stock = Column(Float, nullable=False)
    recommended_order_qty = Column(Float, nullable=False)
    decision = Column(String(20), nullable=False)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    # Relationships
    store = relationship("Store", back_populates="recommendations")
