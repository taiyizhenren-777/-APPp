import atexit
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

PG_URL = os.environ.get(
    "WS_PG_URL", "postgresql://ws:ws@127.0.0.1:5432/weather?sslmode=disable"
)


def _try_connect() -> bool:
    try:
        import psycopg
        conn = psycopg.connect(PG_URL, connect_timeout=3)
        conn.close()
        return True
    except Exception:
        return False


_KEEPALIVE = None


def _keep_wsl_alive() -> None:
    global _KEEPALIVE
    if _KEEPALIVE is not None:
        return
    try:
        _KEEPALIVE = subprocess.Popen(
            ["wsl", "-d", "Ubuntu-20.04", "bash", "-lc", "sleep 7200"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        atexit.register(lambda: _KEEPALIVE and _KEEPALIVE.terminate())
    except Exception:
        _KEEPALIVE = None


def _start_wsl_postgres() -> None:
    try:
        subprocess.run(["wsl", "-d", "Ubuntu-20.04", "bash", "-lc",
                        "sudo service postgresql start"],
                       capture_output=True, timeout=60)
        time.sleep(3)
    except Exception:
        pass


def pg_available() -> bool:
    _keep_wsl_alive()
    if _try_connect():
        return True
    _start_wsl_postgres()
    return _try_connect()


def reset_schema() -> None:
    import psycopg
    last = None
    for attempt in range(4):
        try:
            conn = psycopg.connect(PG_URL, autocommit=True, connect_timeout=8)
            try:
                conn.execute("DROP SCHEMA public CASCADE")
                conn.execute("CREATE SCHEMA public")
            finally:
                conn.close()
            return
        except Exception as exc:
            last = exc
            _start_wsl_postgres()
            time.sleep(2)
    raise unittest.SkipTest("PostgreSQL 不可达：%s" % last)


@unittest.skipUnless(pg_available(), "PostgreSQL 不可用，跳过云端数据库测试")
class PostgresTest(unittest.TestCase):
    def test_full_api_on_postgres(self):
        reset_schema()
        server = Server(database_url=PG_URL)
        try:
            server.wait()
            _status, payload = server.get("/api/bootstrap")
            self.assertEqual(payload["data"]["backend"], "postgres")
            self.assertEqual(payload["data"]["counts"]["datasets"], 12)

            status, payload = server.request("POST", "/api/plans", {"title": "PG 计划"})
            self.assertEqual(status, 201)
            _status, payload = server.get("/api/plans")
            self.assertIn("PG 计划", [item["title"] for item in payload["data"]["items"]])

            status, payload = server.request("POST", "/api/generate", {"preset_id": "port"})
            self.assertEqual(status, 200)
            app = payload["data"]["app"]
            status, payload = server.request("POST", "/api/apps", {"app": app, "name": "PG 应用"})
            self.assertEqual(status, 201)
            _status, payload = server.get("/api/apps")
            self.assertEqual(len(payload["data"]["items"]), 1)

            dsl = {"nodes": [{"id": "n1", "component": "dbs-csv-reader"}], "edges": []}
            status, payload = server.request("POST", "/api/workflows", {"name": "PG 工作流", "dsl": dsl})
            self.assertEqual(status, 201)
            status, payload = server.request("POST", "/api/workflows/run", {"dsl": dsl})
            self.assertEqual(status, 200)

            status, payload = server.request("POST", "/api/agent/chat", {"message": "分析当前数据"})
            self.assertEqual(status, 200)
            _status, payload = server.get("/api/chat/history?limit=10")
            self.assertGreaterEqual(len(payload["data"]["items"]), 2)

            _status, payload = server.get("/api/logs?limit=5")
            self.assertGreaterEqual(payload["data"]["total"], 1)

            status, payload = server.request("POST", "/api/backup", {})
            self.assertEqual(status, 400)
            self.assertEqual(payload["error"]["code"], "backup_unsupported")

            status, payload = server.post_multipart(
                "/api/datasets/preview", "pg.csv",
                b"time,10,20\n2026-09-02 00:00:00,1,2\n")
            self.assertEqual(status, 200)
            upload_id = payload["data"]["upload_id"]
            status, payload = server.request("POST", "/api/datasets/import", {
                "upload_id": upload_id, "kind": "dbs_wide",
                "mapping": {"time_col": "time"}, "name": "PG 导入",
            })
            self.assertEqual(status, 201)
            _status, payload = server.get("/api/datasets")
            self.assertEqual(len(payload["data"]["items"]), 13)
        finally:
            server.stop()

    def test_second_user_isolated_on_postgres(self):
        reset_schema()
        server = Server(database_url=PG_URL)
        try:
            server.wait()
            import json
            status, payload, cookie = server._request(
                "POST", "/api/auth/register",
                json.dumps({"username": "pguser2", "password": "secret123"}).encode(),
                auth=False,
            )
            self.assertEqual(status, 201)
            token = ""
            for part in cookie.split(";"):
                name, _, value = part.strip().partition("=")
                if name == "ws_session":
                    token = value

            server.request("POST", "/api/plans", {"title": "主用户计划"})
            status, payload, _cookie = server._request(
                "GET", "/api/plans", auth=False,
                headers={"Cookie": "ws_session=" + token},
            )
            self.assertEqual(status, 200)
            self.assertEqual(payload["data"]["total"], 0)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()