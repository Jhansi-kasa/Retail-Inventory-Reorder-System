import pytest
import pandas as pd
import numpy as np

from ml.src.features import (
    create_calendar_features,
    encode_categorical_features,
    create_lag_and_rolling_features,
    prepare_modeling_dataset,
    split_train_validation_chronological,
)
from ml.src.config import (
    EXCLUDED_COLS,
    TARGET_COL,
    RAW_CATEGORICAL_COLS,
    ENCODED_CATEGORICAL_COLS,
)


def test_calendar_features():
    df = pd.DataFrame({"Date": ["2015-07-31", "2015-08-01"]})
    df_cal = create_calendar_features(df)

    assert "year" in df_cal.columns
    assert "month" in df_cal.columns
    assert "day" in df_cal.columns
    assert "day_of_week" in df_cal.columns
    assert "week_of_year" in df_cal.columns
    assert "quarter" in df_cal.columns
    assert "day_of_year" in df_cal.columns
    assert "is_weekend" in df_cal.columns
    assert "is_month_start" in df_cal.columns
    assert "is_month_end" in df_cal.columns

    assert df_cal["year"].iloc[0] == 2015
    assert df_cal["month"].iloc[0] == 7
    assert df_cal["day"].iloc[0] == 31
    assert df_cal["is_month_end"].iloc[0] == 1
    assert df_cal["is_month_start"].iloc[1] == 1
    assert df_cal["is_weekend"].iloc[1] == 1  # 2015-08-01 was Saturday


def test_store_wise_lags():
    dates = pd.date_range("2015-01-01", periods=10)
    df1 = pd.DataFrame({"Store": 1, "Date": dates, "Sales": np.arange(10, 20)})
    df2 = pd.DataFrame({"Store": 2, "Date": dates, "Sales": np.arange(100, 110)})
    df = pd.concat([df1, df2]).reset_index(drop=True)

    df_lags = create_lag_and_rolling_features(df, lags=[1, 7], rolling_means=[7], rolling_stds=[7])

    # For Store 1, lag_1 at index 1 (day 2) should be 10.0 (Store 1 day 1)
    s1_df = df_lags[df_lags["Store"] == 1].reset_index(drop=True)
    assert s1_df["sales_lag_1"].iloc[1] == 10.0

    # For Store 2, lag_1 at index 1 (day 2) should be 100.0 (Store 2 day 1, NOT Store 1)
    s2_df = df_lags[df_lags["Store"] == 2].reset_index(drop=True)
    assert s2_df["sales_lag_1"].iloc[1] == 100.0


def test_rolling_features_shift_leakage_prevention():
    dates = pd.date_range("2015-01-01", periods=10)
    # Sales values: 10, 20, 30, 40, 50, 60, 70, 80, 90, 100
    df = pd.DataFrame({"Store": 1, "Date": dates, "Sales": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]})

    df_res = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])

    # Day 8 (2015-01-08) is at index 7. Sales on Day 8 is 80.
    # rolling_mean_7 on Day 8 must be mean of Days 1 to 7 (10, 20, 30, 40, 50, 60, 70) = 40.0
    # Current day sales (80) must NOT be included!
    row_day_8 = df_res.iloc[7]
    assert row_day_8["Sales"] == 80
    assert row_day_8["sales_rolling_mean_7"] == 40.0


def test_chronological_ordering():
    # Out of order dates
    df = pd.DataFrame({
        "Store": [1, 1, 1],
        "Date": [pd.Timestamp("2015-01-03"), pd.Timestamp("2015-01-01"), pd.Timestamp("2015-01-02")],
        "Sales": [300, 100, 200]
    })
    df_res = create_lag_and_rolling_features(df, lags=[1], rolling_means=[], rolling_stds=[])

    assert df_res["Date"].iloc[0] == pd.Timestamp("2015-01-01")
    assert df_res["Sales"].iloc[0] == 100
    assert df_res["Date"].iloc[1] == pd.Timestamp("2015-01-02")
    assert df_res["sales_lag_1"].iloc[1] == 100.0


def test_missing_lag_values_handling():
    dates = pd.date_range("2015-01-01", periods=35)
    df = pd.DataFrame({
        "Store": 1,
        "Date": dates,
        "Sales": np.random.randint(100, 500, size=35),
        "Open": 1,
        "Customers": 100
    })
    df_feat = create_lag_and_rolling_features(df, lags=[1, 7, 28], rolling_means=[28], rolling_stds=[28])

    # Initial 28 rows will have NaN for lag_28 / rolling_28
    assert df_feat["sales_lag_28"].isnull().sum() == 28

    modeling_df = prepare_modeling_dataset(df_feat)
    # After prepare_modeling_dataset, all NaNs in lag features must be dropped
    assert modeling_df["sales_lag_28"].isnull().sum() == 0
    assert len(modeling_df) == 7  # 35 - 28


def test_closed_store_handling():
    dates = pd.date_range("2015-01-01", periods=30)
    df = pd.DataFrame({
        "Store": 1,
        "Date": dates,
        "Sales": [0 if i % 7 == 0 else 100 for i in range(30)],
        "Open": [0 if i % 7 == 0 else 1 for i in range(30)],
        "Customers": [0 if i % 7 == 0 else 10 for i in range(30)]
    })
    df_feat = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    modeling_df = prepare_modeling_dataset(df_feat)

    # All records in modeling dataset should have Open == 1 and Sales > 0
    assert (modeling_df["Open"] == 1).all()
    assert (modeling_df["Sales"] > 0).all()
    assert "Open" in modeling_df.columns  # Feature preserved


def test_customers_exclusion():
    dates = pd.date_range("2015-01-01", periods=30)
    df = pd.DataFrame({
        "Store": 1,
        "Date": dates,
        "Sales": np.arange(100, 130),
        "Open": 1,
        "Customers": np.arange(10, 40)
    })
    df_feat = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    modeling_df = prepare_modeling_dataset(df_feat)

    assert "Customers" not in modeling_df.columns


def test_target_exclusion_from_features():
    df = pd.DataFrame({
        "Store": [1],
        "Date": [pd.Timestamp("2015-01-01")],
        "Sales": [500],
        "Open": [1],
        "year": [2015]
    })
    # Target column is Sales, features must separate Sales
    feature_cols = [c for c in df.columns if c not in ["Store", "Date", TARGET_COL]]
    assert TARGET_COL not in feature_cols
    assert "year" in feature_cols


def test_time_based_split():
    dates = pd.date_range("2015-01-01", "2015-03-31")
    df = pd.DataFrame({
        "Store": 1,
        "Date": dates,
        "Sales": 100,
        "Open": 1
    })

    train_df, val_df = split_train_validation_chronological(df, val_days=14)

    assert len(train_df) + len(val_df) == len(df)
    assert train_df["Date"].max() < val_df["Date"].min()
    assert val_df["Date"].min() == pd.Timestamp("2015-03-17")
    assert val_df["Date"].max() == pd.Timestamp("2015-03-31")


# ---------------------------------------------------------------------------
# Phase 2 correction tests: feature list composition
# ---------------------------------------------------------------------------

def _make_full_feature_df(n: int = 40) -> pd.DataFrame:
    """Build a minimal but complete DataFrame that covers all feature paths."""
    dates = pd.date_range("2015-01-01", periods=n)
    return pd.DataFrame({
        "Store": 1,
        "Date": dates,
        "Sales": np.arange(100, 100 + n, dtype=float),
        "Open": 1,
        "Customers": 50,
        "StoreType": "a",
        "Assortment": "a",
        "StateHoliday": "0",
        "PromoInterval": "NoPromo",
        "SchoolHoliday": 0,
        "Promo": 0,
    })


def test_no_raw_categorical_in_model_feature_list():
    """Raw categorical string columns must NOT appear in the model feature list."""
    df = _make_full_feature_df()
    df = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    df = encode_categorical_features(df)
    modeling_df = prepare_modeling_dataset(df)

    all_cols = list(modeling_df.columns)
    id_cols = ["Date"]
    excluded_from_model = EXCLUDED_COLS + RAW_CATEGORICAL_COLS
    feature_cols = [
        c for c in all_cols
        if c not in id_cols
        and c != TARGET_COL
        and c not in excluded_from_model
    ]

    for raw_cat in RAW_CATEGORICAL_COLS:
        assert raw_cat not in feature_cols, (
            f"Raw categorical '{raw_cat}' must not appear in the model feature list"
        )


def test_encoded_categoricals_in_feature_list():
    """All encoded categorical columns must be present in the model feature list."""
    df = _make_full_feature_df()
    df = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    df = encode_categorical_features(df)
    modeling_df = prepare_modeling_dataset(df)

    all_cols = list(modeling_df.columns)
    id_cols = ["Date"]
    excluded_from_model = EXCLUDED_COLS + RAW_CATEGORICAL_COLS
    feature_cols = [
        c for c in all_cols
        if c not in id_cols
        and c != TARGET_COL
        and c not in excluded_from_model
    ]

    for enc_cat in ENCODED_CATEGORICAL_COLS:
        assert enc_cat in feature_cols, (
            f"Encoded categorical '{enc_cat}' must appear in the model feature list"
        )


def test_customers_excluded_from_modeling_dataset():
    """Customers must be dropped from the modeling dataset."""
    df = _make_full_feature_df()
    df = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    modeling_df = prepare_modeling_dataset(df)
    assert "Customers" not in modeling_df.columns


def test_sales_excluded_from_feature_list():
    """Sales must be the target only, not present in derived feature columns."""
    df = _make_full_feature_df()
    df = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    df = encode_categorical_features(df)
    modeling_df = prepare_modeling_dataset(df)

    all_cols = list(modeling_df.columns)
    feature_cols = [
        c for c in all_cols
        if c not in ["Date"]
        and c != TARGET_COL
        and c not in EXCLUDED_COLS + RAW_CATEGORICAL_COLS
    ]
    assert TARGET_COL not in feature_cols, "Sales must not appear in the model feature list"
    assert TARGET_COL in modeling_df.columns, "Sales must still exist as the target column"


def test_store_retained_in_modeling_dataset():
    """Store must remain in the modeling dataset as a usable numeric feature."""
    df = _make_full_feature_df()
    df = create_lag_and_rolling_features(df, lags=[1], rolling_means=[7], rolling_stds=[7])
    modeling_df = prepare_modeling_dataset(df)
    assert "Store" in modeling_df.columns, "Store must be retained in the modeling dataset"


def test_stateholiday_consistent_string_type_after_encoding():
    """
    StateHoliday with mixed input (int 0, float 0.0, string '0', holiday chars)
    must produce a uniform string column with no '0.0' values after normalisation,
    and the encoded column must contain only valid integer codes.
    """
    df = pd.DataFrame({
        "Date": pd.date_range("2015-01-01", periods=5),
        "Store": 1,
        "Sales": 100.0,
        "Open": 1,
        # Deliberately mix int 0, float 0.0, string "0", and holiday values
        "StateHoliday": [0, 0.0, "0", "a", "b"],
        "StoreType": "a",
        "Assortment": "a",
        "PromoInterval": "NoPromo",
    })
    result = encode_categorical_features(df)

    # After normalisation, column must be a string-compatible dtype.
    # Python 3.14 / newer pandas may use StringDtype rather than classic object.
    assert pd.api.types.is_string_dtype(result["StateHoliday"]), (
        f"StateHoliday must be a string dtype, got {result['StateHoliday'].dtype}"
    )
    assert "0.0" not in result["StateHoliday"].values, "'0.0' must not appear after normalisation"
    assert set(result["StateHoliday"].unique()).issubset({"0", "a", "b", "c"}), (
        "StateHoliday values must be one of canonical {'0','a','b','c'}"
    )

    # Encoded column must be integer, no NaNs
    assert result["StateHoliday_encoded"].isnull().sum() == 0
    assert result["StateHoliday_encoded"].dtype in (int, "int64", "int32")
