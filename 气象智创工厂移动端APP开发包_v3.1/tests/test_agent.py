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
import home  # noqa: E402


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

    def test_model_key_is_bound_to_its_endpoint_and_separate_from_weather(self):
        original = db.get_settings()
        keystore.save({"api_key": "unit-test-ai", "qweather_key": "unit-test-weather"})
        db.set_settings({"llm_provider": "ollama", "llm_endpoint": "http://127.0.0.1:11434/v1"})
        self.assertEqual(agent.llm_config()["key"], "")
        self.assertEqual(keystore.mask_key(), "")
        db.set_settings({"llm_provider": "deepseek", "llm_endpoint": original["llm_endpoint"]})
        self.assertEqual(agent.llm_config()["key"], "unit-test-ai")
        keystore.clear()
        self.assertEqual(keystore.api_key(), "")
        self.assertEqual(keystore.qweather_key(), "unit-test-weather")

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
        self.assertNotIn("未联网", result["reply"])
        self.assertIn("模式当前值", result["reply"])
        self.assertTrue(result["sources"])

    def test_llm_reply_when_configured(self):
        self.set_net()
        db.set_settings({"llm_backend": "custom",
                         "llm_endpoint": "http://127.0.0.1:9/v1/chat",
                         "llm_model": "test-model"})
        keystore.save({"api_key": "sk-test-123456"})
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
        db.set_settings({"llm_backend": "custom", "llm_endpoint": "http://127.0.0.1:9/v1/chat"})
        keystore.save({"api_key": "sk-test"})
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

    def test_selected_frame_evidence_and_recall(self):
        self.set_net()
        dataset_id = datasets.current()["id"]
        selection = {"frame": 6, "height": 127}
        first = agent.chat("解释我所选的高度", page="/cockpit", dataset_id=dataset_id, selection=selection)
        self.assertIn("2026-09-02 01:00:00", first["reply"])
        self.assertIn("5.30 m/s", first["reply"])
        self.assertIn("340.12°", first["reply"])
        ref = first["sources"][0]
        self.assertEqual(ref["kind"], "frame")
        self.assertIn("frame=6", ref["url"])
        self.assertEqual(agent.history(1)[0]["sources"], [ref])
        with mock.patch.object(agent, "llm_ready", return_value=(True, "")), \
                mock.patch.object(agent, "call_llm", return_value={"content": "已复核"}) as model:
            agent.chat("刚才那一层是什么？", dataset_id=dataset_id, selection=selection)
            messages = model.call_args.args[0]
            self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
            self.assertIn("5.30 m/s", messages[2]["content"])
            self.assertIn("01:00:00", messages[-1]["content"])
            db.set_current_user("another-reader")
            try:
                self.assertEqual(agent.history(6), [])
                with self.assertRaises(ValueError):
                    agent.chat("打开此前的帧", dataset_id=dataset_id, selection=selection)
            finally:
                db.set_current_user("")

    def test_absent_layer_and_source_values(self):
        single = {"kind": "dbs", "times": ["t"], "heights": [120],
                  "metrics": {"wind": [[0]], "dir": [[999]]}}
        stats = home.latest_stats(single, 0, 120)
        self.assertEqual(stats["selected_wind"], 0)
        self.assertIsNone(stats["selected_direction"])
        self.assertNotIn("speed_gradient", stats)
        self.assertEqual(stats["height_127"], 120)
        self.assertIn("120 m", home.scenario_cards(stats)[0]["metric"])
        with self.assertRaises(ValueError):
            home.latest_stats(single, 0, 127)
        with self.assertRaises(ValueError):
            home.latest_stats(single, 1, 120)
        weather = {"place": {"name": "青岛"}, "provider": "open-meteo", "temperature": None,
                   "humidity": None, "wind_speed_10m": 0, "source": "https://open-meteo.com/",
                   "time": "01:00", "stale": True}
        report = agent.compose_offline("天气", {}, live=weather, used_external=True)
        self.assertIn("气温缺测", report)
        self.assertIn("0 m/s", report)
        self.assertIn("过期缓存", report)
        self.assertNotIn("未联网", report)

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
        self.assertIn("导入模式预报", result["tools"])
        self.assertNotIn("未来", result["reply"])

    def test_secret_mask(self):
        keystore.save({"api_key": "sk-1234567890abcd"})
        self.assertEqual(keystore.api_key(), "sk-1234567890abcd")
        self.assertEqual(keystore.mask_key(), "sk-1****abcd")


if __name__ == "__main__":
    unittest.main()
