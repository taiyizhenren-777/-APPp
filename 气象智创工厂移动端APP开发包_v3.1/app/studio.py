"""测风复盘工作台的应用绑定编译器。模型代码和离线代码遵循同一个 ES 模块契约。"""

from __future__ import annotations

import json
import math
import re
import unicodedata

import agent
import llm


LABELS = {
    "title": "应用名称", "metric": "指标", "lower_m": "目标高度",
    "upper_m": "上层高度", "threshold": "阈值", "min_samples": "最少连续点数",
    "start_time": "开始时间", "end_time": "结束时间",
}
TITLES = {"vector_shear": "风切变事件复盘", "wind_speed": "风速超阈复盘"}
NUMBER = r"(?<![\d.])(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
HEIGHT_UNIT = r"(?:米(?!\s*[/／每秒])|m(?![a-zA-Z/]))"
PAIR = re.compile(
    rf"({NUMBER})\s*(?:{HEIGHT_UNIT})?\s*(?:[-~～至到→和与、]|以及)\s*"
    rf"({NUMBER})\s*{HEIGHT_UNIT}", re.I)
HEIGHT = re.compile(rf"({NUMBER})\s*{HEIGHT_UNIT}", re.I)
CLOCK = r"(\d{1,2}):(\d{2})"
TIME_RANGE = re.compile(rf"{CLOCK}\s*(?:[-~～到至—]|和)\s*{CLOCK}")
THRESHOLD_UNIT = r"(?:s\s*(?:\^?\s*[-−]\s*1)|1\s*/\s*s|/\s*s|每秒|m\s*/\s*s|米\s*[/每]\s*秒|km\s*/\s*h|公里\s*[/每]\s*小时)"
THRESHOLD = re.compile(
    rf"(?:阈值|门槛|门限|警戒值|达到(?:或超过)?|大于(?:或|并)?等于|不低于|至少为|>=|≥|超阈值?)"
    rf"\s*(?:从\s*{NUMBER}\s*)?(?:提高|提升|降低|调高|调低|调整|改|设|调|切换)?"
    rf"\s*(?:为|成|到|至|是|取|=|:)?\s*({NUMBER})\s*({THRESHOLD_UNIT})?", re.I)
VALUE_WITH_UNIT = re.compile(rf"({NUMBER})\s*({THRESHOLD_UNIT})(?![a-z0-9])", re.I)
MIN_POINTS = re.compile(
    r"(?:至少|最少|连续|持续|保留)(?:连续|持续|点数|样本数)?\s*(?:为|改为)?\s*"
    r"(\d+|[一二两三四五六七八九十]+)\s*(?:个\s*)?(?:采样点|样本点?|时次|观测点|点|帧)")
DURATION = re.compile(r"(?:连续|最少|至少|持续)(?:持续|连续|至少|最少)?\s*"
                      r"(半|\d+(?:\.\d+)?|[一二两三四五六七八九十]+)\s*(?:个)?(分钟|小时)")
DELTA = re.compile(rf"阈值\s*(?:再)?(增加|减小|减少|提高|降低|调高|调低|上调|下调)"
                   rf"(?!至|到|为)\s*({NUMBER})\s*(%|{THRESHOLD_UNIT})?", re.I)
EXAMPLE = "例如“分析 127–142 米风切变，阈值 0.020 s⁻¹”或“分析 127 米风速，阈值 8 m/s”。"
IMPORT = 'import { analyze } from "./studio-engine.js";'
RUN = "export function run(bundle) {\n  return analyze(bundle, spec);\n}"
HEADER = re.compile(
    r"""\s*import\s*\{\s*analyze\s*\}\s*from\s*(["'])\./studio-engine\.js\1\s*;?\s*"""
    r"export\s+const\s+spec\s*=\s*")
FOOTER = re.compile(
    r"\s*;?\s*export\s+function\s+run\s*\(\s*bundle\s*\)\s*\{\s*"
    r"return\s+analyze\s*\(\s*bundle\s*,\s*spec\s*\)\s*;?\s*\}\s*;?\s*")


class CompileError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def emit_source(spec):
    fields = json.dumps(spec, ensure_ascii=False, indent=2, allow_nan=False)
    return f"{IMPORT}\n\nexport const spec = {fields};\n\n{RUN}\n"


def read_source(source):
    """接受真正可导入的 JS 绑定模块，只解析 JSON 字面量，无需执行模型文本。"""
    source = source.strip()
    fence = re.fullmatch(r"```(?:javascript|js|mjs)?\s*\n(.*?)\n?```", source, re.S | re.I)
    if fence:
        source = fence.group(1).strip()
    if source.startswith("无法生成"):
        raise CompileError("unsupported_request", source[:250])
    header = HEADER.match(source)
    if not header:
        raise ValueError("入口应先导入 ./studio-engine.js 的 analyze，并 export const spec = JSON。")
    try:
        spec, end = json.JSONDecoder().raw_decode(source, header.end())
    except ValueError as exc:
        raise ValueError("spec 需要双引号的 JSON 对象，请检查语法。") from exc
    if not FOOTER.fullmatch(source[end:]):
        raise ValueError("run(bundle) 的返回值应绑定 analyze(bundle, spec)，请删除其他语句。")
    return spec, source + "\n"


def _clock(hour, minute):
    if int(hour) > 23 or int(minute) > 59:
        raise CompileError("invalid_time", "时刻应在 00:00–23:59 之间。")
    return f"{int(hour):02d}:{int(minute):02d}"


def _count(text):
    if text.isdigit():
        return int(text)
    digits = "零一二三四五六七八九"
    text = text.replace("两", "二")
    if "十" in text:
        left, _, right = text.partition("十")
        if left in digits and right in digits:
            return (digits.index(left) if left else 1) * 10 + (digits.index(right) if right else 0)
    if len(text) == 1 and text in digits:
        return digits.index(text)
    raise CompileError("invalid_count", "连续点数请使用正整数。")


def _prompt_bindings(prompt, previous, step_seconds):
    text = unicodedata.normalize("NFKC", prompt).replace("–", "-").replace("—", "-").replace("−", "-")
    if re.search(r"小于|低于|严格大于|大于(?!或?等于)|(?<!或)超过|>(?!=)|<", text.replace("不低于", "")):
        raise CompileError("unsupported_comparison", "当前复盘按“达到或超过（≥）”筛选。请确认采用这一口径并重述阈值。")
    if re.search(r"降水|降雨|湿度|气温|温度|气压|预测|反演|降雪|能见度", text):
        raise CompileError("unsupported_request", "本工作台支持水平风速和两层水平风矢量切变的观测复盘。" + EXAMPLE)
    if re.search(r"(?:阈值|至少|连续)[^\d，。]{0,6}-\s*\d", text):
        raise CompileError("invalid_binding", "阈值应为非负数，连续点数应为正整数。")
    fields = {}
    if re.search("切变|风矢量差", text):
        fields["metric"] = "vector_shear"
    elif re.search("风速|风力", text):
        fields["metric"] = "wind_speed"
    metric = fields.get("metric", (previous or {}).get("metric"))

    pair = PAIR.search(text)
    heights = HEIGHT.findall(text)
    if pair:
        fields["lower_m"], fields["upper_m"] = map(float, pair.groups())
    elif len(heights) == 1:
        target = "upper_m" if re.search("上层|高层|上界|上限高度", text) else "lower_m"
        fields[target] = float(heights[0])
    elif len(heights) > 1:
        raise CompileError("ambiguous_height", "请用“127–142 米”指定唯一一组高度，或为风速复盘指定一层。")

    if "全天" in text or "全日" in text:
        fields.update(start_time="", end_time="")
    times = TIME_RANGE.search(text)
    if times:
        fields["start_time"] = _clock(*times.groups()[:2])
        fields["end_time"] = _clock(*times.groups()[2:])
    elif re.search(CLOCK, text):
        clock = re.search(CLOCK, text)
        if re.search("从|起始|开始", text):
            fields["start_time"] = _clock(*clock.groups())
        elif re.search("截至|截止|结束|到|至", text):
            fields["end_time"] = _clock(*clock.groups())
        else:
            raise CompileError("ambiguous_time", "请给出开始与结束时刻，例如 03:50–04:40。")

    multiple = MIN_POINTS.search(text)
    if multiple:
        fields["min_samples"] = _count(multiple.group(1))
    duration = DURATION.search(text)
    if duration:
        if not step_seconds or step_seconds <= 0:
            raise CompileError("unknown_cadence", "数据未给出采样间隔，请改用最少连续采样点数。")
        amount, unit = duration.groups()
        magnitude = 0.5 if amount == "半" else (float(amount) if amount[0].isdigit() else _count(amount))
        # 首末观测时间相隔 N 个采样间隔，包含 N+1 个观测点。
        fields["min_samples"] = math.ceil(magnitude * (3600 if unit == "小时" else 60) / step_seconds) + 1
    threshold = THRESHOLD.search(text) or VALUE_WITH_UNIT.search(text)
    if not threshold and previous:
        threshold = re.fullmatch(rf"\s*(?:把它|那|再)?(?:改[成为到]|换[成为]|调[至到])?\s*"
                                 rf"({NUMBER})\s*({THRESHOLD_UNIT})?\s*(?:呢|试试)?[。?？]?\s*", text, re.I)
    delta = DELTA.search(text)
    if delta:
        if not previous or fields.get("metric", previous["metric"]) != previous["metric"]:
            raise CompileError("relative_threshold", "相对调整需要已有同指标的阈值，请先设置绝对阈值。")
        threshold = None
        direction, raw, unit = delta.groups()
        amount = float(raw)
        if unit == "%":
            amount *= previous["threshold"] / 100
        elif unit:
            amount = _threshold_value(amount, unit, metric)
        if direction in ("减小", "减少", "降低", "调低", "下调"):
            amount = -amount
        fields["threshold"] = round(previous["threshold"] + amount, 12)
    if threshold:
        if not threshold.group(2) and re.match(r"\s*(?:[a-zA-Z%/]|公里|千米|摄氏|节|秒)", text[threshold.end():]):
            raise CompileError("wrong_unit", "可用阈值单位为 m/s、km/h 或 s⁻¹，请核对数值后的单位。")
        fields["threshold"] = _threshold_value(float(threshold.group(1)), threshold.group(2), metric)
    if fields.get("metric") == "wind_speed":
        if pair:
            raise CompileError("ambiguous_height", "单层风速只需要一个目标高度；两层间的梯度请选风切变。")
        fields["upper_m"] = None
    title = re.search(r"(?:命名为|标题(?:改为|设为)|名为)[“「\"]([^”」\"]+)[”」\"]", text)
    if title:
        fields["title"] = title.group(1)
    return fields


def _threshold_value(value, unit, metric):
    unit = (unit or "").lower().replace(" ", "")
    speed_units = {"m/s", "米/秒", "米每秒", "km/h", "公里/小时", "公里每小时"}
    if unit and metric and (unit in speed_units) != (metric == "wind_speed"):
        raise CompileError("wrong_unit", "风速阈值使用 m/s，风切变阈值使用 s⁻¹，请核对指标和单位。")
    return value / 3.6 if unit in {"km/h", "公里/小时", "公里每小时"} else value


def _verify_date(prompt, times):
    dates = {str(t)[:10] for t in times if re.match(r"\d{4}-\d\d-\d\d", str(t))}
    requested = re.findall(r"(?:(\d{4})[-年])?(\d{1,2})月(\d{1,2})[日号]", prompt)
    requested += re.findall(r"(\d{4})-(\d{2})-(\d{2})", prompt)
    for year, month, day in requested:
        tail = f"-{int(month):02d}-{int(day):02d}"
        if len(dates) != 1 or not next(iter(dates)).endswith((year or "") + tail):
            raise CompileError("dataset_date", "需求日期与当前数据范围不一致，请先选择对应日期的廓线数据集。")


def validate_spec(spec, heights=None):
    if not isinstance(spec, dict) or set(spec) != set(LABELS):
        raise ValueError("应用字段应完整且仅包含 " + "、".join(LABELS) + "。")
    if not isinstance(spec["title"], str) or not spec["title"].strip() or len(spec["title"]) > 100:
        raise ValueError("应用名称应为 1–100 字。")
    if not isinstance(spec["metric"], str) or spec["metric"] not in TITLES:
        raise ValueError("支持的指标为 vector_shear 和 wind_speed。")
    for key in ("threshold", "lower_m", "upper_m"):
        if key == "upper_m" and spec["metric"] == "wind_speed":
            if spec[key] is not None:
                raise ValueError("单层风速的 upper_m 为 null。")
            continue
        val = spec[key]
        if type(val) not in (int, float) or not math.isfinite(val) or val < 0:
            raise ValueError(LABELS[key] + "需要有限非负数值。")
        if key != "threshold" and heights is not None and val not in heights:
            nearby = sorted(heights, key=lambda h: abs(h - val))[:3]
            raise ValueError(f"当前廓线没有 {val:g} m，高度可选 " + "、".join(f"{h:g} m" for h in sorted(nearby)) + "。")
    if spec["metric"] == "vector_shear" and spec["upper_m"] <= spec["lower_m"]:
        raise ValueError("切变上层高度必须大于下层高度。")
    if type(spec["min_samples"]) is not int or spec["min_samples"] < 1:
        raise ValueError("最少连续点数应为正整数。")
    for key in ("start_time", "end_time"):
        t = spec[key]
        if t != "" and (not isinstance(t, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t)):
            raise ValueError("时窗请用 24 小时制 HH:MM。")
    if spec["start_time"] and spec["end_time"] and spec["start_time"] > spec["end_time"]:
        raise ValueError("此复盘使用日内闭区间，开始时刻应早于或等于结束时刻。")


def local_spec(fields, previous):
    if not fields:
        raise ValueError("请指明本次要生成的指标或要修改的条件。" + EXAMPLE)
    spec = dict(previous or {"min_samples": 1, "start_time": "", "end_time": ""})
    if previous and fields.get("metric", previous["metric"]) != previous["metric"]:
        # 数值阈值带有量纲；从 m/s 切换到 s⁻¹ 时需重新指定。
        spec.pop("threshold")
        if "title" not in fields:
            spec.pop("title")
    spec.update(fields)
    if spec.get("metric") in TITLES:
        spec.setdefault("title", TITLES[spec["metric"]])
    required = ["metric", "lower_m", "threshold"]
    if spec.get("metric") == "vector_shear":
        required.append("upper_m")
    missing = [LABELS[key] for key in required if spec.get(key) is None]
    if missing:
        raise ValueError("请补充" + "、".join(missing) + "。" + EXAMPLE)
    return spec


def _model_messages(prompt, previous, heights, step_seconds):
    example = emit_source({"title": TITLES["vector_shear"], "metric": "vector_shear",
                           "lower_m": 127, "upper_m": 142, "threshold": 0.02, "min_samples": 1,
                           "start_time": "", "end_time": ""})
    instruction = (
        "你是气象复盘应用代码生成器。只输出一个 ES module，遵守示例的 import、export 与 run 函数。"
        "仅修改双引号严格 JSON 字面量 spec。两层水平风矢量切变为 vector_shear，阈值 s⁻¹；"
        "单层风速为 wind_speed，阈值 m/s 且 upper_m 为 null。比较采用 ≥。"
        "实际高度必须精确存在。时窗可空，非空使用 HH:MM，最少连续样本数默认为 1。"
        "如果有上一版，保留用户未要求变化的参数。更换指标必须使用相应量纲的阈值。"
        "缺少必要输入或无法满足需求时只返回“无法生成：”加具体原因，禁止编造参数。\n"
        "示例代码（数值仅供语法示例）\n" + example
    )
    request = {"需求": prompt, "上版": previous, "可用实际高度_m": heights, "采样间隔_秒": step_seconds}
    return [{"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]


def _check(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def compile_app(prompt, bundle, previous=None):
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2000:
        raise CompileError("invalid_prompt", "需求应为 1–2000 字。")
    heights = bundle.get("heights") or []
    if bundle.get("kind") != "dbs" or not heights or not bundle.get("metrics", {}).get("wind"):
        raise CompileError("dataset_kind", "请先选择带风速和实际高度层的廓线数据集。")
    if previous is not None:
        validate_spec(previous)
    _verify_date(prompt, bundle.get("times", []))
    step_seconds = bundle.get("step_sec") or bundle.get("stats", {}).get("step_sec")
    fields = _prompt_bindings(prompt, previous, step_seconds)
    ready, reason = agent.llm_ready()
    checks = []
    source, model, mode, notice = "", "", "local", ""
    if ready:
        messages = _model_messages(prompt, previous, heights, step_seconds)
        for attempt in (1, 2):
            label = f"模型生成 · 第 {attempt} 轮"
            try:
                response = agent.call_llm(messages, timeout=30)
            except llm.LlmError as exc:
                notice = str(exc)
                checks.append(_check(label, "failed", notice))
                break
            model = response["model"]
            candidate = response["content"]
            try:
                spec, program = read_source(candidate)
                validate_spec(spec, heights)
                expected = fields
                if previous and fields:
                    expected = local_spec(fields, previous)
                for key, value in expected.items():
                    if spec[key] != value:
                        raise ValueError(f"{LABELS[key]}应为 {value}，模型生成了 {spec[key]}。")
                checks.append(_check(label, "passed", "ES 模块语法、组件绑定和参数通过校验。"))
                source, mode = program, "model"
                break
            except CompileError as exc:
                notice = str(exc)
                checks.append(_check(label, "failed", notice))
                break
            except ValueError as exc:
                notice = str(exc)
                checks.append(_check(label, "failed", notice))
                messages.extend([{"role": "assistant", "content": candidate},
                                 {"role": "user", "content": "编译错误：" + notice + " 请修正后返回完整模块。"}])
    if not source:
        mode = "local_fallback" if ready else "local"
        try:
            spec = local_spec(fields, previous)
            validate_spec(spec, heights)
        except ValueError as exc:
            message = str(exc)
            if ready and notice:
                message += " 模型诊断：" + notice
            raise CompileError("invalid_binding", message) from exc
        source = emit_source(spec)
        read_source(source)
        notice = ("模型未完成生成，已使用本地编译。" + notice) if ready else ("本地编译。" + reason)
        checks.append(_check("本地编译", "passed", "已生成可导入的 ES 模块，并重新解析其组件绑定。"))
    elif len(checks) > 1:
        notice = "模型根据首轮校验错误修正了代码。"
    if spec["metric"] == "vector_shear" and not bundle.get("metrics", {}).get("dir"):
        raise CompileError("missing_direction", "所选数据缺少风向，无法计算矢量切变。可改为单层风速复盘。")
    checks.append(_check("数据绑定", "passed", "已核对实际高度、指标、阈值单位和日内时窗。"))
    changes = [{"field": key, "label": label, "before": previous[key], "after": spec[key]}
               for key, label in LABELS.items() if previous and previous[key] != spec[key]]
    return {"spec": spec, "source": source, "mode": mode, "model": model,
            "checks": checks, "changes": changes, "notice": notice}
