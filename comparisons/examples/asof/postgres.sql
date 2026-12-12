-- A single report cutoff for every reading. Change 40 to 22 for the earlier view.
WITH readings AS (
    SELECT 101 AS reading_id, 1 AS device_id,  9 AS sample_s
    UNION ALL SELECT 102, 1, 10
    UNION ALL SELECT 103, 1, 19
    UNION ALL SELECT 104, 1, 20
    UNION ALL SELECT 105, 2, 19
    UNION ALL SELECT 106, 3, 19
    UNION ALL SELECT 107, 1, 19
), history AS (
    SELECT 1 AS device_id, 10 AS valid_s, 10 AS known_s, 1 AS revision, 100 AS gain
    UNION ALL SELECT 1, 10, 25, 2, 105
    UNION ALL SELECT 1, 10, 50, 3, 999
    UNION ALL SELECT 1, 20, 20, 1, 110
    UNION ALL SELECT 2,  8,  8, 1, 200
), visible AS (
    SELECT * FROM history WHERE known_s <= 40
)
SELECT r.reading_id, matched.gain
FROM readings r
LEFT JOIN LATERAL (
    SELECT h.gain FROM visible h
    WHERE h.device_id = r.device_id AND h.valid_s <= r.sample_s
    ORDER BY h.valid_s DESC, h.revision DESC LIMIT 1
) AS matched ON TRUE
ORDER BY r.reading_id;
