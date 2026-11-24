import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import db  # noqa: E402
import plans  # noqa: E402


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-plan-")
        db.set_data_dir(self.tmp)
        db.init_db()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_create_and_list(self):
        plans.create({"title": "看港口告警"})
        plans.create({"title": "写值班简报", "note": "十点前"})
        data = plans.list_for()
        self.assertEqual(data["total"], 2)
        self.assertEqual(data["done"], 0)
        self.assertEqual(data["items"][0]["title"], "看港口告警")
        self.assertEqual(data["items"][1]["note"], "十点前")

    def test_complete_and_progress(self):
        first = plans.create({"title": "A"})
        plans.create({"title": "B"})
        plans.update(first["id"], {"status": "done"})
        data = plans.list_for()
        self.assertEqual(data["done"], 1)
        self.assertEqual(data["progress"], 0.5)
        done = [item for item in data["items"] if item["status"] == "done"][0]
        self.assertTrue(done["completed_at"])

    def test_toggle_back_to_todo(self):
        item = plans.create({"title": "A"})
        plans.update(item["id"], {"status": "done"})
        again = plans.update(item["id"], {"status": "todo"})
        self.assertEqual(again["status"], "todo")
        self.assertEqual(again["completed_at"], "")

    def test_overdue_and_rollover(self):
        item = plans.create({"title": "昨天没做完", "plan_date": "2026-09-01"})
        data = plans.list_for("2026-09-02")
        self.assertEqual(len(data["overdue"]), 1)
        rolled = plans.rollover(item["id"])
        self.assertEqual(rolled["plan_date"], db.today())
        self.assertEqual(plans.list_for(db.today())["total"], 1)
        self.assertEqual(plans.list_for("2026-09-02")["overdue"], [])

    def test_link_roundtrip(self):
        item = plans.create({
            "title": "去港口",
            "link_page": "/bizapp",
            "link_params": {"scenario": "port"},
        })
        loaded = plans.list_for()["items"][0]
        self.assertEqual(loaded["link_page"], "/bizapp")
        self.assertEqual(loaded["link_params"], {"scenario": "port"})

    def test_validation(self):
        with self.assertRaises(ValueError):
            plans.create({"title": ""})
        with self.assertRaises(ValueError):
            plans.create({"title": "x" * 51})
        with self.assertRaises(ValueError):
            plans.create({"title": "ok", "plan_date": "2026/09/02"})
        with self.assertRaises(ValueError):
            plans.create({"title": "ok", "link_page": "https://evil"})
        with self.assertRaises(ValueError):
            plans.update(plans.create({"title": "ok"})["id"], {"status": "doing"})

    def test_delete(self):
        item = plans.create({"title": "删我"})
        plans.delete(item["id"])
        self.assertEqual(plans.list_for()["total"], 0)
        with self.assertRaises(KeyError):
            plans.delete(item["id"])

    def test_summary_limits_and_overdue_count(self):
        for index in range(8):
            plans.create({"title": "任务%d" % index})
        plans.create({"title": "逾期一项", "plan_date": "2020-01-01"})
        summary = plans.summary()
        self.assertEqual(len(summary["items"]), 6)
        self.assertEqual(summary["overdue_count"], 1)
        self.assertEqual(summary["total"], 8)


if __name__ == "__main__":
    unittest.main()