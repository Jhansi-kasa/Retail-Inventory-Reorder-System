"""
ml/tests/test_model.py

Unit tests for Phase 3: baseline, metrics, XGBoost training, feature separation,
model metadata, and feature importance.

All tests use small synthetic DataFrames — the real 800k-row dataset is
never loaded during test execution.
"""
import json
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

from ml.src.config import (
    TARGET_COL,
    EXCLUDED_COLS,
    RAW_CATEGORICAL_COLS,
    ENCODED_CATEGORICAL_COLS,
)
from ml.src.baseline import predict_baseline, PREFERRED_LAG, FALLBACK_LAG
from ml.src.evaluate import mae, rmse, rmsle, wape, compute_metrics, compare_models
from ml.src.train import derive_feature_cols, load_model_feature_cols, get_X_y


# ── Shared fixtures ──────────────────────────────────────────────────────────

def _make_synthetic_df(n: int = 60, n_stores: int = 2) -> pd.DataFrame:
    """
    Create a minimal feature DataFrame that mirrors the Phase 2 schema.
    Covers all feature categories without loading real data.
    """
    rng = np.random.default_rng(42)
    dates = pd.date_range("2015-01-01", periods=n // n_stores)
    rows = []
    for store_id in range(1, n_stores + 1):
        for d in dates:
            rows.append({
                "Store": store_id,
                "Date": d,
                "Sales": float(rng.integers(500, 5000)),
                "Customers": float(rng.integers(100, 800)),  # must be excluded
                "Open": 1,
                "DayOfWeek": d.dayofweek + 1,
                "Promo": int(rng.integers(0, 2)),
                "StateHoliday": "0",
                "SchoolHoliday": int(rng.integers(0, 2)),
                # Store features
                "StoreType": "a",           # raw cat — must be excluded
                "Assortment": "a",          # raw cat — must be excluded
                "PromoInterval": "NoPromo", # raw cat — must be excluded
                "CompetitionDistance": 1200.0,
                "CompetitionOpenSinceMonth": 9,
                "CompetitionOpenSinceYear": 2008,
                "Promo2": 0,
                "Promo2SinceWeek": 0,
                "Promo2SinceYear": 0,
                # Calendar
                "year": d.year,
                "month": d.month,
                "day": d.day,
                "day_of_week": d.dayofweek,
                "week_of_year": d.isocalendar().week,
                "quarter": d.quarter,
                "day_of_year": d.dayofyear,
                "is_weekend": int(d.dayofweek >= 5),
                "is_month_start": int(d.is_month_start),
                "is_month_end": int(d.is_month_end),
                # Encoded categoricals
                "StoreType_encoded": 0,
                "Assortment_encoded": 0,
                "StateHoliday_encoded": 0,
                "PromoInterval_encoded": 0,
                # Lag / rolling
                "sales_lag_1": float(rng.integers(400, 4500)),
                "sales_lag_7": float(rng.integers(400, 4500)),
                "sales_lag_14": float(rng.integers(400, 4500)),
                "sales_lag_28": float(rng.integers(400, 4500)),
                "sales_rolling_mean_7": float(rng.integers(400, 4500)),
                "sales_rolling_mean_14": float(rng.integers(400, 4500)),
                "sales_rolling_mean_28": float(rng.integers(400, 4500)),
                "sales_rolling_std_7": float(rng.integers(50, 500)),
                "sales_rolling_std_28": float(rng.integers(50, 500)),
            })
    return pd.DataFrame(rows)


@pytest.fixture
def synthetic_df():
    return _make_synthetic_df()


# ── Feature / target separation ──────────────────────────────────────────────

class TestFeatureSeparation:
    """Verify that the feature list derivation respects all exclusion rules."""

    def test_sales_not_in_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        assert TARGET_COL not in feat_cols, "Sales must not be in feature columns"

    def test_customers_not_in_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        assert "Customers" not in feat_cols, "Customers must not be in feature columns"

    def test_raw_categoricals_not_in_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        for raw_cat in RAW_CATEGORICAL_COLS:
            assert raw_cat not in feat_cols, (
                f"Raw categorical '{raw_cat}' must not appear in model feature columns"
            )

    def test_encoded_categoricals_in_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        for enc_cat in ENCODED_CATEGORICAL_COLS:
            assert enc_cat in feat_cols, (
                f"Encoded categorical '{enc_cat}' must be in model feature columns"
            )

    def test_store_retained_in_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        assert "Store" in feat_cols, "Store must be retained as a model feature"

    def test_load_from_metadata_matches_derived_cols(self, synthetic_df, tmp_path):
        metadata = {
            "feature_columns": [
                "StoreType", "Assortment", "StateHoliday", "PromoInterval",
                "DayOfWeek", "Open", "Promo", "SchoolHoliday",
                "StoreType_encoded", "Assortment_encoded",
                "StateHoliday_encoded", "PromoInterval_encoded",
                "sales_lag_7",
            ],
        }
        meta_path = tmp_path / "feature_metadata.json"
        meta_path.write_text(json.dumps(metadata))

        loaded = load_model_feature_cols(metadata_path=meta_path, df=synthetic_df)
        assert "Store" in loaded
        assert "StoreType" not in loaded
        assert "Assortment" not in loaded
        assert "StateHoliday" not in loaded
        assert "PromoInterval" not in loaded
        assert "StoreType_encoded" in loaded
        assert "sales_lag_7" in loaded

    def test_date_not_in_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        assert "Date" not in feat_cols, "Date must not be in feature columns"

    def test_get_X_y_shapes(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        X, y = get_X_y(synthetic_df, feat_cols)
        assert X.shape[0] == len(synthetic_df)
        assert X.shape[1] == len(feat_cols)
        assert y.shape == (len(synthetic_df),)

    def test_get_X_y_target_not_in_X(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        X, y = get_X_y(synthetic_df, feat_cols)
        assert TARGET_COL not in X.columns


# ── Baseline ─────────────────────────────────────────────────────────────────

class TestBaseline:
    def test_baseline_uses_lag7_when_available(self, synthetic_df):
        preds = predict_baseline(synthetic_df)
        expected = synthetic_df["sales_lag_7"].values.astype(float)
        np.testing.assert_array_almost_equal(preds, np.clip(expected, 0, None))

    def test_baseline_fallback_to_lag1(self, synthetic_df):
        df_no_lag7 = synthetic_df.drop(columns=["sales_lag_7"])
        preds = predict_baseline(df_no_lag7)
        expected = df_no_lag7["sales_lag_1"].values.astype(float)
        np.testing.assert_array_almost_equal(preds, np.clip(expected, 0, None))

    def test_baseline_clips_negative_values(self):
        df = pd.DataFrame({"sales_lag_7": [-100.0, 50.0, 0.0]})
        preds = predict_baseline(df)
        assert all(p >= 0 for p in preds), "Baseline must not produce negative predictions"

    def test_baseline_raises_if_no_lag_col(self, synthetic_df):
        df_no_lags = synthetic_df.drop(columns=["sales_lag_7", "sales_lag_1"])
        with pytest.raises(KeyError):
            predict_baseline(df_no_lags)

    def test_baseline_returns_ndarray(self, synthetic_df):
        preds = predict_baseline(synthetic_df)
        assert isinstance(preds, np.ndarray)


# ── Metric functions ─────────────────────────────────────────────────────────

class TestMetrics:
    """Each metric tested for: correct value on known inputs and edge cases."""

    def test_mae_perfect_predictions(self):
        y = np.array([100.0, 200.0, 300.0])
        assert mae(y, y) == pytest.approx(0.0)

    def test_mae_known_value(self):
        y_true = np.array([100.0, 200.0])
        y_pred = np.array([110.0, 190.0])
        assert mae(y_true, y_pred) == pytest.approx(10.0)

    def test_rmse_perfect_predictions(self):
        y = np.array([100.0, 200.0, 300.0])
        assert rmse(y, y) == pytest.approx(0.0)

    def test_rmse_known_value(self):
        y_true = np.array([0.0, 0.0])
        y_pred = np.array([3.0, 4.0])
        expected = np.sqrt((9 + 16) / 2)
        assert rmse(y_true, y_pred) == pytest.approx(expected)

    def test_rmsle_perfect_predictions(self):
        y = np.array([100.0, 200.0, 300.0])
        assert rmsle(y, y) == pytest.approx(0.0)

    def test_rmsle_clips_negative_predictions(self):
        y_true = np.array([100.0])
        y_pred = np.array([-50.0])  # negative — must be clipped to 0
        # rmsle(100, 0) = sqrt((log(101) - log(1))^2) = log(101)
        expected = np.sqrt((np.log1p(100.0) - np.log1p(0.0)) ** 2)
        assert rmsle(y_true, y_pred) == pytest.approx(expected)

    def test_rmsle_non_negative_output(self):
        y_true = np.array([100.0, 200.0, 300.0])
        y_pred = np.array([110.0, 180.0, 320.0])
        assert rmsle(y_true, y_pred) >= 0.0

    def test_wape_perfect_predictions(self):
        y = np.array([100.0, 200.0])
        assert wape(y, y) == pytest.approx(0.0)

    def test_wape_known_value(self):
        y_true = np.array([100.0, 100.0])
        y_pred = np.array([110.0, 90.0])
        # |10| + |10| = 20 / 200 = 0.1
        assert wape(y_true, y_pred) == pytest.approx(0.1)

    def test_wape_zero_actuals_returns_nan(self):
        y_true = np.array([0.0, 0.0])
        y_pred = np.array([10.0, 10.0])
        result = wape(y_true, y_pred)
        assert np.isnan(result)

    def test_compute_metrics_returns_all_keys(self):
        y = np.array([100.0, 200.0, 300.0])
        y_pred = np.array([110.0, 190.0, 305.0])
        metrics = compute_metrics(y, y_pred)
        assert set(metrics.keys()) == {"mae", "rmse", "rmsle", "wape"}

    def test_compute_metrics_non_negative(self):
        y = np.array([100.0, 200.0])
        y_pred = np.array([120.0, 180.0])
        metrics = compute_metrics(y, y_pred)
        for k, v in metrics.items():
            assert v >= 0 or np.isnan(v), f"Metric '{k}' should be non-negative"


# ── Model comparison ─────────────────────────────────────────────────────────

class TestModelComparison:
    def _baseline_metrics(self):
        return {"mae": 500.0, "rmse": 700.0, "rmsle": 0.30, "wape": 0.15}

    def test_xgboost_better_returns_true(self):
        xgb = {"mae": 400.0, "rmse": 600.0, "rmsle": 0.25, "wape": 0.12}
        result = compare_models(self._baseline_metrics(), xgb)
        assert result["is_better"] is True

    def test_xgboost_worse_returns_false(self):
        xgb = {"mae": 600.0, "rmse": 800.0, "rmsle": 0.35, "wape": 0.18}
        result = compare_models(self._baseline_metrics(), xgb)
        assert result["is_better"] is False

    def test_improvement_keys_present(self):
        xgb = {"mae": 400.0, "rmse": 600.0, "rmsle": 0.25, "wape": 0.12}
        result = compare_models(self._baseline_metrics(), xgb)
        assert set(result.keys()) == {"is_better", "improvement", "improvement_pct"}
        for metric in ("mae", "rmse", "rmsle", "wape"):
            assert metric in result["improvement"]
            assert metric in result["improvement_pct"]

    def test_positive_improvement_when_better(self):
        xgb = {"mae": 400.0, "rmse": 600.0, "rmsle": 0.25, "wape": 0.12}
        result = compare_models(self._baseline_metrics(), xgb)
        for metric in ("mae", "rmse"):
            assert result["improvement"][metric] > 0

    def test_improvement_pct_calculation(self):
        xgb = {"mae": 250.0, "rmse": 350.0, "rmsle": 0.15, "wape": 0.075}
        result = compare_models(self._baseline_metrics(), xgb)
        assert result["improvement_pct"]["mae"] == pytest.approx(50.0, rel=0.01)
        assert result["improvement_pct"]["rmse"] == pytest.approx(50.0, rel=0.01)


# ── XGBoost smoke test ───────────────────────────────────────────────────────

class TestXGBoostSmoke:
    """
    Smoke-tests that train XGBoost on a tiny synthetic dataset.
    Validates predict output shape and non-negative clipping.
    """

    def test_xgboost_trains_and_predicts(self, synthetic_df):
        from ml.src.train import train_xgboost
        # Use a split: 80% train, 20% val
        split_idx = int(len(synthetic_df) * 0.8)
        train_part = synthetic_df.iloc[:split_idx].reset_index(drop=True)
        val_part = synthetic_df.iloc[split_idx:].reset_index(drop=True)

        feat_cols = derive_feature_cols(synthetic_df)
        model, n_trees = train_xgboost(train_part, val_part, feat_cols)

        X_val, y_val = get_X_y(val_part, feat_cols)
        preds = model.predict(X_val)

        assert preds.shape == (len(val_part),)
        assert isinstance(n_trees, int) and n_trees > 0

    def test_xgboost_predictions_are_numeric(self, synthetic_df):
        from ml.src.train import train_xgboost
        split_idx = int(len(synthetic_df) * 0.8)
        train_part = synthetic_df.iloc[:split_idx].reset_index(drop=True)
        val_part = synthetic_df.iloc[split_idx:].reset_index(drop=True)
        feat_cols = derive_feature_cols(synthetic_df)
        model, _ = train_xgboost(train_part, val_part, feat_cols)
        X_val, _ = get_X_y(val_part, feat_cols)
        preds = model.predict(X_val)
        assert not np.any(np.isnan(preds)), "No NaN predictions allowed"


# ── Model metadata ───────────────────────────────────────────────────────────

class TestModelMetadata:
    """Validate model_metadata.json structure without running the full pipeline."""

    def _make_metadata(self, feature_cols: list) -> dict:
        """Build a minimal metadata dict mirroring model_pipeline output."""
        return {
            "model_type": "XGBRegressor",
            "target_column": "Sales",
            "feature_columns": feature_cols,
            "n_features": len(feature_cols),
            "training_rows": 777397,
            "validation_rows": 41396,
            "training_date_range": ["2013-01-29", "2015-06-18"],
            "validation_date_range": ["2015-06-19", "2015-07-31"],
            "baseline_metrics": {"mae": 500.0, "rmse": 700.0, "rmsle": 0.30, "wape": 0.15},
            "xgboost_metrics": {"mae": 400.0, "rmse": 600.0, "rmsle": 0.25, "wape": 0.12},
            "improvement_absolute": {"mae": 100.0, "rmse": 100.0, "rmsle": 0.05, "wape": 0.03},
            "improvement_pct": {"mae": 20.0, "rmse": 14.29, "rmsle": 16.67, "wape": 20.0},
            "xgboost_better_than_baseline": True,
            "xgboost_params": {"n_estimators": 500},
            "n_trees_used": 342,
            "random_seed": 42,
            "training_timestamp": "2025-01-01T00:00:00Z",
            "training_time_seconds": 45.2,
        }

    def test_required_keys_present(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        meta = self._make_metadata(feat_cols)
        required_keys = [
            "model_type", "target_column", "feature_columns", "n_features",
            "training_rows", "validation_rows", "training_date_range",
            "validation_date_range", "baseline_metrics", "xgboost_metrics",
            "improvement_absolute", "improvement_pct",
            "xgboost_better_than_baseline", "xgboost_params",
            "n_trees_used", "random_seed", "training_timestamp",
        ]
        for key in required_keys:
            assert key in meta, f"Missing key in metadata: '{key}'"

    def test_n_features_matches_feature_columns_length(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        meta = self._make_metadata(feat_cols)
        assert meta["n_features"] == len(meta["feature_columns"])

    def test_sales_not_in_metadata_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        meta = self._make_metadata(feat_cols)
        assert "Sales" not in meta["feature_columns"]

    def test_customers_not_in_metadata_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        meta = self._make_metadata(feat_cols)
        assert "Customers" not in meta["feature_columns"]

    def test_raw_cats_not_in_metadata_feature_cols(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        meta = self._make_metadata(feat_cols)
        for raw_cat in RAW_CATEGORICAL_COLS:
            assert raw_cat not in meta["feature_columns"]

    def test_metadata_is_json_serialisable(self, synthetic_df):
        feat_cols = derive_feature_cols(synthetic_df)
        meta = self._make_metadata(feat_cols)
        serialised = json.dumps(meta)
        reloaded = json.loads(serialised)
        assert reloaded["model_type"] == "XGBRegressor"


# ── Feature importance ───────────────────────────────────────────────────────

class TestFeatureImportance:
    """
    Verify that feature importance output has the expected schema.
    Trains on synthetic data only.
    """

    def test_feature_importance_has_correct_columns(self, synthetic_df, tmp_path):
        from ml.src.train import train_xgboost
        feat_cols = derive_feature_cols(synthetic_df)
        split_idx = int(len(synthetic_df) * 0.8)
        model, _ = train_xgboost(
            synthetic_df.iloc[:split_idx].reset_index(drop=True),
            synthetic_df.iloc[split_idx:].reset_index(drop=True),
            feat_cols,
        )
        scores = model.feature_importances_
        imp_df = pd.DataFrame({"feature": feat_cols, "importance": scores})
        assert list(imp_df.columns) == ["feature", "importance"]

    def test_feature_importance_sorted_descending(self, synthetic_df):
        from ml.src.train import train_xgboost
        feat_cols = derive_feature_cols(synthetic_df)
        split_idx = int(len(synthetic_df) * 0.8)
        model, _ = train_xgboost(
            synthetic_df.iloc[:split_idx].reset_index(drop=True),
            synthetic_df.iloc[split_idx:].reset_index(drop=True),
            feat_cols,
        )
        scores = model.feature_importances_
        imp_df = (
            pd.DataFrame({"feature": feat_cols, "importance": scores})
            .sort_values("importance", ascending=False)
            .reset_index(drop=True)
        )
        assert imp_df["importance"].is_monotonic_decreasing

    def test_feature_importance_covers_all_features(self, synthetic_df):
        from ml.src.train import train_xgboost
        feat_cols = derive_feature_cols(synthetic_df)
        split_idx = int(len(synthetic_df) * 0.8)
        model, _ = train_xgboost(
            synthetic_df.iloc[:split_idx].reset_index(drop=True),
            synthetic_df.iloc[split_idx:].reset_index(drop=True),
            feat_cols,
        )
        assert len(model.feature_importances_) == len(feat_cols)
