"""数据层：本机 SQLite / 云端 PostgreSQL，多用户隔离。

后端选择：
  - 默认：<项目>/data/app.db（SQLite）
  - 云：环境变量 DATABASE_URL=postgresql://user:pass@host:5432/db
"""

from __future__ import annotations

import os
import queue
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime

try:  # 云端才需要
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None
    dict_row = None

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(APP_DIR)

SCHEMA_VERSION = 2

_data_dir = os.path.join(PROJECT_ROOT, "data")
_database_url = os.environ.get("DATABASE_URL", "").strip()
_backend = "postgres" if _database_url.startswith(("postgres://", "postgresql://")) else "sqlite"
_current = threading.local()
_write_lock = threading.RLock()
_pg_pool: "queue.LifoQueue" = queue.LifoQueue(maxsize=8)

DEFAULT_SETTINGS = {
    "app_name": "气象工作台",
    "app_version": "3.3.0",
    "current_dataset": "",
    "llm_backend": "custom",
    "llm_endpoint": "https://api.deepseek.com/v1/chat/completions",
    "llm_model": "deepseek-chat",
    "net_weather": "1",
    "net_literature": "1",
    "net_datasource": "1",
    "net_search": "1",
    "backup_keep": "7",
    "theme": "dark",
    "units": "ms",
    "home_city": "青岛",
}

TABLES_WITH_USER = ("datasets", "plans", "apps", "workflows", "chats", "messages", "logs")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def now_us() -> str:
    return datetime.now().isoformat(timespec="microseconds")


def today() -> str:
    return datetime.now().date().isoformat()


def set_database_url(url: str) -> None:
    global _database_url, _backend
    _database_url = (url or "").strip()
    _backend = "postgres" if _database_url.startswith(("postgres://", "postgresql://")) else "sqlite"


def database_url() -> str:
    return _database_url


def backend() -> str:
    return _backend


def set_data_dir(path: str) -> None:
    global _data_dir
    _data_dir = os.path.abspath(path)


def data_dir() -> str:
    return _data_dir


def db_path() -> str:
    return os.path.join(_data_dir, "app.db")


def set_current_user(user_id: str | None) -> None:
    _current.uid = user_id or ""


def current_user_id() -> str:
    return getattr(_current, "uid", "") or "local"


def ensure_dirs() -> None:
    for sub in ("", "datasets", "generated", "workflows", "logs", "backups", "uploads"):
        os.makedirs(os.path.join(_data_dir, sub), exist_ok=True)


class Connection:
    def __init__(self, raw, kind: str):
        self.raw = raw
        self.kind = kind

    def execute(self, sql: str, params=()):
        if self.kind == "postgres":
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, params)

    def executescript(self, script: str) -> None:
        if self.kind == "sqlite":
            self.raw.executescript(script)
            return
        cursor = self.raw.cursor()
        try:
            for statement in script.split(";"):
                text = statement.strip()
                if text:
                    cursor.execute(text)
        finally:
            cursor.close()

    def commit(self) -> None:
        self.raw.commit()

    def close(self) -> None:
        if self.kind == "postgres":
            _release_pg(self.raw)
        else:
            self.raw.close()


def _acquire_pg():
    while True:
        try:
            raw = _pg_pool.get_nowait()
        except queue.Empty:
            raw = None
        if raw is None:
            return psycopg.connect(_database_url, row_factory=dict_row,
                                   connect_timeout=10, autocommit=True)
        if raw.closed:
            continue
        try:
            raw.execute("SELECT 1")
            return raw
        except Exception:
            try:
                raw.close()
            except Exception:
                pass


def _release_pg(raw) -> None:
    if raw is None:
        return
    try:
        if raw.closed:
            return
        _pg_pool.put_nowait(raw)
    except queue.Full:
        try:
            raw.close()
        except Exception:
            pass


def connect() -> Connection:
    ensure_dirs()
    if _backend == "postgres":
        if psycopg is None:
            raise RuntimeError("缺少 psycopg，无法连接 PostgreSQL")
        last = None
        for _attempt in range(2):
            try:
                return Connection(_acquire_pg(), "postgres")
            except Exception as exc:  # 连接抖动时重试一次
                last = exc
                time.sleep(0.2)
        raise last
    raw = sqlite3.connect(db_path(), timeout=30)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA journal_mode=WAL")
    raw.execute("PRAGMA foreign_keys=ON")
    raw.execute("PRAGMA synchronous=NORMAL")
    return Connection(raw, "sqlite")


def _sqlite_schema_v2() -> str:
    return """
CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL DEFAULT 'user',
  created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token      TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
  user_id    TEXT NOT NULL,
  key        TEXT NOT NULL,
  value      TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (user_id, key)
);
CREATE TABLE IF NOT EXISTS datasets (
  id            TEXT PRIMARY KEY,
  user_id       TEXT NOT NULL DEFAULT 'local',
  name          TEXT NOT NULL,
  kind          TEXT NOT NULL,
  origin        TEXT NOT NULL DEFAULT 'import',
  layout        TEXT NOT NULL DEFAULT '',
  source_path   TEXT NOT NULL DEFAULT '',
  file_size     INTEGER NOT NULL DEFAULT 0,
  rows          INTEGER NOT NULL DEFAULT 0,
  cols          INTEGER NOT NULL DEFAULT 0,
  time_start    TEXT NOT NULL DEFAULT '',
  time_end      TEXT NOT NULL DEFAULT '',
  step_sec      INTEGER NOT NULL DEFAULT 0,
  height_min    REAL,
  height_max    REAL,
  height_count  INTEGER NOT NULL DEFAULT 0,
  missing_rate  REAL NOT NULL DEFAULT 0,
  mapping_json  TEXT NOT NULL DEFAULT '{}',
  stats_json    TEXT NOT NULL DEFAULT '{}',
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  UNIQUE (user_id, name)
);
CREATE TABLE IF NOT EXISTS plans (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL DEFAULT 'local',
  title        TEXT NOT NULL,
  note         TEXT NOT NULL DEFAULT '',
  plan_date    TEXT NOT NULL,
  status       TEXT NOT NULL DEFAULT 'todo',
  link_page    TEXT NOT NULL DEFAULT '',
  link_params  TEXT NOT NULL DEFAULT '',
  sort         INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  completed_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS apps (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL DEFAULT 'local',
  name         TEXT NOT NULL,
  config_json  TEXT NOT NULL,
  dataset_id   TEXT NOT NULL DEFAULT '',
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workflows (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  name       TEXT NOT NULL,
  dsl_json   TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chats (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  title      TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL DEFAULT 'local',
  chat_id      TEXT NOT NULL,
  role         TEXT NOT NULL,
  content      TEXT NOT NULL,
  sources_json TEXT NOT NULL DEFAULT '[]',
  created_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logs (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id     TEXT NOT NULL DEFAULT 'local',
  ts          TEXT NOT NULL,
  level       TEXT NOT NULL,
  module      TEXT NOT NULL,
  action      TEXT NOT NULL,
  result      TEXT NOT NULL DEFAULT 'ok',
  duration_ms INTEGER NOT NULL DEFAULT 0,
  detail      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recent (
  user_id   TEXT NOT NULL DEFAULT 'local',
  kind      TEXT NOT NULL,
  ref_id    TEXT NOT NULL,
  viewed_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, ref_id)
);
CREATE TABLE IF NOT EXISTS login_challenges (
  token      TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_plans_user ON plans(user_id, plan_date, status);
CREATE INDEX IF NOT EXISTS idx_logs_user ON logs(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, created_at);
CREATE INDEX IF NOT EXISTS idx_datasets_user ON datasets(user_id, created_at);
"""


def _postgres_schema_v2() -> str:
    return """
CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL DEFAULT 'user',
  created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token      TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
  user_id    TEXT NOT NULL,
  key        TEXT NOT NULL,
  value      TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (user_id, key)
);
CREATE TABLE IF NOT EXISTS datasets (
  id            TEXT PRIMARY KEY,
  user_id       TEXT NOT NULL DEFAULT 'local',
  name          TEXT NOT NULL,
  kind          TEXT NOT NULL,
  origin        TEXT NOT NULL DEFAULT 'import',
  layout        TEXT NOT NULL DEFAULT '',
  source_path   TEXT NOT NULL DEFAULT '',
  file_size     BIGINT NOT NULL DEFAULT 0,
  rows          INTEGER NOT NULL DEFAULT 0,
  cols          INTEGER NOT NULL DEFAULT 0,
  time_start    TEXT NOT NULL DEFAULT '',
  time_end      TEXT NOT NULL DEFAULT '',
  step_sec      INTEGER NOT NULL DEFAULT 0,
  height_min    DOUBLE PRECISION,
  height_max    DOUBLE PRECISION,
  height_count  INTEGER NOT NULL DEFAULT 0,
  missing_rate  DOUBLE PRECISION NOT NULL DEFAULT 0,
  mapping_json  TEXT NOT NULL DEFAULT '{}',
  stats_json    TEXT NOT NULL DEFAULT '{}',
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  UNIQUE (user_id, name)
);
CREATE TABLE IF NOT EXISTS plans (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL DEFAULT 'local',
  title        TEXT NOT NULL,
  note         TEXT NOT NULL DEFAULT '',
  plan_date    TEXT NOT NULL,
  status       TEXT NOT NULL DEFAULT 'todo',
  link_page    TEXT NOT NULL DEFAULT '',
  link_params  TEXT NOT NULL DEFAULT '',
  sort         INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  completed_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS apps (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL DEFAULT 'local',
  name         TEXT NOT NULL,
  config_json  TEXT NOT NULL,
  dataset_id   TEXT NOT NULL DEFAULT '',
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workflows (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  name       TEXT NOT NULL,
  dsl_json   TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chats (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  title      TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL DEFAULT 'local',
  chat_id      TEXT NOT NULL,
  role         TEXT NOT NULL,
  content      TEXT NOT NULL,
  sources_json TEXT NOT NULL DEFAULT '[]',
  created_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logs (
  id          BIGSERIAL PRIMARY KEY,
  user_id     TEXT NOT NULL DEFAULT 'local',
  ts          TEXT NOT NULL,
  level       TEXT NOT NULL,
  module      TEXT NOT NULL,
  action      TEXT NOT NULL,
  result      TEXT NOT NULL DEFAULT 'ok',
  duration_ms INTEGER NOT NULL DEFAULT 0,
  detail      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recent (
  user_id   TEXT NOT NULL DEFAULT 'local',
  kind      TEXT NOT NULL,
  ref_id    TEXT NOT NULL,
  viewed_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, ref_id)
);
CREATE INDEX IF NOT EXISTS idx_plans_user ON plans(user_id, plan_date, status);
CREATE INDEX IF NOT EXISTS idx_logs_user ON logs(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, created_at);
CREATE INDEX IF NOT EXISTS idx_datasets_user ON datasets(user_id, created_at);
"""


def _columns(conn: Connection, table: str) -> set:
    if conn.kind == "sqlite":
        rows = conn.execute("PRAGMA table_info(%s)" % table).fetchall()
        return {row["name"] for row in rows}
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = ?", (table,)
    ).fetchall()
    return {row["column_name"] for row in rows}


def _migrate_sqlite_v1(conn: Connection) -> None:
    for table in TABLES_WITH_USER:
        try:
            cols = _columns(conn, table)
        except sqlite3.Error:
            continue
        if not cols or "user_id" in cols:
            continue
        conn.execute("ALTER TABLE %s ADD COLUMN user_id TEXT NOT NULL DEFAULT 'local'" % table)

    # settings: 重建为 (user_id, key) 复合主键
    cols = _columns(conn, "settings")
    if cols and "user_id" not in cols:
        conn.executescript("""
CREATE TABLE settings_new (
  user_id TEXT NOT NULL DEFAULT 'local',
  key TEXT NOT NULL,
  value TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (user_id, key)
);
INSERT INTO settings_new(user_id, key, value, updated_at)
  SELECT 'local', key, value, updated_at FROM settings;
DROP TABLE settings;
ALTER TABLE settings_new RENAME TO settings;
""")

    # recent: 重建
    cols = _columns(conn, "recent")
    if cols and "user_id" not in cols:
        conn.executescript("""
CREATE TABLE recent_new (
  user_id TEXT NOT NULL DEFAULT 'local',
  kind TEXT NOT NULL,
  ref_id TEXT NOT NULL,
  viewed_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, ref_id)
);
INSERT INTO recent_new(user_id, kind, ref_id, viewed_at)
  SELECT 'local', kind, ref_id, viewed_at FROM recent;
DROP TABLE recent;
ALTER TABLE recent_new RENAME TO recent;
""")

    conn.executescript(_sqlite_schema_v2())
    conn.execute("PRAGMA user_version=2")
    conn.commit()


REQUIRED_TABLES = ("users", "sessions", "settings", "datasets", "plans",
                   "apps", "workflows", "chats", "messages", "logs", "recent",
                   "login_challenges")
_readiness = {"ok": True, "checked": 0.0}


def _existing_tables(conn: Connection) -> set:
    if conn.kind == "sqlite":
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {row["name"] for row in rows}
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()"
    ).fetchall()
    return {row["table_name"] for row in rows}


def schema_report() -> dict:
    report = {"backend": _backend, "data_dir": _data_dir, "version": 0,
              "tables": [], "missing": [], "writable": False, "error": ""}
    try:
        conn = connect()
        try:
            report["tables"] = sorted(_existing_tables(conn))
            report["missing"] = [n for n in REQUIRED_TABLES if n not in report["tables"]]
            if _backend == "sqlite":
                report["version"] = conn.execute("PRAGMA user_version").fetchone()[0]
                report["writable"] = conn.execute("SELECT COUNT(*) AS n FROM settings").fetchone() is not None
            else:
                report["version"] = 2
                report["writable"] = True
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        report["error"] = str(exc)
    return report


def ensure_ready(force: bool = False) -> bool:
    if not force and _readiness["ok"] and (time.time() - _readiness["checked"]) < 3:
        return True
    probe_ok = True
    try:
        conn = connect()
        try:
            conn.execute("SELECT (SELECT 1 FROM users LIMIT 1), (SELECT 1 FROM sessions LIMIT 1)")
        finally:
            conn.close()
    except Exception:
        probe_ok = False
    if probe_ok:
        _readiness.update(ok=True, checked=time.time())
        return True
    try:
        init_db()
        _readiness.update(ok=True, checked=time.time())
        return True
    except Exception:
        _readiness.update(ok=False, checked=time.time())
        raise


def init_db() -> None:
    ensure_dirs()
    if _backend == "postgres":
        conn = connect()
        try:
            conn.executescript(_postgres_schema_v2())
            conn.commit()
        finally:
            conn.close()
        return
    conn = connect()
    try:
        existing = _existing_tables(conn)
        if bool(existing) and "users" not in existing:
            _migrate_sqlite_v1(conn)
        else:
            conn.executescript(_sqlite_schema_v2())
            conn.execute("PRAGMA user_version=2")
            conn.commit()
        missing = [n for n in REQUIRED_TABLES if n not in _existing_tables(conn)]
        if missing:
            raise RuntimeError("数据库初始化不完整，缺少表：%s" % ", ".join(missing))
    finally:
        conn.close()


@contextmanager
def request_scope():
    """一个 HTTP 请求按需复用一个 SQLite 连接。线程和请求之间都不共享。"""
    if _backend != "sqlite" or hasattr(_current, "sqlite"):
        yield
        return
    _current.sqlite = None
    try:
        yield
    finally:
        conn = _current.sqlite
        del _current.sqlite
        if conn is not None:
            conn.close()


@contextmanager
def _operation():
    if not hasattr(_current, "sqlite"):
        conn = connect()
        try:
            yield conn
        finally:
            conn.close()
        return
    if _current.sqlite is None:
        _current.sqlite = connect()
    conn = _current.sqlite
    try:
        yield conn
    finally:
        # 保持原先每次操作独立提交的语义。失败的写入不得留给下一次操作提交。
        if conn.raw.in_transaction:
            conn.raw.rollback()


def query(sql: str, params=()) -> list:
    with _operation() as conn:
        return conn.execute(sql, params).fetchall()


def query_one(sql: str, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params=()) -> int:
    with _write_lock, _operation() as conn:
        cursor = conn.execute(sql, params)
        if conn.kind == "sqlite":
            conn.commit()
        return getattr(cursor, "lastrowid", 0) or 0


def get_setting(key: str, default: str | None = None) -> str | None:
    row = query_one("SELECT value FROM settings WHERE user_id = ? AND key = ?",
                    (current_user_id(), key))
    return row["value"] if row else default


def get_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    rows = query("SELECT key, value FROM settings WHERE user_id = ?", (current_user_id(),))
    for row in rows:
        data[row["key"]] = row["value"]
    return data


def set_setting(key: str, value: str) -> None:
    execute(
        "INSERT INTO settings(user_id, key, value, updated_at) VALUES(?,?,?,?) "
        "ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (current_user_id(), key, str(value), now()),
    )


def set_settings(values: dict) -> None:
    stamp = now()
    uid = current_user_id()
    with _write_lock, _operation() as conn:
        for key, value in values.items():
            conn.execute(
                "INSERT INTO settings(user_id, key, value, updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value, "
                "updated_at=excluded.updated_at",
                (uid, key, str(value), stamp),
            )
        if conn.kind == "sqlite":
            conn.commit()


def new_id(prefix: str) -> str:
    return "%s_%s" % (prefix, uuid.uuid4().hex[:10])


def log(level: str, module: str, action: str, result: str = "ok",
        duration_ms: int = 0, detail: str = "") -> None:
    ts = now()
    uid = current_user_id() or "local"
    try:
        execute(
            "INSERT INTO logs(user_id, ts, level, module, action, result, duration_ms, detail) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (uid, ts, level, module, action, result, int(duration_ms), detail[:4000]),
        )
    except Exception:
        pass
    try:
        ensure_dirs()
        log_path = os.path.join(_data_dir, "logs", "%s.log" % today())
        line = "%s %-5s %-12s %s | %s | %sms | %s\n" % (
            ts.replace("T", " "), level, module, action, result, duration_ms, detail,
        )
        with _write_lock:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(line)
    except OSError:
        pass
