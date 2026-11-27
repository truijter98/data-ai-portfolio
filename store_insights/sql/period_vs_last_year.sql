WITH bounds AS (
    SELECT
        DATE(:period_end, '-13 days') AS p_start,
        :period_end AS p_end,
        DATE(:period_end, '-377 days') AS ly_start,
        DATE(:period_end, '-364 days') AS ly_end
),
sales AS (
    SELECT
        p.category,
        SUM(CASE WHEN s.date >= b.p_start THEN s.revenue ELSE 0 END) AS revenue,
        SUM(CASE WHEN s.date <= b.ly_end THEN s.revenue ELSE 0 END) AS revenue_ly,
        SUM(CASE WHEN s.date >= b.p_start THEN s.revenue - s.cost ELSE 0 END) AS margin,
        SUM(CASE WHEN s.date <= b.ly_end THEN s.revenue - s.cost ELSE 0 END) AS margin_ly,
        SUM(CASE WHEN s.date >= b.p_start THEN s.units ELSE 0 END) AS units,
        SUM(CASE WHEN s.date <= b.ly_end THEN s.units ELSE 0 END) AS units_ly
    FROM fact_sales s
    JOIN dim_product p USING (sku)
    CROSS JOIN bounds b
    WHERE s.store_id = :store_id
      AND (s.date BETWEEN b.p_start AND b.p_end OR s.date BETWEEN b.ly_start AND b.ly_end)
    GROUP BY p.category
)
SELECT
    category,
    ROUND(revenue, 2) AS revenue,
    ROUND(revenue_ly, 2) AS revenue_ly,
    ROUND(margin, 2) AS margin,
    ROUND(margin_ly, 2) AS margin_ly,
    units,
    units_ly,
    ROUND(100.0 * (revenue - revenue_ly) / NULLIF(revenue_ly, 0), 1) AS growth_pct
FROM sales
ORDER BY revenue DESC;
