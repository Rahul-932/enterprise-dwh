"""
etl/run_pipeline.py

Main ETL pipeline runner for the Enterprise Data Warehouse.
Supports full and incremental load modes.

Usage:
    python etl/run_pipeline.py --mode full
    python etl/run_pipeline.py --mode incremental --date 2024-01-15
"""

import argparse
import logging
import sys
import uuid
from datetime import datetime, date

from sqlalchemy import create_engine

from transformers.sales_transformer import SalesTransformer
from loaders.dimension_loader import DimensionLoader
from loaders.fact_loader import FactLoader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("etl_pipeline.log"),
    ],
)
logger = logging.getLogger("ETLPipeline")


class ETLPipeline:
    """
    Orchestrates the full ETL pipeline:
    Extract → Transform → Load → Validate
    """

    def __init__(self, db_url: str):
        self.engine = create_engine(db_url, pool_size=5, max_overflow=10)
        self.dim_loader = DimensionLoader(self.engine)
        self.fact_loader = FactLoader(self.engine)
        self.batch_id = f"batch_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    def run(self, mode: str = "incremental", run_date: date = None):
        run_date = run_date or date.today()
        logger.info("═" * 60)
        logger.info("ETL PIPELINE START | batch=%s | mode=%s | date=%s",
                    self.batch_id, mode, run_date)
        logger.info("═" * 60)

        results = {}

        try:
            # ── Stage 1: Dimensions ──────────────────────────────────
            logger.info("Stage 1: Loading Dimensions...")
            results["dimensions"] = self._load_dimensions(mode, run_date)

            # ── Stage 2: Facts ───────────────────────────────────────
            logger.info("Stage 2: Loading Facts...")
            results["facts"] = self._load_facts(mode, run_date)

            logger.info("═" * 60)
            logger.info("✅ PIPELINE SUCCESS | %s", results)
            logger.info("═" * 60)

        except Exception as e:
            logger.error("❌ PIPELINE FAILED: %s", e, exc_info=True)
            raise

        return results

    def _load_dimensions(self, mode: str, run_date: date) -> dict:
        import pandas as pd

        # In production: replace with real extractors
        # Here we generate sample data for demonstration
        customers_df = self._generate_sample_customers(100)
        products_df = self._generate_sample_products(50)
        stores_df = self._generate_sample_stores(10)

        return {
            "customers": self.dim_loader.load_dim_customer(customers_df, self.batch_id),
            "products": self.dim_loader.load_dim_product(products_df, self.batch_id),
            "stores": self.dim_loader.load_dim_store(stores_df, self.batch_id),
        }

    def _load_facts(self, mode: str, run_date: date) -> dict:
        raw_sales = self._generate_sample_sales(1000, run_date)

        transformer = SalesTransformer(source_system="POS")
        clean_df, rejected_df = transformer.transform(raw_sales)

        logger.info("Transform: %d clean, %d rejected", len(clean_df), len(rejected_df))

        if len(rejected_df) > 0:
            rejected_df.to_csv(
                f"rejected_records_{self.batch_id}.csv", index=False
            )
            logger.warning("Rejected records saved to CSV")

        return self.fact_loader.load_fact_sales(clean_df, self.batch_id)

    def _generate_sample_customers(self, n: int):
        import pandas as pd, numpy as np
        np.random.seed(42)
        return pd.DataFrame({
            "customer_id": [f"C{i:05d}" for i in range(n)],
            "first_name": [f"FirstName{i}" for i in range(n)],
            "last_name": [f"LastName{i}" for i in range(n)],
            "email": [f"user{i}@example.com" for i in range(n)],
            "city": np.random.choice(["Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai"], n),
            "state": np.random.choice(["Maharashtra", "Karnataka", "Telangana", "Tamil Nadu"], n),
            "country": "India",
            "customer_segment": np.random.choice(["Consumer", "Corporate", "Home Office"], n),
            "loyalty_tier": np.random.choice(["Bronze", "Silver", "Gold", "Platinum"], n),
        })

    def _generate_sample_products(self, n: int):
        import pandas as pd, numpy as np
        np.random.seed(42)
        categories = ["Electronics", "Clothing", "Food", "Home", "Sports"]
        return pd.DataFrame({
            "product_id": [f"P{i:05d}" for i in range(n)],
            "product_name": [f"Product {i}" for i in range(n)],
            "category": np.random.choice(categories, n),
            "subcategory": [f"Sub{i % 5}" for i in range(n)],
            "brand": np.random.choice(["BrandA", "BrandB", "BrandC", "BrandD"], n),
            "unit_cost": np.random.uniform(10, 500, n).round(2),
            "list_price": np.random.uniform(20, 1000, n).round(2),
            "supplier": np.random.choice(["SupplierX", "SupplierY", "SupplierZ"], n),
        })

    def _generate_sample_stores(self, n: int):
        import pandas as pd
        cities = ["Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai",
                  "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Surat"]
        return pd.DataFrame({
            "store_id": [f"S{i:03d}" for i in range(n)],
            "store_name": [f"Store {cities[i]}" for i in range(n)],
            "store_type": ["Physical"] * 7 + ["Online"] * 2 + ["Kiosk"] * 1,
            "city": cities,
            "state": ["State"] * n,
            "country": ["India"] * n,
            "region": ["North"] * 3 + ["South"] * 3 + ["East"] * 2 + ["West"] * 2,
            "is_active": [True] * n,
            "open_date": ["2020-01-01"] * n,
        })

    def _generate_sample_sales(self, n: int, run_date: date):
        import pandas as pd, numpy as np
        np.random.seed(42)
        return pd.DataFrame({
            "transaction_id": [f"TXN{i:08d}" for i in range(n)],
            "order_id": [f"ORD{i // 3:06d}" for i in range(n)],
            "line_number": [i % 3 + 1 for i in range(n)],
            "customer_id": [f"C{np.random.randint(0, 100):05d}" for _ in range(n)],
            "product_id": [f"P{np.random.randint(0, 50):05d}" for _ in range(n)],
            "store_id": [f"S{np.random.randint(0, 10):03d}" for _ in range(n)],
            "promotion_id": np.random.choice(["NO_PROMO", "PROMO001", "PROMO002"], n),
            "transaction_date": pd.date_range(end=run_date, periods=n, freq="1min"),
            "quantity_sold": np.random.randint(1, 10, n),
            "unit_price": np.random.uniform(10, 500, n).round(2),
            "discount_amount": np.random.uniform(0, 20, n).round(2),
            "cost_of_goods": np.random.uniform(5, 200, n).round(2),
            "tax_amount": np.random.uniform(0, 50, n).round(2),
            "shipping_cost": np.random.uniform(0, 15, n).round(2),
            "payment_method": np.random.choice(["Cash", "Card", "Online", "Wallet"], n),
            "sales_channel": np.random.choice(["InStore", "Online", "App"], n),
            "is_return": np.random.choice([False, False, False, True], n),
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Enterprise DWH ETL Pipeline")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--date", type=str, default=None, help="Run date YYYY-MM-DD")
    parser.add_argument("--db-url", type=str,
                        default="postgresql://dwh_user:dwh_pass@localhost:5432/enterprise_dwh")
    args = parser.parse_args()

    run_date = date.fromisoformat(args.date) if args.date else date.today()
    pipeline = ETLPipeline(db_url=args.db_url)
    pipeline.run(mode=args.mode, run_date=run_date)
