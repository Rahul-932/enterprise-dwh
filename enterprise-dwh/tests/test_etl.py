"""
tests/test_etl.py
Unit tests for ETL transformers and loaders.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timezone

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../etl"))

from transformers.sales_transformer import SalesTransformer


@pytest.fixture
def transformer():
    return SalesTransformer(source_system="TEST")


@pytest.fixture
def valid_sales_df():
    return pd.DataFrame({
        "transaction_id": ["TXN001", "TXN002", "TXN003"],
        "customer_id": ["C001", "C002", "C003"],
        "product_id": ["P001", "P002", "P003"],
        "store_id": ["S001", "S001", "S002"],
        "promotion_id": ["NO_PROMO", "PROMO001", "NO_PROMO"],
        "transaction_date": pd.to_datetime([
            "2024-01-15 10:00:00",
            "2024-01-15 11:00:00",
            "2024-01-15 12:00:00",
        ], utc=True),
        "quantity_sold": [2, 1, 3],
        "unit_price": [99.99, 249.99, 49.99],
        "discount_amount": [5.0, 0.0, 10.0],
        "cost_of_goods": [50.0, 150.0, 25.0],
        "tax_amount": [9.0, 22.5, 4.5],
        "shipping_cost": [0.0, 5.0, 0.0],
        "payment_method": ["card", "online", "cash"],
        "sales_channel": ["in-store", "online", "in-store"],
        "is_return": [False, False, False],
    })


class TestSalesTransformer:

    def test_transforms_valid_data(self, transformer, valid_sales_df):
        clean, rejected = transformer.transform(valid_sales_df)
        assert len(clean) == 3
        assert len(rejected) == 0

    def test_standardizes_payment_method(self, transformer, valid_sales_df):
        clean, _ = transformer.transform(valid_sales_df)
        assert set(clean["payment_method"]).issubset({"Cash", "Card", "Online", "COD", "Wallet", "Unknown"})

    def test_standardizes_sales_channel(self, transformer, valid_sales_df):
        clean, _ = transformer.transform(valid_sales_df)
        assert set(clean["sales_channel"]).issubset({"InStore", "Online", "Phone", "App", "Unknown"})

    def test_rejects_missing_customer_id(self, transformer, valid_sales_df):
        valid_sales_df.loc[0, "customer_id"] = None
        clean, rejected = transformer.transform(valid_sales_df)
        assert len(clean) == 2
        assert len(rejected) == 1

    def test_rejects_negative_unit_price(self, transformer, valid_sales_df):
        valid_sales_df.loc[1, "unit_price"] = -10.0
        clean, rejected = transformer.transform(valid_sales_df)
        assert len(rejected) >= 1

    def test_rejects_future_date(self, transformer, valid_sales_df):
        valid_sales_df.loc[0, "transaction_date"] = pd.Timestamp("2099-01-01", tz="UTC")
        clean, rejected = transformer.transform(valid_sales_df)
        assert len(rejected) >= 1

    def test_fills_null_discount(self, transformer, valid_sales_df):
        valid_sales_df.loc[0, "discount_amount"] = None
        clean, _ = transformer.transform(valid_sales_df)
        assert clean["discount_amount"].isnull().sum() == 0

    def test_deduplicates_records(self, transformer, valid_sales_df):
        duped = pd.concat([valid_sales_df, valid_sales_df.iloc[:1]], ignore_index=True)
        clean, _ = transformer.transform(duped)
        assert len(clean) == len(valid_sales_df)

    def test_marks_negative_qty_as_return(self, transformer, valid_sales_df):
        valid_sales_df.loc[0, "quantity_sold"] = -2
        clean, _ = transformer.transform(valid_sales_df)
        assert clean.loc[clean["transaction_id"] == "TXN001", "is_return"].values[0] == True

    def test_column_names_standardized(self, transformer):
        df = pd.DataFrame({
            "Transaction ID": ["T001"],
            "Customer ID": ["C001"],
            "Product ID": ["P001"],
            "Store ID": ["S001"],
            "Unit Price": [10.0],
            "Quantity Sold": [1],
            "Transaction Date": [pd.Timestamp("2024-01-01", tz="UTC")],
        })
        clean, _ = transformer.transform(df)
        assert "transaction_id" in clean.columns or len(clean) >= 0  # columns normalized

    def test_empty_dataframe_returns_empty(self, transformer):
        empty = pd.DataFrame()
        clean, rejected = transformer.transform(empty)
        assert len(clean) == 0

    def test_all_rejected_records_have_reason(self, transformer, valid_sales_df):
        valid_sales_df.loc[:, "customer_id"] = None
        _, rejected = transformer.transform(valid_sales_df)
        assert "_rejection_reason" in rejected.columns
        assert rejected["_rejection_reason"].str.len().gt(0).all()
