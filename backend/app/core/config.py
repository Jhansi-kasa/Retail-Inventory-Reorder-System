"""
backend/app/core/config.py

Application configuration using Pydantic Settings.
"""
from pathlib import Path
from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
ML_DIR = PROJECT_ROOT / "ml"
ML_MODELS_DIR = ML_DIR / "models"
ML_DATA_PROCESSED_DIR = ML_DIR / "data" / "processed"


class Settings(BaseSettings):
    """Core application settings loaded from environment or defaults."""

    APP_NAME: str = "Retail Inventory Reorder Point Optimizer"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api"

    # PostgreSQL Database URL
    DATABASE_URL: str = "postgresql://retail_user:retail_pass@localhost:5432/retail_inventory"

    # CORS configuration
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    # ML Artifact paths
    MODEL_PATH: Path = ML_MODELS_DIR / "demand_forecaster.joblib"
    MODEL_METADATA_PATH: Path = ML_MODELS_DIR / "model_metadata.json"
    STORE_DATA_PATH: Path = ML_DATA_PROCESSED_DIR / "store_processed.csv"
    SALES_DATA_PATH: Path = ML_DATA_PROCESSED_DIR / "train_processed.csv"
    FEATURES_VAL_PATH: Path = ML_DATA_PROCESSED_DIR / "features_validation.csv"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
