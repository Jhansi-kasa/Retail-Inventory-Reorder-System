"""
backend/app/api/model.py

Model performance, metadata, and explainability endpoints.
"""
import logging
from fastapi import APIRouter, HTTPException, status

from backend.app.schemas.model import ModelPerformanceResponse
from backend.app.services.ml_client import ml_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/model", tags=["Model"])


@router.get("/performance", response_model=ModelPerformanceResponse)
def get_model_performance() -> ModelPerformanceResponse:
    """
    Retrieve real Phase 3 XGBoost model training metrics, baseline comparisons,
    hyperparameters, feature importances, and SHAP explainability values.
    """
    try:
        data = ml_client.get_model_performance_metadata()
        return ModelPerformanceResponse.model_validate(data)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except Exception as exc:
        logger.exception(f"Failed to load model performance metadata: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving model performance metadata: {str(exc)}",
        )
