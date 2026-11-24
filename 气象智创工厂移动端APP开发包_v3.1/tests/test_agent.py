import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import agent  # noqa: E402
import llm  # noqa: E402
import datasets  # noqa: E402
import db  # noqa: E402
import keystore  # noqa: E402


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-agent-")
        db.set_data_dir(self.tmp)
        db.init_db()
        datasets.seed_if_empty()
        keystore.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def set_net(self, weather="0", literature="0", datasource="0"):
        db.set_settings({"net_weather": weather, "net_literature": literature,
                         "net_datasource": datasource})

    def test_extract_place(self):
        self.assertEqual(agent.extract_place("青岛现在风速"), "青岛")
        self.assertEqual(agent.extract_place("请帮我查一下上海洋山港现在的海浪"), "上海洋山港")
        self.assertIsNone(agent.extract_place("分析当前数据"))

    def test_catalog_search(self):
        hits = agent.search_catalog("找风速公开数据源")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["name"], "Open-Meteo")

    def test_offline_reply_uses_dataset(self):
        self.set_net()
        result = agent.chat("分析当前数据")
        self.assertTrue(result["offline"])
        self.assertIn("未联网", result["reply"])
        self.assertIn("实测 · 强风切变过程 2026-09-02", result["reply"])
        self.assertEqual(result["sources"], [])

    def test_network_off_does_not_call_http(self):
        self.set_net()
        with mock.patch.object(agent, "_http_get_json",
                               side_effect=AssertionError("不应联网")):
            result = agent.chat("青岛现在风速")
        self.assertTrue(result["offline"])
        self.assertIn("未联网", result["reply"])

    def test_weather_tool_with_mock(self):
        self.set_net(weather="1")
        fake = {"place": {"name": "青岛", "latitude": 36.06, "longitude": 120.38,
                          "admin1": "山东", "country": "中国"},
                "time": "2026-11-05T15:00", "temperature": 18.5, "humidity": 60,
                "pressure": 1012.0, "wind_speed_10m": 7.2, "wind_direction_10m": 330,
                "gust": 11.0, "source": "https://open-meteo.com/", "provider": "open-meteo",
                "fetched_at": "2026-11-05T15:01:00", "stale": False, "cached": False}
        with mock.patch("netdata.live_weather", return_value=fake) as patched:
            result = agent.chat("青岛现在风速")
        self.assertTrue(patched.called)
        self.assertTrue(result["live"])
        self.assertTrue(any("实况天气" in tool for tool in result["tools"]))
        self.assertTrue(result["sources"])

    def test_llm_reply_when_configured(self):
        self.set_net()
        keystore.save({"api_key": "sk-test-123456"})
        db.set_settings({"llm_backend": "custom",
                         "llm_endpoint": "http://127.0.0.1:9/v1/chat",
                         "llm_model": "test-model"})
        fake = {"content": "这是大模型回答", "url": "http://127.0.0.1:9/v1/chat",
                "model": "test-model", "latency_ms": 12}
        with mock.patch.object(llm, "chat", return_value=fake) as patched:
            result = agent.chat("解释一下风切变")
        self.assertFalse(result["offline"])
        self.assertEqual(result["reply"], "这是大模型回答")
        self.assertTrue(patched.called)
        kwargs = patched.call_args.kwargs
        self.assertEqual(kwargs.get("key"), "sk-test-123456")
        self.assertTrue(kwargs.get("endpoint"))

    def test_llm_failure_falls_back_offline(self):
        self.set_net()
        keystore.save({"api_key": "sk-test"})
        db.set_settings({"llm_backend": "custom", "llm_endpoint": "http://127.0.0.1:9/v1/chat"})
        with mock.patch.object(llm, "chat", side_effect=llm.LlmError("认证失败（401）：Key 无效")):
            result = agent.chat("分析当前数据")
        self.assertTrue(result["offline"])
        self.assertIn("未联网", result["reply"])
        self.assertIn("401", result["llm_error"])

    def test_history_persisted(self):
        self.set_net()
        agent.chat("第一条")
        agent.chat("第二条")
        items = agent.history(10)
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0]["role"], "user")
        self.assertEqual(items[0]["content"], "第一条")
        self.assertEqual(items[-1]["role"], "assistant")

    def test_auto_import_city_weather(self):
        self.set_net(weather="1")
        fake = {
            "dataset": {"id": "ds_fake", "name": "青岛 · 10m 实况与预报", "rows": 48, "cols": 1},
            "place": {"name": "青岛"},
            "hours": 48,
            "source": "https://open-meteo.com/",
        }
        with mock.patch("netdata.import_city_weather", return_value=fake) as patched:
            result = agent.chat("帮我导入青岛现在的风温数据并分析")
        self.assertTrue(patched.called)
        self.assertIsNotNone(result["imported"])
        self.assertIn("青岛", result["reply"])
        self.assertIn("导入实况数据", result["tools"])

    def test_secret_mask(self):
        keystore.save({"api_key": "sk-1234567890abcd"})
        self.assertEqual(keystore.api_key(), "sk-1234567890abcd")
        self.assertEqual(keystore.mask_key(), "sk-1****abcd")


if __name__ == "__main__":
    unittest.main()