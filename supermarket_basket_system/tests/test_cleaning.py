import pandas as pd
import pytest

from basket_system.data_cleaner import DataCleaner
from basket_system.data_loader import DataLoader, DataValidationError


def test_missing_column_is_rejected():
    with pytest.raises(DataValidationError):
        DataLoader.validate_columns(pd.DataFrame(columns=["Member_number", "Date"]))


def test_normalise_item():
    assert DataCleaner.normalise_item("  Whole   Milk ") == "whole milk"
    assert DataCleaner.normalise_item(None) == ""


def test_clean_counts(raw_df):
    clean, report = DataCleaner().clean(raw_df)
    assert report.rows_in == 12
    assert report.missing_dropped == 1
    assert report.invalid_date_dropped == 1
    assert report.exact_duplicate_rows == 1
    assert report.rows_out == 9
    assert clean["basket_id"].nunique() == 4
    assert clean["date"].min() == pd.Timestamp("2015-01-01")


def test_duplicate_policies(raw_df):
    agg, _ = DataCleaner(duplicate_policy="aggregate").clean(raw_df)
    drop, _ = DataCleaner(duplicate_policy="drop").clean(raw_df)
    assert agg.loc[agg["member_id"] == 3, "quantity"].item() == 2
    assert drop.loc[drop["member_id"] == 3, "quantity"].item() == 1


def test_to_baskets(raw_df):
    clean, _ = DataCleaner().clean(raw_df)
    baskets = DataCleaner.to_baskets(clean)
    assert baskets["1_2015-01-02"] == {"bread", "butter", "jam"}


def test_rejected_rows_are_kept_with_line_number_and_reason(raw_df):
    from basket_system.data_cleaner import DataCleaner
    cleaner = DataCleaner()
    cleaner.clean(raw_df)
    rows = cleaner.rejected.set_index("line_no")
    assert list(rows.index) == [12, 13]                     # CSV lines: header is line 1
    assert rows.loc[12, "reason"] == "missing value" and rows.loc[12, "item_raw"] == "eggs"
    assert rows.loc[13, "reason"] == "date could not be read" and rows.loc[13, "date_raw"] == "99-99-2015"
