import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import datasets  # noqa: E402
import db  # noqa: E402
import generate  # noqa: E402


class GenerateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-gen-")
        db.set_data_dir(self.tmp)
        db.init_db()
        datasets.seed_if_empty()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_components_registry(self):
        items = generate.load_components()
        self.assertEqual(len(items), 16)
        ids = {item["id"] for item in items}
        for expected in ("dbs-csv-reader", "ppi-csv-reader", "radar-data-qc",
                         "barb-thi-chart", "weather-risk-index"):
            self.assertIn(expected, ids)

    def test_presets_and_wizards(self):
        self.assertEqual(len(generate.PRESETS), 8)
        self.assertEqual(len(generate.WIZARDS), 5)
        self.assertEqual(len(generate.STEPS), 12)
        known = {item["id"] for item in generate.load_components()}
        for preset in generate.PRESETS:
            for component in preset["components"]:
                self.assertIn(component, known)

    def test_build_app_from_preset(self):
        app = generate.build_app(preset_id="port")
        self.assertEqual(app["scenario"], "port")
        self.assertTrue(app["charts"])
        self.assertEqual(len(app["workflow"]["nodes"]), len(app["components"]))
        self.assertEqual(len(app["workflow"]["edges"]), len(app["components"]) - 1)
        self.assertEqual(app["thresholds"]["wind"], 15)
        self.assertTrue(app["dataset_id"])

    def test_match_preset_by_prompt(self):
        app = generate.build_app(prompt="帮我做一个港口岸桥防风预警")
        self.assertEqual(app["preset_id"], "port")
        app = generate.build_app(prompt="做风电功率预测")
        self.assertEqual(app["preset_id"], "windpower")
        app = generate.build_app(prompt="随便看看")
        self.assertEqual(app["preset_id"], "lowalt")

    def test_build_app_from_wizard(self):
        app = generate.build_app(wizard_id="w-wind")
        self.assertEqual(app["name"], "风电场轮毂功率推演")
        self.assertEqual(app["preset_id"], "windpower")

    def test_describe_steps(self):
        app = generate.build_app(preset_id="lowalt")
        steps = generate.describe_steps(app)
        self.assertEqual(len(steps), 12)
        self.assertEqual([step["index"] for step in steps], list(range(1, 13)))
        self.assertTrue(all(step["status"] in ("done", "skipped") for step in steps))

    def test_validate_workflow_ok(self):
        dsl = {
            "nodes": [
                {"id": "n1", "component": "dbs-csv-reader"},
                {"id": "n2", "component": "radar-data-qc"},
                {"id": "n3", "component": "barb-thi-chart"},
            ],
            "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}],
        }
        self.assertEqual(generate.validate_workflow(dsl), ["n1", "n2", "n3"])

    def test_validate_workflow_cycle(self):
        dsl = {
            "nodes": [
                {"id": "n1", "component": "dbs-csv-reader"},
                {"id": "n2", "component": "radar-data-qc"},
            ],
            "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n1"}],
        }
        with self.assertRaises(ValueError):
            generate.validate_workflow(dsl)

    def test_validate_workflow_bad_refs(self):
        with self.assertRaises(ValueError):
            generate.validate_workflow({"nodes": [], "edges": []})
        with self.assertRaises(ValueError):
            generate.validate_workflow({
                "nodes": [{"id": "n1", "component": "dbs-csv-reader"}],
                "edges": [{"from": "n1", "to": "n9"}],
            })
        with self.assertRaises(ValueError):
            generate.validate_workflow({
                "nodes": [{"id": "n1", "component": "not-exist"}], "edges": [],
            })

    def test_run_workflow(self):
        dsl = {
            "nodes": [
                {"id": "n1", "component": "dbs-csv-reader"},
                {"id": "n2", "component": "radar-data-qc"},
                {"id": "n3", "component": "wind-shear-analyzer"},
            ],
            "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}],
        }
        result = generate.run_workflow(dsl)
        self.assertEqual(result["order"], ["n1", "n2", "n3"])
        self.assertEqual(result["outputs"]["n1"]["result"]["rows"], 144)
        self.assertGreater(result["outputs"]["n2"]["result"]["missing_rate"], 0)
        self.assertGreater(result["outputs"]["n3"]["result"]["max_shear"], 0)

    def test_save_app_and_workflow(self):
        app = generate.build_app(preset_id="lowalt")
        saved = generate.save_app(app, "测试应用")
        row = db.query_one("SELECT * FROM apps WHERE id = ?", (saved["id"],))
        self.assertEqual(row["name"], "测试应用")

        dsl = {"nodes": [{"id": "n1", "component": "dbs-csv-reader"}], "edges": []}
        workflow = generate.save_workflow("测试工作流", dsl)
        row = db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow["id"],))
        self.assertEqual(row["name"], "测试工作流")


if __name__ == "__main__":
    unittest.main()