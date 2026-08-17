"""
backend/app/api package
"""
from fastapi import APIRouter
from backend.app.api.health import router as health_router
from backend.app.api.stores import router as stores_router
from backend.app.api.recommendations import router as recommendations_router
from backend.app.api.model import router as model_router
from backend.app.api.simulation import router as simulation_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(stores_router)
api_router.include_router(recommendations_router)
api_router.include_router(model_router)
api_router.include_router(simulation_router)

__all__ = ["api_router"]
