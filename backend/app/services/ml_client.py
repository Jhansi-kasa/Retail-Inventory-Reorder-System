"""
backend/app/services/ml_client.py

Client interface connecting FastAPI backend to the Phase 3 XGBoost demand forecaster
and Phase 4 demand variability calculation.
"""
import logging
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any
from datetime import timedelta
import joblib
import numpy as np
import pandas as pd

from backend.app.core.config import settings
from ml.src.train import load_model_feature_cols, get_X_y
from ml.src.inventory_optimizer import calculate_historical_demand_std

logger = logging.getLogger(__name__)


class MLClient:
    """Manages model artifact loading and inference for backend requests."""

    def __init__(self):
        self._model = None
        self._feature_cols: Optional[List[str]] = None
        self._features_val_df: Optional[pd.DataFrame] = None
        self._sales_history_df: Optional[pd.DataFrame] = None

    @property
    def model(self):
        """Lazy loader for XGBoost model."""
        if self._model is None:
            if not settings.MODEL_PATH.exists():
                raise FileNotFoundError(
                    f"Trained XGBoost model not found at {settings.MODEL_PATH}."
                )
            logger.info(f"Loading XGBoost model from {settings.MODEL_PATH} ...")
            self._model = joblib.load(settings.MODEL_PATH)
        return self._model

    @property
    def feature_cols(self) -> List[str]:
        """Load and cache model feature columns."""
        if self._feature_cols is None:
            self._feature_cols = load_model_feature_cols(
                metadata_path=settings.MODEL_METADATA_PATH
            )
        return self._feature_cols

    @property
    def features_val_df(self) -> pd.DataFrame:
        """Lazy loader for validation features dataset used for real inference."""
        if self._features_val_df is None:
            if settings.FEATURES_VAL_PATH.exists():
                logger.info(f"Loading validation features from {settings.FEATURES_VAL_PATH} ...")
                self._features_val_df = pd.read_csv(
                    settings.FEATURES_VAL_PATH, parse_dates=["Date"]
                )
            else:
                logger.warning(
                    f"Validation features not found at {settings.FEATURES_VAL_PATH}."
                )
                self._features_val_df = pd.DataFrame()
        return self._features_val_df

    @property
    def sales_history_df(self) -> pd.DataFrame:
        """Lazy loader for processed sales history used for demand std calculation."""
        if self._sales_history_df is None:
            if settings.SALES_DATA_PATH.exists():
                logger.info(f"Loading sales history from {settings.SALES_DATA_PATH} ...")
                self._sales_history_df = pd.read_csv(
                    settings.SALES_DATA_PATH, parse_dates=["Date"]
                )
            else:
                logger.warning(
                    f"Sales history dataset not found at {settings.SALES_DATA_PATH}."
                )
                self._sales_history_df = pd.DataFrame()
        return self._sales_history_df

    def is_model_loaded(self) -> bool:
        """Check if model artifact exists and can be loaded."""
        try:
            _ = self.model
            return True
        except Exception as exc:
            logger.warning(f"Model check failed: {exc}")
            return False

    def predict_demand(self, store_id: int) -> float:
        """
        Generate daily sales demand forecast for a store using the frozen Phase 3 XGBoost model.

        Looks up the latest feature row for the store from the validation feature set,
        extracts the feature matrix X, and runs model.predict().
        """
        val_df = self.features_val_df
        feature_cols = self.feature_cols

        if not val_df.empty and "Store" in val_df.columns:
            store_rows = val_df[val_df["Store"] == store_id]
            if not store_rows.empty:
                # Take the latest available feature vector for this store
                latest_row = store_rows.sort_values("Date").iloc[[-1]]
                X, _ = get_X_y(latest_row, feature_cols)
                pred = float(self.model.predict(X)[0])
                return max(0.0, pred)

        # Fallback if specific store rows are not in the validation slice
        # Use mean store feature vector with this store_id
        logger.info(f"Using default feature vector for store {store_id} inference.")
        default_vector = {col: 0.0 for col in feature_cols}
        default_vector["Store"] = store_id
        default_vector["Open"] = 1
        default_vector["DayOfWeek"] = 2
        default_vector["month"] = 7
        default_vector["year"] = 2015
        default_vector["Sales"] = 0.0  # target placeholder for get_X_y

        dummy_df = pd.DataFrame([default_vector])
        X, _ = get_X_y(dummy_df, feature_cols)
        pred = float(self.model.predict(X)[0])
        return max(0.0, pred)

    def calculate_demand_std(self, store_id: int) -> float:
        """
        Calculate historical daily demand standard deviation for the store
        using the Phase 4 calculate_historical_demand_std utility (no future leakage).
        """
        sales_df = self.sales_history_df
        if not sales_df.empty and "Store" in sales_df.columns:
            demand_std = calculate_historical_demand_std(
                sales_df,
                store_id=store_id,
            )
            if demand_std > 0:
                return demand_std

        # Fallback to general historical std or safe default if store history is brief
        return 150.0

    def predict_demand_and_std(self, store_id: int) -> Tuple[float, float]:
        """Return both forecasted daily demand and historical demand standard deviation."""
        forecast = self.predict_demand(store_id)
        demand_std = self.calculate_demand_std(store_id)
        return forecast, demand_std

    def get_model_performance_metadata(self) -> Dict[str, Any]:
        """Load and return model training metadata and explainability metrics."""
        import json
        meta_path = settings.MODEL_PATH.parent / "model_metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Model metadata not found at {meta_path}")
        return json.loads(meta_path.read_text(encoding="utf-8"))

    def get_store_demand_history(self, store_id: int) -> List[Dict[str, Any]]:
        """
        Generate time-series demand history containing both actual sales and
        model-forecasted daily demand for the given store.
        """
        val_df = self.features_val_df
        history_points: List[Dict[str, Any]] = []

        if not val_df.empty and "Store" in val_df.columns:
            store_rows = val_df[val_df["Store"] == store_id].copy()
            if not store_rows.empty and "Date" in store_rows.columns:
                store_rows = store_rows.sort_values("Date")
                feature_cols = self.feature_cols
                
                try:
                    X, _ = get_X_y(store_rows, feature_cols)
                    preds = self.model.predict(X)
                except Exception as exc:
                    logger.warning(f"Batch prediction for store {store_id} history failed: {exc}")
                    preds = [self.predict_demand(store_id)] * len(store_rows)

                for idx, (_, row) in enumerate(store_rows.iterrows()):
                    pred_val = float(preds[idx]) if idx < len(preds) else 0.0
                    history_points.append({
                        "date": str(row.get("Date", "")),
                        "actual_sales": float(row.get("Sales", 0.0)),
                        "predicted_sales": round(max(0.0, pred_val), 2),
                        "open": int(row.get("Open", 1)),
                        "promo": int(row.get("Promo", 0)),
                        "day_of_week": int(row.get("DayOfWeek", row.get("day_of_week", 1))),
                    })
                return history_points

        # Fallback if no validation rows exist for this store: generate a single forecast point
        forecast = self.predict_demand(store_id)
        history_points.append({
            "date": "Forecast Baseline",
            "actual_sales": None,
            "predicted_sales": round(forecast, 2),
            "open": 1,
            "promo": 0,
            "day_of_week": 1,
        })
        return history_points

    def predict_7_day_forecast(
        self,
        store_id: int,
        start_day_index: int = 1,
        custom_history: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Generate a multi-day XGBoost forecast for the next 7 days without repeating a static value.
        
        Features:
        - Accurately builds calendar features (day of week, weekend, month, etc.) for each separate day.
        - Autoregressively updates sales_lag_1, sales_lag_7, sales_lag_14, sales_lag_28,
          and rolling statistics (mean_7, mean_14, mean_28, std_7, std_28) after each predicted day.
        - Respects user-evaluated actual sales for evaluated historical days when provided.
        """
        val_df = self.features_val_df
        sales_df = self.sales_history_df
        feature_cols = self.feature_cols

        # 1. Base sales sequence from historical dataset
        store_sales = pd.DataFrame()
        if not sales_df.empty and "Store" in sales_df.columns:
            store_sales = sales_df[sales_df["Store"] == store_id].sort_values("Date")
        
        if not store_sales.empty:
            sales_history = list(store_sales["Sales"].astype(float).values)
            last_date = store_sales["Date"].max()
        else:
            sales_history = [self.predict_demand(store_id)] * 30
            last_date = pd.Timestamp("2015-07-31")

        # 2. Extract base static store characteristics
        store_val = pd.DataFrame()
        if not val_df.empty and "Store" in val_df.columns:
            store_val = val_df[val_df["Store"] == store_id].sort_values("Date")
        
        if not store_val.empty:
            base_row = store_val.iloc[-1].to_dict()
        else:
            base_row = {col: 0.0 for col in feature_cols}
            base_row["Store"] = store_id
            base_row["Open"] = 1
            base_row["Promo"] = 0
            base_row["SchoolHoliday"] = 0
            base_row["CompetitionDistance"] = 1000.0
            base_row["StoreType_encoded"] = 0
            base_row["Assortment_encoded"] = 0
            base_row["StateHoliday_encoded"] = 0
            base_row["PromoInterval_encoded"] = 0

        # 3. If custom history provided (from simulation), integrate evaluated sales into sequence
        if custom_history:
            for hist_item in custom_history:
                act = hist_item.get("actual_sales")
                pred = hist_item.get("predicted_sales") or hist_item.get("daily_demand")
                if hist_item.get("is_user_actual") and act is not None:
                    sales_history.append(float(act))
                elif pred is not None:
                    sales_history.append(float(pred))

        forecast_points = []
        curr_date = last_date + timedelta(days=(start_day_index - 1))

        for step in range(1, 8):
            day_num = start_day_index + step - 1
            curr_date = curr_date + timedelta(days=1)
            row = dict(base_row)

            # Calendar features for this specific date
            row["Date"] = curr_date
            row["year"] = int(curr_date.year)
            row["month"] = int(curr_date.month)
            row["day"] = int(curr_date.day)
            row["day_of_week"] = int(curr_date.weekday())
            row["DayOfWeek"] = int(curr_date.isoweekday())
            row["week_of_year"] = int(curr_date.isocalendar()[1])
            row["quarter"] = int((curr_date.month - 1) // 3 + 1)
            row["day_of_year"] = int(curr_date.timetuple().tm_yday)
            row["is_weekend"] = 1 if curr_date.weekday() >= 5 else 0
            row["is_month_start"] = 1 if curr_date.day == 1 else 0
            row["is_month_end"] = 1 if (curr_date + timedelta(days=1)).day == 1 else 0
            
            # Store open logic (most stores closed Sunday, Open otherwise unless holiday)
            row["Open"] = 0 if curr_date.isoweekday() == 7 else 1

            # Autoregressive lag features from updated sequence
            row["sales_lag_1"] = float(sales_history[-1]) if len(sales_history) >= 1 else 0.0
            row["sales_lag_7"] = float(sales_history[-7]) if len(sales_history) >= 7 else 0.0
            row["sales_lag_14"] = float(sales_history[-14]) if len(sales_history) >= 14 else 0.0
            row["sales_lag_28"] = float(sales_history[-28]) if len(sales_history) >= 28 else 0.0

            # Rolling statistics from updated sequence
            s7 = pd.Series(sales_history[-7:])
            s14 = pd.Series(sales_history[-14:])
            s28 = pd.Series(sales_history[-28:])
            row["sales_rolling_mean_7"] = float(s7.mean())
            row["sales_rolling_mean_14"] = float(s14.mean())
            row["sales_rolling_mean_28"] = float(s28.mean())
            row["sales_rolling_std_7"] = float(s7.std()) if len(s7) > 1 else 0.0
            row["sales_rolling_std_28"] = float(s28.std()) if len(s28) > 1 else 0.0
            row["Sales"] = 0.0  # Placeholder for get_X_y

            df_row = pd.DataFrame([row])
            X, _ = get_X_y(df_row, feature_cols)
            if row["Open"] == 1:
                pred = float(self.model.predict(X)[0])
                pred = max(100.0, pred)
            else:
                pred = 0.0

            forecast_val = int(round(pred))
            forecast_points.append({
                "day": day_num,
                "day_label": f"Day {day_num}",
                "date": curr_date.strftime("%Y-%m-%d"),
                "predicted_sales": forecast_val,
                "is_weekend": bool(row["is_weekend"]),
                "open": int(row["Open"]),
            })

            # Append predicted demand to sequence for next day's lag/rolling updates
            sales_history.append(float(pred))

        return forecast_points


ml_client = MLClient()
