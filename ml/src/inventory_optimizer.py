"""
ml/src/inventory_optimizer.py

Inventory reorder optimization business logic.

Computes lead-time demand, safety stock, reorder point, target stock,
recommended order quantity, and a REORDER / NO_REORDER decision from
application-level inventory parameters and forecasted demand statistics.
"""
import logging
from typing import Optional, Union

import numpy as np
import pandas as pd

from ml.src.inventory_models import (
    InventoryOptimizationInput,
    InventoryOptimizationResult,
    ReorderDecision,
    SERVICE_LEVEL_Z_SCORES,
    SUPPORTED_SERVICE_LEVELS,
)

logger = logging.getLogger(__name__)


class InventoryValidationError(ValueError):
    """Raised when inventory optimization inputs fail validation."""


def get_z_score(service_level: float) -> float:
    """
    Return the standard normal z-score for a supported cycle service level.

    Supported levels: 90%, 95%, 97.5%, and 99%.
    """
    if service_level not in SERVICE_LEVEL_Z_SCORES:
        supported = ", ".join(f"{lvl:.1%}" for lvl in SUPPORTED_SERVICE_LEVELS)
        raise InventoryValidationError(
            f"Unsupported service_level {service_level}. "
            f"Supported values: {supported}."
        )
    return SERVICE_LEVEL_Z_SCORES[service_level]


def validate_inventory_inputs(
    current_inventory: float,
    on_order_inventory: float,
    lead_time_days: float,
    service_level: float,
    review_period_days: float,
    forecast_daily_demand: float,
    demand_std: float,
) -> None:
    """Validate inventory optimization inputs."""
    numeric_checks = {
        "current_inventory": current_inventory,
        "on_order_inventory": on_order_inventory,
        "lead_time_days": lead_time_days,
        "review_period_days": review_period_days,
        "forecast_daily_demand": forecast_daily_demand,
        "demand_std": demand_std,
    }

    for name, value in numeric_checks.items():
        if value is None or not np.isfinite(value):
            raise InventoryValidationError(f"{name} must be a finite number.")
        if value < 0:
            raise InventoryValidationError(f"{name} must be non-negative.")

    if lead_time_days <= 0:
        raise InventoryValidationError("lead_time_days must be greater than zero.")

    get_z_score(service_level)


def calculate_lead_time_demand(
    forecast_daily_demand: float, lead_time_days: float
) -> float:
    """Expected demand during the supplier lead time."""
    return forecast_daily_demand * lead_time_days


def calculate_safety_stock(
    demand_std: float, lead_time_days: float, z_score: float
) -> float:
    """Safety stock buffer for demand variability during lead time."""
    return z_score * demand_std * np.sqrt(lead_time_days)


def calculate_reorder_point(lead_time_demand: float, safety_stock: float) -> float:
    """Inventory level that triggers replenishment."""
    return lead_time_demand + safety_stock


def calculate_inventory_position(
    current_inventory: float, on_order_inventory: float
) -> float:
    """On-hand plus in-transit inventory."""
    return current_inventory + on_order_inventory


def calculate_target_stock(
    forecast_daily_demand: float,
    lead_time_days: float,
    review_period_days: float,
    safety_stock: float,
) -> float:
    """Target stock level covering lead time, review period, and safety stock."""
    return (
        forecast_daily_demand * (lead_time_days + review_period_days) + safety_stock
    )


def calculate_recommended_order_qty(
    target_stock: float, inventory_position: float
) -> float:
    """Order quantity needed to reach target stock; never negative."""
    return max(0.0, target_stock - inventory_position)


def make_reorder_decision(
    inventory_position: float, reorder_point: float
) -> ReorderDecision:
    """Return REORDER when inventory position is at or below the reorder point."""
    if inventory_position <= reorder_point:
        return ReorderDecision.REORDER
    return ReorderDecision.NO_REORDER


def optimize_inventory(
    current_inventory: float,
    on_order_inventory: float,
    lead_time_days: float,
    service_level: float,
    review_period_days: float,
    forecast_daily_demand: float,
    demand_std: float,
    store_id: Optional[int] = None,
) -> InventoryOptimizationResult:
    """
    Run the full inventory reorder optimization workflow.

    Parameters
    ----------
    current_inventory, on_order_inventory
        Application-level stock levels (not in Rossmann).
    lead_time_days, service_level, review_period_days
        Application-level replenishment configuration.
    forecast_daily_demand, demand_std
        Demand statistics from the forecasting layer.
    store_id
        Optional store identifier for traceability.

    Returns
    -------
    InventoryOptimizationResult with all intermediate calculations.
    """
    validate_inventory_inputs(
        current_inventory=current_inventory,
        on_order_inventory=on_order_inventory,
        lead_time_days=lead_time_days,
        service_level=service_level,
        review_period_days=review_period_days,
        forecast_daily_demand=forecast_daily_demand,
        demand_std=demand_std,
    )

    z_score = get_z_score(service_level)
    lead_time_demand = calculate_lead_time_demand(
        forecast_daily_demand, lead_time_days
    )
    safety_stock = calculate_safety_stock(demand_std, lead_time_days, z_score)
    reorder_point = calculate_reorder_point(lead_time_demand, safety_stock)
    inventory_position = calculate_inventory_position(
        current_inventory, on_order_inventory
    )
    target_stock = calculate_target_stock(
        forecast_daily_demand, lead_time_days, review_period_days, safety_stock
    )
    recommended_order_qty = calculate_recommended_order_qty(
        target_stock, inventory_position
    )
    decision = make_reorder_decision(inventory_position, reorder_point)

    inputs = InventoryOptimizationInput(
        current_inventory=current_inventory,
        on_order_inventory=on_order_inventory,
        lead_time_days=lead_time_days,
        service_level=service_level,
        review_period_days=review_period_days,
        forecast_daily_demand=forecast_daily_demand,
        demand_std=demand_std,
        store_id=store_id,
    )

    logger.info(
        "Store %s — decision=%s  ROP=%.2f  position=%.2f  order_qty=%.2f",
        store_id if store_id is not None else "N/A",
        decision.value,
        reorder_point,
        inventory_position,
        recommended_order_qty,
    )

    return InventoryOptimizationResult(
        store_id=store_id,
        service_level=service_level,
        z_score=z_score,
        forecast_daily_demand=forecast_daily_demand,
        demand_std=demand_std,
        lead_time_days=lead_time_days,
        review_period_days=review_period_days,
        current_inventory=current_inventory,
        on_order_inventory=on_order_inventory,
        lead_time_demand=lead_time_demand,
        safety_stock=safety_stock,
        reorder_point=reorder_point,
        inventory_position=inventory_position,
        target_stock=target_stock,
        recommended_order_qty=recommended_order_qty,
        decision=decision,
        inputs=inputs.__dict__,
    )


def optimize_inventory_from_input(
    inputs: InventoryOptimizationInput,
) -> InventoryOptimizationResult:
    """Convenience wrapper accepting an ``InventoryOptimizationInput`` dataclass."""
    return optimize_inventory(
        current_inventory=inputs.current_inventory,
        on_order_inventory=inputs.on_order_inventory,
        lead_time_days=inputs.lead_time_days,
        service_level=inputs.service_level,
        review_period_days=inputs.review_period_days,
        forecast_daily_demand=inputs.forecast_daily_demand,
        demand_std=inputs.demand_std,
        store_id=inputs.store_id,
    )


def calculate_historical_demand_std(
    sales_history: pd.DataFrame,
    *,
    sales_col: str = "Sales",
    open_col: str = "Open",
    date_col: str = "Date",
    store_col: str = "Store",
    store_id: Optional[int] = None,
    as_of_date: Optional[Union[str, pd.Timestamp]] = None,
) -> float:
    """
    Calculate historical daily demand standard deviation without leakage.

    Rules
    -----
    - Uses only rows on or before ``as_of_date`` when provided (no future data).
    - Excludes closed-store days (``Open != 1`` or non-positive sales).
    - Optionally filters to a single store.
    - Returns sample standard deviation (``ddof=1``) when at least two
      operating days remain; otherwise returns ``0.0``.

    Parameters
    ----------
    sales_history
        DataFrame with at least Date, Sales, and Open columns.
    store_id
        If provided, restrict calculation to this store.
    as_of_date
        Inclusive cutoff date; rows after this date are ignored.

    Returns
    -------
    float
        Historical demand standard deviation.
    """
    required_cols = {sales_col, open_col, date_col}
    missing = required_cols - set(sales_history.columns)
    if missing:
        raise KeyError(f"sales_history missing required columns: {sorted(missing)}")

    df = sales_history.copy()
    if not pd.api.types.is_datetime64_any_dtype(df[date_col]):
        df[date_col] = pd.to_datetime(df[date_col])

    if store_id is not None:
        if store_col not in df.columns:
            raise KeyError(f"sales_history missing store column '{store_col}'.")
        df = df[df[store_col] == store_id]

    if as_of_date is not None:
        cutoff = pd.to_datetime(as_of_date)
        df = df[df[date_col] <= cutoff]

    operating = df[(df[open_col] == 1) & (df[sales_col] > 0)]
    demand = operating[sales_col].astype(float)

    if len(demand) < 2:
        logger.warning(
            "Insufficient operating-day history for std calculation; returning 0.0."
        )
        return 0.0

    return float(demand.std(ddof=1))
