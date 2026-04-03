-- schema/dimensions/dim_date.sql
-- Date Dimension: Pre-populated calendar table for time-based analysis

CREATE TABLE IF NOT EXISTS dim_date (
    date_key        INT             PRIMARY KEY,   -- YYYYMMDD format
    full_date       DATE            NOT NULL UNIQUE,
    day             SMALLINT        NOT NULL,
    month           SMALLINT        NOT NULL,
    month_name      VARCHAR(10)     NOT NULL,
    month_short     VARCHAR(3)      NOT NULL,
    quarter         SMALLINT        NOT NULL,
    quarter_name    VARCHAR(6)      NOT NULL,
    year            SMALLINT        NOT NULL,
    week_of_year    SMALLINT        NOT NULL,
    day_of_week     SMALLINT        NOT NULL,      -- 1=Sunday, 7=Saturday
    day_name        VARCHAR(10)     NOT NULL,
    day_short       VARCHAR(3)      NOT NULL,
    is_weekend      BOOLEAN         NOT NULL DEFAULT FALSE,
    is_holiday      BOOLEAN         NOT NULL DEFAULT FALSE,
    holiday_name    VARCHAR(100),
    fiscal_year     SMALLINT,
    fiscal_quarter  SMALLINT,
    _created_at     TIMESTAMPTZ     DEFAULT NOW()
);

-- Populate dim_date for 2020–2030
INSERT INTO dim_date (
    date_key, full_date, day, month, month_name, month_short,
    quarter, quarter_name, year, week_of_year, day_of_week,
    day_name, day_short, is_weekend
)
SELECT
    TO_CHAR(d, 'YYYYMMDD')::INT                         AS date_key,
    d::DATE                                              AS full_date,
    EXTRACT(DAY FROM d)::SMALLINT                        AS day,
    EXTRACT(MONTH FROM d)::SMALLINT                      AS month,
    TO_CHAR(d, 'Month')                                  AS month_name,
    TO_CHAR(d, 'Mon')                                    AS month_short,
    EXTRACT(QUARTER FROM d)::SMALLINT                    AS quarter,
    'Q' || EXTRACT(QUARTER FROM d)::TEXT                 AS quarter_name,
    EXTRACT(YEAR FROM d)::SMALLINT                       AS year,
    EXTRACT(WEEK FROM d)::SMALLINT                       AS week_of_year,
    EXTRACT(DOW FROM d)::SMALLINT + 1                    AS day_of_week,
    TO_CHAR(d, 'Day')                                    AS day_name,
    TO_CHAR(d, 'Dy')                                     AS day_short,
    EXTRACT(DOW FROM d) IN (0, 6)                        AS is_weekend
FROM generate_series('2020-01-01'::DATE, '2030-12-31'::DATE, '1 day') AS d
ON CONFLICT (date_key) DO NOTHING;


-- schema/dimensions/dim_customer.sql
-- Customer Dimension with SCD Type 2

CREATE TABLE IF NOT EXISTS dim_customer (
    customer_key        SERIAL          PRIMARY KEY,
    customer_id         VARCHAR(50)     NOT NULL,     -- Natural key from source
    first_name          VARCHAR(100),
    last_name           VARCHAR(100),
    full_name           VARCHAR(200),
    email               VARCHAR(200),
    phone               VARCHAR(30),
    address_line1       VARCHAR(200),
    city                VARCHAR(100),
    state               VARCHAR(100),
    postal_code         VARCHAR(20),
    country             VARCHAR(100),
    customer_segment    VARCHAR(50),                  -- Consumer / Corporate / Home Office
    loyalty_tier        VARCHAR(30),                  -- Bronze / Silver / Gold / Platinum
    registration_date   DATE,
    birth_date          DATE,
    age_group           VARCHAR(20),                  -- 18-25, 26-35, etc.
    gender              VARCHAR(20),

    -- SCD Type 2 columns
    effective_date      DATE            NOT NULL DEFAULT CURRENT_DATE,
    expiry_date         DATE            DEFAULT '9999-12-31',
    is_current          BOOLEAN         NOT NULL DEFAULT TRUE,
    version             INT             NOT NULL DEFAULT 1,

    -- Audit columns
    _source_system      VARCHAR(50),
    _created_at         TIMESTAMPTZ     DEFAULT NOW(),
    _updated_at         TIMESTAMPTZ     DEFAULT NOW()
);

CREATE INDEX idx_dim_customer_id      ON dim_customer(customer_id);
CREATE INDEX idx_dim_customer_current ON dim_customer(customer_id, is_current);
CREATE INDEX idx_dim_customer_segment ON dim_customer(customer_segment);
CREATE INDEX idx_dim_customer_tier    ON dim_customer(loyalty_tier);


-- schema/dimensions/dim_product.sql
-- Product Dimension with SCD Type 2

CREATE TABLE IF NOT EXISTS dim_product (
    product_key         SERIAL          PRIMARY KEY,
    product_id          VARCHAR(50)     NOT NULL,     -- Natural key
    product_name        VARCHAR(300)    NOT NULL,
    product_code        VARCHAR(50),
    description         TEXT,
    category            VARCHAR(100),
    subcategory         VARCHAR(100),
    brand               VARCHAR(100),
    supplier            VARCHAR(200),
    supplier_id         VARCHAR(50),
    unit_cost           NUMERIC(12, 4),
    list_price          NUMERIC(12, 4),
    weight_kg           NUMERIC(8, 3),
    is_active           BOOLEAN         DEFAULT TRUE,
    launch_date         DATE,
    discontinue_date    DATE,

    -- SCD Type 2
    effective_date      DATE            NOT NULL DEFAULT CURRENT_DATE,
    expiry_date         DATE            DEFAULT '9999-12-31',
    is_current          BOOLEAN         NOT NULL DEFAULT TRUE,
    version             INT             NOT NULL DEFAULT 1,

    -- Audit
    _source_system      VARCHAR(50),
    _created_at         TIMESTAMPTZ     DEFAULT NOW(),
    _updated_at         TIMESTAMPTZ     DEFAULT NOW()
);

CREATE INDEX idx_dim_product_id       ON dim_product(product_id);
CREATE INDEX idx_dim_product_current  ON dim_product(product_id, is_current);
CREATE INDEX idx_dim_product_category ON dim_product(category, subcategory);
CREATE INDEX idx_dim_product_brand    ON dim_product(brand);


-- schema/dimensions/dim_store.sql
-- Store / Channel Dimension

CREATE TABLE IF NOT EXISTS dim_store (
    store_key       SERIAL          PRIMARY KEY,
    store_id        VARCHAR(50)     NOT NULL UNIQUE,
    store_name      VARCHAR(200)    NOT NULL,
    store_type      VARCHAR(50),                      -- Physical / Online / Kiosk
    address         VARCHAR(300),
    city            VARCHAR(100),
    state           VARCHAR(100),
    postal_code     VARCHAR(20),
    country         VARCHAR(100),
    region          VARCHAR(100),
    district        VARCHAR(100),
    manager_name    VARCHAR(200),
    open_date       DATE,
    close_date      DATE,
    is_active       BOOLEAN         DEFAULT TRUE,
    floor_area_sqft INT,
    phone           VARCHAR(30),

    -- Audit
    _source_system  VARCHAR(50),
    _created_at     TIMESTAMPTZ     DEFAULT NOW(),
    _updated_at     TIMESTAMPTZ     DEFAULT NOW()
);

CREATE INDEX idx_dim_store_region ON dim_store(region);
CREATE INDEX idx_dim_store_type   ON dim_store(store_type);


-- schema/dimensions/dim_promotion.sql
-- Promotion / Campaign Dimension

CREATE TABLE IF NOT EXISTS dim_promotion (
    promotion_key       SERIAL          PRIMARY KEY,
    promotion_id        VARCHAR(50)     NOT NULL UNIQUE,
    promotion_name      VARCHAR(300)    NOT NULL,
    promotion_type      VARCHAR(50),                  -- Discount / BOGO / Bundle / Clearance
    channel             VARCHAR(50),                  -- Email / InStore / Online / SMS
    discount_percent    NUMERIC(5, 2),
    min_purchase_amount NUMERIC(12, 2),
    start_date          DATE,
    end_date            DATE,
    is_active           BOOLEAN         DEFAULT TRUE,
    campaign_id         VARCHAR(50),
    campaign_name       VARCHAR(200),

    -- Audit
    _created_at         TIMESTAMPTZ     DEFAULT NOW()
);

-- Default "No Promotion" record
INSERT INTO dim_promotion (promotion_id, promotion_name, promotion_type, discount_percent)
VALUES ('NO_PROMO', 'No Promotion', 'None', 0.0)
ON CONFLICT (promotion_id) DO NOTHING;
