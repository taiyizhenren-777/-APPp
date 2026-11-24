import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))

import totp  # noqa: E402
from server_util import Server  # noqa: E402


class V28Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()
        cls.server.wait()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_totp_roundtrip(self):
        secret = totp.generate_secret()
        code = totp.totp(secret)
        self.assertTrue(totp.verify(secret, code))
        self.assertFalse(totp.verify(secret, "000000"))

    def test_2fa_login_flow(self):
        status, payload = self.server.request("POST", "/api/auth/2fa/setup", {})
        self.assertEqual(status, 200)
        secret = payload["data"]["secret"]
        code = totp.totp(secret)
        status, payload = self.server.request("POST", "/api/auth/2fa/enable", {"code": code})
        self.assertEqual(status, 200)

        self.server.request("POST", "/api/auth/logout", {})
        status, payload = self.server.request(
            "POST", "/api/auth/login",
            {"username": "tester", "password": "secret123"})
        self.assertTrue(payload["data"]["twofa_required"])
        challenge = payload["data"]["challenge"]

        status, payload, cookie = self.server._request(
            "POST", "/api/auth/login/2fa",
            json.dumps({"challenge": challenge, "code": totp.totp(secret)}).encode(),
            auth=False)
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["user"]["username"], "tester")

        token = ""
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "ws_session":
                token = value
        self.assertTrue(token)
        self.server.token = token

        # 关闭 2FA，避免影响后续测试
        self.server.request("POST", "/api/auth/2fa/disable",
                            {"code": totp.totp(secret)})

    def test_notify_rejects_non_wecom_host(self):
        status, payload = self.server.request(
            "POST", "/api/notify/test", {"webhook": "https://example.com/hook"})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "notify_failed")

    def test_pdf_rejects_non_pdf(self):
        status, payload = self.server.post_multipart(
            "/api/docs/extract", "a.txt", b"hello")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "bad_file")


if __name__ == "__main__":
    unittest.main()