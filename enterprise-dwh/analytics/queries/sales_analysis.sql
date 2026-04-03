-- analytics/queries/sales_analysis.sql
-- Business Analytics Queries for the Enterprise Data Warehouse
-- All queries optimized for Star Schema joins

-- ═══════════════════════════════════════════════════════════════════
-- 1. MONTHLY REVENUE TREND (YoY Comparison)
-- ═══════════════════════════════════════════════════════════════════
SELECT
    d.year,
    d.month,
    d.month_name,
    SUM(f.net_amount)                           AS revenue,
    SUM(f.gross_profit)                         AS profit,
    ROUND(AVG(f.profit_margin) * 100, 2)        AS avg_margin_pct,
    COUNT(DISTINCT f.transaction_id)            AS transactions,
    COUNT(DISTINCT f.customer_key)              AS unique_customers,
    SUM(f.quantity_sold)                        AS units_sold,
    -- YoY growth
    LAG(SUM(f.net_amount), 12) OVER (ORDER BY d.year, d.month) AS prev_year_revenue,
    ROUND(
        100.0 * (SUM(f.net_amount) - LAG(SUM(f.net_amount), 12) OVER (ORDER BY d.year, d.month))
        / NULLIF(LAG(SUM(f.net_amount), 12) OVER (ORDER BY d.year, d.month), 0),
    2)                                          AS yoy_growth_pct
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
WHERE f.is_return = FALSE
GROUP BY d.year, d.month, d.month_name
ORDER BY d.year, d.month;


-- ═══════════════════════════════════════════════════════════════════
-- 2. TOP 10 PRODUCTS BY REVENUE & PROFIT
-- ═══════════════════════════════════════════════════════════════════
SELECT
    p.category,
    p.subcategory,
    p.product_name,
    p.brand,
    SUM(f.quantity_sold)                        AS units_sold,
    SUM(f.net_amount)                           AS total_revenue,
    SUM(f.gross_profit)                         AS total_profit,
    ROUND(AVG(f.profit_margin) * 100, 2)        AS avg_profit_margin_pct,
    ROUND(AVG(f.unit_price), 2)                 AS avg_selling_price,
    COUNT(DISTINCT f.customer_key)              AS unique_buyers,
    -- Revenue rank within category
    RANK() OVER (
        PARTITION BY p.category
        ORDER BY SUM(f.net_amount) DESC
    )                                           AS rank_in_category
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
WHERE f.is_return = FALSE
  AND p.is_current = TRUE
GROUP BY p.category, p.subcategory, p.product_name, p.brand
ORDER BY total_revenue DESC
LIMIT 10;


-- ═══════════════════════════════════════════════════════════════════
-- 3. CUSTOMER SEGMENT ANALYSIS
-- ═══════════════════════════════════════════════════════════════════
SELECT
    c.customer_segment,
    c.loyalty_tier,
    COUNT(DISTINCT c.customer_key)              AS customer_count,
    COUNT(f.sale_key)                           AS total_transactions,
    ROUND(COUNT(f.sale_key)::NUMERIC /
          NULLIF(COUNT(DISTINCT c.customer_key), 0), 2) AS avg_txn_per_customer,
    SUM(f.net_amount)                           AS total_revenue,
    ROUND(AVG(f.net_amount), 2)                 AS avg_order_value,
    ROUND(SUM(f.net_amount) /
          NULLIF(COUNT(DISTINCT c.customer_key), 0), 2) AS revenue_per_customer,
    SUM(f.gross_profit)                         AS total_profit,
    ROUND(AVG(f.profit_margin) * 100, 2)        AS avg_margin_pct
FROM fact_sales f
JOIN dim_customer c ON f.customer_key = c.customer_key
WHERE f.is_return = FALSE
  AND c.is_current = TRUE
GROUP BY c.customer_segment, c.loyalty_tier
ORDER BY total_revenue DESC;


-- ═══════════════════════════════════════════════════════════════════
-- 4. STORE PERFORMANCE RANKING
-- ═══════════════════════════════════════════════════════════════════
SELECT
    s.region,
    s.store_name,
    s.store_type,
    s.city,
    s.state,
    SUM(f.net_amount)                           AS revenue,
    SUM(f.gross_profit)                         AS profit,
    COUNT(DISTINCT f.transaction_id)            AS transactions,
    COUNT(DISTINCT f.customer_key)              AS unique_customers,
    ROUND(AVG(f.net_amount), 2)                 AS avg_basket_size,
    RANK() OVER (ORDER BY SUM(f.net_amount) DESC) AS revenue_rank,
    RANK() OVER (
        PARTITION BY s.region
        ORDER BY SUM(f.net_amount) DESC
    )                                           AS regional_rank
FROM fact_sales f
JOIN dim_store s ON f.store_key = s.store_key
WHERE f.is_return = FALSE
  AND s.is_active = TRUE
GROUP BY s.region, s.store_name, s.store_type, s.city, s.state
ORDER BY revenue DESC;


-- ═══════════════════════════════════════════════════════════════════
-- 5. PROMOTION EFFECTIVENESS ANALYSIS
-- ═══════════════════════════════════════════════════════════════════
SELECT
    pr.promotion_name,
    pr.promotion_type,
    pr.discount_percent,
    COUNT(f.sale_key)                           AS transactions_with_promo,
    SUM(f.net_amount)                           AS revenue_with_promo,
    SUM(f.discount_amount)                      AS total_discount_given,
    SUM(f.gross_profit)                         AS profit_with_promo,
    ROUND(AVG(f.profit_margin) * 100, 2)        AS avg_margin_pct,
    ROUND(AVG(f.net_amount), 2)                 AS avg_order_value,
    -- Uplift vs no-promotion baseline
    ROUND(AVG(f.net_amount) - (
        SELECT AVG(net_amount) FROM fact_sales
        WHERE promotion_key = (
            SELECT promotion_key FROM dim_promotion WHERE promotion_id = 'NO_PROMO'
        )
    ), 2)                                       AS avg_order_uplift
FROM fact_sales f
JOIN dim_promotion pr ON f.promotion_key = pr.promotion_key
WHERE f.is_return = FALSE
  AND pr.promotion_id != 'NO_PROMO'
GROUP BY pr.promotion_name, pr.promotion_type, pr.discount_percent
ORDER BY revenue_with_promo DESC;


-- ═══════════════════════════════════════════════════════════════════
-- 6. ROLLING 30-DAY REVENUE (for dashboards)
-- ═══════════════════════════════════════════════════════════════════
SELECT
    d.full_date,
    SUM(f.net_amount)                           AS daily_revenue,
    SUM(f.gross_profit)                         AS daily_profit,
    COUNT(DISTINCT f.transaction_id)            AS daily_transactions,
    -- 7-day rolling average
    AVG(SUM(f.net_amount)) OVER (
        ORDER BY d.full_date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    )                                           AS revenue_7d_avg,
    -- 30-day rolling total
    SUM(SUM(f.net_amount)) OVER (
        ORDER BY d.full_date
        ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
    )                                           AS revenue_30d_rolling
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
WHERE f.is_return = FALSE
GROUP BY d.full_date
ORDER BY d.full_date DESC;


-- ═══════════════════════════════════════════════════════════════════
-- 7. DATA QUALITY CHECKS
-- ═══════════════════════════════════════════════════════════════════
SELECT
    'Total Sales Records'           AS metric, COUNT(*) AS value FROM fact_sales
UNION ALL
SELECT 'Orphan date_key',           COUNT(*) FROM fact_sales
    WHERE date_key NOT IN (SELECT date_key FROM dim_date)
UNION ALL
SELECT 'Orphan customer_key',       COUNT(*) FROM fact_sales
    WHERE customer_key NOT IN (SELECT customer_key FROM dim_customer)
UNION ALL
SELECT 'Orphan product_key',        COUNT(*) FROM fact_sales
    WHERE product_key NOT IN (SELECT product_key FROM dim_product)
UNION ALL
SELECT 'Negative net_amount',       COUNT(*) FROM fact_sales WHERE net_amount < 0
UNION ALL
SELECT 'NULL transaction_id',       COUNT(*) FROM fact_sales WHERE transaction_id IS NULL
UNION ALL
SELECT 'Zero quantity records',     COUNT(*) FROM fact_sales WHERE quantity_sold = 0;
