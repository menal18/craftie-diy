ALTER TABLE orders
    ADD COLUMN expected_dispatch_date DATE NULL,
    ADD COLUMN actual_shipped_at DATETIME NULL;

UPDATE orders
SET expected_dispatch_date = DATE_ADD(
    DATE(DATE_ADD(created_at, INTERVAL 330 MINUTE)),
    INTERVAL 15 DAY
)
WHERE expected_dispatch_date IS NULL
  AND created_at IS NOT NULL;
