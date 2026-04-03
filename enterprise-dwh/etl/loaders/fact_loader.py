"""
etl/loaders/fact_loader.py

Fact table loader: resolves surrogate keys from dimensions,
applies business rules, and bulk-inserts into fact_sales.
"""

import logging
from datetime import datetime
from typing import Optional

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


class FactLoader:
    """
    Loads transformed sales data into fact_sales.

    Key responsibilities:
    1. Surrogate key lookup for all dimensions
    2. Derive calculated measures (profit, margin, discount rate)
    3. Bulk insert with conflict handling
    4. Post-load row count validation
    """

    UNKNOWN_KEY = -1  # Surrogate key for unresolved dimensions

    def __init__(self, engine: Engine):
        self.engine = engine
        self._date_map: dict = {}
        self._customer_map: dict = {}
        self._product_map: dict = {}
        self._store_map: dict = {}
        self._promotion_map: dict = {}

    def _load_lookup_maps(self):
        """Pre-load surrogate key maps for fast lookups."""
        with self.engine.connect() as conn:
            self._date_map = {
                str(r[0]): r[1]
                for r in conn.execute(text("SELECT full_date::TEXT, date_key FROM dim_date"))
            }
            self._customer_map = {
                r[0]: r[1]
                for r in conn.execute(
                    text("SELECT customer_id, customer_key FROM dim_customer WHERE is_current=TRUE")
                )
            }
            self._product_map = {
                r[0]: r[1]
                for r in conn.execute(
                    text("SELECT product_id, product_key FROM dim_product WHERE is_current=TRUE")
                )
            }
            self._store_map = {
                r[0]: r[1]
                for r in conn.execute(
                    text("SELECT store_id, store_key FROM dim_store")
                )
            }
            self._promotion_map = {
                r[0]: r[1]
                for r in conn.execute(
                    text("SELECT promotion_id, promotion_key FROM dim_promotion")
                )
            }
        logger.info(
            "Lookup maps loaded: %d dates, %d customers, %d products, %d stores",
            len(self._date_map), len(self._customer_map),
            len(self._product_map), len(self._store_map),
        )

    def _resolve_keys(self, df: pd.DataFrame) -> pd.DataFrame:
        """Replace natural keys with surrogate keys."""
        df = df.copy()

        df["date_key"] = df["transaction_date"].astype(str).str[:10].map(
            self._date_map
        ).fillna(self.UNKNOWN_KEY).astype(int)

        df["customer_key"] = df["customer_id"].map(
            self._customer_map
        ).fillna(self.UNKNOWN_KEY).astype(int)

        df["product_key"] = df["product_id"].map(
            self._product_map
        ).fillna(self.UNKNOWN_KEY).astype(int)

        df["store_key"] = df["store_id"].map(
            self._store_map
        ).fillna(self.UNKNOWN_KEY).astype(int)

        df["promotion_key"] = df["promotion_id"].map(
            self._promotion_map
        ).fillna(self.UNKNOWN_KEY).astype(int)

        # Log unresolved keys
        unresolved = df[df["customer_key"] == self.UNKNOWN_KEY]
        if len(unresolved) > 0:
            logger.warning("%d records with unresolved customer_key", len(unresolved))

        return df

    def _calculate_measures(self, df: pd.DataFrame) -> pd.DataFrame:
        """Derive calculated fact measures."""
        df = df.copy()

        df["gross_amount"] = df["quantity_sold"] * df["unit_price"]
        df["net_amount"] = df["gross_amount"] - df["discount_amount"].fillna(0)
        df["gross_profit"] = df["net_amount"] - df["cost_of_goods"].fillna(0)

        df["profit_margin"] = df.apply(
            lambda r: r["gross_profit"] / r["net_amount"]
            if r["net_amount"] > 0 else 0,
            axis=1,
        )
        df["discount_rate"] = df.apply(
            lambda r: r["discount_amount"] / r["gross_amount"]
            if r["gross_amount"] > 0 else 0,
            axis=1,
        )

        return df

    def load_fact_sales(
        self,
        df: pd.DataFrame,
        batch_id: str,
        chunk_size: int = 5000,
    ) -> dict:
        """
        Load sales transactions into fact_sales.

        Args:
            df: Transformed sales DataFrame.
            batch_id: ETL batch identifier.
            chunk_size: Records per INSERT batch.

        Returns:
            dict with loaded, skipped, failed counts.
        """
        stats = {"loaded": 0, "skipped": 0, "failed": 0}

        self._load_lookup_maps()
        df = self._resolve_keys(df)
        df = self._calculate_measures(df)
        df["_batch_id"] = batch_id
        df["_loaded_at"] = datetime.utcnow()

        fact_cols = [
            "date_key", "customer_key", "product_key", "store_key",
            "promotion_key", "transaction_id", "order_id", "line_number",
            "payment_method", "sales_channel", "quantity_sold", "unit_price",
            "gross_amount", "discount_amount", "net_amount", "cost_of_goods",
            "gross_profit", "tax_amount", "shipping_cost", "profit_margin",
            "discount_rate", "is_return", "transaction_date",
            "_batch_id", "_loaded_at",
        ]

        # Keep only columns that exist
        available_cols = [c for c in fact_cols if c in df.columns]
        df_load = df[available_cols]

        with self.engine.begin() as conn:
            for i in range(0, len(df_load), chunk_size):
                chunk = df_load.iloc[i:i + chunk_size]
                try:
                    chunk.to_sql(
                        "fact_sales",
                        conn,
                        if_exists="append",
                        index=False,
                        method="multi",
                    )
                    stats["loaded"] += len(chunk)
                    logger.info(
                        "Loaded chunk %d/%d (%d rows)",
                        i // chunk_size + 1,
                        (len(df_load) // chunk_size) + 1,
                        len(chunk),
                    )
                except Exception as e:
                    logger.error("Chunk load failed: %s", e)
                    stats["failed"] += len(chunk)

        # Post-load validation
        self._validate_load(batch_id, stats["loaded"])
        logger.info("fact_sales load complete: %s", stats)
        return stats

    def _validate_load(self, batch_id: str, expected_count: int):
        """Verify row count matches what we tried to load."""
        with self.engine.connect() as conn:
            actual = conn.execute(
                text("SELECT COUNT(*) FROM fact_sales WHERE _batch_id = :bid"),
                {"bid": batch_id},
            ).scalar()

        if actual != expected_count:
            logger.error(
                "VALIDATION FAILED: expected %d rows, found %d in warehouse",
                expected_count, actual,
            )
        else:
            logger.info("✅ Post-load validation passed: %d rows confirmed", actual)
