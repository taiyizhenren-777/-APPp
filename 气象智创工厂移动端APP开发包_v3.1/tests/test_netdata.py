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
import datasets  # noqa: E402
import db  # noqa: E402
import netdata  # noqa: E402


class NetDataTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-net-")
        db.set_data_dir(self.tmp)
        db.init_db()
        db.set_current_user("")
        netdata._live_cache.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_safe_url_rules(self):
        self.assertFalse(netdata.is_safe_url("http://127.0.0.1/a.csv"))
        self.assertFalse(netdata.is_safe_url("http://localhost/a.csv"))
        self.assertFalse(netdata.is_safe_url("file:///etc/passwd"))
        self.assertFalse(netdata.is_safe_url(""))
        fake = [(2, 1, 6, "", ("93.184.216.34", 80))]
        with mock.patch.object(netdata.socket, "getaddrinfo", return_value=fake):
            self.assertTrue(netdata.is_safe_url("http://example.com/data.csv"))
        private = [(2, 1, 6, "", ("192.168.1.10", 80))]
        with mock.patch.object(netdata.socket, "getaddrinfo", return_value=private):
            self.assertFalse(netdata.is_safe_url("http://example.com/data.csv"))

    def test_import_from_url(self):
        csv = b"time,10,20\n2026-09-02 00:00:00,1.0,2.0\n2026-09-02 00:10:00,3.0,4.0\n"
        with mock.patch.object(netdata, "fetch_url",
                               return_value=(csv, "text/csv", "https://example.com/a.csv")):
            result = netdata.import_from_url("https://example.com/a.csv")
        self.assertEqual(result["kind"], "dbs_wide")
        dataset = result["dataset"]
        self.assertEqual(dataset["rows"], 2)
        self.assertEqual(dataset["cols"], 2)
        self.assertEqual(len(datasets.list_all()), 1)

    def test_import_city_weather(self):
        def fake_get(url, timeout=12, headers=None):
            if "geocoding" in url:
                return {"results": [{"name": "青岛", "latitude": 36.06, "longitude": 120.38,
                                     "admin1": "山东", "country": "中国"}]}
            hours = ["2026-11-05T%02d:00" % h for h in range(48)]
            return {"hourly": {"time": hours,
                "temperature_2m": [15.0 + i * 0.1 for i in range(48)],
                "relative_humidity_2m": [60 + i for i in range(48)],
                "wind_speed_10m": [3.0 + i * 0.1 for i in range(48)],
                "wind_direction_10m": [300 + i for i in range(48)],
                "wind_gusts_10m": [6.0 + i * 0.1 for i in range(48)]}}
        with mock.patch.object(netdata, "get_json", side_effect=fake_get):
            result = netdata.import_city_weather("青岛")
        dataset = result["dataset"]
        self.assertEqual(dataset["rows"], 48)
        self.assertEqual(dataset["height_min"], 10)
        self.assertEqual(dataset["height_max"], 10)
        self.assertEqual(datasets.current()["id"], dataset["id"])
        payload = datasets.load_payload(dataset["id"])
        self.assertEqual(payload["meta"]["source_type"], "模式预报")
        self.assertEqual(result["time_start"], payload["times"][0])
        self.assertEqual(result["time_end"], payload["times"][-1])
        self.assertEqual(payload["heights"], [10.0])
        self.assertEqual(len(payload["metrics"]["wind"]), 48)

    def test_live_weather_cache(self):
        calls = {"n": 0}
        def fake(city):
            calls["n"] += 1
            return {"place": {"name": "青岛", "latitude": 36.0, "longitude": 120.3,
                              "admin1": "", "country": ""}, "time": "2026-11-05T17:00",
                    "temperature": 15, "humidity": 60, "pressure": 1010,
                    "wind_speed_10m": 5, "wind_direction_10m": 300, "gust": 8,
                    "source": "https://open-meteo.com/", "provider": "open-meteo"}
        with mock.patch.dict(netdata.FETCHERS, {"open-meteo": fake}, clear=False):
            first = netdata.live_weather("青岛")
            second = netdata.live_weather("青岛")
        self.assertEqual(first["city"], "青岛")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(first["time"], second["time"])


if __name__ == "__main__":
    unittest.main()
