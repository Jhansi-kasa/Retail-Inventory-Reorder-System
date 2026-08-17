"""
ml/src/inventory_models.py

Data models for inventory reorder optimization.

Application-level inputs (not present in the Rossmann dataset) are captured
explicitly so downstream services can supply them from configuration or UI.
"""
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


class ReorderDecision(str, Enum):
    """Inventory replenishment decision."""

    REORDER = "REORDER"
    NO_REORDER = "NO_REORDER"


# Cycle service level → standard normal z-score (one-sided)
SERVICE_LEVEL_Z_SCORES: Dict[float, float] = {
    0.90: 1.2816,
    0.95: 1.6449,
    0.975: 1.9600,
    0.99: 2.3263,
}

SUPPORTED_SERVICE_LEVELS = tuple(SERVICE_LEVEL_Z_SCORES.keys())


@dataclass(frozen=True)
class InventoryOptimizationInput:
    """
    Application-level inputs for reorder optimization.

    ``forecast_daily_demand`` and ``demand_std`` typically come from the
    demand-forecasting layer; inventory and lead-time fields are supplied
    by the application because Rossmann does not contain them.
    """

    current_inventory: float
    on_order_inventory: float
    lead_time_days: float
    service_level: float
    review_period_days: float
    forecast_daily_demand: float
    demand_std: float
    store_id: Optional[int] = None


@dataclass
class InventoryOptimizationResult:
    """Structured reorder optimization output with all intermediate values."""

    store_id: Optional[int]
    service_level: float
    z_score: float
    forecast_daily_demand: float
    demand_std: float
    lead_time_days: float
    review_period_days: float
    current_inventory: float
    on_order_inventory: float
    lead_time_demand: float
    safety_stock: float
    reorder_point: float
    inventory_position: float
    target_stock: float
    recommended_order_qty: float
    decision: ReorderDecision
    inputs: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize result to a JSON-friendly dictionary."""
        payload = asdict(self)
        payload["decision"] = self.decision.value
        return payload

