"""
ml/src/train.py

XGBoost demand-forecasting model training.

Responsibilities
----------------
- Load the authoritative feature list from feature_metadata.json.
- Split X / y cleanly (no leakage columns in X).
- Train XGBRegressor with early stopping when supported.
- Return the trained model, the feature list used, and the number of trees.
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from ml.src.config import (
    TARGET_COL,
    EXCLUDED_COLS,
    RAW_CATEGORICAL_COLS,
    FEATURE_METADATA_PATH,
)

logger = logging.getLogger(__name__)

# ── Reproducibility ──────────────────────────────────────────────────────────
RANDOM_SEED = 42

# ── XGBoost hyper-parameters ─────────────────────────────────────────────────
XGB_PARAMS: Dict[str, Any] = {
    "objective": "reg:squarederror",
    "n_estimators": 500,
    "max_depth": 6,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": RANDOM_SEED,
    "n_jobs": -1,
}

# Columns that are NEVER part of the model feature matrix, regardless of CSV content
_NON_FEATURE_COLS = ["Date"] + [TARGET_COL] + EXCLUDED_COLS + RAW_CATEGORICAL_COLS


def load_model_feature_cols(
    metadata_path: Optional[Path] = None,
    df: Optional[pd.DataFrame] = None,
) -> List[str]:
    """
    Load the model feature list from ``feature_metadata.json``.

    Applies Phase 3 rules on top of the metadata:
      - exclude raw categorical string columns (encoded versions are used)
      - exclude target, leakage, and identifier columns
      - retain ``Store`` as a model feature

    Falls back to ``derive_feature_cols`` when metadata is unavailable.
    """
    meta_path = Path(metadata_path) if metadata_path else FEATURE_METADATA_PATH

    if meta_path.exists():
        with open(meta_path) as f:
            metadata = json.load(f)

        # Metadata may list raw categoricals; always exclude them from X.
        blocked = set(_NON_FEATURE_COLS + RAW_CATEGORICAL_COLS)
        feature_cols = [
            col
            for col in metadata["feature_columns"]
            if col not in blocked
        ]

        if "Store" not in feature_cols:
            feature_cols = ["Store"] + feature_cols

        if df is not None:
            missing = [c for c in feature_cols if c not in df.columns]
            if missing:
                raise KeyError(
                    f"Feature columns from metadata missing in DataFrame: {missing}"
                )

        logger.info(
            f"Loaded {len(feature_cols)} model feature columns from {meta_path.name}."
        )
        return feature_cols

    if df is None:
        raise FileNotFoundError(
            f"Feature metadata not found at {meta_path} and no DataFrame supplied."
        )

    logger.warning(
        f"Metadata not found at {meta_path}; deriving feature columns from DataFrame."
    )
    return derive_feature_cols(df)


def derive_feature_cols(df: pd.DataFrame) -> List[str]:
    """
    Derive the model feature column list from the DataFrame's actual columns.

    Excludes:
      - ``Date``            (index / identifier only)
      - ``Sales``           (target)
      - ``Customers``       (future leakage)
      - raw categorical str columns (StoreType, Assortment, StateHoliday, PromoInterval)

    Retains:
      - ``Store``           (numeric store identifier — valid model input)
      - all encoded categoricals
      - all lag and rolling features
      - all calendar features

    Parameters
    ----------
    df : DataFrame whose columns define the available feature space.

    Returns
    -------
    Ordered list of feature column names.
    """
    feature_cols = [c for c in df.columns if c not in _NON_FEATURE_COLS]
    logger.info(f"Derived {len(feature_cols)} model feature columns.")
    return feature_cols


def get_X_y(
    df: pd.DataFrame, feature_cols: List[str]
) -> Tuple[pd.DataFrame, np.ndarray]:
    """
    Extract feature matrix X and target vector y from a DataFrame.

    Parameters
    ----------
    df          : Dataset containing both features and target.
    feature_cols: Ordered list of feature column names.

    Returns
    -------
    (X, y) where X is a DataFrame and y is a 1-D numpy array.
    """
    missing = [c for c in feature_cols if c not in df.columns]
    if missing:
        raise KeyError(f"Feature columns missing from DataFrame: {missing}")
    X = df[feature_cols]
    y = df[TARGET_COL].values.astype(float)
    return X, y


def train_xgboost(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    feature_cols: List[str],
) -> Tuple[XGBRegressor, int]:
    """
    Train an XGBRegressor with optional early stopping.

    Parameters
    ----------
    train_df     : Training dataset (features + target).
    val_df       : Validation dataset used for early stopping only.
    feature_cols : Feature column names (derived from ``derive_feature_cols``).

    Returns
    -------
    (model, n_trees_used)
    """
    X_train, y_train = get_X_y(train_df, feature_cols)
    X_val, y_val = get_X_y(val_df, feature_cols)

    logger.info(
        f"Training XGBoost on {X_train.shape[0]:,} rows × {X_train.shape[1]} features."
    )
    logger.info(f"  Params: {XGB_PARAMS}")

    model = XGBRegressor(early_stopping_rounds=30, **XGB_PARAMS)

    try:
        model.fit(
            X_train,
            y_train,
            eval_set=[(X_val, y_val)],
            verbose=50,
        )
        n_trees = model.best_iteration + 1 if hasattr(model, "best_iteration") and model.best_iteration is not None else XGB_PARAMS["n_estimators"]
        logger.info(f"Training complete. Trees used (early stopping): {n_trees}")
    except TypeError:
        # Older XGBoost versions may not support early_stopping_rounds in constructor
        logger.warning("Early stopping not supported via constructor; training fixed n_estimators.")
        model = XGBRegressor(**XGB_PARAMS)
        model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=50)
        n_trees = XGB_PARAMS["n_estimators"]
        logger.info(f"Training complete. Fixed n_estimators: {n_trees}")

    return model, n_trees
