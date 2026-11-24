import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import datasets  # noqa: E402
import db  # noqa: E402
import payload as P  # noqa: E402


class DatasetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-ds-")
        db.set_data_dir(self.tmp)
        db.init_db()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def seed(self):
        added = datasets.seed_if_empty()
        self.assertEqual(added, 12)
        return added

    def test_seed_if_empty(self):
        self.seed()
        rows = datasets.list_all()
        self.assertEqual(len(rows), 12)
        current = datasets.current()
        self.assertIsNotNone(current)
        self.assertEqual(current["name"], "实测 · 强风切变过程 2026-09-02")
        self.assertEqual(datasets.seed_if_empty(), 0)

    def test_seed_payload_and_stats(self):
        self.seed()
        row = db.query_one("SELECT * FROM datasets WHERE source_path = ?", ("seed:2026-09-02",))
        self.assertIsNotNone(row)
        self.assertEqual(row["rows"], 144)
        self.assertEqual(row["cols"], 294)
        self.assertEqual(row["origin"], "builtin")
        payload = datasets.load_payload(row["id"])
        self.assertEqual(len(payload["metrics"]["wind"]), 144)
        self.assertEqual(len(payload["metrics"]["wind"][0]), 294)
        stats = json.loads(row["stats_json"])
        self.assertIn("missing_rate", stats)
        self.assertGreater(stats["missing_rate"], 0.1)

    def test_set_current(self):
        self.seed()
        row = db.query_one("SELECT * FROM datasets WHERE source_path = ?", ("seed:2026-09-01",))
        datasets.set_current(row["id"])
        self.assertEqual(db.get_setting("current_dataset"), row["id"])
        self.assertEqual(datasets.current()["id"], row["id"])

    def test_rename_and_duplicate(self):
        self.seed()
        row = db.query_one("SELECT * FROM datasets WHERE source_path = ?", ("seed:2026-09-01",))
        renamed = datasets.rename(row["id"], "我的 0901 数据")
        self.assertEqual(renamed["name"], "我的 0901 数据")
        other = db.query_one("SELECT * FROM datasets WHERE source_path = ?", ("seed:2026-09-02",))
        with self.assertRaises(ValueError):
            datasets.rename(other["id"], "我的 0901 数据")

    def test_delete_and_restore(self):
        self.seed()
        row = db.query_one("SELECT * FROM datasets WHERE source_path = ?", ("seed:2026-09-01",))
        datasets.delete(row["id"])
        self.assertIsNone(datasets.get(row["id"]))
        self.assertEqual(datasets.restore_builtin(), 1)
        self.assertIsNotNone(db.query_one(
            "SELECT id FROM datasets WHERE source_path = ?", ("seed:2026-09-01",)))

    def test_delete_current_clears_setting(self):
        self.seed()
        current = datasets.current()
        datasets.delete(current["id"])
        self.assertEqual(db.get_setting("current_dataset"), "")

    def test_save_dataset_payload(self):
        data = {
            "schema": 1,
            "kind": "dbs",
            "layout": "wide",
            "times": ["2026-09-02 00:00:00", "2026-09-02 00:10:00"],
            "heights": [10.0, 20.0],
            "metrics": {"wind": [[1.0, 2.0], [3.0, 999.0]]},
            "series": {},
            "obtainRates": [],
            "meta": {"synthetic": False},
        }
        data["stats"] = P.compute_stats(data)
        row = datasets.save_dataset(data, "小测试集", origin="import", layout="wide")
        self.assertEqual(row["rows"], 2)
        self.assertEqual(row["cols"], 2)
        self.assertEqual(row["missing_rate"], round(1 / 4, 4))
        self.assertTrue(os.path.isfile(datasets.payload_path(row["id"])))

    def test_upload_roundtrip(self):
        upload_id, path = datasets.save_upload("a.csv", b"time,10\n2026-09-02 00:00:00,1\n")
        self.assertTrue(os.path.isfile(path))
        meta, loaded = datasets.load_upload(upload_id)
        self.assertEqual(meta["filename"], "a.csv")
        self.assertEqual(loaded, path)
        datasets.delete_upload(upload_id)
        with self.assertRaises(KeyError):
            datasets.load_upload(upload_id)

    def test_bad_upload_id_rejected(self):
        with self.assertRaises(KeyError):
            datasets.load_upload("../../etc/passwd")


if __name__ == "__main__":
    unittest.main()