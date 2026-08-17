"""
backend/app/api/stores.py

Store, inventory configuration, demand history, and reorder recommendation endpoints.
"""
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.schemas.store import (
    StoreResponse,
    StoreListResponse,
    StoreForecastResponse,
)
from backend.app.schemas.inventory import (
    InventoryConfigCreate,
    InventoryConfigResponse,
)
from backend.app.schemas.recommendation import ReorderRecommendationResponse
from backend.app.schemas.model import StoreDemandHistoryResponse, DemandHistoryPoint
from backend.app.services import (
    get_stores,
    get_store_by_id,
    count_stores,
    get_inventory_config,
    upsert_inventory_config,
    generate_recommendation_for_store,
    get_latest_recommendation_for_store,
    get_recommendations_for_store,
    ml_client,
)
from ml.src.inventory_optimizer import InventoryValidationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stores", tags=["Stores"])


@router.get("", response_model=StoreListResponse)
def list_stores(
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(100, ge=1, le=1200, description="Page limit"),
    search: Optional[str] = Query(None, description="Search by store_id or store_type"),
    store_type: Optional[str] = Query(None, description="Filter by store type (a, b, c, d)"),
    assortment: Optional[str] = Query(None, description="Filter by assortment (a, b, c)"),
    promo2: Optional[int] = Query(None, description="Filter by Promo2 participation (0 or 1)"),
    db: Session = Depends(get_db),
) -> StoreListResponse:
    """Retrieve list of retail stores with pagination, search, and filtering."""
    stores = get_stores(
        db,
        skip=skip,
        limit=limit,
        search=search,
        store_type=store_type,
        assortment=assortment,
        promo2=promo2,
    )
    total = count_stores(
        db,
        search=search,
        store_type=store_type,
        assortment=assortment,
        promo2=promo2,
    )
    return StoreListResponse(
        total=total,
        stores=[StoreResponse.model_validate(s) for s in stores],
    )


@router.get("/{store_id}", response_model=StoreResponse)
def get_store(
    store_id: int,
    db: Session = Depends(get_db),
) -> StoreResponse:
    """Retrieve store metadata by store_id."""
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )
    return StoreResponse.model_validate(store)


@router.get("/{store_id}/inventory", response_model=InventoryConfigResponse)
def get_store_inventory(
    store_id: int,
    db: Session = Depends(get_db),
) -> InventoryConfigResponse:
    """Retrieve current inventory configuration for a store."""
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )

    config = get_inventory_config(db, store_id)
    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Inventory configuration for store {store_id} not found",
        )

    return InventoryConfigResponse.model_validate(config)


@router.put("/{store_id}/inventory", response_model=InventoryConfigResponse)
def update_store_inventory(
    store_id: int,
    config_in: InventoryConfigCreate,
    db: Session = Depends(get_db),
) -> InventoryConfigResponse:
    """Create or update inventory parameters for a store."""
    try:
        updated_config = upsert_inventory_config(
            db=db,
            store_id=store_id,
            config_in=config_in,
        )
        return InventoryConfigResponse.model_validate(updated_config)
    except ValueError as exc:
        if "does not exist" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except InventoryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )


@router.get("/{store_id}/demand-history", response_model=StoreDemandHistoryResponse)
def get_store_demand_history(
    store_id: int,
    db: Session = Depends(get_db),
) -> StoreDemandHistoryResponse:
    """
    Retrieve real historical sales and XGBoost demand predictions for the store.
    """
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )

    history = ml_client.get_store_demand_history(store_id)
    return StoreDemandHistoryResponse(
        store_id=store_id,
        count=len(history),
        history=[DemandHistoryPoint(**pt) for pt in history],
    )


@router.get("/{store_id}/forecast", response_model=StoreForecastResponse)
def get_store_7_day_forecast(
    store_id: int,
    start_day: int = Query(1, ge=1, description="Simulation day offset to start forecast from"),
    db: Session = Depends(get_db),
) -> StoreForecastResponse:
    """
    Generate dynamic 7-day multi-day demand predictions using XGBoost.
    Each future day uses its own calendar, store, lag, and rolling features,
    updating the feature sequence after each predicted day.
    """
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )

    from backend.app.services.inventory_simulator import get_store_inventory_history_records
    sim_history_records = get_store_inventory_history_records(db, store_id, limit=50)
    custom_hist = [
        {
            "simulated_day": r.simulated_day,
            "actual_sales": r.actual_sales,
            "predicted_sales": r.predicted_sales,
            "daily_demand": r.daily_demand,
            "is_user_actual": r.is_user_actual,
        }
        for r in sim_history_records
    ]

    forecast_points = ml_client.predict_7_day_forecast(
        store_id=store_id,
        start_day_index=start_day,
        custom_history=custom_hist,
    )
    return StoreForecastResponse(
        store_id=store_id,
        forecast_days=len(forecast_points),
        forecast=forecast_points,
    )


@router.get("/{store_id}/recommendation", response_model=ReorderRecommendationResponse)
def get_store_recommendation(
    store_id: int,
    db: Session = Depends(get_db),
) -> ReorderRecommendationResponse:
    """
    Generate and retrieve an inventory replenishment recommendation using
    the Phase 3 XGBoost demand forecast and Phase 4 inventory optimizer.
    """
    try:
        recommendation = generate_recommendation_for_store(db, store_id)
        return ReorderRecommendationResponse.model_validate(recommendation)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        logger.exception(f"Failed to generate recommendation for store {store_id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Recommendation calculation failed: {str(exc)}",
        )


@router.get("/{store_id}/recommendation/latest", response_model=ReorderRecommendationResponse)
def get_latest_store_recommendation_endpoint(
    store_id: int,
    db: Session = Depends(get_db),
) -> ReorderRecommendationResponse:
    """
    Retrieve the latest saved recommendation for a store from database without recalculating or creating duplicate records.
    """
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )
    rec = get_latest_recommendation_for_store(db, store_id)
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No saved recommendation found for store {store_id}",
        )
    return ReorderRecommendationResponse.model_validate(rec)


@router.post("/{store_id}/evaluate", response_model=ReorderRecommendationResponse)
@router.post("/{store_id}/recommendation", response_model=ReorderRecommendationResponse)
def evaluate_store_recommendation_endpoint(
    store_id: int,
    db: Session = Depends(get_db),
) -> ReorderRecommendationResponse:
    """
    Explicitly trigger an inventory evaluation for a store, saving a new recommendation record.
    """
    try:
        recommendation = generate_recommendation_for_store(db, store_id)
        return ReorderRecommendationResponse.model_validate(recommendation)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        logger.exception(f"Failed to evaluate recommendation for store {store_id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Recommendation evaluation failed: {str(exc)}",
        )


@router.get("/{store_id}/recommendations", response_model=List[ReorderRecommendationResponse])
def get_store_recommendations_history(
    store_id: int,
    limit: int = Query(50, ge=1, le=200, description="Max records to retrieve"),
    db: Session = Depends(get_db),
) -> List[ReorderRecommendationResponse]:
    """Retrieve historical recommendation calculations for a specific store."""
    store = get_store_by_id(db, store_id)
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Store {store_id} not found",
        )
    recs = get_recommendations_for_store(db, store_id, limit=limit)
    return [ReorderRecommendationResponse.model_validate(r) for r in recs]


@router.get("/{store_id}/inventory-history")
def get_store_inventory_history_endpoint_direct(
    store_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """Retrieve simulated daily inventory transition log for a store."""
    from backend.app.services.inventory_simulator import get_store_inventory_history_records
    from backend.app.schemas.simulation import StoreInventoryHistoryResponse, InventoryHistoryPoint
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

