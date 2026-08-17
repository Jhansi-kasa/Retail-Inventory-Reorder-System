"""
backend/app/schemas/health.py

Health check response schema.
"""
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check payload."""

    status: str = Field(default="ok", json_schema_extra={"example": "ok"})
    app: str = Field(..., json_schema_extra={"example": "Retail Inventory Reorder Point Optimizer"})
    environment: str = Field(..., json_schema_extra={"example": "development"})
    model_loaded: bool = Field(..., json_schema_extra={"example": True})
