WITH weekly AS (
    SELECT
        d.week_start,
        SUM(s.revenue) AS revenue,
        SUM(s.revenue - s.cost) AS margin,
        SUM(s.units) AS units
    FROM fact_sales s
    JOIN dim_date d USING (date)
    WHERE s.store_id = :store_id
    GROUP BY d.week_start
)
SELECT
    w.week_start,
    ROUND(w.revenue, 2) AS revenue,
    ROUND(w.margin, 2) AS margin,
    w.units,
    ROUND(ly.revenue, 2) AS revenue_ly
FROM weekly w
LEFT JOIN weekly ly ON ly.week_start = DATE(w.week_start, '-364 days')
WHERE w.week_start > DATE(:period_end, :window)
  AND w.week_start <= :period_end
ORDER BY w.week_start;
