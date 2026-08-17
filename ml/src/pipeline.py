import logging
from pathlib import Path
from typing import Dict, Any, Optional
import pandas as pd

from ml.src.config import (
    DATA_RAW_DIR,
    DATA_PROCESSED_DIR,
    REQUIRED_TRAIN_COLS,
    REQUIRED_STORE_COLS,
    REQUIRED_TEST_COLS,
)
from ml.src.loader import load_all_raw_data
from ml.src.validator import (
    validate_required_columns,
    validate_non_empty,
    validate_no_null_keys,
)
from ml.src.preprocess import (
    parse_dates,
    clean_store_data,
    clean_sales_data,
    merge_sales_and_store,
    sort_data,
)

logger = logging.getLogger(__name__)


def run_pipeline(
    raw_dir: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    filter_closed_stores: bool = False,
) -> Dict[str, Any]:
    """
    Executes the end-to-end data ingestion, validation, preprocessing, and saving pipeline.
    
    Args:
        raw_dir: Directory containing raw CSV datasets.
        output_dir: Directory to save processed CSV outputs.
        filter_closed_stores: Optional flag to filter out closed stores (default: False, preserving full dataset).
        
    Returns:
        Dictionary containing summary statistics and execution metadata.
    """
    raw_dir = Path(raw_dir) if raw_dir else DATA_RAW_DIR
    output_dir = Path(output_dir) if output_dir else DATA_PROCESSED_DIR

    logger.info("==========================================")
    logger.info("Starting Rossmann Data Preprocessing Pipeline")
    logger.info("==========================================")

    # 1. Load raw datasets
    train_df, store_df, test_df = load_all_raw_data(raw_dir)

    raw_shapes = {
        "train_raw_shape": train_df.shape,
        "store_raw_shape": store_df.shape,
        "test_raw_shape": test_df.shape,
    }

    # 2. Validate columns and non-emptiness
    validate_non_empty(train_df, "train.csv")
    validate_non_empty(store_df, "store.csv")
    validate_non_empty(test_df, "test.csv")

    validate_required_columns(train_df, REQUIRED_TRAIN_COLS, "train.csv")
    validate_required_columns(store_df, REQUIRED_STORE_COLS, "store.csv")
    validate_required_columns(test_df, REQUIRED_TEST_COLS, "test.csv")

    validate_no_null_keys(train_df, ["Store", "Date"], "train.csv")
    validate_no_null_keys(store_df, ["Store"], "store.csv")

    # 3. Parse Dates
    train_parsed = parse_dates(train_df, date_col="Date")
    test_parsed = parse_dates(test_df, date_col="Date")

    # 4. Clean store metadata
    cleaned_store, store_imputations = clean_store_data(store_df)

    # 5. Clean sales data (closed stores handling)
    cleaned_train, sales_stats = clean_sales_data(
        train_parsed, filter_closed_stores=filter_closed_stores
    )

    # 6. Merge sales with store metadata
    merged_df = merge_sales_and_store(cleaned_train, cleaned_store)

    # 7. Sort by Store and Date
    processed_df = sort_data(merged_df, sort_cols=["Store", "Date"])

    # 8. Post-processing Validation
    validate_no_null_keys(processed_df, ["Store", "Date", "Sales"], "train_processed")

    # 9. Save outputs
    output_dir.mkdir(parents=True, exist_ok=True)
    train_processed_path = output_dir / "train_processed.csv"
    store_processed_path = output_dir / "store_processed.csv"

    logger.info(f"Saving processed train data to {train_processed_path}...")
    processed_df.to_csv(train_processed_path, index=False)

    logger.info(f"Saving processed store data to {store_processed_path}...")
    cleaned_store.to_csv(store_processed_path, index=False)

    logger.info("Pipeline execution completed successfully!")

    summary = {
        "raw_shapes": raw_shapes,
        "processed_train_shape": processed_df.shape,
        "processed_store_shape": cleaned_store.shape,
        "store_imputations": store_imputations,
        "sales_stats": sales_stats,
        "train_date_range": (
            str(processed_df["Date"].min()),
            str(processed_df["Date"].max()),
        ),
        "output_train_path": str(train_processed_path),
        "output_store_path": str(store_processed_path),
    }

    return summary


if __name__ == "__main__":
    pipeline_summary = run_pipeline()
    print("\n--- Pipeline Summary ---")
    for key, val in pipeline_summary.items():
        print(f"{key}: {val}")
