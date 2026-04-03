"""
etl/transformers/sales_transformer.py

Cleans, standardizes, and validates raw sales data before loading
into the data warehouse. Applies business rules and data quality checks.
"""

import logging
import re
from typing import Tuple

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


class SalesTransformer:
    """
    Transforms raw sales data from source systems into
    warehouse-ready format with high data integrity.

    Applies:
    - Null handling and imputation
    - Type casting and format standardization
    - Business rule validation
    - Deduplication
    - Anomaly detection (negative amounts, future dates, etc.)
    """

    VALID_PAYMENT_METHODS = {"Cash", "Card", "Online", "COD", "Wallet", "Unknown"}
    VALID_CHANNELS = {"InStore", "Online", "Phone", "App", "Unknown"}
    MAX_UNIT_PRICE = 1_000_000
    MAX_QUANTITY = 10_000

    def __init__(self, source_system: str = "POS"):
        self.source_system = source_system
        self.rejection_log: list[dict] = []

    def transform(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Full transformation pipeline.

        Returns:
            Tuple of (clean_df, rejected_df)
        """
        logger.info("Starting transformation: %d raw records", len(df))

        df = df.copy()
        df = self._standardize_columns(df)
        df = self._cast_types(df)
        df = self._clean_nulls(df)
        df = self._standardize_categoricals(df)
        df = self._apply_business_rules(df)
        df, rejected = self._validate_and_split(df)
        df = self._deduplicate(df)

        logger.info(
            "Transformation complete: %d clean, %d rejected",
            len(df), len(rejected),
        )
        return df, rejected

    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize column names to snake_case."""
        df.columns = (
            df.columns.str.strip()
            .str.lower()
            .str.replace(r"[\s\-]+", "_", regex=True)
            .str.replace(r"[^\w]", "", regex=True)
        )
        return df

    def _cast_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """Cast columns to correct types."""
        numeric_cols = [
            "quantity_sold", "unit_price", "discount_amount",
            "cost_of_goods", "tax_amount", "shipping_cost",
        ]
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        date_cols = ["transaction_date", "order_date"]
        for col in date_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce", utc=True)

        str_cols = [
            "transaction_id", "customer_id", "product_id",
            "store_id", "payment_method", "sales_channel",
        ]
        for col in str_cols:
            if col in df.columns:
                df[col] = df[col].astype(str).str.strip()

        return df

    def _clean_nulls(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle missing values with appropriate strategies."""
        df["discount_amount"] = df.get("discount_amount", pd.Series(0)).fillna(0)
        df["tax_amount"] = df.get("tax_amount", pd.Series(0)).fillna(0)
        df["shipping_cost"] = df.get("shipping_cost", pd.Series(0)).fillna(0)
        df["is_return"] = df.get("is_return", pd.Series(False)).fillna(False)
        df["payment_method"] = df.get("payment_method", pd.Series("Unknown")).fillna("Unknown")
        df["sales_channel"] = df.get("sales_channel", pd.Series("Unknown")).fillna("Unknown")
        df["promotion_id"] = df.get("promotion_id", pd.Series("NO_PROMO")).fillna("NO_PROMO")
        df["line_number"] = df.get("line_number", pd.Series(1)).fillna(1).astype(int)
        return df

    def _standardize_categoricals(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize categorical values to canonical forms."""
        if "payment_method" in df.columns:
            payment_map = {
                "cash": "Cash", "credit": "Card", "credit card": "Card",
                "debit": "Card", "debit card": "Card", "online": "Online",
                "cod": "COD", "cash on delivery": "COD",
                "wallet": "Wallet", "ewallet": "Wallet",
            }
            df["payment_method"] = (
                df["payment_method"].str.lower().map(payment_map).fillna("Unknown")
            )

        if "sales_channel" in df.columns:
            channel_map = {
                "in-store": "InStore", "instore": "InStore", "store": "InStore",
                "online": "Online", "web": "Online", "ecommerce": "Online",
                "phone": "Phone", "call": "Phone",
                "app": "App", "mobile": "App",
            }
            df["sales_channel"] = (
                df["sales_channel"].str.lower().map(channel_map).fillna("Unknown")
            )

        return df

    def _apply_business_rules(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply business-defined derivations and corrections."""
        # Cap unreasonable discounts (can't exceed 100%)
        if "discount_amount" in df.columns and "unit_price" in df.columns:
            max_discount = df["unit_price"] * df.get("quantity_sold", 1)
            df["discount_amount"] = df["discount_amount"].clip(lower=0, upper=max_discount)

        # Ensure cost_of_goods is never negative
        if "cost_of_goods" in df.columns:
            df["cost_of_goods"] = df["cost_of_goods"].clip(lower=0)

        # Mark as return if quantity is negative
        if "quantity_sold" in df.columns:
            df["is_return"] = df["is_return"] | (df["quantity_sold"] < 0)
            df["quantity_sold"] = df["quantity_sold"].abs()

        return df

    def _validate_and_split(
        self, df: pd.DataFrame
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Separate valid from invalid records."""
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        rejection_mask = pd.Series(False, index=df.index)
        rejection_reasons = pd.Series("", index=df.index)

        # Required fields
        for required in ["transaction_id", "customer_id", "product_id", "store_id"]:
            if required in df.columns:
                mask = df[required].isnull() | (df[required] == "nan") | (df[required] == "")
                rejection_mask |= mask
                rejection_reasons[mask] += f"missing_{required}; "

        # Negative unit price
        if "unit_price" in df.columns:
            mask = df["unit_price"] <= 0
            rejection_mask |= mask
            rejection_reasons[mask] += "non_positive_unit_price; "

        # Future transaction dates
        if "transaction_date" in df.columns:
            mask = df["transaction_date"] > now
            rejection_mask |= mask
            rejection_reasons[mask] += "future_transaction_date; "

        # Extreme values
        if "unit_price" in df.columns:
            mask = df["unit_price"] > self.MAX_UNIT_PRICE
            rejection_mask |= mask
            rejection_reasons[mask] += "unit_price_exceeds_max; "

        clean = df[~rejection_mask].copy()
        rejected = df[rejection_mask].copy()
        rejected["_rejection_reason"] = rejection_reasons[rejection_mask]

        return clean, rejected

    def _deduplicate(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate transaction lines — keep latest."""
        if "transaction_id" not in df.columns or "line_number" not in df.columns:
            return df

        before = len(df)
        df = df.sort_values("transaction_date", ascending=False)
        df = df.drop_duplicates(subset=["transaction_id", "line_number"], keep="first")
        dupes = before - len(df)

        if dupes > 0:
            logger.warning("Removed %d duplicate transaction lines", dupes)

        return df
