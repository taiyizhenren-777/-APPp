import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import auth  # noqa: E402
import datasets  # noqa: E402
import db  # noqa: E402
import plans  # noqa: E402

V1_SCHEMA = """
CREATE TABLE settings (
  key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE datasets (
  id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, kind TEXT NOT NULL,
  origin TEXT NOT NULL DEFAULT 'import', layout TEXT NOT NULL DEFAULT '',
  source_path TEXT NOT NULL DEFAULT '', file_size INTEGER NOT NULL DEFAULT 0,
  rows INTEGER NOT NULL DEFAULT 0, cols INTEGER NOT NULL DEFAULT 0,
  time_start TEXT NOT NULL DEFAULT '', time_end TEXT NOT NULL DEFAULT '',
  step_sec INTEGER NOT NULL DEFAULT 0, height_min REAL, height_max REAL,
  height_count INTEGER NOT NULL DEFAULT 0, missing_rate REAL NOT NULL DEFAULT 0,
  mapping_json TEXT NOT NULL DEFAULT '{}', stats_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE plans (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  plan_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'todo',
  link_page TEXT NOT NULL DEFAULT '', link_params TEXT NOT NULL DEFAULT '',
  sort INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
  completed_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE apps (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, config_json TEXT NOT NULL,
  dataset_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE workflows (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, dsl_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE chats (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE messages (
  id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
  sources_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, level TEXT NOT NULL,
  module TEXT NOT NULL, action TEXT NOT NULL, result TEXT NOT NULL DEFAULT 'ok',
  duration_ms INTEGER NOT NULL DEFAULT 0, detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE recent (
  kind TEXT NOT NULL, ref_id TEXT NOT NULL, viewed_at TEXT NOT NULL,
  PRIMARY KEY (kind, ref_id)
);
"""


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-mig-")
        db.set_database_url("")
        db.set_data_dir(self.tmp)
        conn = sqlite3.connect(os.path.join(self.tmp, "app.db"))
        conn.executescript(V1_SCHEMA)
        conn.execute("INSERT INTO settings VALUES('theme','dark','2026-11-01T00:00:00')")
        conn.execute(
            "INSERT INTO datasets(id,name,kind,created_at,updated_at) "
            "VALUES('ds_old','旧数据集','dbs','2026-11-01T00:00:00','2026-11-01T00:00:00')"
        )
        conn.execute(
            "INSERT INTO plans(id,title,plan_date,created_at) "
            "VALUES('pl_old','旧计划','2026-11-01','2026-11-01T00:00:00')"
        )
        conn.execute("PRAGMA user_version=1")
        conn.commit()
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_v1_to_v2_migration_and_claim(self):
        db.init_db()
        version = db.query_one("PRAGMA user_version")[0]
        self.assertEqual(version, 2)

        row = db.query_one("SELECT * FROM datasets WHERE id='ds_old'")
        self.assertEqual(row["user_id"], "local")
        setting = db.query_one("SELECT * FROM settings WHERE key='theme'")
        self.assertEqual(setting["user_id"], "local")
        self.assertEqual(setting["value"], "dark")

        user = auth.create_user("owner", "secret123")
        self.assertEqual(user["role"], "owner")
        db.set_current_user(user["id"])
        names = [item["name"] for item in datasets.list_all()]
        self.assertIn("旧数据集", names)
        self.assertEqual(len(names), 13)  # 旧数据 + 12 个内置
        self.assertEqual(plans.list_for("2026-11-01")["total"], 1)
        self.assertEqual(db.get_setting("theme"), "dark")

    def test_second_user_does_not_see_old_data(self):
        db.init_db()
        first = auth.create_user("owner", "secret123")
        db.set_current_user(first["id"])
        self.assertEqual(len(datasets.list_all()), 13)
        second = auth.create_user("guest", "secret123")
        db.set_current_user(second["id"])
        # 新用户会拿到内置数据集，但看不到旧用户的那份
        names = [item["name"] for item in datasets.list_all()]
        self.assertNotIn("旧数据集", names)


if __name__ == "__main__":
    unittest.main()