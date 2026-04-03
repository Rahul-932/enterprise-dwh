-- schema/facts/fact_sales.sql
-- Central Fact Table: Retail Sales Transactions (Star Schema Core)

CREATE TABLE IF NOT EXISTS fact_sales (
    sale_key            BIGSERIAL       PRIMARY KEY,

    -- Foreign Keys to Dimensions
    date_key            INT             NOT NULL REFERENCES dim_date(date_key),
    customer_key        INT             NOT NULL REFERENCES dim_customer(customer_key),
    product_key         INT             NOT NULL REFERENCES dim_product(product_key),
    store_key           INT             NOT NULL REFERENCES dim_store(store_key),
    promotion_key       INT             REFERENCES dim_promotion(promotion_key),

    -- Degenerate Dimensions (no separate table needed)
    transaction_id      VARCHAR(100)    NOT NULL,
    order_id            VARCHAR(100),
    line_number         SMALLINT,
    payment_method      VARCHAR(50),                  -- Cash / Card / Online / COD
    sales_channel       VARCHAR(50),                  -- InStore / Online / Phone

    -- Measures (Additive Facts)
    quantity_sold       INT             NOT NULL DEFAULT 0,
    unit_price          NUMERIC(12, 4)  NOT NULL DEFAULT 0,
    gross_amount        NUMERIC(14, 4)  NOT NULL DEFAULT 0,  -- qty × unit_price
    discount_amount     NUMERIC(14, 4)  NOT NULL DEFAULT 0,
    net_amount          NUMERIC(14, 4)  NOT NULL DEFAULT 0,  -- gross − discount
    cost_of_goods       NUMERIC(14, 4)  NOT NULL DEFAULT 0,
    gross_profit        NUMERIC(14, 4)  NOT NULL DEFAULT 0,  -- net − cogs
    tax_amount          NUMERIC(14, 4)  NOT NULL DEFAULT 0,
    shipping_cost       NUMERIC(14, 4)  NOT NULL DEFAULT 0,

    -- Semi-Additive / Derived Measures
    profit_margin       NUMERIC(8, 6),                        -- gross_profit / net_amount
    discount_rate       NUMERIC(8, 6),                        -- discount_amount / gross_amount

    -- Return tracking
    is_return           BOOLEAN         NOT NULL DEFAULT FALSE,
    return_reason       VARCHAR(200),

    -- Audit
    transaction_date    TIMESTAMPTZ,
    _source_system      VARCHAR(50),
    _loaded_at          TIMESTAMPTZ     DEFAULT NOW(),
    _batch_id           VARCHAR(100),

    -- Constraints
    CONSTRAINT chk_quantity     CHECK (quantity_sold >= 0),
    CONSTRAINT chk_net_amount   CHECK (net_amount >= 0),
    CONSTRAINT chk_margin       CHECK (profit_margin IS NULL OR profit_margin BETWEEN -1 AND 1)
);

-- Performance indexes for common query patterns
CREATE INDEX idx_fact_sales_date        ON fact_sales(date_key);
CREATE INDEX idx_fact_sales_customer    ON fact_sales(customer_key);
CREATE INDEX idx_fact_sales_product     ON fact_sales(product_key);
CREATE INDEX idx_fact_sales_store       ON fact_sales(store_key);
CREATE INDEX idx_fact_sales_transaction ON fact_sales(transaction_id);
CREATE INDEX idx_fact_sales_date_store  ON fact_sales(date_key, store_key);
CREATE INDEX idx_fact_sales_date_prod   ON fact_sales(date_key, product_key);

-- Partition by year for large datasets (PostgreSQL 15+)
-- ALTER TABLE fact_sales PARTITION BY RANGE (date_key);


-- schema/facts/fact_inventory.sql
-- Inventory Snapshot Fact Table (Periodic Snapshot)

CREATE TABLE IF NOT EXISTS fact_inventory (
    inventory_key       BIGSERIAL       PRIMARY KEY,
    date_key            INT             NOT NULL REFERENCES dim_date(date_key),
    product_key         INT             NOT NULL REFERENCES dim_product(product_key),
    store_key           INT             NOT NULL REFERENCES dim_store(store_key),

    -- Measures
    units_on_hand       INT             NOT NULL DEFAULT 0,
    units_on_order      INT             NOT NULL DEFAULT 0,
    units_in_transit    INT             NOT NULL DEFAULT 0,
    reorder_point       INT,
    units_sold_mtd      INT             NOT NULL DEFAULT 0,  -- Month-to-date
    inventory_value     NUMERIC(14, 4),                       -- units_on_hand × cost
    days_of_supply      NUMERIC(8, 2),                        -- on_hand / avg_daily_sales

    -- Audit
    snapshot_date       DATE            NOT NULL,
    _loaded_at          TIMESTAMPTZ     DEFAULT NOW(),
    _batch_id           VARCHAR(100)
);

CREATE INDEX idx_fact_inv_date    ON fact_inventory(date_key);
CREATE INDEX idx_fact_inv_product ON fact_inventory(product_key);
CREATE INDEX idx_fact_inv_store   ON fact_inventory(store_key);
CREATE UNIQUE INDEX idx_fact_inv_unique ON fact_inventory(date_key, product_key, store_key);
