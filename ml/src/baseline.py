"""
ml/src/baseline.py

Historical-demand baseline for daily sales forecasting.

Strategy: use sales_lag_7 (same weekday last week) as the prediction.
Falls back to sales_lag_1 if sales_lag_7 is unavailable.
No model is trained — this is a pure lookup baseline.
"""
import logging
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

PREFERRED_LAG = "sales_lag_7"
FALLBACK_LAG = "sales_lag_1"


def predict_baseline(df: pd.DataFrame) -> np.ndarray:
    """
    Returns baseline predictions using the preferred historical lag feature.

    Parameters
    ----------
    df : pd.DataFrame
        Validation dataset that must contain at least one of
        ``sales_lag_7`` or ``sales_lag_1``.

    Returns
    -------
    np.ndarray of shape (n_rows,) with non-negative float predictions.

    Raises
    ------
    KeyError
        If neither the preferred nor the fallback lag column is found.
    """
    if PREFERRED_LAG in df.columns:
        lag_col = PREFERRED_LAG
        logger.info(f"Baseline using '{lag_col}' as prediction.")
    elif FALLBACK_LAG in df.columns:
        lag_col = FALLBACK_LAG
        logger.warning(
            f"'{PREFERRED_LAG}' not found; falling back to '{FALLBACK_LAG}'."
        )
    else:
        raise KeyError(
            f"Baseline requires '{PREFERRED_LAG}' or '{FALLBACK_LAG}' in the "
            f"DataFrame, but neither was found. Columns: {list(df.columns)}"
        )

    preds = df[lag_col].values.astype(float)
    # Clip negative predictions to 0 (should not happen with real sales data)
    preds = np.clip(preds, 0.0, None)
    return preds
