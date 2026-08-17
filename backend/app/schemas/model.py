"""
backend/app/schemas/model.py

Model performance, metadata, and explainability schemas.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class MetricComparison(BaseModel):
    """Metric comparison between baseline and XGBoost."""

    mae: float = Field(..., description="Mean Absolute Error")
    rmse: float = Field(..., description="Root Mean Squared Error")
    rmsle: float = Field(..., description="Root Mean Squared Log Error")
    wape: float = Field(..., description="Weighted Absolute Percentage Error")


class ImprovementPct(BaseModel):
    """Percentage improvement of XGBoost over baseline."""

    mae: float = Field(..., description="MAE percentage improvement")
    rmse: float = Field(..., description="RMSE percentage improvement")
    rmsle: float = Field(..., description="RMSLE percentage improvement")
    wape: float = Field(..., description="WAPE percentage improvement")


class FeatureImportanceItem(BaseModel):
    """Feature importance or SHAP contribution item."""

    feature: str = Field(..., description="Feature column name")
    importance: float = Field(..., description="Importance score or mean absolute SHAP value")


class ModelPerformanceResponse(BaseModel):
    """Structured response detailing the trained XGBoost demand forecaster and explainability artifacts."""

    model_type: str = Field(..., description="Model class name (e.g., XGBRegressor)")
    target_column: str = Field(..., description="Target regression column")
    n_features: int = Field(..., description="Number of input features")
    feature_columns: List[str] = Field(..., description="List of feature column names")
    training_rows: int = Field(..., description="Count of training observations")
    validation_rows: int = Field(..., description="Count of validation observations")
    training_date_range: List[str] = Field(..., description="Start and end date for training data")
    validation_date_range: List[str] = Field(..., description="Start and end date for validation data")
    baseline_metrics: MetricComparison = Field(..., description="Baseline model evaluation metrics")
    xgboost_metrics: MetricComparison = Field(..., description="XGBoost model evaluation metrics")
    improvement_absolute: MetricComparison = Field(..., description="Absolute metric improvements")
    improvement_pct: ImprovementPct = Field(..., description="Percentage metric improvements")
    xgboost_better_than_baseline: bool = Field(..., description="Whether XGBoost beats the baseline")
    xgboost_params: Dict[str, Any] = Field(..., description="XGBoost hyperparameters")
    n_trees_used: int = Field(..., description="Total trees fitted")
    random_seed: int = Field(..., description="Random seed used in training")
    training_timestamp: str = Field(..., description="Timestamp of training execution")
    training_time_seconds: float = Field(..., description="Training duration in seconds")
    top_10_features_by_importance: List[FeatureImportanceItem] = Field(
        ..., description="Top 10 features ranked by XGBoost gain"
    )
    top_10_shap_features: List[FeatureImportanceItem] = Field(
        ..., description="Top 10 features ranked by mean absolute SHAP value"
    )


class DemandHistoryPoint(BaseModel):
    """Single point in store demand time series."""

    date: str
    actual_sales: Optional[float] = None
    predicted_sales: Optional[float] = None
    open: int
    promo: int
    day_of_week: int


class StoreDemandHistoryResponse(BaseModel):
    """Time-series demand history and forecast for a store."""

    store_id: int
    count: int
    history: List[DemandHistoryPoint]
