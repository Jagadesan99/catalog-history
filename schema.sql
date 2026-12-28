CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    sku TEXT NOT NULL,
    effective INTEGER NOT NULL CHECK(effective >= 0),
    revision INTEGER NOT NULL CHECK(revision > 0),
    cents INTEGER CHECK(cents IS NULL OR cents > 0),
    UNIQUE(sku, effective, revision)
) STRICT;

CREATE TABLE IF NOT EXISTS history (
    sku TEXT NOT NULL,
    start_at INTEGER NOT NULL,
    end_at INTEGER,
    cents INTEGER,
    PRIMARY KEY (sku, start_at),
    CHECK (end_at IS NULL OR end_at > start_at)
) STRICT;

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    sku TEXT NOT NULL,
    placed INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units > 0)
) STRICT;

CREATE VIEW IF NOT EXISTS valued_orders AS
SELECT o.*, h.cents AS unit_price, o.units * h.cents AS value_cents,
       CASE WHEN h.sku IS NULL THEN 'unknown'
            WHEN h.cents IS NULL THEN 'withdrawn'
            ELSE 'priced' END AS status
FROM orders o LEFT JOIN history h
  ON o.sku = h.sku AND o.placed >= h.start_at
 AND (h.end_at IS NULL OR o.placed < h.end_at);
