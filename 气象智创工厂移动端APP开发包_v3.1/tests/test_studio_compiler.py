"""生成器的语言约束、可执行绑定、模型修正和正常 HTTP 使用入口。"""
import sys
import json
import shutil
import subprocess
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

    def test_combined_chinese_edits_and_dataset_date(self):
        original = self.local()["spec"]
        cases = [
            ("仅保留从03:50开始、截至04:40的事件，提高阈值到0.025", "03:50", "04:40", 0.025, 1),
            ("只看凌晨3点到5点，把阈值提高到0.030", "03:00", "05:00", 0.03, 1),
            ("阈值降至0.015，保留连续三点", "", "", 0.015, 3),
            ("阈值0.020，持续不少于30分钟", "", "", 0.020, 4),
        ]
        for prompt, start, end, value, samples in cases:
            with self.subTest(prompt=prompt):
                out = self.local(prompt, original)["spec"]
                self.assertEqual((out["start_time"], out["end_time"], out["threshold"], out["min_samples"]),
                                 (start, end, value, samples))
        hourly = dict(BUNDLE, origin="builtin", meta={"synthetic": True},
                      times=["2026-09-02 08:00:00", "2026-09-02 09:00:00", "2026-09-02 10:00:00"])
        self.assertEqual(self.local("持续不少于30分钟", original, hourly)["spec"]["min_samples"], 2)
        with self.assertRaisesRegex(studio.CompileError, "日期"):
            self.local("9/1的127到142米风切变，阈值0.03")
        switch = self.local("把风切变换成127米单层风速，阈值8 m/s", original)["spec"]
        self.assertEqual((switch["metric"], switch["lower_m"], switch["upper_m"]), ("wind_speed", 127, None))

    def test_formula_code_derives_its_ast_from_the_function(self):
        out = self.local("以127米风速计算动压，空气密度1.225 kg/m³，阈值40 Pa")
        spec = out["spec"]
        self.assertEqual((spec["metric"], spec["formula_unit"], spec["formula_label"]), ("formula", "Pa", "动压"))
        self.assertEqual(spec["expression"], ["*", ["*", ["*", 0.5, 1.225], "low"], "low"])
        self.assertIn("return 0.5 * 1.225 * low * low;", out["source"])
        self.assertEqual(studio.read_source(out["source"])[0], spec)
        changed = self.local("阈值调至45 Pa", spec)
        self.assertEqual(changed["changes"], [{"field": "threshold", "label": "阈值", "before": 40, "after": 45}])
        self.assertEqual(changed["spec"]["expression"], spec["expression"])
        self.assertEqual(self.local("动压阈值下调2 Pa", spec)["spec"]["threshold"], 38)
        self.assertIn("1.2 * low", self.local("空气密度改为1.2 kg/m³", spec)["spec"]["formula"])
        with self.assertRaisesRegex(studio.CompileError, "kg/m³"):
            self.local("以127米风速计算动压，阈值40 Pa")
        with self.assertRaisesRegex(studio.CompileError, "Pa"):
            self.local("把阈值调成45 kg", spec)

    def test_custom_formula_preserves_direction_units_and_operator_precedence(self):
        result = self.local("用127到142米，指标名称为方向差值，单位m/s，"
                            "公式 high - (low - 2)，阈值 -1 m/s，至少连续2点")
        spec = result["spec"]
        self.assertEqual(spec["expression"], ["-", "high", ["-", "low", 2]])
        self.assertEqual((spec["upper_m"], spec["threshold"], spec["min_samples"]), (142, -1, 2))
        for code in ("low ** 2", "Math.unknown(low)", "Math.sqrt(low, high)", "low[0]"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                studio.parse_formula(code)
        with self.assertRaises(studio.CompileError):
            self.local("以127米计算，名称为试算，公式 low ^ 2，单位 m/s，阈值 8 m/s")
        with self.assertRaisesRegex(ValueError, "不一致"):
            studio.read_source(result["source"].replace("return high - (low - 2);", "return high + low;"))
        spec_no_high = dict(spec, upper_m=None)
        with self.assertRaisesRegex(ValueError, "两个真实高度"):
            studio.validate_spec(spec_no_high, BUNDLE["heights"])

    def test_model_can_write_a_new_operator_from_a_description(self):
        fields = dict(title="配对风速", lower_m=127, upper_m=142, threshold=8, min_samples=1,
                      start_time="", end_time="", metric="formula", formula_label="配对风速", formula_unit="m/s")
        code = studio.IMPORT + "\nexport const spec = " + json.dumps(fields, ensure_ascii=False) + ";\n"
        code += "export function metric(low, high, dz) { return Math.hypot(low, high) / Math.sqrt(2); }\n"
        code += "export function run(bundle) { return analyze(bundle, spec, metric); }"
        with patch("studio.agent.llm_ready", return_value=(True, "")), \
             patch("studio.agent.call_llm", return_value={"content": code, "model": "test"}):
            result = studio.compile_app("用127到142米，指标名为配对风速，单位m/s，"
                                        "取两层风速的均方根，阈值8 m/s", BUNDLE)
        self.assertEqual(result["mode"], "model")
        self.assertEqual(result["spec"]["expression"], ["/", ["hypot", "low", "high"], ["sqrt", 2]])
        self.assertEqual(studio.read_source(result["source"])[0], result["spec"])
        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "package.json").write_text('{"type":"module"}', encoding="utf-8")
                (root / "studio-engine.js").write_text("export const analyze = (b,s,m)=>m(...b);", encoding="utf-8")
                (root / "app.js").write_text(result["source"], encoding="utf-8")
                stdout = subprocess.check_output(["node", "--input-type=module", "-e",
                    'import {run} from "./app.js"; console.log(run([3,4,15]));'], cwd=root, text=True)
                self.assertAlmostEqual(float(stdout), 5 / 2**0.5)

    def test_judge_can_ask_for_an_unlabelled_formula_then_change_it(self):
        spec = dict(title="双层风速", lower_m=127, upper_m=142, threshold=8, min_samples=2,
                    start_time="", end_time="", metric="formula", formula_label="均方根风速", formula_unit="m/s")
        def module(formula, **updates):
            data = dict(spec, **updates, formula=formula, expression=studio.parse_formula(formula))
            return {"content": studio.emit_source(data), "model": "test"}
        with patch("studio.agent.llm_ready", return_value=(True, "")), patch("studio.agent.call_llm",
                side_effect=[module("Math.hypot(low, high) / Math.sqrt(2)", metric="wind_speed"),
                             module("Math.hypot(low, high) / Math.sqrt(2)"),
                             module("(low + high) / 2", formula_label="平均风速", threshold=6)]):
            first = studio.compile_app("用127米和142米两层风速计算均方根，阈值8 m/s，最少连续2个采样点", BUNDLE)
            self.assertEqual(first["mode"], "model")
            self.assertEqual(first["checks"][0]["status"], "failed")
            second = studio.compile_app("把公式改为两层风速平均，阈值改为6 m/s", BUNDLE, first["spec"])
            self.assertEqual(second["spec"]["expression"], ["/", ["+", "low", "high"], 2])
        with self.assertRaisesRegex(studio.CompileError, "公式"):
            self.local("把公式改为两层风速平均，阈值改为6 m/s", first["spec"])
        signed = dict(second["spec"], threshold=-1)
        for prompt, target in [("阈值从-1改为-0.5", -0.5), ("那-0.5呢？", -0.5),
                               ("-0.5 m/s", -0.5), ("阈值提高20%", -0.8)]:
            with self.subTest(prompt=prompt):
                self.assertEqual(self.local(prompt, signed)["spec"]["threshold"], target)

    def test_switch_metric_does_not_reuse_threshold_in_another_unit(self):
        old = self.local()["spec"]
        with self.assertRaisesRegex(studio.CompileError, "阈值"):
            self.local("改成127m风速", old)
        spec = self.local("改成127m风速，阈值28.8 km/h", old)["spec"]
        self.assertEqual((spec["metric"], spec["upper_m"], spec["threshold"]), ("wind_speed", None, 8))
        self.assertEqual(self.local("142m风速达到8m/s", None)["spec"]["lower_m"], 142)

    def test_named_formula_parameter_edits_preserve_both_heights_and_code(self):
        for label, formula in [("平均风速", "(low + high) / 2"), ("配对风速", "Math.max(low, high)"),
                               ("均方根风速", "Math.sqrt((low * low + high * high) / 2)")]:
            with self.subTest(label=label):
                previous = self.local(f"127到142米，名称为{label}，单位 m/s，公式 {formula}，阈值8 m/s")["spec"]
                output = self.local(f"把{label}阈值改成 6 m/s", previous)
                self.assertEqual(studio.read_source(output["source"])[0], dict(previous, threshold=6))
                self.assertEqual([item["field"] for item in output["changes"]], ["threshold"])
                self.assertEqual(self.local("把风速阈值改成6 m/s", previous)["spec"], dict(previous, threshold=6))
        switched = self.local("切换为127米单层风速，阈值6 m/s", previous)["spec"]
        self.assertEqual((switched["metric"], switched["upper_m"]), ("wind_speed", None))

    def test_model_cannot_drop_an_existing_formula_on_a_named_threshold_edit(self):
        previous = self.local("127到142米，名称为平均风速，单位 m/s，公式 (low + high) / 2，阈值8 m/s")["spec"]
        expected = dict(previous, threshold=6)
        wrong = self.local("127米风速阈值6 m/s")["source"]
        with patch("studio.agent.llm_ready", return_value=(True, "")), patch("studio.agent.call_llm", side_effect=[
                {"content": wrong, "model": "test"}, {"content": studio.emit_source(expected), "model": "test"}]):
            result = studio.compile_app("把平均风速阈值改成6 m/s", BUNDLE, previous)
        self.assertEqual(result["spec"], expected)
        self.assertEqual([c["status"] for c in result["checks"]], ["failed", "passed", "passed"])

    def test_formula_switch_uses_new_units_and_retains_units_for_plain_edits(self):
        previous = self.local("以127米风速计算动压，空气密度1.225 kg/m³，阈值40 Pa")["spec"]
        expected = self.local("127到142米，名称为平均风速，单位 m/s，公式 (low + high) / 2，阈值6 m/s")["spec"]
        for wording in ("把公式改为两层风速平均", "把动压换成两层风速平均"):
            with self.subTest(wording=wording), patch("studio.agent.llm_ready", return_value=(True, "")), \
                    patch("studio.agent.call_llm", side_effect=[
                        {"content": studio.emit_source(dict(expected, formula_unit="Pa")), "model": "test"},
                        {"content": studio.emit_source(expected), "model": "test"}]):
                result = studio.compile_app(wording + "，127到142米，阈值改为6 m/s", BUNDLE, previous)
                self.assertEqual(result["spec"], expected)
                self.assertEqual(result["checks"][0]["status"], "failed")
        with self.assertRaisesRegex(studio.CompileError, "单位"):
            self.local("把动压阈值改为6 m/s", previous)

    def test_unlabelled_derived_wind_can_reach_the_model(self):
        cases = [("求127到142米两层风速的几何平均，阈值6 m/s", "几何平均风速", "m/s", "Math.sqrt(low * high)", 142),
                 ("用127米风速计算风功率密度，空气密度1.225 kg/m³，阈值200 W/m²",
                  "风功率密度", "W/m²", "0.5 * 1.225 * low * low * low", None)]
        for prompt, label, unit, formula, upper in cases:
            with self.subTest(label=label):
                expected = dict(metric="formula", title=label, formula_label=label, formula_unit=unit,
                                formula=formula, expression=studio.parse_formula(formula), lower_m=127, upper_m=upper,
                                threshold=6 if upper else 200, min_samples=1, start_time="", end_time="")
                with patch("studio.agent.llm_ready", return_value=(True, "")), patch("studio.agent.call_llm",
                        return_value={"content": studio.emit_source(expected), "model": "test"}):
                    result = studio.compile_app(prompt, BUNDLE)
                self.assertEqual(result["spec"], expected)
                with self.assertRaisesRegex(studio.CompileError, "公式"):
                    self.local(prompt)

    def test_duration_uses_cadence_from_imported_csv_statistics(self):
        dataset = dict(BUNDLE, stats={"step_sec": 3600})
        del dataset["step_sec"]
        spec = self.local("127米风速阈值8m/s，至少持续两小时", bundle=dataset)["spec"]
        self.assertEqual(spec["min_samples"], 3)

    def test_compound_edits_require_all_requested_restrictions(self):
        previous = self.local()["spec"]
        revised = self.local("阈值下降到0.018，连续三点", previous)["spec"]
        self.assertEqual((revised["threshold"], revised["min_samples"]), (0.018, 3))
        for prompt in ("阈值改成0.025，只看明天上午", "只保留最长的达阈事件"):
            with self.subTest(prompt=prompt), self.assertRaises(studio.CompileError):
                self.local(prompt, previous)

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
            with self.assertRaisesRegex(studio.CompileError, "请指定高度"):
                studio.compile_app("127米风速立方，阈值500", BUNDLE)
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
