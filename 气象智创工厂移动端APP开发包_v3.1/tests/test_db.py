import os
import shutil
import sys
import tempfile
import unittest

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT, "app"))

import db  # noqa: E402


class DbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-db-")
        db.set_data_dir(self.tmp)
        db.init_db()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tables_created(self):
        rows = db.query("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        names = {row["name"] for row in rows}
        for table in ("settings", "datasets", "plans", "apps", "workflows",
                      "chats", "messages", "logs", "recent"):
            self.assertIn(table, names)

    def test_schema_version(self):
        row = db.query_one("PRAGMA user_version")
        self.assertEqual(row[0] if not isinstance(row, dict) else list(row)[0], db.SCHEMA_VERSION)

    def test_default_settings(self):
        settings = db.get_settings()
        self.assertEqual(settings["app_name"], "气象工作台")
        self.assertEqual(settings["current_dataset"], "")
        self.assertEqual(settings["net_weather"], "1")

    def test_set_setting_persists(self):
        db.set_setting("net_weather", "0")
        self.assertEqual(db.get_setting("net_weather"), "0")

    def test_init_is_idempotent(self):
        db.set_setting("theme", "dark2")
        db.init_db()
        self.assertEqual(db.get_setting("theme"), "dark2")

    def test_log_written_to_db_and_file(self):
        db.log("INFO", "test", "写入一条日志", "ok", 12, "detail")
        row = db.query_one("SELECT * FROM logs ORDER BY id DESC LIMIT 1")
        self.assertIsNotNone(row)
        self.assertEqual(row["module"], "test")
        self.assertEqual(row["duration_ms"], 12)
        files = os.listdir(os.path.join(self.tmp, "logs"))
        self.assertTrue(files, "日志文件未生成")


if __name__ == "__main__":
    unittest.main()