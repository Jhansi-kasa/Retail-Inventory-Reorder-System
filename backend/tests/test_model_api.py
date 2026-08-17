"""
backend/tests/test_model_api.py

Tests for GET /api/model/performance and GET /api/stores/{store_id}/demand-history.

Metric assertions are pinned to exact values from ml/models/model_metadata.json
(training timestamp: 2026-08-13). If the model is retrained, update these constants.
"""

# ── Exact values from ml/models/model_metadata.json ──────────────────────────
EXPECTED_BASELINE_MAE  = 2178.0045
EXPECTED_XGBOOST_MAE   = 559.3099
EXPECTED_BASELINE_RMSE = 2809.0742
EXPECTED_XGBOOST_RMSE  = 813.7526
EXPECTED_BASELINE_WAPE = 0.3114
EXPECTED_XGBOOST_WAPE  = 0.08
EXPECTED_MAE_IMPROVEMENT_PCT  = 74.32
EXPECTED_RMSE_IMPROVEMENT_PCT = 71.03
EXPECTED_WAPE_IMPROVEMENT_PCT = 74.32
EXPECTED_N_FEATURES   = 34
EXPECTED_N_TREES      = 500
EXPECTED_MAX_DEPTH    = 6
EXPECTED_TRAINING_ROWS   = 777397
EXPECTED_VALIDATION_ROWS = 41396
EXPECTED_TOP_SHAP_FEATURE  = "Promo"
EXPECTED_TOP_GAIN_FEATURE  = "sales_lag_14"
# ─────────────────────────────────────────────────────────────────────────────
from fastapi.testclient import TestClient
from backend.app.models.store import Store


def test_get_model_performance(client: TestClient):
    """GET /api/model/performance returns exact Phase 3 XGBoost metrics from model_metadata.json."""
    response = client.get("/api/model/performance")
    assert response.status_code == 200
    data = response.json()

    # Model identity
    assert data["model_type"] == "XGBRegressor"
    assert data["n_features"] == EXPECTED_N_FEATURES
    assert len(data["feature_columns"]) == EXPECTED_N_FEATURES
    assert data["training_rows"] == EXPECTED_TRAINING_ROWS
    assert data["validation_rows"] == EXPECTED_VALIDATION_ROWS
    assert data["n_trees_used"] == EXPECTED_N_TREES
    assert data["xgboost_params"]["max_depth"] == EXPECTED_MAX_DEPTH

    # Exact baseline metric values
    bm = data["baseline_metrics"]
    assert round(bm["mae"], 4) == EXPECTED_BASELINE_MAE
    assert round(bm["rmse"], 4) == EXPECTED_BASELINE_RMSE
    assert round(bm["wape"], 4) == EXPECTED_BASELINE_WAPE

    # Exact XGBoost metric values
    xm = data["xgboost_metrics"]
    assert round(xm["mae"], 4) == EXPECTED_XGBOOST_MAE
    assert round(xm["rmse"], 4) == EXPECTED_XGBOOST_RMSE
    assert round(xm["wape"], 2) == EXPECTED_XGBOOST_WAPE

    # Exact improvement percentages
    ip = data["improvement_pct"]
    assert round(ip["mae"], 2) == EXPECTED_MAE_IMPROVEMENT_PCT
    assert round(ip["rmse"], 2) == EXPECTED_RMSE_IMPROVEMENT_PCT
    assert round(ip["wape"], 2) == EXPECTED_WAPE_IMPROVEMENT_PCT

    # XGBoost must beat baseline
    assert xm["mae"] < bm["mae"]
    assert data["xgboost_better_than_baseline"] is True

    # Explainability artifacts are present and correct
    assert len(data["top_10_features_by_importance"]) == 10
    assert len(data["top_10_shap_features"]) == 10
    assert data["top_10_shap_features"][0]["feature"] == EXPECTED_TOP_SHAP_FEATURE
    assert data["top_10_features_by_importance"][0]["feature"] == EXPECTED_TOP_GAIN_FEATURE


def test_get_store_demand_history_success(client: TestClient, sample_store: Store):
    """GET /api/stores/{store_id}/demand-history returns time-series data with actual & predicted sales."""
    response = client.get(f"/api/stores/{sample_store.store_id}/demand-history")
    assert response.status_code == 200
    data = response.json()

    assert data["store_id"] == sample_store.store_id
    assert data["count"] >= 1
    assert len(data["history"]) >= 1

    first_point = data["history"][0]
    assert "date" in first_point
    assert "predicted_sales" in first_point
    assert "open" in first_point
    assert "promo" in first_point


def test_get_store_demand_history_not_found(client: TestClient):
    """GET /api/stores/{store_id}/demand-history for non-existent store returns 404."""
    response = client.get("/api/stores/99999/demand-history")
    assert response.status_code == 404
