import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()
        cls.health = cls.server.wait()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    # -- 基础 --------------------------------------------------------------
    def test_health(self):
        status, payload = self.server.get("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["data"]["name"], "气象工作台")

    def test_bootstrap(self):
        status, payload = self.server.get("/api/bootstrap")
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertEqual(data["counts"]["datasets"], 12)
        self.assertIsNotNone(data["current_dataset"])
        self.assertEqual(data["current_dataset"]["name"], "实测 · 强风切变过程 2026-09-02")

    def test_settings_roundtrip(self):
        status, payload = self.server.request("PUT", "/api/settings", {"net_weather": "0"})
        self.assertEqual(status, 200)
        status, payload = self.server.get("/api/settings")
        self.assertEqual(payload["data"]["settings"]["net_weather"], "0")
        self.server.request("PUT", "/api/settings", {"net_weather": "1"})

    def test_settings_rejects_bad_value(self):
        status, payload = self.server.request("PUT", "/api/settings", {"net_weather": "yes"})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "bad_value")

    def test_unknown_api_returns_404(self):
        status, payload = self.server.get("/api/nope")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["code"], "not_found")

    def test_static_index(self):
        status, body = self.server.raw_request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("气象工作台", body)
        self.assertIn("/js/app.js", body)

    def test_static_app_js(self):
        status, body = self.server.raw_request("GET", "/js/app.js")
        self.assertEqual(status, 200)
        self.assertIn("selftest", body)

    def test_path_traversal_blocked(self):
        status, body = self.server.raw_request("GET", "/../../app/db.py")
        self.assertEqual(status, 404)

    def test_host_header_spoof_blocked(self):
        status, body = self.server.raw_request("GET", "/api/health", host="evil.example.com")
        self.assertEqual(status, 403)

    def test_logs_endpoint(self):
        status, payload = self.server.get("/api/logs?limit=10")
        self.assertEqual(status, 200)
        self.assertIn("items", payload["data"])

    def test_storage_endpoint(self):
        status, payload = self.server.get("/api/storage")
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["counts"]["datasets"], 12)

    # -- 数据集 ------------------------------------------------------------
    def test_datasets_seeded(self):
        status, payload = self.server.get("/api/datasets")
        self.assertEqual(status, 200)
        items = payload["data"]["items"]
        self.assertEqual(len(items), 12)
        kinds = {item["kind"] for item in items}
        self.assertEqual(kinds, {"dbs", "scan"})

    def find_dataset(self, name):
        _status, payload = self.server.get("/api/datasets")
        for item in payload["data"]["items"]:
            if item["name"] == name:
                return item
        return None

    def test_dataset_detail_and_grid(self):
        item = self.find_dataset("实测 · 强风切变过程 2026-09-02")
        self.assertIsNotNone(item)
        status, payload = self.server.get("/api/datasets/%s" % item["id"])
        self.assertEqual(status, 200)
        self.assertIn("wind", payload["data"]["metrics"])
        status, payload = self.server.get("/api/datasets/%s/grid" % item["id"])
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertEqual(len(data["times"]), 144)
        self.assertEqual(len(data["heights"]), 294)
        self.assertEqual(len(data["values"]), 144)
        self.assertEqual(len(data["values"][0]), 294)

    def test_scan_grid(self):
        _status, payload = self.server.get("/api/datasets")
        scan = next(item for item in payload["data"]["items"] if item["kind"] == "scan")
        status, payload = self.server.get("/api/datasets/%s/grid" % scan["id"])
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["data"]["azimuths"]), 84)
        self.assertEqual(len(payload["data"]["gates"]), 229)

    def test_bundle_endpoint(self):
        item = self.find_dataset("实测 · 强风切变过程 2026-09-02")
        status, payload = self.server.get("/api/datasets/%s/bundle" % item["id"])
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertEqual(len(data["times"]), 144)
        self.assertEqual(len(data["heights"]), 294)
        self.assertEqual(len(data["metrics"]["wind"]), 144)
        self.assertIn("dir", data["metrics"])
        self.assertIn("zwind", data["metrics"])
        self.assertEqual(len(data["series"]["temperature"]), 144)

    def test_current_switch(self):
        item = self.find_dataset("实测 · 平稳边界层过程 2026-09-01")
        status, payload = self.server.request("POST", "/api/datasets/%s/current" % item["id"])
        self.assertEqual(status, 200)
        _status, payload = self.server.get("/api/bootstrap")
        self.assertEqual(payload["data"]["current_dataset"]["id"], item["id"])

    def test_rename_dataset(self):
        item = self.find_dataset("实测 · 平稳边界层过程 2026-09-01")
        status, payload = self.server.request("PATCH", "/api/datasets/%s" % item["id"],
                                              {"name": "API 改名测试"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["name"], "API 改名测试")
        status, payload = self.server.request("PATCH", "/api/datasets/%s" % item["id"],
                                              {"name": "实测 · 平稳边界层过程 2026-09-01"})
        self.assertEqual(status, 200)

    def test_import_preview_and_import(self):
        csv = ("time,127,130\n"
               "2026-09-02 00:00:00,1.5,2.5\n"
               "2026-09-02 00:10:00,999,3.5\n").encode("utf-8")
        status, payload = self.server.post_multipart("/api/datasets/preview", "user.csv", csv)
        self.assertEqual(status, 200)
        preview = payload["data"]
        self.assertEqual(preview["headers"], ["time", "127", "130"])
        self.assertEqual(preview["suggested"]["kind"], "dbs_wide")
        upload_id = preview["upload_id"]

        status, payload = self.server.request("POST", "/api/datasets/import", {
            "upload_id": upload_id,
            "kind": "dbs_wide",
            "mapping": {"time_col": "time"},
            "name": "API 导入测试",
        })
        self.assertEqual(status, 201)
        dataset = payload["data"]
        self.assertEqual(dataset["rows"], 2)
        self.assertEqual(dataset["cols"], 2)
        self.assertEqual(dataset["missing_rate"], 0.25)

        status, payload = self.server.get("/api/datasets/%s/grid" % dataset["id"])
        self.assertEqual(payload["data"]["values"][1], [999.0, 3.5])

        status, payload = self.server.request("DELETE", "/api/datasets/%s" % dataset["id"])
        self.assertEqual(status, 200)
        self.assertIsNone(self.find_dataset("API 导入测试"))

    def test_import_rejects_bad_kind(self):
        csv = b"time,127\n2026-09-02 00:00:00,1\n"
        _status, payload = self.server.post_multipart("/api/datasets/preview", "x.csv", csv)
        upload_id = payload["data"]["upload_id"]
        status, payload = self.server.request("POST", "/api/datasets/import", {
            "upload_id": upload_id, "kind": "nope", "mapping": {},
        })
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "bad_kind")

    def test_delete_and_restore_builtin(self):
        item = self.find_dataset("实测 · 平稳边界层过程 2026-09-01")
        status, payload = self.server.request("DELETE", "/api/datasets/%s" % item["id"])
        self.assertEqual(status, 200)
        status, payload = self.server.request("POST", "/api/datasets/restore-builtin", {})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["added"], 1)
        self.assertIsNotNone(self.find_dataset("实测 · 平稳边界层过程 2026-09-01"))


    def test_home_endpoint(self):
        status, payload = self.server.get("/api/home")
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertIn("plan", data)
        self.assertIn("scenarios", data)
        self.assertEqual(len(data["scenarios"]), 4)
        self.assertIsNotNone(data["dataset"])
        self.assertIsNotNone(data["latest"])
        self.assertIn("wind_127", data["latest"])

    def test_plan_flow(self):
        status, payload = self.server.request("POST", "/api/plans", {
            "title": "API 计划测试",
            "link_page": "/bizapp",
            "link_params": {"scenario": "port"},
        })
        self.assertEqual(status, 201)
        plan = payload["data"]
        self.assertEqual(plan["link_params"], {"scenario": "port"})

        status, payload = self.server.get("/api/plans")
        self.assertGreaterEqual(payload["data"]["total"], 1)

        status, payload = self.server.request("PATCH", "/api/plans/%s" % plan["id"],
                                              {"status": "done"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["status"], "done")

        status, payload = self.server.request("POST", "/api/plans/%s/rollover" % plan["id"], {})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["status"], "todo")

        status, payload = self.server.request("DELETE", "/api/plans/%s" % plan["id"])
        self.assertEqual(status, 200)

    def test_plan_validation(self):
        status, payload = self.server.request("POST", "/api/plans", {"title": ""})
        self.assertEqual(status, 400)


    def test_agent_chat_offline(self):
        self.server.request("PUT", "/api/settings", {
            "net_weather": "0", "net_literature": "0", "net_datasource": "0",
        })
        status, payload = self.server.request("POST", "/api/agent/chat", {
            "message": "分析当前数据",
        })
        self.assertEqual(status, 200)
        self.assertTrue(payload["data"]["offline"])
        self.assertIn("未联网", payload["data"]["reply"])
        self.server.request("PUT", "/api/settings", {
            "net_weather": "1", "net_literature": "1", "net_datasource": "1",
        })

    def test_llm_settings_and_mask(self):
        status, payload = self.server.request("PUT", "/api/settings/llm", {
            "backend": "custom",
            "endpoint": "http://127.0.0.1:9/v1/chat",
            "model": "test-model",
            "key": "sk-abcd1234efgh",
        })
        self.assertEqual(status, 200)
        self.assertTrue(payload["data"]["has_key"])
        self.assertEqual(payload["data"]["masked_key"], "sk-a****efgh")
        self.assertNotIn("sk-abcd1234efgh", json.dumps(payload))

        status, payload = self.server.get("/api/settings")
        self.assertTrue(payload["data"]["llm"]["has_key"])
        self.assertNotIn("sk-abcd1234efgh", json.dumps(payload))

        status, payload = self.server.request("PUT", "/api/settings/llm", {"key": ""})
        self.assertEqual(status, 200)
        self.assertFalse(payload["data"]["has_key"])

    def test_test_llm_without_key(self):
        self.server.request("PUT", "/api/settings/llm", {"key": ""})
        status, payload = self.server.request("POST", "/api/settings/test-llm", {})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "llm_test_failed")

    def test_chat_history(self):
        status, payload = self.server.get("/api/chat/history?limit=10")
        self.assertEqual(status, 200)
        self.assertIn("items", payload["data"])


    def test_generate_and_apps(self):
        status, payload = self.server.get("/api/components")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["data"]["items"]), 16)

        status, payload = self.server.request("POST", "/api/generate", {
            "preset_id": "port",
        })
        self.assertEqual(status, 200)
        app = payload["data"]["app"]
        self.assertEqual(len(payload["data"]["steps"]), 12)
        self.assertTrue(app["charts"])

        status, payload = self.server.request("POST", "/api/apps", {"app": app, "name": "API 应用"})
        self.assertEqual(status, 201)
        app_id = payload["data"]["id"]
        status, payload = self.server.get("/api/apps")
        self.assertTrue(any(item["id"] == app_id for item in payload["data"]["items"]))

        status, payload = self.server.request("DELETE", "/api/apps/%s" % app_id)
        self.assertEqual(status, 200)

    def test_workflow_run_api(self):
        dsl = {
            "nodes": [
                {"id": "n1", "component": "dbs-csv-reader"},
                {"id": "n2", "component": "wind-shear-analyzer"},
            ],
            "edges": [{"from": "n1", "to": "n2"}],
        }
        status, payload = self.server.request("POST", "/api/workflows", {
            "name": "API 工作流", "dsl": dsl,
        })
        self.assertEqual(status, 201)
        workflow_id = payload["data"]["id"]

        status, payload = self.server.request("POST", "/api/workflows/run", {"dsl": dsl})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["order"], ["n1", "n2"])
        self.assertIn("n1", payload["data"]["outputs"])

        status, payload = self.server.request("POST", "/api/workflows", {
            "name": "坏工作流", "dsl": {"nodes": [], "edges": []},
        })
        self.assertEqual(status, 400)

        status, payload = self.server.request("DELETE", "/api/workflows/%s" % workflow_id)
        self.assertEqual(status, 200)


    def test_backup_and_restore(self):
        status, payload = self.server.request("POST", "/api/backup", {})
        self.assertEqual(status, 201)
        name = payload["data"]["name"]
        self.assertGreater(payload["data"]["size"], 0)

        status, payload = self.server.get("/api/backups")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["name"] == name for item in payload["data"]["items"]))

        status, payload = self.server.request("POST", "/api/restore", {"name": name})
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["restored"], name)

        status, payload = self.server.get("/api/datasets")
        self.assertEqual(len(payload["data"]["items"]), 12)

    def test_logs_clear(self):
        status, payload = self.server.request("DELETE", "/api/logs")
        self.assertEqual(status, 200)
        status, payload = self.server.get("/api/logs?limit=5")
        self.assertEqual(payload["data"]["total"], 0)


    def test_logs_export_csv(self):
        self.server.request("POST", "/api/plans", {"title": "导出日志用"})
        self.server.get("/api/logs?limit=1")
        status, body = self.server.raw_request("GET", "/api/logs/export")
        self.assertEqual(status, 200)
        self.assertIn("时间,级别,模块", body)
        self.assertIn("plans", body)


    def test_import_city_respects_network_switch(self):
        self.server.request("PUT", "/api/settings", {"net_weather": "0"})
        status, payload = self.server.request("POST", "/api/datasets/import-city", {"city": "青岛"})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "net_off")
        self.server.request("PUT", "/api/settings", {"net_weather": "1"})


    def test_llm_provider_and_resolved_endpoint(self):
        for route, field in [("/api/settings/llm", "endpoint"), ("/api/settings", "llm_endpoint")]:
            status, payload = self.server.request("PUT", route, {field: "http://[invalid"})
            self.assertEqual(status, 400)
            self.assertEqual(payload["error"]["code"], "bad_endpoint")
            self.assertEqual(self.server.get("/api/bootstrap")[0], 200)
        status, payload = self.server.request("PUT", "/api/settings/llm", {
            "provider": "deepseek",
            "endpoint": "https://api.deepseek.com",
            "model": "deepseek-chat",
            "key": "Bearer sk-test-abcdefgh",
        })
        self.assertEqual(status, 200)
        data = payload["data"]
        self.assertEqual(data["provider"], "deepseek")
        self.assertEqual(data["resolved_endpoint"],
                         "https://api.deepseek.com/v1/chat/completions")
        self.assertTrue(data["has_key"])
        self.assertTrue(data["ready"])
        self.assertGreaterEqual(len(data["providers"]), 6)

        status, payload = self.server.request("PUT", "/api/settings/llm", {
            "provider": "ollama", "endpoint": "http://127.0.0.1:11434/v1",
        })
        self.assertEqual(status, 200)
        self.assertFalse(payload["data"]["has_key"])
        self.assertEqual(payload["data"]["masked_key"], "")
        status, payload = self.server.request("PUT", "/api/settings/llm", {
            "provider": "deepseek", "endpoint": "https://api.deepseek.com",
        })
        self.assertTrue(payload["data"]["has_key"])
        status, payload = self.server.request("PUT", "/api/settings", {"llm_endpoint": "https://example.invalid/v1"})
        self.assertEqual(status, 200)
        self.assertFalse(self.server.get("/api/settings")[1]["data"]["llm"]["has_key"])

        status, payload = self.server.request("PUT", "/api/settings/llm", {
            "provider": "deepseek", "endpoint": "", "model": "", "key": "",
        })
        self.assertEqual(status, 200)
        self.assertFalse(payload["data"]["has_key"])
        self.assertFalse(payload["data"]["ready"])

    def test_llm_test_reports_real_error(self):
        self.server.request("PUT", "/api/settings/llm", {
            "provider": "custom",
            "endpoint": "http://127.0.0.1:9/v1/chat/completions",
            "model": "test",
            "key": "sk-test-123456",
        })
        status, payload = self.server.request("POST", "/api/settings/test-llm", {})
        self.assertEqual(status, 400)
        message = payload["error"]["message"]
        self.assertTrue(any(k in message for k in ("连不上", "失败", "服务商", "接口地址")), message)

    def test_network_switches_roundtrip(self):
        status, payload = self.server.request("PUT", "/api/settings", {"net_weather": "0"})
        self.assertEqual(status, 200)
        status, payload = self.server.get("/api/settings")
        self.assertFalse(payload["data"]["llm"]["network"]["weather"])
        self.server.request("PUT", "/api/settings", {"net_weather": "1"})

    def test_backup_download(self):
        status, payload = self.server.request("POST", "/api/backup", {})
        self.assertEqual(status, 201)
        name = payload["data"]["name"]
        status, info, data = self.server.download("/api/backups/%s/download" % name)
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"PK"), "下载的不是 zip")
        self.assertIn("attachment", info.get("Content-Disposition", ""))


if __name__ == "__main__":
    unittest.main()
