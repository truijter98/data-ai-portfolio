CREATE TABLE dim_store (
    store_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    archetype TEXT NOT NULL,
    region TEXT NOT NULL,
    pos_system TEXT NOT NULL
);

CREATE TABLE dim_product (
    sku TEXT PRIMARY KEY,
    ean TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    case_size INTEGER NOT NULL,
    purchase_price REAL NOT NULL,
    retail_price REAL NOT NULL
);

CREATE TABLE dim_date (
    date TEXT PRIMARY KEY,
    week_start TEXT NOT NULL,
    iso_week INTEGER NOT NULL,
    weekday INTEGER NOT NULL
);

CREATE TABLE dim_promo (
    category TEXT NOT NULL,
    week_start TEXT NOT NULL,
    PRIMARY KEY (category, week_start)
);

CREATE TABLE fact_sales (
    store_id TEXT NOT NULL REFERENCES dim_store (store_id),
    date TEXT NOT NULL REFERENCES dim_date (date),
    sku TEXT NOT NULL REFERENCES dim_product (sku),
    units INTEGER NOT NULL,
    revenue REAL NOT NULL,
    cost REAL NOT NULL,
    stock_end INTEGER,
    on_promo INTEGER NOT NULL,
    PRIMARY KEY (store_id, date, sku)
);

CREATE TABLE fact_deliveries (
    store_id TEXT NOT NULL REFERENCES dim_store (store_id),
    date TEXT NOT NULL,
    sku TEXT NOT NULL REFERENCES dim_product (sku),
    units INTEGER NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE load_rejects (
    store_id TEXT NOT NULL,
    date TEXT NOT NULL,
    ean TEXT NOT NULL,
    qty INTEGER NOT NULL,
    amount REAL NOT NULL,
    reason TEXT NOT NULL
);

CREATE TABLE load_alerts (
    store_id TEXT NOT NULL,
    date TEXT NOT NULL,
    alert TEXT NOT NULL
);

CREATE VIEW v_sales_weekly AS
SELECT
    s.store_id,
    d.week_start,
    p.category,
    s.sku,
    SUM(s.units) AS units,
    SUM(s.revenue) AS revenue,
    SUM(s.revenue - s.cost) AS margin,
    SUM(CASE WHEN s.stock_end = 0 AND d.weekday < 6 THEN 1 ELSE 0 END) AS days_out_of_stock,
    MAX(s.on_promo) AS on_promo
FROM fact_sales s
JOIN dim_date d USING (date)
JOIN dim_product p USING (sku)
GROUP BY s.store_id, d.week_start, p.category, s.sku;
