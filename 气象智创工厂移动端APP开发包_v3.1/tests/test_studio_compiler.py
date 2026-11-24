"""生成器的语言约束、可执行绑定、模型修正和正常 HTTP 使用入口。"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import studio
import llm
from server_util import Server


BUNDLE = {
    "kind": "dbs", "heights": [127, 142, 156, 2956, 2970],
    "times": ["2026-09-02 01:00:00"], "step_sec": 600, "metrics": {"wind": [[0]*5], "dir": [[0]*5]},
}
PROMPT = "用9月2日数据生成127到142米风切变复盘，阈值 0.020 s⁻¹。"


class StudioCompilerTest(unittest.TestCase):
    def local(self, prompt=PROMPT, previous=None, bundle=BUNDLE):
        with patch("studio.agent.llm_ready", return_value=(False, "未配置")):
            return studio.compile_app(prompt, bundle, previous)

    def test_revision_is_local_and_source_compiles_to_the_returned_spec(self):
        first = self.local()
        self.assertEqual(first["mode"], "local")
        self.assertEqual(studio.read_source(first["source"])[0], first["spec"])
        change = self.local("把阈值从0.020改为0.030，其他照旧", first["spec"])
        self.assertEqual(change["changes"], [{"field": "threshold", "label": "阈值",
                          "before": 0.02, "after": 0.03}])
        self.assertIn("0.03", change["source"])
        cut = self.local("换成2956至2970米，只看3:50–04:40，至少连续六个点", change["spec"])
        self.assertEqual((cut["spec"]["lower_m"], cut["spec"]["upper_m"]), (2956, 2970))
        self.assertEqual((cut["spec"]["start_time"], cut["spec"]["end_time"], cut["spec"]["min_samples"]),
                         ("03:50", "04:40", 6))
        self.assertEqual(self.local("改看全天", cut["spec"])["spec"]["start_time"], "")

    def test_relative_threshold_and_duration_have_defined_units(self):
        first = self.local()["spec"]
        raised = self.local("阈值提高20%，要求持续至少半小时", first)["spec"]
        self.assertEqual((raised["threshold"], raised["min_samples"]), (0.024, 4))
        self.assertEqual(self.local("阈值下调0.004 s⁻¹", raised)["spec"]["threshold"], 0.02)
        self.assertEqual(self.local("那0.030呢？", raised)["spec"]["threshold"], 0.03)
        self.assertEqual(self.local("阈值设成2.4e-2 s⁻¹", raised)["spec"]["threshold"], 0.024)

    def test_switch_metric_does_not_reuse_threshold_in_another_unit(self):
        old = self.local()["spec"]
        with self.assertRaisesRegex(studio.CompileError, "阈值"):
            self.local("改成127m风速", old)
        spec = self.local("改成127m风速，阈值28.8 km/h", old)["spec"]
        self.assertEqual((spec["metric"], spec["upper_m"], spec["threshold"]), ("wind_speed", None, 8))
        self.assertEqual(self.local("142m风速达到8m/s", None)["spec"]["lower_m"], 142)

    def test_duration_uses_cadence_from_imported_csv_statistics(self):
        dataset = dict(BUNDLE, stats={"step_sec": 3600})
        del dataset["step_sec"]
        spec = self.local("127米风速阈值8m/s，至少持续两小时", bundle=dataset)["spec"]
        self.assertEqual(spec["min_samples"], 3)

    def test_incomplete_or_incompatible_request_never_produces_a_guess(self):
        previous = self.local()["spec"]
        for prompt, reason in [
            ("生成降水量复盘", "风速"), ("改成9月1日", "日期"), ("把下层改成128米", "没有 128"),
            ("只看25:00到26:00", "时刻"), ("改为22:00至02:00", "日内"),
            ("阈值改成-0.2 s⁻¹", "非负"), ("阈值改成0.02 m/s", "单位"),
            ("阈值改成0.02 kg", "单位"),
            ("这次严格大于0.02", "≥"), ("随便点个歌", "指明"),
        ]:
            with self.subTest(prompt=prompt), self.assertRaisesRegex(studio.CompileError, reason):
                self.local(prompt, previous)
        with self.assertRaisesRegex(studio.CompileError, "补充"):
            self.local("生成风切变复盘")
        with self.assertRaisesRegex(studio.CompileError, "缺少风向"):
            self.local(bundle=dict(BUNDLE, metrics={"wind": [[0]*5]}))

    def test_model_code_must_match_the_explicit_request_before_it_can_run(self):
        first = self.local()["spec"]
        wrong = studio.emit_source(first)
        correct = studio.emit_source(dict(first, threshold=0.03))
        replies = [{"content": code, "model": "test"} for code in (wrong, correct)]
        with patch("studio.agent.llm_ready", return_value=(True, "")), \
             patch("studio.agent.call_llm", side_effect=replies) as model_call:
            out = studio.compile_app("只把阈值提高到0.030", BUNDLE, first)
        self.assertEqual(out["mode"], "model")
        self.assertEqual(out["source"], correct)
        self.assertEqual([c["status"] for c in out["checks"]], ["failed", "passed", "passed"])
        self.assertEqual(model_call.call_count, 2)
        self.assertIn("0.03", model_call.call_args.args[0][-1]["content"])

    def test_declined_or_unusable_model_code_is_reported(self):
        with patch("studio.agent.llm_ready", return_value=(True, "")), \
             patch("studio.agent.call_llm", return_value={"content": "无法生成：请指定高度", "model": "test"}):
            with self.assertRaisesRegex(studio.CompileError, "请指定高度"):
                studio.compile_app("帮我看一眼", BUNDLE)
        malformed = {"content": "export const x = {};", "model": "test"}
        with patch("studio.agent.llm_ready", return_value=(True, "")), \
             patch("studio.agent.call_llm", return_value=malformed) as model_call:
            out = studio.compile_app(PROMPT, BUNDLE)
            self.assertEqual(model_call.call_count, 2)
            self.assertEqual(out["mode"], "local_fallback")
        with patch("studio.agent.llm_ready", return_value=(True, "")), \
             patch("studio.agent.call_llm", side_effect=llm.LlmError("额度不足")):
            out = studio.compile_app(PROMPT, BUNDLE)
            self.assertIn("额度不足", out["notice"])
            self.assertEqual(studio.read_source(out["source"])[0]["threshold"], 0.02)

    def test_non_template_js_is_not_executed_as_a_module(self):
        spec = self.local()["spec"]
        module = studio.emit_source(spec)
        self.assertEqual(studio.read_source("```js\n" + module + "```")[0], spec)
        with self.assertRaisesRegex(ValueError, "run"):
            studio.read_source(module + "export const unrelated = 1;")


class StudioHttpTest(unittest.TestCase):
    def test_user_dataset_compile_and_resume(self):
        with tempfile.TemporaryDirectory() as work:
            server = Server(data_dir=work)
            try:
                server.wait()
                _, bootstrap = server.get("/api/bootstrap")
                did = bootstrap["data"]["current_dataset"]["id"]
                path = "/api/studio/compile"
                status, result = server.request("POST", path, {"dataset_id": did, "prompt": PROMPT})
                self.assertEqual(status, 200, result)
                result = result["data"]
                self.assertEqual(result["dataset_id"], did)
                self.assertEqual(result["spec"]["threshold"], 0.02)
                self.assertEqual(studio.read_source(result["source"])[0], result["spec"])
                status, edited = server.request("POST", path, {"dataset_id": did, "previous": result["spec"],
                                                "prompt": "改为2956到2970米，阈值仍取0.020 s⁻¹"})
                self.assertEqual(status, 200, edited)
                self.assertEqual(edited["data"]["spec"]["lower_m"], 2956)
                self.assertEqual(server.request("POST", path, {"dataset_id": did,
                                 "prompt": "请分析128米风速，阈值8m/s"})[0], 422)
                self.assertEqual(server.request("POST", path, {"dataset_id": "ds_unavailable", "prompt": PROMPT})[0], 404)
            finally:
                server.stop()


if __name__ == "__main__":
    unittest.main()
