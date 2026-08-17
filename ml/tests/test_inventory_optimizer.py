"""
ml/tests/test_inventory_optimizer.py

Unit tests for Phase 4 inventory reorder optimization.

All tests use synthetic data. XGBoost is not retrained; the end-to-end test
loads the frozen Phase 3 artifact only for inference.
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from ml.src.inventory_models import (
    InventoryOptimizationInput,
    ReorderDecision,
    SERVICE_LEVEL_Z_SCORES,
    SUPPORTED_SERVICE_LEVELS,
)
from ml.src.inventory_optimizer import (
    InventoryValidationError,
    calculate_historical_demand_std,
    calculate_inventory_position,
    calculate_lead_time_demand,
    calculate_recommended_order_qty,
    calculate_reorder_point,
    calculate_safety_stock,
    calculate_target_stock,
    get_z_score,
    make_reorder_decision,
    optimize_inventory,
    optimize_inventory_from_input,
    validate_inventory_inputs,
)
from ml.src.train import load_model_feature_cols, get_X_y


# ── Shared constants for formula tests ───────────────────────────────────────

FORECAST = 100.0
DEMAND_STD = 20.0
LEAD_TIME = 7.0
REVIEW = 7.0
SERVICE = 0.95
Z = SERVICE_LEVEL_Z_SCORES[SERVICE]


# ── Service levels ───────────────────────────────────────────────────────────

class TestServiceLevels:
    @pytest.mark.parametrize("level", SUPPORTED_SERVICE_LEVELS)
    def test_supported_service_levels_return_z_score(self, level):
        z = get_z_score(level)
        assert z > 0
        assert z == SERVICE_LEVEL_Z_SCORES[level]

    def test_unsupported_service_level_raises(self):
        with pytest.raises(InventoryValidationError, match="Unsupported service_level"):
            get_z_score(0.85)


# ── Input validation ─────────────────────────────────────────────────────────

class TestValidation:
    def _valid_kwargs(self):
        return dict(
            current_inventory=500.0,
            on_order_inventory=100.0,
            lead_time_days=7.0,
            service_level=0.95,
            review_period_days=7.0,
            forecast_daily_demand=100.0,
            demand_std=20.0,
        )

    def test_valid_inputs_pass(self):
        validate_inventory_inputs(**self._valid_kwargs())

    @pytest.mark.parametrize(
        "field,bad_value",
        [
            ("current_inventory", -1.0),
            ("on_order_inventory", -5.0),
            ("lead_time_days", 0.0),
            ("review_period_days", -1.0),
            ("forecast_daily_demand", -10.0),
            ("demand_std", -1.0),
        ],
    )
    def test_negative_or_zero_lead_time_raises(self, field, bad_value):
        kwargs = self._valid_kwargs()
        kwargs[field] = bad_value
        with pytest.raises(InventoryValidationError):
            validate_inventory_inputs(**kwargs)

    def test_non_finite_input_raises(self):
        kwargs = self._valid_kwargs()
        kwargs["forecast_daily_demand"] = float("nan")
        with pytest.raises(InventoryValidationError, match="finite"):
            validate_inventory_inputs(**kwargs)


# ── Individual formulas ──────────────────────────────────────────────────────

class TestFormulas:
    def test_lead_time_demand(self):
        assert calculate_lead_time_demand(FORECAST, LEAD_TIME) == pytest.approx(700.0)

    def test_safety_stock(self):
        expected = Z * DEMAND_STD * np.sqrt(LEAD_TIME)
        assert calculate_safety_stock(DEMAND_STD, LEAD_TIME, Z) == pytest.approx(expected)

    def test_reorder_point(self):
        ltd = calculate_lead_time_demand(FORECAST, LEAD_TIME)
        ss = calculate_safety_stock(DEMAND_STD, LEAD_TIME, Z)
        assert calculate_reorder_point(ltd, ss) == pytest.approx(ltd + ss)

    def test_inventory_position(self):
        assert calculate_inventory_position(500.0, 150.0) == pytest.approx(650.0)

    def test_target_stock(self):
        ss = calculate_safety_stock(DEMAND_STD, LEAD_TIME, Z)
        expected = FORECAST * (LEAD_TIME + REVIEW) + ss
        assert calculate_target_stock(FORECAST, LEAD_TIME, REVIEW, ss) == pytest.approx(
            expected
        )

    def test_recommended_order_qty_non_negative(self):
        assert calculate_recommended_order_qty(1000.0, 1200.0) == pytest.approx(0.0)
        assert calculate_recommended_order_qty(1000.0, 800.0) == pytest.approx(200.0)


# ── Reorder decisions ──────────────────────────────────────────────────────────

class TestReorderDecision:
    def test_reorder_when_at_reorder_point(self):
        assert make_reorder_decision(500.0, 500.0) == ReorderDecision.REORDER

    def test_reorder_when_below_reorder_point(self):
        assert make_reorder_decision(400.0, 500.0) == ReorderDecision.REORDER

    def test_no_reorder_when_above_reorder_point(self):
        assert make_reorder_decision(501.0, 500.0) == ReorderDecision.NO_REORDER


# ── Full optimization ──────────────────────────────────────────────────────────

class TestOptimizeInventory:
    def _run_default(self, **overrides):
        params = dict(
            current_inventory=200.0,
            on_order_inventory=50.0,
            lead_time_days=LEAD_TIME,
            service_level=SERVICE,
            review_period_days=REVIEW,
            forecast_daily_demand=FORECAST,
            demand_std=DEMAND_STD,
            store_id=1,
        )
        params.update(overrides)
        return optimize_inventory(**params)

    def test_result_contains_all_intermediate_fields(self):
        result = self._run_default()
        expected_fields = [
            "lead_time_demand",
            "safety_stock",
            "reorder_point",
            "inventory_position",
            "target_stock",
            "recommended_order_qty",
            "decision",
            "z_score",
        ]
        payload = result.to_dict()
        for field in expected_fields:
            assert field in payload

    def test_intermediate_calculations_are_consistent(self):
        result = self._run_default()
        assert result.lead_time_demand == pytest.approx(FORECAST * LEAD_TIME)
        assert result.safety_stock == pytest.approx(
            Z * DEMAND_STD * np.sqrt(LEAD_TIME)
        )
        assert result.reorder_point == pytest.approx(
            result.lead_time_demand + result.safety_stock
        )
        assert result.inventory_position == pytest.approx(250.0)
        assert result.target_stock == pytest.approx(
            FORECAST * (LEAD_TIME + REVIEW) + result.safety_stock
        )
        assert result.recommended_order_qty == pytest.approx(
            max(0.0, result.target_stock - result.inventory_position)
        )

    def test_reorder_scenario(self):
        result = self._run_default(current_inventory=100.0, on_order_inventory=0.0)
        assert result.decision == ReorderDecision.REORDER
        assert result.recommended_order_qty > 0

    def test_no_reorder_scenario(self):
        result = self._run_default(
            current_inventory=5000.0,
            on_order_inventory=5000.0,
        )
        assert result.decision == ReorderDecision.NO_REORDER
        assert result.recommended_order_qty == pytest.approx(0.0)

    def test_optimize_from_input_dataclass(self):
        inputs = InventoryOptimizationInput(
            current_inventory=300.0,
            on_order_inventory=100.0,
            lead_time_days=LEAD_TIME,
            service_level=SERVICE,
            review_period_days=REVIEW,
            forecast_daily_demand=FORECAST,
            demand_std=DEMAND_STD,
            store_id=7,
        )
        result = optimize_inventory_from_input(inputs)
        assert result.store_id == 7
        assert result.decision in (ReorderDecision.REORDER, ReorderDecision.NO_REORDER)

    def test_to_dict_is_json_serializable(self):
        result = self._run_default()
        json.dumps(result.to_dict())


# ── Historical demand std ──────────────────────────────────────────────────────

class TestHistoricalDemandStd:
    @staticmethod
    def _make_history():
        dates = pd.date_range("2015-01-01", periods=10, freq="D")
        return pd.DataFrame(
            {
                "Store": [1] * 10,
                "Date": dates,
                "Open": [1, 1, 0, 1, 1, 1, 1, 0, 1, 1],
                "Sales": [100, 120, 0, 110, 90, 130, 100, 50, 115, 105],
            }
        )

    def test_excludes_closed_store_days(self):
        history = self._make_history()
        std_all = calculate_historical_demand_std(history)
        open_only = history[(history["Open"] == 1) & (history["Sales"] > 0)]["Sales"]
        assert std_all == pytest.approx(float(open_only.std(ddof=1)))

    def test_respects_as_of_date_no_future_leakage(self):
        history = self._make_history()
        std_partial = calculate_historical_demand_std(
            history, as_of_date="2015-01-05"
        )
        partial = history[history["Date"] <= "2015-01-05"]
        open_partial = partial[(partial["Open"] == 1) & (partial["Sales"] > 0)][
            "Sales"
        ]
        assert std_partial == pytest.approx(float(open_partial.std(ddof=1)))

    def test_store_filter(self):
        history = pd.concat(
            [
                self._make_history(),
                self._make_history().assign(Store=2, Sales=1000),
            ],
            ignore_index=True,
        )
        std_store1 = calculate_historical_demand_std(history, store_id=1)
        std_store2 = calculate_historical_demand_std(history, store_id=2)
        assert std_store1 != std_store2
        assert std_store2 == pytest.approx(0.0)  # only one operating day for store 2

    def test_insufficient_history_returns_zero(self):
        history = pd.DataFrame(
            {"Date": ["2015-01-01"], "Open": [1], "Sales": [100.0]}
        )
        assert calculate_historical_demand_std(history) == pytest.approx(0.0)

    def test_missing_columns_raises(self):
        with pytest.raises(KeyError):
            calculate_historical_demand_std(pd.DataFrame({"Sales": [1, 2]}))


# ── End-to-end: forecast → optimizer (no retraining) ──────────────────────────

class TestForecastToOptimizerE2E:
    """
    Loads the frozen Phase 3 XGBoost artifact for inference only,
    then passes the predicted demand into the inventory optimizer.
    """

    @pytest.fixture
    def model_path(self):
        path = Path(__file__).resolve().parent.parent / "models" / "demand_forecaster.joblib"
        if not path.exists():
            pytest.skip("Phase 3 model artifact not found.")
        return path

    @pytest.fixture
    def metadata_path(self):
        return Path(__file__).resolve().parent.parent / "models" / "model_metadata.json"

    def _synthetic_feature_row(self) -> pd.DataFrame:
        """Minimal single-row feature vector matching Phase 2/3 schema."""
        return pd.DataFrame(
            [
                {
                    "Store": 1,
                    "DayOfWeek": 1,
                    "Open": 1,
                    "Promo": 0,
                    "SchoolHoliday": 0,
                    "CompetitionDistance": 1000.0,
                    "CompetitionOpenSinceMonth": 1,
                    "CompetitionOpenSinceYear": 2010,
                    "Promo2": 0,
                    "Promo2SinceWeek": 0,
                    "Promo2SinceYear": 0,
                    "year": 2015,
                    "month": 6,
                    "day": 15,
                    "day_of_week": 0,
                    "week_of_year": 25,
                    "quarter": 2,
                    "day_of_year": 166,
                    "is_weekend": 0,
                    "is_month_start": 0,
                    "is_month_end": 0,
                    "StoreType_encoded": 0,
                    "Assortment_encoded": 0,
                    "StateHoliday_encoded": 0,
                    "PromoInterval_encoded": 0,
                    "sales_lag_1": 5000.0,
                    "sales_lag_7": 4800.0,
                    "sales_lag_14": 4700.0,
                    "sales_lag_28": 4600.0,
                    "sales_rolling_mean_7": 4900.0,
                    "sales_rolling_mean_14": 4850.0,
                    "sales_rolling_mean_28": 4800.0,
                    "sales_rolling_std_7": 200.0,
                    "sales_rolling_std_28": 250.0,
                    "Sales": 5100.0,
                }
            ]
        )

    def test_xgboost_forecast_feeds_optimizer(self, model_path, metadata_path):
        model = joblib.load(model_path)
        row_df = self._synthetic_feature_row()
        feature_cols = load_model_feature_cols(metadata_path=metadata_path, df=row_df)
        X, _ = get_X_y(row_df, feature_cols)

        forecast_daily_demand = float(model.predict(X)[0])
        assert forecast_daily_demand > 0

        demand_std = calculate_historical_demand_std(
            pd.DataFrame(
                {
                    "Store": [1] * 14,
                    "Date": pd.date_range("2015-06-01", periods=14),
                    "Open": [1] * 14,
                    "Sales": np.linspace(4000, 5200, 14),
                }
            ),
            store_id=1,
        )

        result = optimize_inventory(
            current_inventory=3000.0,
            on_order_inventory=500.0,
            lead_time_days=7,
            service_level=0.95,
            review_period_days=7,
            forecast_daily_demand=forecast_daily_demand,
            demand_std=demand_std,
            store_id=1,
        )

        assert result.forecast_daily_demand == pytest.approx(forecast_daily_demand)
        assert result.reorder_point > 0
        assert result.decision in (ReorderDecision.REORDER, ReorderDecision.NO_REORDER)
        assert result.recommended_order_qty >= 0
