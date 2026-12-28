"""Incremental event ingestion with valid-time price history."""
import json
from pathlib import Path
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).parent
REBUILD = (ROOT / "rebuild.sql").read_text()


def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript((ROOT / "schema.sql").read_text())
    db.execute("CREATE TEMP TABLE changed(sku TEXT PRIMARY KEY)")
    return db


def ingest(db, batch):
    """Each event is (event_id, sku, effective_second, revision, cents_or_none)."""
    with db:
        db.execute("DELETE FROM changed")
        for event in batch:
            event_id, sku, when, revision, cents = event
            if (not all(type(v) is str and v.strip() for v in (event_id, sku))
                    or type(when) is not int or type(revision) is not int
                    or (cents is not None and type(cents) is not int)):
                raise ValueError("Invalid event types")
            old = db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
            if old:
                if tuple(old) != tuple(event):
                    raise ValueError("Conflicting event ID")
                continue
            db.execute("INSERT INTO events VALUES (?,?,?,?,?)", event)
            db.execute("INSERT OR IGNORE INTO changed VALUES (?)", (sku,))
        count = db.execute("SELECT count(*) FROM changed").fetchone()[0]
        if count:
            db.execute("DELETE FROM history WHERE sku IN (SELECT sku FROM changed)")
            db.execute(REBUILD)
        return count


def export(db, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for table, order in [("history", "sku,start_at"), ("valued_orders", "order_id")]:
        rows = db.execute(f"SELECT * FROM {table} ORDER BY {order}")
        names = [column[0] for column in rows.description]
        schema = pa.schema([(name, pa.string() if name in {"sku", "order_id", "status"}
                             else pa.int64()) for name in names])
        data = pa.Table.from_pylist([dict(row) for row in rows], schema=schema)
        pq.write_table(data, folder / f"{table}.parquet")


def demo():
    db = connect()
    # Each product has 12 price events. Period 6 arrives after the initial load.
    events = [(f"{i}-{m}", f"sku{i}", m*100, 1, 1000+i+m*25)
              for i in range(1000) for m in range(12)]
    late = [event for event in events if event[2] == 600 and event[1].endswith("0")]
    delayed = {event[0] for event in late}
    ingest(db, [e for e in reversed(events) if e[0] not in delayed])
    with db:
        db.executemany("INSERT INTO orders VALUES (?,?,?,?)",
                       ((f"o{i}-{j}", f"sku{i}", j*50, 2) for i in range(1000)
                        for j in range(24)))

    def value():
        return db.execute("SELECT sum(value_cents) FROM valued_orders").fetchone()[0]

    before = value()
    changed = ingest(db, late)
    after = value()
    replay = ingest(db, events)
    export(db, Path("out"))
    count = db.execute("SELECT count(*) FROM valued_orders").fetchone()[0]
    db.close()
    return dict(events=len(events), orders=count, late=len(late), rebuilt=changed,
                before_cents=before, after_cents=after, replayed_keys_rebuilt=replay)


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
