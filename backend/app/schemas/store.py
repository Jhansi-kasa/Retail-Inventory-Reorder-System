"""
backend/app/schemas/store.py

Store request and response schemas.
"""
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class StoreResponse(BaseModel):
    """Store entity representation."""

    model_config = ConfigDict(from_attributes=True)

    store_id: int
    store_type: str
    assortment: str
    competition_distance: Optional[float] = None
    promo2: int


class StoreListResponse(BaseModel):
    """Paginated or complete list of stores."""

    total: int
    stores: List[StoreResponse]


class DayForecastPoint(BaseModel):
    """Single day forecast representation."""
    day: int
    day_label: str
    date: str
    predicted_sales: int
    is_weekend: bool = False
    open: int = 1


class StoreForecastResponse(BaseModel):
    """7-day multi-day demand forecast response."""
    store_id: int
    forecast_days: int = 7
    forecast: List[DayForecastPoint]
