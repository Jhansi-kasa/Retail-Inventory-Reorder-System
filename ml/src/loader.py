import logging
from pathlib import Path
from typing import Dict, Tuple
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def load_raw_dataset(file_path: Path) -> pd.DataFrame:
    """
    Loads a single CSV dataset from raw storage.
    
    Args:
        file_path: Path to the CSV file.
        
    Returns:
        pd.DataFrame containing loaded dataset.
        
    Raises:
        FileNotFoundError: If the CSV file does not exist.
        ValueError: If file is empty or corrupted.
    """
    if not file_path.exists():
        logger.error(f"Dataset file missing: {file_path}")
        raise FileNotFoundError(f"Missing required raw dataset file: {file_path}")
        
    logger.info(f"Loading raw dataset from {file_path.name}...")
    try:
        df = pd.read_csv(file_path, low_memory=False)
        logger.info(f"Successfully loaded {file_path.name} with shape {df.shape}")
        return df
    except Exception as e:
        logger.error(f"Failed to read CSV at {file_path}: {e}")
        raise ValueError(f"Corrupted or invalid CSV file: {file_path}") from e


def load_all_raw_data(data_dir: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Loads train.csv, store.csv, and test.csv from data directory.
    
    Args:
        data_dir: Directory containing raw CSV files.
        
    Returns:
        Tuple of (train_df, store_df, test_df).
    """
    train_path = data_dir / "train.csv"
    store_path = data_dir / "store.csv"
    test_path = data_dir / "test.csv"
    
    train_df = load_raw_dataset(train_path)
    store_df = load_raw_dataset(store_path)
    test_df = load_raw_dataset(test_path)
    
    return train_df, store_df, test_df
