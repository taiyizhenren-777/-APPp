import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))

import db  # noqa: E402
import push  # noqa: E402
from server_util import Server  # noqa: E402


class PushTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-push-")
        db.set_data_dir(self.tmp)
        db.init_db()
        db.set_current_user("")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_public_key_generated(self):
        key = push.public_key()
        self.assertGreater(len(key), 40)
        self.assertEqual(key, push.public_key())

    def test_reject_bad_subscription(self):
        with self.assertRaises(push.PushError):
            push.subscribe({"endpoint": "http://example.com"})

    def test_send_requires_subscription(self):
        with self.assertRaises(push.PushError):
            push.send({"title": "x"})

    def test_send_with_mock(self):
        push.subscribe({"endpoint": "https://example.com/push", "keys": {"p256dh": "a", "auth": "b"}})
        with mock.patch.object(push, "webpush") as mocked:
            result = push.send({"title": "测试"})
        self.assertTrue(result["sent"])
        self.assertTrue(mocked.called)


class PushApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()
        cls.server.wait()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_public_key_endpoint(self):
        status, payload = self.server.get("/api/push/key")
        self.assertEqual(status, 200)
        self.assertGreater(len(payload["data"]["publicKey"]), 40)

    def test_test_push_without_subscription(self):
        status, payload = self.server.request("POST", "/api/push/test", {})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "push_failed")


if __name__ == "__main__":
    unittest.main()