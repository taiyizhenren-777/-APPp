import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import backup  # noqa: E402
import datasets  # noqa: E402
import db  # noqa: E402
import payload as P  # noqa: E402
import plans  # noqa: E402
import keystore  # noqa: E402


def make_dataset(name="小测试集"):
    data = {
        "schema": 1, "kind": "dbs", "layout": "wide",
        "times": ["2026-09-02 00:00:00", "2026-09-02 00:10:00"],
        "heights": [10.0, 20.0],
        "metrics": {"wind": [[1.0, 2.0], [3.0, 4.0]]},
        "series": {}, "obtainRates": [],
    }
    data["stats"] = P.compute_stats(data)
    return datasets.save_dataset(data, name, origin="import", layout="wide")


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-backup-test-")
        db.set_data_dir(self.tmp)
        db.init_db()
        keystore.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_create_backup(self):
        dataset = make_dataset()
        plans.create({"title": "备份前的计划"})
        result = backup.create_backup("manual")
        path = os.path.join(self.tmp, "backups", result["name"])
        self.assertTrue(os.path.isfile(path))
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            self.assertIn("manifest.json", names)
            self.assertIn("app.db", names)
            self.assertIn("datasets/%s/parsed.json" % dataset["id"], names)
            import json
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        self.assertEqual(manifest["counts"]["datasets"], 1)
        self.assertEqual(manifest["counts"]["plans"], 1)
        self.assertTrue(manifest["files"])

    def test_restore_rolls_back(self):
        dataset = make_dataset()
        plans.create({"title": "保留的计划"})
        created = backup.create_backup("manual")

        plans.create({"title": "备份之后新增"})
        datasets.delete(dataset["id"])
        self.assertIsNone(datasets.get(dataset["id"]))

        result = backup.restore_backup(created["name"])
        self.assertEqual(result["restored"], created["name"])
        self.assertTrue(result["pre_restore"].startswith("backup-pre-restore-"))
        self.assertIsNotNone(datasets.get(dataset["id"]))
        titles = [item["title"] for item in plans.list_for()["items"]]
        self.assertEqual(titles, ["保留的计划"])

        names = [item["name"] for item in backup.list_backups()]
        self.assertIn(result["pre_restore"], names)

    def test_restore_keeps_local_key(self):
        keystore.save({"api_key": "sk-local-key"})
        make_dataset()
        created = backup.create_backup("manual")
        backup.restore_backup(created["name"])
        self.assertEqual(keystore.api_key(), "sk-local-key")

    def test_prune_auto(self):
        make_dataset()
        for _ in range(9):
            backup.create_backup("auto")
        removed = backup.prune_auto(7)
        self.assertEqual(removed, 2)
        autos = [item for item in backup.list_backups() if item["name"].startswith("backup-auto-")]
        self.assertEqual(len(autos), 7)

    def test_invalid_names(self):
        with self.assertRaises(ValueError):
            backup.restore_backup("../evil.zip")
        with self.assertRaises(ValueError):
            backup.delete_backup("a/b.zip")
        with self.assertRaises(KeyError):
            backup.restore_backup("backup-missing.zip")

    def test_restore_rejects_bad_zip(self):
        bad = os.path.join(self.tmp, "backups", "backup-bad-20260101-000000.zip")
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("hello.txt", "not a backup")
        with self.assertRaises(ValueError):
            backup.restore_backup(os.path.basename(bad))


if __name__ == "__main__":
    unittest.main()