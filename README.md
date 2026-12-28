# What was the catalog price when the order was placed?

A late price change can alter historical reporting. Replacing every order price with the latest price loses the entire timeline. This local data pipeline keeps an immutable change log and materializes a slowly changing dimension (SCD Type 2) in SQLite.

## Reproduce

Use Python 3.12, SQLite 3.37 or newer and an isolated environment.

~~~sh
python -m pip install -r requirements.txt
python -m unittest -v
python catalog.py
~~~

The synthetic demo processes 12,000 price events for 1,000 products and values 24,000 orders. It writes history.parquet and valued_orders.parquet in out/. [Results](results.json) are deterministic.

| Step | Result |
|---|---:|
| Price orders before 100 delayed events arrive | 78,566,000 cents |
| Products rebuilt after delayed delivery | 100 |
| Reprice using corrected history | 78,576,000 cents |
| Product histories rebuilt on full replay | 0 |

Each delayed event raises the price by 25 cents for two orders of two units each. Across 100 products the difference is exactly 10,000 cents. This hand calculation checks the SQL independently.

## Design

- [catalog.py](catalog.py) accepts events with an ID, SKU, effective second, positive revision and price in integer cents. A null price withdraws a product. Identical retries are safe. Conflicting IDs or revisions roll back the entire batch.
- [rebuild.sql](rebuild.sql) selects the highest revision per effective time. It coalesces repeated values, then uses LEAD to close each interval at the next change. A delayed event only rebuilds affected SKUs.
- [schema.sql](schema.sql) joins orders to intervals including the start and excluding the end. An order before the first event is unknown. One during a withdrawal is explicitly withdrawn. Both keep a null value to avoid inventing revenue.

## Boundary worth testing

Run the half-open interval test. An order at second 20 belongs to the withdrawal starting at 20. Change the end comparison to inclusive and the order will match twice.

The ledger records valid time. The current view shows corrected catalog values, which can differ from actual invoices. Reconstructing what the system knew on a past reporting date would require a recorded-at field and another time dimension. Exports materialize in memory and are intended for a local batch.
