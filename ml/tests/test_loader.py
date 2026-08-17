import pytest
from pathlib import Path
import pandas as pd

from ml.src.loader import load_raw_dataset, load_all_raw_data


def test_load_raw_dataset_success(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("Store,Sales\n1,100\n2,200\n")
    
    df = load_raw_dataset(csv_file)
    assert isinstance(df, pd.DataFrame)
    assert df.shape == (2, 2)
    assert list(df.columns) == ["Store", "Sales"]


def test_load_raw_dataset_missing_file():
    missing_path = Path("non_existent_file.csv")
    with pytest.raises(FileNotFoundError):
        load_raw_dataset(missing_path)


def test_load_all_raw_data(tmp_path):
    (tmp_path / "train.csv").write_text("Store,Date,Sales\n1,2015-01-01,500\n")
    (tmp_path / "store.csv").write_text("Store,StoreType\n1,a\n")
    (tmp_path / "test.csv").write_text("Id,Store,Date\n1,1,2015-09-01\n")

    train_df, store_df, test_df = load_all_raw_data(tmp_path)
    assert len(train_df) == 1
    assert len(store_df) == 1
    assert len(test_df) == 1
