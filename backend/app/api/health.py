"""
backend/app/api/health.py

Health check endpoint.
"""
from fastapi import APIRouter
from backend.app.core.config import settings
from backend.app.schemas.health import HealthResponse
from backend.app.services.ml_client import ml_client

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Check API server health and ML model availability."""
    return HealthResponse(
        status="ok",
        app=settings.APP_NAME,
        environment=settings.APP_ENV,
        model_loaded=ml_client.is_model_loaded(),
    )
