import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402


class PersistenceTest(unittest.TestCase):
    def setUp(self):
        self.servers = []

    def tearDown(self):
        for server in self.servers:
            try:
                server.stop()
            except Exception:
                pass

    def start(self, data_dir=None):
        server = Server(data_dir)
        self.servers.append(server)
        server.wait()
        return server

    def test_restart_keeps_plan_and_dataset(self):
        first = self.start()
        status, _payload = first.request("POST", "/api/plans", {"title": "重启也要在"})
        self.assertEqual(status, 201)
        csv = b"time,10,20\n2026-09-02 00:00:00,1.5,2.5\n"
        _status, preview = first.post_multipart("/api/datasets/preview", "keep.csv", csv)
        status, _payload = first.request("POST", "/api/datasets/import", {
            "upload_id": preview["data"]["upload_id"],
            "kind": "dbs_wide",
            "mapping": {"time_col": "time"},
            "name": "重启保留数据集",
        })
        self.assertEqual(status, 201)

        first.proc.kill()
        first.proc.wait(timeout=10)

        second = self.start(first.data_dir)
        _status, payload = second.get("/api/plans")
        titles = [item["title"] for item in payload["data"]["items"]]
        self.assertIn("重启也要在", titles)
        _status, payload = second.get("/api/datasets")
        names = [item["name"] for item in payload["data"]["items"]]
        self.assertIn("重启保留数据集", names)

    def test_bind_only_loopback(self):
        server = self.start()
        output = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=30).stdout
        lines = [line for line in output.splitlines() if "LISTENING" in line and ":%d" % server.port in line]
        self.assertTrue(lines, "没有找到监听记录")
        joined = "\n".join(lines)
        self.assertIn("127.0.0.1:%d" % server.port, joined)
        self.assertNotIn("0.0.0.0:%d" % server.port, joined)

    def test_origin_header_rejected(self):
        server = self.start()
        status, body = server.raw_request("POST", "/api/plans",
                                          host="127.0.0.1:%d" % server.port,
                                          origin="http://evil.example.com")
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()