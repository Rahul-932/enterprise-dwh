"""
etl/loaders/dimension_loader.py

Dimension table loader implementing SCD Type 2 (Slowly Changing Dimensions).
Handles inserts for new records and versioning for changed records.
"""

import logging
from datetime import date, datetime
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


class DimensionLoader:
    """
    Loads dimension tables with full SCD Type 2 support.

    SCD Type 2 Logic:
    - New record   → INSERT with is_current=True, effective_date=today
    - Changed record → expire old row (expiry_date=today, is_current=False)
                     + INSERT new row with incremented version
    - Unchanged    → skip
    """

    def __init__(self, engine: Engine):
        self.engine = engine

    def load_dim_customer(self, df: pd.DataFrame, batch_id: str) -> dict:
        """
        Load customer dimension with SCD Type 2.

        Args:
            df: Cleaned customer DataFrame from transformer.
            batch_id: Unique batch identifier for audit.

        Returns:
            dict with inserted, updated, unchanged counts.
        """
        scd_cols = [
            "email", "phone", "address_line1", "city", "state",
            "country", "customer_segment", "loyalty_tier"
        ]

        return self._load_scd2(
            df=df,
            table="dim_customer",
            natural_key="customer_id",
            scd_columns=scd_cols,
            batch_id=batch_id,
        )

    def load_dim_product(self, df: pd.DataFrame, batch_id: str) -> dict:
        """Load product dimension with SCD Type 2."""
        scd_cols = ["product_name", "category", "subcategory", "brand",
                    "unit_cost", "list_price", "supplier"]

        return self._load_scd2(
            df=df,
            table="dim_product",
            natural_key="product_id",
            scd_columns=scd_cols,
            batch_id=batch_id,
        )

    def load_dim_store(self, df: pd.DataFrame, batch_id: str) -> dict:
        """Load store dimension (Type 1 — overwrite)."""
        stats = {"inserted": 0, "updated": 0, "unchanged": 0}

        with self.engine.begin() as conn:
            for _, row in df.iterrows():
                result = conn.execute(
                    text("SELECT store_key FROM dim_store WHERE store_id = :sid"),
                    {"sid": row["store_id"]},
                ).fetchone()

                if result is None:
                    conn.execute(
                        text("""
                            INSERT INTO dim_store
                                (store_id, store_name, store_type, city, state,
                                 country, region, open_date, is_active, _source_system)
                            VALUES
                                (:store_id, :store_name, :store_type, :city, :state,
                                 :country, :region, :open_date, :is_active, :source)
                        """),
                        {**row.to_dict(), "source": "ETL"},
                    )
                    stats["inserted"] += 1
                else:
                    conn.execute(
                        text("""
                            UPDATE dim_store SET
                                store_name=:store_name, store_type=:store_type,
                                city=:city, state=:state, region=:region,
                                is_active=:is_active, _updated_at=NOW()
                            WHERE store_id=:store_id
                        """),
                        row.to_dict(),
                    )
                    stats["updated"] += 1

        logger.info("dim_store: %s", stats)
        return stats

    def _load_scd2(
        self,
        df: pd.DataFrame,
        table: str,
        natural_key: str,
        scd_columns: list[str],
        batch_id: str,
    ) -> dict:
        """
        Generic SCD Type 2 loader.
        - Compares incoming records to current warehouse records
        - Expires changed records, inserts new versions
        """
        stats = {"inserted": 0, "updated": 0, "unchanged": 0}
        today = date.today().isoformat()

        with self.engine.begin() as conn:
            # Load current dimension records into memory for comparison
            current = pd.read_sql(
                f"SELECT * FROM {table} WHERE is_current = TRUE",
                conn,
            )
            current_map = {
                row[natural_key]: row
                for _, row in current.iterrows()
            }

            for _, incoming in df.iterrows():
                key = incoming[natural_key]
                existing = current_map.get(key)

                if existing is None:
                    # ── New record ───────────────────────────────────────
                    self._insert_dim_row(conn, table, incoming, batch_id)
                    stats["inserted"] += 1

                else:
                    # ── Check for changes in SCD columns ────────────────
                    changed = any(
                        str(incoming.get(col, "")) != str(existing.get(col, ""))
                        for col in scd_columns
                        if col in incoming
                    )

                    if changed:
                        # Expire the old row
                        conn.execute(
                            text(f"""
                                UPDATE {table}
                                SET expiry_date = :today,
                                    is_current = FALSE,
                                    _updated_at = NOW()
                                WHERE {natural_key} = :key
                                  AND is_current = TRUE
                            """),
                            {"today": today, "key": key},
                        )
                        # Insert new version
                        incoming["version"] = int(existing.get("version", 1)) + 1
                        self._insert_dim_row(conn, table, incoming, batch_id)
                        stats["updated"] += 1
                    else:
                        stats["unchanged"] += 1

        logger.info("%s SCD2 load: %s", table, stats)
        return stats

    def _insert_dim_row(
        self,
        conn,
        table: str,
        row: pd.Series,
        batch_id: str,
    ):
        """Insert a single row into a dimension table."""
        data = row.to_dict()
        data["_source_system"] = "ETL"
        data["effective_date"] = date.today().isoformat()
        data["expiry_date"] = "9999-12-31"
        data["is_current"] = True
        data.setdefault("version", 1)

        cols = ", ".join(data.keys())
        placeholders = ", ".join(f":{k}" for k in data.keys())

        conn.execute(
            text(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"),
            data,
        )
