import pytest
import pandas as pd

from ml.src.validator import (
    validate_required_columns,
    validate_non_empty,
    validate_no_null_keys,
)


def test_validate_required_columns_pass():
    df = pd.DataFrame({"Store": [1], "Sales": [100]})
    validate_required_columns(df, ["Store", "Sales"], "test_dataset")


def test_validate_required_columns_fail():
    df = pd.DataFrame({"Store": [1]})
    with pytest.raises(ValueError, match="missing required columns"):
        validate_required_columns(df, ["Store", "Sales"], "test_dataset")


def test_validate_non_empty():
    df_empty = pd.DataFrame()
    with pytest.raises(ValueError, match="is empty"):
        validate_non_empty(df_empty, "empty_dataset")

    df_valid = pd.DataFrame({"a": [1]})
    validate_non_empty(df_valid, "valid_dataset")


def test_validate_no_null_keys():
    df_null = pd.DataFrame({"Store": [1, None], "Date": ["2015-01-01", "2015-01-02"]})
    with pytest.raises(ValueError, match="contains NULL values"):
        validate_no_null_keys(df_null, ["Store"], "null_key_dataset")
