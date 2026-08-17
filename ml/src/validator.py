import logging
from typing import List
import pandas as pd

logger = logging.getLogger(__name__)


def validate_required_columns(df: pd.DataFrame, required_cols: List[str], dataset_name: str) -> None:
    """
    Validates that all expected columns exist in the DataFrame.
    
    Args:
        df: DataFrame to validate.
        required_cols: List of required column names.
        dataset_name: Name of the dataset for log context.
        
    Raises:
        ValueError: If any required column is missing.
    """
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        msg = f"Dataset '{dataset_name}' is missing required columns: {missing_cols}"
        logger.error(msg)
        raise ValueError(msg)
    logger.info(f"Column validation passed for '{dataset_name}'.")


def validate_non_empty(df: pd.DataFrame, dataset_name: str) -> None:
    """
    Validates that DataFrame is not empty.
    """
    if df.empty:
        msg = f"Dataset '{dataset_name}' is empty (0 rows)."
        logger.error(msg)
        raise ValueError(msg)


def validate_no_null_keys(df: pd.DataFrame, key_cols: List[str], dataset_name: str) -> None:
    """
    Validates that primary key/identifier columns do not contain NaN values.
    """
    for col in key_cols:
        if col in df.columns and df[col].isnull().any():
            msg = f"Dataset '{dataset_name}' contains NULL values in critical key column '{col}'"
            logger.error(msg)
            raise ValueError(msg)
