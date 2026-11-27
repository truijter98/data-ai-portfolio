WITH recent AS (
    SELECT
        s.sku,
        SUM(s.units) AS units_12w,
        SUM(s.revenue) AS revenue_12w,
        SUM(s.revenue - s.cost) AS margin_12w,
        SUM(CASE WHEN s.stock_end = 0 AND d.weekday < 6 THEN 1 ELSE 0 END) AS days_out_of_stock
    FROM fact_sales s
    JOIN dim_date d USING (date)
    WHERE s.store_id = :store_id
      AND s.date > DATE(:period_end, '-84 days')
      AND s.date <= :period_end
    GROUP BY s.sku
),
stock AS (
    SELECT sku, stock_end
    FROM fact_sales
    WHERE store_id = :store_id AND date = :period_end
)
SELECT
    r.sku,
    p.name,
    p.category,
    r.units_12w,
    ROUND(r.units_12w / 12.0, 1) AS units_per_week,
    ROUND(r.revenue_12w, 2) AS revenue_12w,
    ROUND(r.margin_12w, 2) AS margin_12w,
    r.days_out_of_stock,
    k.stock_end AS stock,
    ROUND(k.stock_end * p.purchase_price, 2) AS stock_value,
    CASE WHEN r.units_12w > 0 THEN ROUND(k.stock_end / (r.units_12w / 12.0), 1) END AS weeks_of_cover,
    RANK() OVER (ORDER BY r.units_12w DESC) AS rank_units
FROM recent r
JOIN dim_product p USING (sku)
JOIN stock k USING (sku)
ORDER BY rank_units, r.sku;
