import pytest
import pandas as pd
import numpy as np

from ml.src.preprocess import (
    parse_dates,
    clean_store_data,
    clean_sales_data,
    merge_sales_and_store,
    sort_data,
)


def test_parse_dates():
    df = pd.DataFrame({"Date": ["31-07-2015", "2015-08-01"]})
    parsed = parse_dates(df, "Date")
    assert pd.api.types.is_datetime64_any_dtype(parsed["Date"])
    assert parsed["Date"].iloc[0] == pd.Timestamp("2015-07-31")
    assert parsed["Date"].iloc[1] == pd.Timestamp("2015-08-01")


def test_clean_store_data():
    store_df = pd.DataFrame(
        {
            "Store": [1, 2],
            "StoreType": ["a", "b"],
            "Assortment": ["a", "c"],
            "CompetitionDistance": [100.0, np.nan],
            "CompetitionOpenSinceMonth": [np.nan, 5.0],
            "CompetitionOpenSinceYear": [np.nan, 2010.0],
            "Promo2": [0, 1],
            "Promo2SinceWeek": [np.nan, 14.0],
            "Promo2SinceYear": [np.nan, 2011.0],
            "PromoInterval": [np.nan, "Jan,Apr,Jul,Oct"],
        }
    )

    cleaned, summary = clean_store_data(store_df)

    assert cleaned["CompetitionDistance"].isnull().sum() == 0
    assert cleaned["CompetitionDistance"].iloc[1] == 100.0  # imputed median
    assert cleaned["CompetitionOpenSinceMonth"].iloc[0] == 0
    assert cleaned["PromoInterval"].iloc[0] == "NoPromo"
    assert summary["CompetitionDistance_imputed"] == 1


def test_clean_sales_data_preserves_closed_stores_by_default():
    train_df = pd.DataFrame(
        {
            "Store": [1, 1, 2],
            "Sales": [500, 0, 1000],
            "Open": [1, 0, 1],
            "StateHoliday": ["0", 0, "a"],
        }
    )

    cleaned, stats = clean_sales_data(train_df, filter_closed_stores=False)

    assert len(cleaned) == 3  # All 3 records preserved
    assert "Open" in cleaned.columns
    assert (cleaned["Open"] == 0).sum() == 1  # Closed store record preserved
    assert cleaned["StateHoliday"].tolist() == ["0", "0", "a"]
    assert stats["filtered_rows"] == 0
    assert stats["closed_store_rows"] == 1


def test_clean_sales_data_explicit_filtering():
    train_df = pd.DataFrame(
        {
            "Store": [1, 1, 2],
            "Sales": [500, 0, 1000],
            "Open": [1, 0, 1],
            "StateHoliday": ["0", 0, "a"],
        }
    )

    cleaned, stats = clean_sales_data(train_df, filter_closed_stores=True)

    assert len(cleaned) == 2
    assert (cleaned["Open"] == 1).all()
    assert (cleaned["Sales"] > 0).all()
    assert stats["filtered_rows"] == 1


def test_merge_sales_and_store():
    sales = pd.DataFrame({"Store": [1, 2], "Sales": [100, 200]})
    store = pd.DataFrame({"Store": [1, 2], "StoreType": ["a", "b"]})

    merged = merge_sales_and_store(sales, store)
    assert merged.shape == (2, 3)
    assert "StoreType" in merged.columns


def test_sort_data():
    df = pd.DataFrame(
        {
            "Store": [2, 1, 1],
            "Date": [
                pd.Timestamp("2015-01-02"),
                pd.Timestamp("2015-01-02"),
                pd.Timestamp("2015-01-01"),
            ],
        }
    )
    sorted_df = sort_data(df, ["Store", "Date"])
    assert sorted_df["Store"].tolist() == [1, 1, 2]
    assert sorted_df["Date"].iloc[0] == pd.Timestamp("2015-01-01")
    assert sorted_df["Date"].iloc[1] == pd.Timestamp("2015-01-02")
