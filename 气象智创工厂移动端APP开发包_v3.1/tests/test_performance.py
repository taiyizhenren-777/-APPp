import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402


class PerformanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()
        cls.server.wait()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_import_10k_rows_under_10s(self):
        lines = ["time,100,150,200"]
        for index in range(10000):
            minute = index % 60
            hour = (index // 60) % 24
            lines.append("2026-09-02 %02d:%02d:00,%.1f,%.1f,%.1f" % (
                hour, minute, 5 + (index % 50) * 0.1, 6 + (index % 40) * 0.1, 7 + (index % 30) * 0.1))
        content = ("\n".join(lines) + "\n").encode("utf-8")
        started = time.time()
        status, payload = self.server.post_multipart("/api/datasets/preview", "big.csv", content)
        self.assertEqual(status, 200)
        upload_id = payload["data"]["upload_id"]
        status, payload = self.server.request("POST", "/api/datasets/import", {
            "upload_id": upload_id,
            "kind": "dbs_wide",
            "mapping": {"time_col": "time"},
            "name": "性能测试 1 万行",
        })
        elapsed = time.time() - started
        self.assertEqual(status, 201)
        self.assertGreaterEqual(payload["data"]["rows"], 10000)
        self.assertLess(elapsed, 10.0, "导入耗时 %.2fs 超过 10s" % elapsed)
        self.server.request("DELETE", "/api/datasets/%s" % payload["data"]["id"])

    def test_bundle_latency(self):
        _status, payload = self.server.get("/api/datasets")
        item = next(entry for entry in payload["data"]["items"]
                    if entry["name"] == "实测 · 强风切变过程 2026-09-02")
        started = time.time()
        status, payload = self.server.get("/api/datasets/%s/bundle" % item["id"])
        elapsed = time.time() - started
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["data"]["times"]), 144)
        self.assertLess(elapsed, 2.0, "数据包耗时 %.2fs" % elapsed)


if __name__ == "__main__":
    unittest.main()