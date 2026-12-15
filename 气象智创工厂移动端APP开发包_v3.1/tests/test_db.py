import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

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

    def test_request_reuses_only_its_own_connection_and_closes_on_error(self):
        opened = []
        connect = db.connect

        def record():
            conn = connect()
            opened.append(conn.raw)
            return conn

        with patch.object(db, "connect", record):
            with self.assertRaisesRegex(RuntimeError, "interrupted"), db.request_scope():
                db.set_setting("theme", "light")
                self.assertEqual(db.get_setting("theme"), "light")
                self.assertEqual(len(opened), 1)
                raise RuntimeError("interrupted")
            with self.assertRaises(sqlite3.ProgrammingError):
                opened[0].execute("SELECT 1")
            with db.request_scope():
                self.assertEqual(db.get_setting("theme"), "light")
            self.assertEqual(len(opened), 2)

    def test_failed_batch_cannot_be_committed_by_next_write(self):
        with db.request_scope():
            with self.assertRaises(sqlite3.ProgrammingError):
                db.set_settings({"partial": "must roll back", object(): "invalid key"})
            db.set_setting("later", "ok")
            self.assertIsNone(db.get_setting("partial"))
        self.assertEqual(db.get_setting("later"), "ok")
        self.assertIsNone(db.get_setting("partial"))

    def test_parallel_request_has_its_own_user_and_sees_committed_writes(self):
        first = db.current_user_id()

        def other_user():
            with db.request_scope():
                db.set_current_user(first)
                self.assertEqual(db.get_setting("theme"), "first value")
                db.set_current_user("second")
                self.assertIsNone(db.get_setting("theme"))
                db.set_setting("theme", "second value")
                return db.get_setting("theme")

        with db.request_scope(), ThreadPoolExecutor(max_workers=1) as pool:
            db.set_setting("theme", "first value")
            self.assertEqual(pool.submit(other_user).result(timeout=15), "second value")
            self.assertEqual(db.get_setting("theme"), "first value")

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
