import logging
from typing import Dict, Any, Tuple
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def parse_dates(df: pd.DataFrame, date_col: str = "Date") -> pd.DataFrame:
    """
    Parses date strings into pandas datetime objects using flexible format handling.
    """
    df = df.copy()
    if date_col in df.columns:
        logger.info(f"Parsing '{date_col}' column as datetime...")
        parsed = pd.to_datetime(df[date_col], format="%d-%m-%Y", errors="coerce").fillna(
            pd.to_datetime(df[date_col], format="%Y-%m-%d", errors="coerce")
        )
        if parsed.isnull().any():
            parsed = parsed.fillna(pd.to_datetime(df[date_col], format="mixed"))
        df[date_col] = parsed
    return df


def clean_store_data(store_df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Cleans store information by handling missing values in competition and promo data.
    
    Returns:
        Tuple of (cleaned_store_df, imputation_summary_dict)
    """
    store = store_df.copy()
    imputation_summary = {}

    # 1. CompetitionDistance missing values -> Impute with median
    missing_dist_count = store["CompetitionDistance"].isnull().sum()
    if missing_dist_count > 0:
        median_dist = float(store["CompetitionDistance"].median())
        store["CompetitionDistance"] = store["CompetitionDistance"].fillna(median_dist)
        imputation_summary["CompetitionDistance_imputed"] = missing_dist_count
        logger.info(f"Imputed {missing_dist_count} missing CompetitionDistance values with median ({median_dist}).")
    else:
        imputation_summary["CompetitionDistance_imputed"] = 0

    # 2. CompetitionOpenSinceMonth & CompetitionOpenSinceYear -> Fill 0
    missing_comp_month = store["CompetitionOpenSinceMonth"].isnull().sum()
    missing_comp_year = store["CompetitionOpenSinceYear"].isnull().sum()
    store["CompetitionOpenSinceMonth"] = store["CompetitionOpenSinceMonth"].fillna(0).astype(int)
    store["CompetitionOpenSinceYear"] = store["CompetitionOpenSinceYear"].fillna(0).astype(int)
    imputation_summary["CompetitionOpenSinceMonth_imputed"] = missing_comp_month
    imputation_summary["CompetitionOpenSinceYear_imputed"] = missing_comp_year

    # 3. Promo2 columns -> Fill 0 / 'None'
    missing_p2_week = store["Promo2SinceWeek"].isnull().sum()
    missing_p2_year = store["Promo2SinceYear"].isnull().sum()
    missing_p2_interval = store["PromoInterval"].isnull().sum()

    store["Promo2SinceWeek"] = store["Promo2SinceWeek"].fillna(0).astype(int)
    store["Promo2SinceYear"] = store["Promo2SinceYear"].fillna(0).astype(int)
    store["PromoInterval"] = store["PromoInterval"].fillna("NoPromo").astype(str)

    imputation_summary["Promo2SinceWeek_imputed"] = missing_p2_week
    imputation_summary["Promo2SinceYear_imputed"] = missing_p2_year
    imputation_summary["PromoInterval_imputed"] = missing_p2_interval

    logger.info("Store data cleaning completed successfully.")
    return store, imputation_summary


def clean_sales_data(
    train_df: pd.DataFrame, filter_closed_stores: bool = False
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Cleans training sales data:
    - Standardizes StateHoliday values
    - Preserves Open operating status column and closed-store records by default
    - Ensures valid numeric types for Sales and Customers
    """
    df = train_df.copy()
    stats = {}
    initial_rows = len(df)

    # Standardize StateHoliday: convert 0 or '0' to string '0'
    df["StateHoliday"] = df["StateHoliday"].astype(str).replace({"0.0": "0", "0": "0"})

    # Record operating status statistics
    closed_stores_count = int((df["Open"] == 0).sum())
    stats["initial_rows"] = initial_rows
    stats["closed_store_rows"] = closed_stores_count

    if filter_closed_stores:
        df = df[df["Open"] == 1].copy()
        df = df[df["Sales"] > 0].copy()
        filtered_rows = initial_rows - len(df)
        stats["retained_rows"] = len(df)
        stats["filtered_rows"] = filtered_rows
        logger.info(
            f"Filtered out {filtered_rows} closed/zero-sales rows. Retained {len(df)} open store sales records."
        )
    else:
        stats["retained_rows"] = len(df)
        stats["filtered_rows"] = 0
        logger.info(f"Preserved all {initial_rows} rows (including {closed_stores_count} closed store records) in base dataset.")

    return df, stats


def merge_sales_and_store(sales_df: pd.DataFrame, store_df: pd.DataFrame) -> pd.DataFrame:
    """
    Merges sales DataFrame with store information DataFrame using 'Store' key.
    """
    logger.info("Merging sales data with store metadata...")
    merged = pd.merge(sales_df, store_df, on="Store", how="left")
    logger.info(f"Merged dataset shape: {merged.shape}")
    return merged


def sort_data(df: pd.DataFrame, sort_cols: list = None) -> pd.DataFrame:
    """
    Sorts dataset chronologically by Store and Date.
    """
    if sort_cols is None:
        sort_cols = ["Store", "Date"]
    logger.info(f"Sorting dataset by {sort_cols}...")
    sorted_df = df.sort_values(by=sort_cols, ascending=[True, True]).reset_index(drop=True)
    return sorted_df
