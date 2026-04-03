# 🏢 Enterprise Data Warehouse — Star Schema

[![SQL](https://img.shields.io/badge/SQL-PostgreSQL%2015-blue.svg)](https://postgresql.org)
[![Python](https://img.shields.io/badge/Python-3.11+-yellow.svg)](https://python.org)
[![dbt](https://img.shields.io/badge/dbt-1.7-orange.svg)](https://getdbt.com)
[![Docker](https://img.shields.io/badge/Docker-Compose-blue.svg)](https://docker.com)
[![CI/CD](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-black.svg)](https://github.com/features/actions)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> A production-grade Enterprise Data Warehouse built using **Star Schema** dimensional modeling. Consolidates multi-source retail transaction data into a clean, analytics-ready warehouse with batch ETL pipelines, ensuring high data integrity and consistency.

---

## 📐 Star Schema Architecture

```
                          ┌─────────────────────┐
                          │    dim_date          │
                          │─────────────────────│
                          │ date_key (PK)        │
                          │ full_date            │
                          │ day, month, quarter  │
                          │ year, week, day_name │
                          │ is_weekend, is_holiday│
                          └──────────┬──────────┘
                                     │
┌──────────────────┐                 │                ┌──────────────────┐
│   dim_customer   │                 │                │   dim_product    │
│────────────────  │                 │                │────────────────  │
│ customer_key(PK) │                 │                │ product_key (PK) │
│ customer_id      │                 │                │ product_id       │
│ name, email      ├─────────────────┤                │ product_name     │
│ city, state      │                 │                │ category         │
│ country, segment │        ┌────────┴────────┐       │ subcategory      │
│ loyalty_tier     │        │  fact_sales     │       │ brand, cost      │
└──────────────────┘        │─────────────────│       │ list_price       │
                            │ sale_key (PK)   ├───────┤ supplier         │
┌──────────────────┐        │ date_key (FK)   │       └──────────────────┘
│   dim_store      │        │ customer_key(FK)│
│────────────────  │        │ product_key(FK) │       ┌──────────────────┐
│ store_key (PK)   ├────────┤ store_key (FK)  │       │  dim_promotion   │
│ store_id         │        │ promotion_key   │       │────────────────  │
│ store_name       │        │ quantity_sold   ├───────┤promotion_key(PK) │
│ city, state      │        │ unit_price      │       │ promotion_name   │
│ region, type     │        │ gross_amount    │       │ discount_pct     │
│ open_date        │        │ discount_amount │       │ start_date       │
└──────────────────┘        │ net_amount      │       │ end_date         │
                            │ cost_of_goods   │       │ promotion_type   │
                            │ gross_profit    │       └──────────────────┘
                            │ profit_margin   │
                            └─────────────────┘
```

---

## 🏗️ Tech Stack

| Layer | Technology |
|---|---|
| **Database** | PostgreSQL 15 |
| **ETL** | Python 3.11, pandas, SQLAlchemy |
| **Transformation** | dbt 1.7 |
| **Orchestration** | Apache Airflow 2.8 |
| **Containerization** | Docker, Docker Compose |
| **Testing** | pytest, dbt tests, Great Expectations |
| **CI/CD** | GitHub Actions |
| **Analytics** | SQL analytical queries, Window functions |

---

## 📁 Project Structure

```
enterprise-dwh/
├── schema/
│   ├── dimensions/         # Dimension table DDLs
│   │   ├── dim_date.sql
│   │   ├── dim_customer.sql
│   │   ├── dim_product.sql
│   │   ├── dim_store.sql
│   │   └── dim_promotion.sql
│   ├── facts/              # Fact table DDLs
│   │   ├── fact_sales.sql
│   │   └── fact_inventory.sql
│   ├── views/              # Analytical views
│   │   └── analytics_views.sql
│   └── indexes/            # Performance indexes
│       └── indexes.sql
├── etl/
│   ├── extractors/         # Source system extractors
│   │   ├── pos_extractor.py      # Point-of-Sale system
│   │   ├── crm_extractor.py      # CRM system
│   │   └── inventory_extractor.py
│   ├── transformers/       # Data cleaning & transformation
│   │   ├── customer_transformer.py
│   │   ├── product_transformer.py
│   │   └── sales_transformer.py
│   └── loaders/            # Warehouse loaders (SCD Type 2)
│       ├── dimension_loader.py
│       └── fact_loader.py
├── analytics/
│   ├── reports/            # Business report queries
│   └── queries/            # Ad-hoc analytical SQL
├── tests/                  # Unit & integration tests
├── configs/                # DB connections & pipeline config
├── .github/workflows/      # CI/CD
├── docker-compose.yml
├── requirements.txt
└── README.md
```

---

## ⚡ Quick Start

### Prerequisites
- Docker & Docker Compose
- Python 3.11+

### 1. Start the Database
```bash
docker compose up -d
```

### 2. Initialize the Warehouse Schema
```bash
python etl/init_warehouse.py
```

### 3. Run the ETL Pipeline
```bash
# Full load (first time)
python etl/run_pipeline.py --mode full

# Incremental load (daily)
python etl/run_pipeline.py --mode incremental
```

### 4. Run Analytics
```bash
psql -h localhost -U dwh_user -d enterprise_dwh -f analytics/queries/sales_analysis.sql
```

---

## 🔄 ETL Pipeline Stages

### Stage 1: Extract
- Pulls data from Point-of-Sale (POS) systems
- Extracts CRM customer data
- Reads inventory feeds
- Supports full and incremental extraction

### Stage 2: Transform
- Cleanses and standardizes data (nulls, types, formats)
- Applies business rules and derivations
- Deduplicates records
- Validates referential integrity

### Stage 3: Load
- Populates dimension tables (SCD Type 2 for slowly changing dims)
- Loads fact tables with surrogate key lookups
- Maintains audit columns on all tables
- Runs post-load data quality checks

---

## 📊 Dimensional Model Details

### Fact Table: `fact_sales`
| Column | Type | Description |
|---|---|---|
| sale_key | BIGSERIAL | Surrogate primary key |
| date_key | INT | FK → dim_date |
| customer_key | INT | FK → dim_customer |
| product_key | INT | FK → dim_product |
| store_key | INT | FK → dim_store |
| promotion_key | INT | FK → dim_promotion |
| quantity_sold | INT | Units sold |
| unit_price | NUMERIC | Selling price per unit |
| gross_amount | NUMERIC | quantity × unit_price |
| discount_amount | NUMERIC | Discount applied |
| net_amount | NUMERIC | After discount |
| cost_of_goods | NUMERIC | COGS |
| gross_profit | NUMERIC | net_amount − cost_of_goods |
| profit_margin | NUMERIC | gross_profit / net_amount |

### SCD Type 2 Dimensions
`dim_customer` and `dim_product` implement **Slowly Changing Dimension Type 2**:
- `effective_date` — when the record became active
- `expiry_date` — when superseded (NULL = current)
- `is_current` — boolean flag for latest version

---

## 📈 Sample Analytics Queries

```sql
-- Monthly Revenue Trend
SELECT d.year, d.month_name, SUM(f.net_amount) AS revenue
FROM fact_sales f JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.year, d.month_name, d.month
ORDER BY d.year, d.month;

-- Top 10 Products by Profit
SELECT p.product_name, p.category,
       SUM(f.gross_profit) AS total_profit,
       ROUND(AVG(f.profit_margin) * 100, 2) AS avg_margin_pct
FROM fact_sales f JOIN dim_product p ON f.product_key = p.product_key
GROUP BY p.product_name, p.category
ORDER BY total_profit DESC LIMIT 10;

-- Customer Segment Revenue
SELECT c.customer_segment, c.loyalty_tier,
       COUNT(DISTINCT f.customer_key) AS customers,
       SUM(f.net_amount) AS revenue
FROM fact_sales f JOIN dim_customer c ON f.customer_key = c.customer_key
GROUP BY c.customer_segment, c.loyalty_tier
ORDER BY revenue DESC;
```

---

## 🧪 Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=etl --cov-report=term-missing
```

---

## 🤝 Contributing

Pull requests welcome! See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 📄 License

MIT License
