import os
import sys
import unittest
import uuid
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402


PG_URL = os.environ.get("WS_PG_URL", "").strip()


@unittest.skipUnless(PG_URL, "设置 WS_PG_URL 可运行 PostgreSQL 测试")
class PostgresTest(unittest.TestCase):
    def isolated_server(self):
        import psycopg
        from psycopg import sql

        schema = "weather_test_" + uuid.uuid4().hex
        conn = psycopg.connect(PG_URL, autocommit=True, connect_timeout=8)
        self.addCleanup(conn.close)
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        self.addCleanup(conn.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

        parts = urlsplit(PG_URL)
        query = dict(parse_qsl(parts.query))
        query["options"] = (query.get("options", "") + " -c search_path=" + schema).strip()
        return Server(database_url=urlunsplit(parts._replace(query=urlencode(query, quote_via=quote))))

    def test_full_api_on_postgres(self):
        server = self.isolated_server()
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
        server = self.isolated_server()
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
