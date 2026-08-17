Inventory Reorder Optimization (Phase 4)

Overview

Phase 4 adds inventory reorder optimization business logic on top of the Phase 3 demand forecast. It calculates when to reorder and how much to order using forecasted demand, demand variability, and application-level configuration that the Rossmann dataset does not provide.

The ML layer predicts daily sales demand only. Inventory levels, lead times, and service levels are supplied by the application (backend database, frontend controls, or operational configuration).



Why Rossmann Cannot Provide Inventory Inputs

The Rossmann Store Sales dataset includes:





Historical daily sales



Customer counts, promotions, holidays, store metadata

It does not include:







Missing field



Why it matters





Current inventory



Required to know on-hand stock





On-order inventory



Required for inventory position





Supplier lead time



Required for lead-time demand and safety stock





Stockout history



Cannot infer service-level performance





Historical reorder quantities



No ground truth for replenishment

These values must never be fabricated into the dataset or hardcoded as synthetic model outputs. Phase 4 treats them as explicit application inputs.





Application-Level Inputs







Input



Description





current_inventory



Units on hand today





on_order_inventory



Units already ordered but not yet received





lead_time_days



Supplier delivery lead time in days





service_level



Target cycle service level (90%, 95%, 97.5%, 99%)





review_period_days



Days between inventory reviews





forecast_daily_demand



Expected daily demand (from Phase 3 XGBoost or other forecast)





demand_std



Standard deviation of daily demand





Formulas



Lead-time demand

Expected units consumed while waiting for a replenishment order:

lead_time_demand = forecast_daily_demand × lead_time_days



Safety stock

Buffer stock for demand uncertainty during lead time:

safety_stock = z_score × demand_std × sqrt(lead_time_days)

z_score is the standard normal quantile for the chosen cycle service level:







Service level



z-score





90%



1.2816





95%



1.6449





97.5%



1.9600





99%



2.3263



Reorder point (ROP)

Inventory position threshold that triggers replenishment:

reorder_point = lead_time_demand + safety_stock



Inventory position

On-hand plus in-transit stock:

inventory_position = current_inventory + on_order_inventory



Target stock

Stock level covering lead time, review period, and safety buffer:

target_stock = forecast_daily_demand × (lead_time_days + review_period_days)
             + safety_stock



Recommended order quantity

recommended_order_qty = max(0, target_stock - inventory_position)



Reorder decision

if inventory_position <= reorder_point:
    decision = REORDER
else:
    decision = NO_REORDER





Historical Demand Variability

calculate_historical_demand_std() estimates daily demand standard deviation from sales history:





Optionally filter to a single store and an as_of_date cutoff (no future leakage).



Exclude closed-store days (Open != 1 or Sales <= 0).



Compute sample standard deviation (ddof=1) over remaining operating days.

This utility supports supplying demand_std from observed history rather than assuming a fixed value.





Assumptions and Limitations





Demand during lead time is approximated as forecast_daily_demand × lead_time_days (constant mean demand).



Safety stock uses the classic normal approximation: Z × σ × √L.



Lead time is deterministic (no lead-time variability modeled).



Review period extends target stock for periodic review policies.



Forecast accuracy from Phase 3 directly affects reorder recommendations.



No multi-echelon, per-SKU, or supplier capacity constraints are modeled.





Code Structure







Module



Responsibility





ml/src/inventory_models.py



Input/result dataclasses, service levels, decision enum





ml/src/inventory_optimizer.py



Formulas, validation, optimization orchestration, demand std utility





ml/tests/test_inventory_optimizer.py



Unit and integration tests (synthetic data only)

Phase 3 XGBoost artifacts (ml/models/demand_forecaster.joblib) remain frozen. The optimizer accepts forecast_daily_demand as an input; it does not retrain or modify the forecasting model.





Example Usage

from ml.src.inventory_optimizer import optimize_inventory

result = optimize_inventory(
    current_inventory=1200,
    on_order_inventory=300,
    lead_time_days=7,
    service_level=0.95,
    review_period_days=7,
    forecast_daily_demand=850.0,
    demand_std=120.0,
    store_id=42,
)

print(result.decision)                  # REORDER or NO_REORDER
print(result.reorder_point)             # e.g. 6275.76
print(result.recommended_order_qty)     # e.g. 4825.76
print(result.to_dict())                 # full structured output





Integration Path (Future Phases)





Backend (FastAPI): Expose reorder endpoints; persist inventory config in PostgreSQL.



Frontend (React): Allow managers to set lead time, service level, and current inventory.



ML inference: Load Phase 3 model for forecast_daily_demand; combine with historical std utility for demand_std.

Phase 4 stops at pure business logic inside ml/. No API, database, or UI changes are included.