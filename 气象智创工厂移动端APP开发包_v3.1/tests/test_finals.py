"""Finals regression cases. Exercise the actual parser and executable bindings."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
sys.path.insert(0, str(APP.parent / "tools"))

import check_wind_case as independent
import parsers
import studio

DBS = APP / "seed" / "dbs_2026-09-02.json"


class FinalsCompilerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = json.loads(DBS.read_text(encoding="utf8"))

    def compile(self, prompt, previous=None):
        with patch.object(studio.agent, "llm_ready", return_value=(False, "离线")):
            result = studio.compile_app(prompt, self.bundle, previous)
        spec = result["spec"]
        self.assertEqual(studio.read_source(result["source"])[0], spec)
        return spec

    def test_retune_validates_bindings_and_reemits_the_module(self):
        spec = self.compile("127–142 米风切变，阈值0.02 s⁻¹")
        result = studio.retune(self.bundle, spec, {"threshold": 0.03, "min_samples": 2})
        self.assertEqual(result["mode"], "tuned")
        self.assertEqual(studio.read_source(result["source"])[0], dict(spec, threshold=0.03, min_samples=2))
        self.assertEqual({c["field"] for c in result["changes"]}, {"threshold", "min_samples"})
        self.assertEqual(spec["threshold"], .02)
        for invalid in (None, {}, {"title": "x"}, {"threshold": float("inf")}, {"upper_m": None},
                        {"lower_m": 159}, {"min_samples": 0}, {"start_time": "24:00"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                studio.retune(self.bundle, spec, invalid)
        with self.assertRaisesRegex(ValueError, "风向"):
            studio.retune(dict(self.bundle, metrics={"wind": [[5]]}), spec, {"threshold": 0.025})

    def test_local_only_bypasses_the_model_and_preserves_single_level_formula(self):
        with patch.object(studio.agent, "llm_ready", side_effect=AssertionError("unexpected model lookup")):
            first = studio.compile_app("127米动压，空气密度1.225 kg/m³，阈值40 Pa", self.bundle, local_only=True)
        self.assertEqual(first["mode"], "local")
        revised = studio.retune(self.bundle, first["spec"], {"lower_m": 142, "threshold": 50})
        self.assertEqual(revised["spec"]["formula"], first["spec"]["formula"])
        self.assertIsNone(revised["spec"]["upper_m"])
        with self.assertRaisesRegex(ValueError, "层数"):
            studio.retune(self.bundle, first["spec"], {"upper_m": 142})

    def test_explicit_replacement_and_pasted_timestamps(self):
        initial = self.compile("127–142 米风切变，阈值 20×10⁻³ s⁻¹，时段 03:00:00–04:40:00")
        self.assertEqual((initial["threshold"], initial["start_time"], initial["end_time"]), (.02, "03:00", "04:40"))
        revised = self.compile("从 127–142 米改成 156–170 米，把时段从 03:00–04:40 改成 12:00–18:00", initial)
        self.assertEqual(revised, dict(initial, lower_m=156, upper_m=170, start_time="12:00", end_time="18:00"))
        speed = self.compile("分析127米风速，阈值8 m/s")
        changed = self.compile("把目标高度从127米改为142米，阈值从8 m/s改为7 m/s，标题改成午后", speed)
        self.assertEqual(changed, dict(speed, threshold=7, lower_m=142, title="午后"))
        self.assertEqual(self.compile("只看20点以后且至少持续2小时", speed),
                         dict(speed, start_time="20:00", min_samples=13))
        self.assertEqual(self.compile("阈值改为8.2，从下午 2 点开始", speed),
                         dict(speed, start_time="14:00", threshold=8.2))

    def test_unsupported_conditions_do_not_silently_become_all_day(self):
        for extra in ["只看夜间", "03:20:30–04:50:00", "最多连续3个点", "忽略缺测继续累计",
                      "排除北风的时次", "阈值以下也保留", "01:00–02:00 和 12:00–13:00",
                      "另外加上 156–170 米", "导出为Excel"]:
            with self.subTest(extra=extra), self.assertRaises(studio.CompileError):
                self.compile("分析127–142米风切变，阈值0.02，" + extra)

    def test_pressure_and_metric_changes(self):
        first = self.compile("分析 127 米的动压，空气密度取 1.225 kg/m³，阈值 40 Pa，只看08:00–18:00，连续2个点")
        changed = self.compile("高度改到142米，密度改为1.2 kg/m³", first)
        self.assertIn("1.2 *", changed["formula"])
        self.assertEqual((changed["lower_m"], changed["min_samples"], changed["start_time"]), (142, 2, "08:00"))
        self.assertEqual(self.compile("改看 127 米风速，阈值 8 m/s", first)["metric"], "wind_speed")
        wrong = studio.emit_source(dict(changed, start_time="", end_time="", min_samples=1))
        with patch.object(studio.agent, "llm_ready", return_value=(True, "")), \
             patch.object(studio.agent, "call_llm", side_effect=[
                 {"content": wrong, "model": "test"}, {"content": studio.emit_source(changed), "model": "test"}]):
            actual = studio.compile_app("高度改到142米，密度改为1.2 kg/m³", self.bundle, first)
        self.assertEqual(actual["mode"], "model")
        self.assertEqual(actual["spec"], changed)
        self.assertEqual(actual["checks"][0]["status"], "failed")


class ProfileImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def test_long_direction_and_calm(self):
        file = self.path / "paired.csv"
        for titles in ["时间,高度(m),风速(m/s),风向(°)", "timestamp,height_m,wind_speed,wind_direction"]:
            file.write_text(titles + "\n2026-09-02 00:00,142,0,\n2026-09-02 00:00,127,5,0\n"
                            "2026-09-02 00:10,127,7,345\n", encoding="utf8")
            suggested = parsers.preview_file(str(file))["suggested"]
            self.assertEqual(suggested["kind"], "dbs_long")
            data = parsers.parse_file(str(file), **suggested)
            self.assertEqual(data["metrics"]["wind"], [[5, 0], [7, 999]])
            self.assertEqual(data["metrics"]["dir"], [[0, 999], [345, 999]])
            self.assertEqual(data["step_sec"], 600)
            spec = studio.local_spec({"metric": "vector_shear", "lower_m": 127, "upper_m": 142, "threshold": .02}, None)
            studio.validate_spec(spec, data["heights"])

    def test_bad_units_duplicate_and_missing_profiles(self):
        base = ["time", "height", "wind", "dir"]
        point = ["2026-09-01 00:00", "127", "4", "290"]
        for head, rows in [(["time", "height", "wind(km/h)", "dir"], [point]),
                           (base, [point, point]), (base, [["bad", "127", "4", "90"]]),
                           (base, [[point[0], "inf", "4", "90"]])]:
            with self.assertRaises(parsers.ParseError):
                parsers.parse_dbs_long([head] + rows, {"direction_col": 3})

    def test_builtin_profile_round_trip_and_provenance(self):
        for file in DBS.parent.glob("dbs_*.json"):
            with self.subTest(file=file.name):
                raw = json.loads(file.read_text(encoding="utf8"))
                preview = parsers.preview_file(str(file))
                self.assertEqual(preview["suggested"]["kind"], "dbs_json")
                out = parsers.parse_file(str(file), **preview["suggested"])
                self.assertEqual(out["origin"], "import")
                self.assertEqual(preview["synthetic"], raw["meta"]["synthetic"])
                for key in ["times", "heights", "step_sec", "series", "obtainRates"]:
                    self.assertEqual(out[key], raw[key])
                self.assertEqual(out["metrics"]["wind"], raw["metrics"]["wind"])
                self.assertEqual(out["metrics"]["dir"], raw["metrics"]["dir"])

    def test_measurement_scan_round_trip_retains_real_angles_and_signed_values(self):
        for file in DBS.parent.glob("ppi_*.json"):
            with self.subTest(file=file.name):
                preview = parsers.preview_file(str(file))
                self.assertEqual(preview["suggested"]["kind"], "scan_json")
                data = parsers.parse_file(str(file), **preview["suggested"])
                raw = json.loads(file.read_text(encoding="utf8"))
                self.assertEqual(data["origin"], "import")
                for key in ("pitch", "azimuths", "gates", "metrics"):
                    self.assertEqual(data[key], raw[key])
                self.assertEqual((len(data["azimuths"]), len(data["gates"])), (84, 229))

    def test_scan_axes_and_shapes(self):
        source = {"kind": "scan", "azimuths": [0, 90], "gates": [300, 450],
                  "metrics": {"wind": [[0, -1], [999, 2]]}}
        path = self.path / "input.json"
        for changes in ({"pitch": 100}, {"azimuths": [0, 361]}, {"gates": [-1, 300]},
                        {"gates": [300, 300]}, {"metrics": {"wind": [[0], [1]]}}):
            path.write_text(json.dumps(dict(source, **changes)), encoding="utf8")
            with self.assertRaises(parsers.ParseError):
                parsers.preview_file(str(path))
        head = ["time", "azimuth", "distance(m)", "radial_wind"]
        row = ["09:00", "12", "300", "-4"]
        suggestion = parsers.suggest(head, [row])
        self.assertEqual(suggestion["mapping"]["value_col"], "radial_wind")
        parsed = parsers.parse_scan([head, row, ["09:00", "24", "300"]], suggestion["mapping"])
        self.assertEqual(parsed["metrics"]["wind"], [[-4], [999]])
        for bad in ("nan", "inf", "361", "-1"):
            with self.assertRaises(parsers.ParseError):
                parsers.parse_scan([head, ["09:00", bad, "300", "-4"]], suggestion["mapping"])

    def test_json_dimensions_and_times(self):
        base = {"kind": "dbs", "times": ["2026-09-02 00:00"], "heights": [127], "metrics": {"wind": [[0]]}}
        file = self.path / "profile.json"
        for changes in [{"times": []}, {"heights": [127, 142]}, {"times": ["invalid"]},
                        {"metrics": {"wind": [[True]]}}, {"metrics": {"wind": [[5]], "dir": []}}]:
            file.write_text(json.dumps(dict(base, **changes)), encoding="utf8")
            with self.assertRaises(parsers.ParseError):
                parsers.preview_file(str(file))

class WorkflowDataTest(unittest.TestCase):
    def setUp(self):
        import generate
        self.engine = generate
        self.data = {"kind": "dbs", "heights": [127, 142, 156], "times": ["09:00", "09:10"],
                     "metrics": {"wind": [[0, 5, 10], [999, 7, 12]], "dir": [[0, 180, 200], [999, 90, 300]]}}
        self.graph = {"nodes": [
            {"id": "a", "component": "dbs-csv-reader"},
            {"id": "b", "component": "radar-data-qc", "params": {"max_height_m": 142}},
            {"id": "c", "component": "weather-risk-index", "params": {"threshold": 8}},
            {"id": "d", "component": "weather-risk-index", "params": {"threshold": 8}},
        ], "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"}, {"from": "a", "to": "d"}]}

    def run_graph(self):
        with patch.object(self.engine.datasets, "current", return_value={"id": "demo", "name": "test"}), \
                patch.object(self.engine.datasets, "load_payload", return_value=self.data):
            return self.engine.run_workflow(self.graph)["outputs"]

    def test_independent_branches(self):
        original = json.dumps(self.data)
        output = self.run_graph()
        self.assertEqual(output["b"]["result"]["missing_rate"], .25)
        self.assertEqual(output["c"]["height_range_m"], [127, 142])
        self.assertEqual(output["c"]["upstream"], ["b"])
        self.assertEqual(output["c"]["result"]["hits"], 0)
        self.assertEqual(output["d"]["result"]["hits"], 2)
        self.assertEqual(json.dumps(self.data), original)
        self.graph["nodes"][1]["params"]["max_height_m"] = 156
        self.assertEqual(self.run_graph()["c"]["result"]["hits"], 2)

    def test_incompatible_joins_and_empty_layer_crops(self):
        self.graph["edges"].append({"from": "d", "to": "c"})
        with self.assertRaisesRegex(ValueError, "不同的高度"):
            self.run_graph()
        self.graph["nodes"][1]["params"]["max_height_m"] = 20
        with self.assertRaisesRegex(ValueError, "没有观测层"):
            self.run_graph()

    def test_all_layer_vector_shear_map_and_qc_bounds(self):
        profile = json.loads(DBS.read_text(encoding="utf8"))
        component = "spatial-fusion-gis-chart"
        result = self.engine.component_result(component, profile)
        self.assertEqual(result["points"], 14890)
        self.assertEqual(result["peak"]["time"], "2026-09-02 08:50:00")
        self.assertEqual(result["peak"]["pair_m"], [2132, 2146])
        # At 08:50 the two readings are 8.9 m/s at 18.25° and 8.6 m/s at 10.50°.
        self.assertAlmostEqual(result["peak"]["value"], 0.08713841991091957, places=12)
        audit = independent.adjacent(profile, "00:00", "23:59")
        self.assertEqual(audit["有效观测对数"], result["points"])
        self.assertEqual(audit["时窗峰值"]["高度_m"], result["peak"]["pair_m"])
        self.assertAlmostEqual(audit["时窗峰值"]["切变_s-1"], result["peak"]["value"], places=12)
        pair = independent.check(profile, *result["peak"]["pair_m"], .02, "00:00", "23:59", 1)
        self.assertEqual((pair["有效对数"], pair["达到阈值点数"], pair["连续事件数"]), (18, 5, 4))
        self.graph["nodes"][2]["component"] = component
        filtered = self.run_graph()["c"]["result"]
        self.assertEqual(filtered["points"], 1)
        self.assertAlmostEqual(filtered["peak"]["value"], 5 / 15)
        self.graph["nodes"][1]["params"]["max_height_m"] = 127
        self.assertEqual(self.run_graph()["c"]["result"]["status"], "skipped")

    def test_real_component_values(self):
        self.graph["nodes"][1]["params"]["min_height_m"] = 142
        node = self.graph["nodes"][2]
        node["component"] = "wind-power-port-dispatch"
        self.assertAlmostEqual(self.run_graph()["c"]["result"]["mean_power_density_w_m2"], 143.325)
        node["component"] = "turbulence-gust-analyzer"
        self.assertEqual(self.run_graph()["c"]["result"]["population_std_ms"], 1)
        node["component"] = "wind-field-3d-inversion"
        r = self.run_graph()["c"]["result"]
        self.assertEqual((r["height_m"], r["u_ms"], r["v_ms"], r["w_ms"]), (142, -7, 0, None))
