-- Each revision is a complete replacement. A replay has the same payload.
WITH deliveries AS (
    SELECT 1 AS arrival_id, 1 AS order_id, 2 AS revision, 80 AS amount, 0 AS cancelled
    UNION ALL SELECT 2,  2, 1,  50, 0
    UNION ALL SELECT 3,  1, 1, 100, 0
    UNION ALL SELECT 4,  1, 2,  80, 0
    UNION ALL SELECT 5,  2, 2,   0, 1
    UNION ALL SELECT 6,  2, 1,  50, 0
    UNION ALL SELECT 7,  1, 3,  70, 0
    UNION ALL SELECT 8,  3, 1,  70, 0
    UNION ALL SELECT 9,  1, 4,   0, 1
    UNION ALL SELECT 10, 3, 2,   0, 1
), ranked AS (
    SELECT c.arrival_id AS cutoff_id, d.amount AS amount, d.cancelled AS cancelled,
           ROW_NUMBER() OVER (
               PARTITION BY c.arrival_id, d.order_id
               ORDER BY d.revision DESC, d.arrival_id DESC
           ) AS rn
    FROM deliveries AS c CROSS JOIN deliveries AS d
    WHERE d.arrival_id <= c.arrival_id
)
SELECT cutoff_id, SUM(amount) AS raw_total,
       SUM(CASE WHEN rn = 1 AND cancelled = 0 THEN 1 ELSE 0 END) AS active_orders,
       SUM(CASE WHEN rn = 1 AND cancelled = 0 THEN amount ELSE 0 END) AS active_total
FROM ranked
GROUP BY cutoff_id
ORDER BY cutoff_id;
