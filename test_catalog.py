from pathlib import Path
import sqlite3
import tempfile
import unittest

import pyarrow.parquet as pq

from catalog import connect, ingest, export


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        self.rows = [("a", "shoe", 10, 1, 100), ("b", "shoe", 20, 1, None),
                     ("c", "shoe", 30, 1, 200)]
        ingest(self.db, self.rows[::-1])

    def history(self):
        return [tuple(r) for r in self.db.execute("SELECT * FROM history ORDER BY start_at")]

    def test_half_open_ranges_and_withdrawal(self):
        with self.db:
            self.db.executemany("INSERT INTO orders VALUES (?, 'shoe', ?, 1)",
                                [(str(i), i) for i in [9, 10, 19, 20, 30]])
        rows = self.db.execute("SELECT status FROM valued_orders ORDER BY placed")
        self.assertEqual([r[0] for r in rows], ["unknown", "priced", "priced", "withdrawn", "priced"])

    def test_revision_and_coalescing(self):
        ingest(self.db, [("d", "shoe", 20, 3, 100), ("e", "shoe", 20, 2, 90)])
        self.assertEqual(self.history(), [("shoe", 10, 30, 100), ("shoe", 30, None, 200)])
        self.assertEqual(ingest(self.db, self.rows), 0)

    def test_batch_rollback(self):
        before = self.history()
        with self.assertRaises(ValueError):
            ingest(self.db, [("x", "shoe", 11, 1, 10), ("a", "shoe", 10, 1, 9)])
        self.assertEqual(self.history(), before)
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone()[0], 3)

    def test_conflicting_version(self):
        with self.assertRaises(sqlite3.IntegrityError):
            ingest(self.db, [("z", "shoe", 10, 1, 99)])

    def test_late_event_matches_fresh_build(self):
        late = [("x", "shoe", 15, 1, 125)]
        ingest(self.db, late)
        expected = self.history()
        self.db = connect()
        self.addCleanup(self.db.close)
        ingest(self.db, late + self.rows)
        self.assertEqual(self.history(), expected)

    def test_parquet_nulls(self):
        with tempfile.TemporaryDirectory() as folder:
            export(self.db, Path(folder))
            table = pq.read_table(Path(folder) / "history.parquet")
            self.assertEqual(table.column("cents").null_count, 1)
