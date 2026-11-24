import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
EXTRACTOR = os.path.join(PROJECT, "tools", "extract_seed.py")
sys.path.insert(0, os.path.join(PROJECT, "app"))

import payload as P  # noqa: E402


class ExtractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(PROJECT, "tools"))
        import extract_seed  # noqa: E402
        cls.extract = extract_seed
        cls.source_ok = os.path.isfile(extract_seed.DEFAULT_SRC)

    @unittest.skipUnless(os.path.isfile(os.path.join(PROJECT, "app", "seed", "manifest.json")),
                         "app/seed 尚未生成")
    def test_seed_manifest(self):
        with open(os.path.join(PROJECT, "app", "seed", "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(len(manifest["datasets"]), 12)
        real = [e for e in manifest["datasets"] if e["key"] in ("2026-09-01", "2026-09-02")]
        self.assertEqual(len(real), 2)
        for entry in real:
            self.assertEqual(entry["rows"], 144)
            self.assertEqual(entry["cols"], 294)
        scans = [e for e in manifest["datasets"] if e["kind"] == "scan"]
        self.assertEqual(len(scans), 6)
        for entry in scans:
            self.assertEqual(entry["rows"], 84)
            self.assertEqual(entry["cols"], 229)

    @unittest.skipUnless(os.path.isfile(os.path.join(PROJECT, "app", "seed", "manifest.json")),
                         "app/seed 尚未生成")
    def test_seed_payload_integrity(self):
        seed_dir = os.path.join(PROJECT, "app", "seed")
        with open(os.path.join(seed_dir, "dbs_2026-09-02.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(len(data["times"]), 144)
        self.assertEqual(len(data["heights"]), 294)
        self.assertEqual(len(data["metrics"]["wind"]), 144)
        self.assertEqual(len(data["metrics"]["wind"][0]), 294)
        self.assertEqual(data["heights"][0], 127)
        self.assertEqual(data["heights"][-1], 4292)
        missing = sum(1 for row in data["metrics"]["wind"] for v in row if P.is_missing(v))
        self.assertGreater(missing, 0)
        self.assertAlmostEqual(missing / (144 * 294), data["stats"]["missing_rate"], places=3)

    @unittest.skipUnless(os.path.isfile(os.path.join(PROJECT, "app", "seed", "manifest.json")),
                         "app/seed 尚未生成")
    def test_extract_reruns_to_temp(self):
        if not self.source_ok:
            self.skipTest("找不到原交付包 HTML")
        tmp = tempfile.mkdtemp(prefix="ws-extract-")
        try:
            proc = subprocess.run(
                [sys.executable, EXTRACTOR, "--out", tmp],
                capture_output=True, timeout=180,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
            with open(os.path.join(tmp, "manifest.json"), encoding="utf-8") as fh:
                manifest = json.load(fh)
            self.assertEqual(len(manifest["datasets"]), 12)
            for day in ("2026-09-01", "2026-09-02"):
                filename = "dbs_" + day + ".json"
                with open(os.path.join(tmp, filename), encoding="utf-8") as fh:
                    rebuilt = json.load(fh)
                with open(os.path.join(PROJECT, "app", "seed", filename), encoding="utf-8") as fh:
                    shipped = json.load(fh)
                for field in ("times", "heights"):
                    self.assertTrue(rebuilt[field] == shipped[field], f"{day} {field}")
                for metric in ("wind", "dir"):
                    self.assertTrue(rebuilt["metrics"][metric] == shipped["metrics"][metric],
                                    f"{day} {metric} differs from the original radar payload")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
