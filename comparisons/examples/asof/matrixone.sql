-- A single report cutoff for every reading. Change 40 to 22 for the earlier view.
WITH readings AS (
    SELECT * FROM (VALUES
        ROW(101, 1,  9), ROW(102, 1, 10), ROW(103, 1, 19),
        ROW(104, 1, 20), ROW(105, 2, 19), ROW(106, 3, 19), ROW(107, 1, 19)
    ) AS samples(reading_id, device_id, sample_s)
), history AS (
    SELECT * FROM (VALUES
        ROW(1, 10, 10, 1, 100), ROW(1, 10, 25, 2, 105), ROW(1, 10, 50, 3, 999),
        ROW(1, 20, 20, 1, 110), ROW(2,  8,  8, 1, 200)
    ) AS changes(device_id, valid_s, known_s, revision, gain)
), visible AS (
    SELECT * FROM history WHERE known_s <= 40
), ranked AS (
    SELECT r.reading_id, h.gain,
           ROW_NUMBER() OVER (
               PARTITION BY r.reading_id
               ORDER BY h.valid_s DESC, h.revision DESC
           ) AS rn
    FROM readings r LEFT JOIN visible h
      ON r.device_id = h.device_id AND r.sample_s >= h.valid_s
)
SELECT reading_id, gain FROM ranked WHERE rn = 1 ORDER BY reading_id;
