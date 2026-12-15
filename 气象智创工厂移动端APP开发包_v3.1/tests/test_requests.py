"""同一服务进程中的默认配置、账号和请求边界。"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT, "app"))

import api  # noqa: E402
import db  # noqa: E402


class RequestTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="ws-request-")
        self.addCleanup(folder.cleanup)
        self.addCleanup(db.set_current_user, "")
        db.set_data_dir(folder.name)
        db.set_current_user("")
        db.init_db()

    def test_portable_network_defaults_apply_before_first_save(self):
        flags = {key: "0" for key in ("net_weather", "net_search", "net_datasource", "net_literature")}
        with (patch.dict(db.DEFAULT_SETTINGS, flags),
              patch.object(api.auth, "session_user", return_value={"id": "visitor"}),
              patch.object(api.netdata, "import_city_weather") as city,
              patch.object(api.netdata, "import_from_url") as url,
              patch.object(api.netdata, "live_weather") as weather,
              patch.object(api.search, "search") as search):
            for path in ("/api/net/status", "/api/live/weather", "/api/search/providers", "/api/search"):
                with self.subTest(path=path):
                    status, result = api.handle("GET", path, {}, b"", {})
                    self.assertEqual(status, 200)
                    self.assertFalse(result["data"]["enabled"])
            for path in ("/api/datasets/import-city", "/api/datasets/import-url", "/api/search/import"):
                with self.subTest(path=path):
                    status, result = api.handle("POST", path, {}, b'{"url":"https://example.org"}', {})
                    self.assertEqual(status, 400)
                    self.assertEqual(result["error"]["code"], "net_off")
            for fetch in (city, url, weather, search):
                fetch.assert_not_called()

            status, _ = api.handle("PUT", "/api/settings", {}, b'{"net_weather":"1"}', {})
            self.assertEqual(status, 200)
            weather.return_value = {"sample": True}
            _, result = api.handle("GET", "/api/live/weather", {}, b"", {})
            self.assertTrue(result["data"]["enabled"])
            weather.assert_called_once()

    def test_request_user_is_cleared_even_if_session_read_fails(self):
        with patch.object(api.auth, "session_user", return_value={"id": "first"}):
            status, _ = api.handle("GET", "/api/health", {}, b"", {})
            self.assertEqual(status, 200)
        self.assertIsNone(api.current_user())
        self.assertEqual(db.current_user_id(), "local")

        db.set_current_user("previous")
        with (patch.object(api.auth, "session_user", side_effect=RuntimeError("session unavailable")),
              patch.object(api.traceback, "print_exc")):
            status, _ = api.handle("GET", "/api/auth/me", {}, b"", {})
        self.assertEqual(status, 500)
        self.assertIsNone(api.current_user())
        self.assertEqual(db.current_user_id(), "local")
        self.assertEqual(db.query_one("SELECT user_id FROM logs WHERE module='api'")["user_id"], "local")


if __name__ == "__main__":
    unittest.main()
