"""工坊保存的指标以可移植的参数快照进入工作流，沿用同一份实测数据。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

import db
import generate
import studio
import studio_metric


def wind(**fields):
    return {**dict(title="复盘", metric="vector_shear", lower_m=127, upper_m=142,
                   start_time="", end_time="", min_samples=1, threshold=0.02), **fields}


def metric(text, **fields):
    return wind(metric="formula", formula=text, expression=studio.parse_formula(text),
                formula_unit="m/s", formula_label="自定风速", **fields)


def node(spec):
    return {"id": "index", "component": "studio-metric", "params": {"version": 2, "spec": spec}}


class StudioNodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.day = json.loads((APP / "seed/dbs_2026-09-02.json").read_text(encoding="utf-8"))

    def run_node(self, spec, bundle=None):
        return generate.component_result("studio-metric", self.day if bundle is None else bundle, node(spec)["params"])

    def test_zero_and_missing_have_different_outputs(self):
        base = self.run_node(wind())
        self.assertEqual((base["valid"], base["hits"], base["events"]), (144, 26, 15))
        self.assertEqual(base["spans"][7], [23, 28])
        high = self.run_node(wind(threshold=.03))
        self.assertEqual((high["valid"], high["hits"], high["events"]), (144, 0, 0))
        missing = self.run_node(wind(lower_m=2956, upper_m=2970, start_time="03:50", end_time="04:40"))
        self.assertEqual((missing["eligible"], missing["valid"]), (6, 0))
        self.assertIsNone(missing["hits"])
        self.assertIsNone(missing["events"])
        self.assertIsNone(missing["peak"])

    def test_minimum_breaks_at_gaps_and_missing_readings(self):
        data = dict(kind="dbs", heights=[127, 142], step_sec=600,
                    times=["00:00", "00:10", "00:30", "00:40", "00:50", "01:00"],
                    metrics={"wind": [[0, 3], [2, 1], [0, 3], [999, 3], [0, 3], [3, 0]],
                             "dir": [[999, 1], [180, 0], [0, 0], [0, 0], [0, 0], [90, None]]})
        result = self.run_node(wind(threshold=.2, min_samples=2), data)
        self.assertEqual((result["hits"], result["spans"]), (5, [[0, 1], [4, 5]]))
        data["metrics"]["dir"][4] = [0, 999]
        self.assertEqual(self.run_node(wind(threshold=.2, min_samples=2), data)["spans"], [[0, 1]])

    def test_formula_uses_only_required_winds_and_handles_undefined_values(self):
        data = dict(kind="dbs", heights=[127, 142], times=["00:00", "00:10", "00:20"], step_sec=600,
                    metrics={"wind": [[None, 2], [0, 3], [2, 999]]})
        for expression, valid, peak in [
            ("Math.max(high)", 2, 3),
            ("Math.abs(-high) + dz / 15", 2, 4),
            ("Math.hypot(low, high)", 1, 3),
            ("Math.min(1 / low, 2)", 2, 2),
            ("Math.sqrt(low - 1)", 1, 1),
            ("0 / low", 1, 0),
        ]:
            with self.subTest(formula=expression):
                result = self.run_node(metric(expression), data)
                self.assertEqual((result["valid"], result["peak"]), (valid, peak))
        data.pop("metrics")
        self.assertEqual(self.run_node(wind(), data)["status"], "skipped")

    def test_saved_metric_is_a_snapshot_and_obeys_upstream_heights(self):
        spec = metric("(low + high) / 2", threshold=9)
        dsl = {"nodes": [{"id": "qc", "component": "radar-data-qc", "params": {"max_height_m": 142}},
                         node(spec)], "edges": [{"from": "qc", "to": "index"}]}
        with patch.object(generate.datasets, "current", return_value={"id": "d", "name": "复盘"}), \
                patch.object(generate.datasets, "load_payload", return_value=self.day):
            out = generate.run_workflow(json.loads(json.dumps(dsl)))["outputs"]["index"]
            self.assertEqual((out["layers"], out["result"]["hits"], out["result"]["events"]), (2, 2, 1))
            dsl["nodes"][0]["params"]["max_height_m"] = 127
            skipped = generate.run_workflow(dsl)["outputs"]["index"]["result"]
            self.assertEqual(skipped["status"], "skipped")
            self.assertIn("142 m", skipped["message"])
            self.assertNotIn("hits", skipped)

    def test_imported_parameters_are_checked_before_saving_or_running(self):
        good = node(metric("Math.sqrt(low * high)"))
        for params in ({}, {"spec": wind(), "version": 0}, dict(good["params"], source="raw"),
                       dict(good["params"], spec=dict(good["params"]["spec"], expression=["neg", "low"]))):
            with self.subTest(params=params), self.assertRaises(ValueError):
                generate.validate_workflow({"nodes": [dict(good, params=params)]})

    def test_only_the_saved_revision_of_this_account_is_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(db.set_current_user, "")
            db.set_data_dir(tmp)
            db.init_db()
            db.set_current_user("u1")
            revisions = [{"spec": wind()}, {"spec": wind(threshold=.03), "prompt": "do not forward"}]
            saved = generate.save_app({"kind": "studio", "studio_versions": revisions,
                                       "studio_current": 1, "dataset_id": "profile"})
            generate.save_app({"kind": "studio", "studio_versions": [{}], "studio_current": 0})
            generate.save_app({"kind": "legacy"})
            self.assertEqual(generate.saved_metrics(), [{
                "id": saved["id"], "dataset_id": "profile",
                "params": {"version": 2, "spec": wind(threshold=.03)},
            }])
            db.set_current_user("u2")
            self.assertEqual(generate.saved_metrics(), [])


if __name__ == "__main__":
    unittest.main()
