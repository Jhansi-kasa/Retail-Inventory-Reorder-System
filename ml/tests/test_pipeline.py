import pytest
import pandas as pd
from pathlib import Path

from ml.src.pipeline import run_pipeline


def test_run_pipeline_end_to_end(tmp_path):
    raw_dir = tmp_path / "raw"
    output_dir = tmp_path / "processed"
    raw_dir.mkdir()

    # Create dummy raw CSVs
    train_content = (
        "Store,DayOfWeek,Date,Sales,Customers,Open,Promo,StateHoliday,SchoolHoliday\n"
        "1,5,31-07-2015,5263,555,1,1,0,1\n"
        "1,4,30-07-2015,5020,546,1,1,0,1\n"
        "1,7,26-07-2015,0,0,0,0,0,0\n"
    )
    store_content = (
        "Store,StoreType,Assortment,CompetitionDistance,CompetitionOpenSinceMonth,CompetitionOpenSinceYear,Promo2,Promo2SinceWeek,Promo2SinceYear,PromoInterval\n"
        "1,c,a,1270,9,2008,0,,,\n"
    )
    test_content = (
        "Id,Store,DayOfWeek,Date,Open,Promo,StateHoliday,SchoolHoliday\n"
        "1,1,4,17-09-2015,1,1,0,0\n"
    )

    (raw_dir / "train.csv").write_text(train_content)
    (raw_dir / "store.csv").write_text(store_content)
    (raw_dir / "test.csv").write_text(test_content)

    summary = run_pipeline(raw_dir=raw_dir, output_dir=output_dir, filter_closed_stores=False)

    assert summary["processed_train_shape"] == (3, 18)
    assert summary["processed_store_shape"] == (1, 10)
    assert (output_dir / "train_processed.csv").exists()
    assert (output_dir / "store_processed.csv").exists()

    processed_df = pd.read_csv(output_dir / "train_processed.csv")
    assert len(processed_df) == 3
    assert "Open" in processed_df.columns
    assert (processed_df["Open"] == 0).sum() == 1
    assert processed_df["Store"].iloc[0] == 1
    assert processed_df["Date"].iloc[0] == "2015-07-26"  # Chronologically sorted: 26-07-2015 comes first
