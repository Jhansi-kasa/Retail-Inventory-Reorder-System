"""
backend/app/models/store.py

SQLAlchemy model for retail store metadata.
"""
from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import relationship

from backend.app.core.database import Base


class Store(Base):
    """Retail store entity matching Rossmann store characteristics."""

    __tablename__ = "stores"

    store_id = Column(Integer, primary_key=True, index=True)
    store_type = Column(String(10), nullable=False)
    assortment = Column(String(10), nullable=False)
    competition_distance = Column(Float, nullable=True)
    promo2 = Column(Integer, nullable=False, default=0)

    # Relationships
    inventory_config = relationship(
        "InventoryConfig",
        back_populates="store",
        uselist=False,
        cascade="all, delete-orphan",
    )
    recommendations = relationship(
        "ReorderRecommendation",
        back_populates="store",
        cascade="all, delete-orphan",
        order_by="desc(ReorderRecommendation.created_at)",
    )
