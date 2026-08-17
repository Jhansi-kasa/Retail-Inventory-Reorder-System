import logging
import json
from pathlib import Path
from typing import Dict, Any, Optional
import pandas as pd

from ml.src.config import (
    DATA_PROCESSED_DIR,
    FEATURES_TRAIN_PATH,
    FEATURES_VAL_PATH,
    FEATURE_METADATA_PATH,
    TARGET_COL,
    EXCLUDED_COLS,
    RAW_CATEGORICAL_COLS,
    ENCODED_CATEGORICAL_COLS,
    VALIDATION_WINDOW_DAYS,
)
from ml.src.features import (
    create_calendar_features,
    encode_categorical_features,
    create_lag_and_rolling_features,
    prepare_modeling_dataset,
    split_train_validation_chronological,
)

logger = logging.getLogger(__name__)


def run_feature_pipeline(
    processed_train_path: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    val_days: int = VALIDATION_WINDOW_DAYS,
) -> Dict[str, Any]:
    """
    Orchestrates the feature engineering pipeline:
    - Loads base processed training data
    - Generates calendar, categorical, lag, and rolling features
    - Applies modeling filters (excludes non-operating days & Customers, drops boundary lag NaNs)
    - Performs chronological train/validation split
    - Saves features_train.csv, features_validation.csv, and feature_metadata.json
    """
    input_path = Path(processed_train_path) if processed_train_path else DATA_PROCESSED_DIR / "train_processed.csv"
    out_dir = Path(output_dir) if output_dir else DATA_PROCESSED_DIR

    logger.info("==========================================")
    logger.info("Starting Phase 2 Feature Engineering Pipeline")
    logger.info("==========================================")

    if not input_path.exists():
        raise FileNotFoundError(f"Processed training file not found at {input_path}. Run Phase 1 pipeline first.")

    logger.info(f"Loading processed training data from {input_path}...")
    df = pd.read_csv(input_path)

    # 1. Calendar Features
    df = create_calendar_features(df)

    # 2. Categorical Encodings
    df = encode_categorical_features(df)

    # 3. Lag and Rolling Features (Store-grouped, shift applied to prevent leakage)
    df = create_lag_and_rolling_features(df)

    # 4. Modeling Dataset Filter (Excludes Customers & non-operating days, drops startup NaNs)
    modeling_df = prepare_modeling_dataset(df)

    # 5. Chronological Train / Validation Split
    train_df, val_df = split_train_validation_chronological(modeling_df, val_days=val_days)

    # 6. Metadata preparation
    all_cols = list(train_df.columns)

    # Columns that are pure identifiers / not model inputs
    id_cols = ["Date"]  # Store is kept as a numeric feature; Date is index-only
    target_col = TARGET_COL

    # Columns excluded from the model feature matrix
    #   - Customers: future leakage
    #   - Raw categoricals: replaced by their encoded counterparts
    excluded_from_model = EXCLUDED_COLS + RAW_CATEGORICAL_COLS

    feature_cols = [
        col for col in all_cols
        if col not in id_cols
        and col != target_col
        and col not in excluded_from_model
    ]

    numerical_cols = [
        col for col in feature_cols
        if col not in ENCODED_CATEGORICAL_COLS
        and not col.startswith("is_")
        and col not in RAW_CATEGORICAL_COLS
    ]

    metadata = {
        "target_column": target_col,
        "excluded_columns": {
            "leakage": EXCLUDED_COLS,
            "raw_categoricals_kept_in_csv_for_interpretability": RAW_CATEGORICAL_COLS,
        },
        "feature_columns": feature_cols,
        "categorical_encoded_columns": ENCODED_CATEGORICAL_COLS,
        "numerical_columns": numerical_cols,
        "dataset_shapes": {
            "features_train": list(train_df.shape),
            "features_validation": list(val_df.shape),
        },
        "date_ranges": {
            "train": [str(train_df["Date"].min()), str(train_df["Date"].max())],
            "validation": [str(val_df["Date"].min()), str(val_df["Date"].max())],
        },
        "missing_lags_handling_strategy": "Startup boundary NaN rows (first 28 days per store) were dropped to avoid artificial zero-demand bias.",
        "closed_store_handling_strategy": "Closed-store records were preserved in base dataset, then explicitly excluded in modeling dataset to train on active sales demand.",
        "leakage_prevention_rules": [
            "Lags grouped strictly by Store",
            "Rolling statistics computed after applying shift(1)",
            "Customers column excluded from forecasting features",
            "Raw categorical string columns excluded from feature matrix X (encoded versions used instead)",
            "Target column Sales excluded from feature matrix X",
            "Chronological out-of-time validation split (last 42 days)",
        ],
    }

    # 7. Save outputs
    out_dir.mkdir(parents=True, exist_ok=True)
    train_out_path = out_dir / "features_train.csv"
    val_out_path = out_dir / "features_validation.csv"
    meta_out_path = out_dir / "feature_metadata.json"

    logger.info(f"Saving features_train.csv to {train_out_path}...")
    train_df.to_csv(train_out_path, index=False)

    logger.info(f"Saving features_validation.csv to {val_out_path}...")
    val_df.to_csv(val_out_path, index=False)

    logger.info(f"Saving feature_metadata.json to {meta_out_path}...")
    with open(meta_out_path, "w") as f:
        json.dump(metadata, f, indent=2)

    logger.info("Feature engineering pipeline completed successfully!")
    return metadata


if __name__ == "__main__":
    meta = run_feature_pipeline()
    print("\n--- Feature Pipeline Execution Summary ---")
    print(json.dumps(meta, indent=2))
