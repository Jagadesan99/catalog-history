-- Replace history only for changed keys. Keep withdrawals as explicit null periods.
INSERT INTO history(sku, start_at, end_at, cents)
WITH ranked AS (
    SELECT e.*, row_number() OVER (
        PARTITION BY sku,effective ORDER BY revision DESC
    ) AS rn
    FROM changed JOIN events e USING (sku)
), marked AS (
    SELECT sku, effective, cents,
           lag(cents) OVER w AS previous_price,
           lag(effective) OVER w AS previous_time
    FROM ranked WHERE rn = 1
    WINDOW w AS (PARTITION BY sku ORDER BY effective)
), boundaries AS (
    SELECT * FROM marked
    WHERE previous_time IS NULL OR cents IS NOT previous_price
)
SELECT sku, effective, lead(effective) OVER (PARTITION BY sku ORDER BY effective), cents
FROM boundaries;
