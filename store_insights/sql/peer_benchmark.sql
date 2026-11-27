WITH me AS (
    SELECT archetype FROM dim_store WHERE store_id = :store_id
),
per_store AS (
    SELECT
        s.store_id,
        p.category,
        SUM(CASE WHEN s.date > DATE(:period_end, '-84 days') THEN s.revenue ELSE 0 END) AS revenue,
        SUM(CASE WHEN s.date <= DATE(:period_end, '-364 days') THEN s.revenue ELSE 0 END) AS revenue_ly
    FROM fact_sales s
    JOIN dim_product p USING (sku)
    JOIN dim_store st USING (store_id)
    JOIN me ON st.archetype = me.archetype
    WHERE s.store_id <> :store_id
      AND (
          s.date BETWEEN DATE(:period_end, '-83 days') AND :period_end
          OR s.date BETWEEN DATE(:period_end, '-447 days') AND DATE(:period_end, '-364 days')
      )
    GROUP BY s.store_id, p.category
),
growth AS (
    SELECT category, 100.0 * (revenue - revenue_ly) / NULLIF(revenue_ly, 0) AS growth_pct
    FROM per_store
),
ranked AS (
    SELECT
        category,
        growth_pct,
        ROW_NUMBER() OVER (PARTITION BY category ORDER BY growth_pct) AS rn,
        COUNT(*) OVER (PARTITION BY category) AS n
    FROM growth
)
SELECT
    category,
    ROUND(AVG(growth_pct), 1) AS peer_median_growth_pct,
    MAX(n) AS peers
FROM ranked
WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
GROUP BY category
HAVING MAX(n) >= :min_peers;
