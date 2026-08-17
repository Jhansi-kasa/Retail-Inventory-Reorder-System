import logging
from typing import Tuple, Dict, Any, List
import pandas as pd
import numpy as np

from ml.src.config import (
    LAG_WINDOWS,
    ROLLING_MEAN_WINDOWS,
    ROLLING_STD_WINDOWS,
    VALIDATION_WINDOW_DAYS,
    TARGET_COL,
    EXCLUDED_COLS,
    RAW_CATEGORICAL_COLS,
    ENCODED_CATEGORICAL_COLS,
    STORE_TYPE_MAP,
    ASSORTMENT_MAP,
    STATE_HOLIDAY_MAP,
    PROMO_INTERVAL_MAP,
)

logger = logging.getLogger(__name__)


def create_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Extracts calendar and temporal features from Date column.
    
    Features created:
    - year, month, day
    - day_of_week (0=Mon, 6=Sun)
    - week_of_year
    - quarter
    - day_of_year
    - is_weekend (1 if Saturday or Sunday, else 0)
    - is_month_start (1 if day is 1st of month, else 0)
    - is_month_end (1 if day is last day of month, else 0)
    """
    df = df.copy()
    if not pd.api.types.is_datetime64_any_dtype(df["Date"]):
        df["Date"] = pd.to_datetime(df["Date"])

    logger.info("Generating calendar features...")
    df["year"] = df["Date"].dt.year
    df["month"] = df["Date"].dt.month
    df["day"] = df["Date"].dt.day
    df["day_of_week"] = df["Date"].dt.dayofweek
    df["week_of_year"] = df["Date"].dt.isocalendar().week.astype(int)
    df["quarter"] = df["Date"].dt.quarter
    df["day_of_year"] = df["Date"].dt.dayofyear
    df["is_weekend"] = (df["Date"].dt.dayofweek >= 5).astype(int)
    df["is_month_start"] = df["Date"].dt.is_month_start.astype(int)
    df["is_month_end"] = df["Date"].dt.is_month_end.astype(int)

    return df


def encode_categorical_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Encodes categorical features into integer representations.

    StateHoliday is first normalised to a consistent string representation:
    numeric 0 (loaded as int or float, becoming "0.0" after .astype(str))
    is mapped to canonical "0" so that STATE_HOLIDAY_MAP never misses a key.

    Categoricals encoded:
    - StoreType
    - Assortment
    - StateHoliday  (normalised first)
    - PromoInterval
    """
    df = df.copy()
    logger.info("Encoding categorical features...")

    # --- StateHoliday normalisation -----------------------------------------
    # Raw column can contain int 0, float 0.0, or strings "0", "a", "b", "c".
    # After .astype(str), int/float 0 becomes "0" or "0.0"; unify to "0".
    df["StateHoliday"] = (
        df["StateHoliday"]
        .astype(str)
        .str.strip()
        .replace({"0.0": "0", "nan": "0"})
    )
    # -------------------------------------------------------------------------

    df["StoreType_encoded"] = df["StoreType"].map(STORE_TYPE_MAP).fillna(0).astype(int)
    df["Assortment_encoded"] = df["Assortment"].map(ASSORTMENT_MAP).fillna(0).astype(int)
    df["StateHoliday_encoded"] = (
        df["StateHoliday"].map(STATE_HOLIDAY_MAP).fillna(0).astype(int)
    )
    df["PromoInterval_encoded"] = (
        df["PromoInterval"].astype(str).map(PROMO_INTERVAL_MAP).fillna(0).astype(int)
    )

    return df


def create_lag_and_rolling_features(
    df: pd.DataFrame,
    lags: List[int] = None,
    rolling_means: List[int] = None,
    rolling_stds: List[int] = None,
) -> pd.DataFrame:
    """
    Calculates store-wise lag and rolling window features.
    
    Critical leakage rules applied:
    - Sorts chronologically by Store and Date first.
    - Lags calculated independently per Store.
    - Rolling calculations apply shift(1) first to strictly exclude current day Sales.
    """
    df = df.copy()
    if lags is None:
        lags = LAG_WINDOWS
    if rolling_means is None:
        rolling_means = ROLLING_MEAN_WINDOWS
    if rolling_stds is None:
        rolling_stds = ROLLING_STD_WINDOWS

    if not pd.api.types.is_datetime64_any_dtype(df["Date"]):
        df["Date"] = pd.to_datetime(df["Date"])

    # Strict sorting by Store, Date
    df = df.sort_values(by=["Store", "Date"], ascending=[True, True]).reset_index(drop=True)
    logger.info("Calculating store-wise lag and rolling features...")

    # Lag features
    for lag in lags:
        col_name = f"sales_lag_{lag}"
        df[col_name] = df.groupby("Store")["Sales"].shift(lag)

    # Rolling mean features (shift 1 applied prior to rolling)
    for window in rolling_means:
        col_name = f"sales_rolling_mean_{window}"
        df[col_name] = (
            df.groupby("Store")["Sales"]
            .shift(1)
            .transform(lambda x: x.rolling(window=window).mean())
        )

    # Rolling std features (shift 1 applied prior to rolling)
    for window in rolling_stds:
        col_name = f"sales_rolling_std_{window}"
        df[col_name] = (
            df.groupby("Store")["Sales"]
            .shift(1)
            .transform(lambda x: x.rolling(window=window).std())
        )

    return df


def prepare_modeling_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """
    Prepares dataset for modeling:
    - Filters for operating store days (Open == 1 & Sales > 0)
    - Drops initial boundary rows per store where lag/rolling features are NaN
    - Excludes 'Customers' column to prevent future leakage
    """
    df = df.copy()
    initial_shape = df.shape
    logger.info(f"Initial raw dataset shape before modeling filter: {initial_shape}")

    # Exclude non-operating days for active demand modeling while keeping Open feature
    df = df[(df["Open"] == 1) & (df["Sales"] > 0)].copy()

    # Identify all created lag and rolling feature columns
    lag_cols = [c for c in df.columns if c.startswith("sales_lag_") or c.startswith("sales_rolling_")]

    # Drop startup NaNs resulting from lag calculations
    df = df.dropna(subset=lag_cols).reset_index(drop=True)

    # Drop excluded columns (e.g. Customers)
    for col in EXCLUDED_COLS:
        if col in df.columns:
            df = df.drop(columns=[col])
            logger.info(f"Excluded column '{col}' from feature matrix.")

    logger.info(f"Filtered modeling dataset shape: {df.shape}")
    return df


def split_train_validation_chronological(
    df: pd.DataFrame, val_days: int = VALIDATION_WINDOW_DAYS
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Splits dataset chronologically into train and validation sets.
    Validation set represents the last `val_days` of available timeline.
    """
    df = df.copy()
    if not pd.api.types.is_datetime64_any_dtype(df["Date"]):
        df["Date"] = pd.to_datetime(df["Date"])

    max_date = df["Date"].max()
    split_cutoff = max_date - pd.Timedelta(days=val_days)

    train_df = df[df["Date"] < split_cutoff].copy().reset_index(drop=True)
    val_df = df[df["Date"] >= split_cutoff].copy().reset_index(drop=True)

    logger.info(f"Chronological split cutoff date: {split_cutoff}")
    logger.info(
        f"Train set: {len(train_df)} rows ({train_df['Date'].min()} to {train_df['Date'].max()})"
    )
    logger.info(
        f"Validation set: {len(val_df)} rows ({val_df['Date'].min()} to {val_df['Date'].max()})"
    )

    return train_df, val_df
