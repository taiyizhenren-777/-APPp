import http.client
import json
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402


def parse_token(cookie: str) -> str:
    for part in cookie.split(";"):
        name, _, value = part.strip().partition("=")
        if name == "ws_session":
            return value
    return ""


class AuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()
        cls.server.wait()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def call(self, method, path, body=None, token=None):
        headers = {}
        if token:
            headers["Cookie"] = "ws_session=" + token
        data = None if body is None else json.dumps(body).encode("utf-8")
        return self.server._request(method, path, data, auth=False, headers=headers)

    def register(self, username, password="secret123"):
        status, payload, cookie = self.call("POST", "/api/auth/register",
                                            {"username": username, "password": password})
        return status, payload, parse_token(cookie)

    def test_unauthenticated_requests_rejected(self):
        status, _payload, _cookie = self.call("GET", "/api/plans")
        self.assertEqual(status, 401)
        status, _payload, _cookie = self.call("GET", "/api/auth/me")
        self.assertEqual(status, 401)
        status, _payload, _cookie = self.call("GET", "/api/datasets")
        self.assertEqual(status, 401)

    def test_register_login_logout(self):
        status, payload, token = self.register("alice")
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["data"]["user"]["username"], "alice")
        self.assertEqual(payload["data"]["user"]["role"], "user")
        self.assertTrue(token)

        status, payload, _cookie = self.call("GET", "/api/auth/me", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["user"]["username"], "alice")

        status, _payload, _cookie = self.call("POST", "/api/auth/logout", token=token)
        self.assertEqual(status, 200)
        status, _payload, _cookie = self.call("GET", "/api/auth/me", token=token)
        self.assertEqual(status, 401)

        status, payload, token = self.call("POST", "/api/auth/login",
                                           {"username": "alice", "password": "secret123"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["user"]["username"], "alice")
        self.assertTrue(token)

    def test_bad_password_and_duplicate(self):
        status, _payload, _cookie = self.call("POST", "/api/auth/login",
                                              {"username": "tester", "password": "wrong"})
        self.assertEqual(status, 401)
        status, payload, _cookie = self.register("tester")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "username_taken")

    def test_parallel_registration_reports_duplicate(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = sorted(pool.map(self.register, ["same.name", "same.name"]), key=lambda r: r[0])
        self.assertEqual([r[0] for r in replies], [201, 400])
        self.assertEqual(replies[1][1]["error"]["code"], "username_taken")

    def test_keep_alive_does_not_repeat_login_cookie_on_static_files(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=30)
        self.addCleanup(conn.close)
        body = json.dumps({"username": "tester", "password": "secret123"})
        conn.request("POST", "/api/auth/login", body, {"Content-Type": "application/json"})
        login = conn.getresponse()
        login.read()
        self.assertEqual(login.status, 200)
        self.assertTrue(login.getheader("Set-Cookie"))
        self.assertFalse(login.will_close)
        conn.request("GET", "/")
        page = conn.getresponse()
        page.read()
        self.assertEqual(page.status, 200)
        self.assertIsNone(page.getheader("Set-Cookie"))

    def test_short_password_rejected(self):
        status, payload, _cookie = self.register("bob", "123")
        self.assertEqual(status, 400)
        self.assertIn("密码", payload["error"]["message"])

    def test_data_isolation(self):
        manager = self.server.token
        status, payload, alice = self.register("carol")
        self.assertEqual(status, 201)

        self.call("POST", "/api/plans", {"title": "管理员计划"}, token=manager)
        self.call("POST", "/api/plans", {"title": "Carol 计划"}, token=alice)

        _s, manager_plans, _c = self.call("GET", "/api/plans", token=manager)
        _s, alice_plans, _c = self.call("GET", "/api/plans", token=alice)
        manager_titles = [item["title"] for item in manager_plans["data"]["items"]]
        alice_titles = [item["title"] for item in alice_plans["data"]["items"]]
        self.assertIn("管理员计划", manager_titles)
        self.assertNotIn("Carol 计划", manager_titles)
        self.assertIn("Carol 计划", alice_titles)
        self.assertNotIn("管理员计划", alice_titles)

        _s, manager_ds, _c = self.call("GET", "/api/datasets", token=manager)
        _s, alice_ds, _c = self.call("GET", "/api/datasets", token=alice)
        self.assertEqual(len(manager_ds["data"]["items"]), 12)
        self.assertEqual(len(alice_ds["data"]["items"]), 12)
        target = alice_ds["data"]["items"][0]["id"]
        self.call("DELETE", "/api/datasets/%s" % target, token=alice)
        _s, manager_ds, _c = self.call("GET", "/api/datasets", token=manager)
        self.assertEqual(len(manager_ds["data"]["items"]), 12)

    def test_only_owner_can_backup(self):
        status, payload, bob = self.register("dave")
        self.assertEqual(status, 201)
        status, payload, _cookie = self.call("POST", "/api/backup", {}, token=bob)
        self.assertEqual(status, 403)
        status, payload, _cookie = self.call("POST", "/api/backup", {}, token=self.server.token)
        self.assertEqual(status, 201)


if __name__ == "__main__":
    unittest.main()