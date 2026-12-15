"""测风复盘工作台的应用绑定编译器。模型代码和离线代码遵循同一个 ES 模块契约。"""

from __future__ import annotations

import ast
import json
import math
import re
import sys
import unicodedata
from datetime import datetime

import agent
import llm
import payload


LABELS = {
    "title": "应用名称", "metric": "指标", "lower_m": "目标高度",
    "upper_m": "上层高度", "threshold": "阈值", "min_samples": "最少连续点数",
    "start_time": "开始时间", "end_time": "结束时间",
}
TITLES = {"vector_shear": "风切变事件复盘", "wind_speed": "风速超阈复盘"}
FORMULA_FIELDS = {"formula_label": "指标名称", "formula_unit": "指标单位",
                  "formula": "计算公式", "expression": "计算表达式"}
NUMBER = r"(?<![\d.])(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
HEIGHT_UNIT = r"(?:米(?!\s*[/／每秒^²³])|m(?![a-zA-Z0-9/^*]))"
PAIR = re.compile(
    rf"({NUMBER})\s*(?:{HEIGHT_UNIT})?\s*(?:[-~～至到→和与、]|以及)\s*"
    rf"({NUMBER})\s*{HEIGHT_UNIT}", re.I)
HEIGHT = re.compile(rf"({NUMBER})\s*{HEIGHT_UNIT}", re.I)
CLOCK = r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d:])"
TIME_RANGE = re.compile(rf"{CLOCK}\s*(?:[-~～到至—]|和)\s*{CLOCK}")
THRESHOLD_UNIT = r"(?:s\s*(?:\^?\s*[-−]\s*1)|1\s*/\s*s|/\s*s|每秒|m\s*/\s*s|米\s*[/每]\s*秒|km\s*/\s*h|公里\s*[/每]\s*小时)"
CHANGE_TO = r"(?:提高|提升|上升|降低|下降|调高|调低|上调|下调|调整|修改|切换|改|换|调|降|升|变|设)(?:为|成|到|至)"
THRESHOLD_LABEL = r"(?:阈值|门槛|门限|警戒值)"
THRESHOLD = re.compile(
    rf"(?:{THRESHOLD_LABEL}|达到(?:或超过)?|大于(?:或|并)?等于|不低于|至少为|>=|≥|超阈值?)"
    rf"\s*(?:{CHANGE_TO}|提高|提升|上升|降低|下降|调高|调低|调整|改|设|调|降|升|切换)?"
    rf"\s*(?:为|成|到|至|是|取|=|:)?\s*(-?{NUMBER})\s*({THRESHOLD_UNIT})?", re.I)
VALUE_WITH_UNIT = re.compile(rf"(-?{NUMBER})\s*({THRESHOLD_UNIT})(?![a-z0-9])", re.I)
COUNT = r"(?:\d+|[一二两三四五六七八九十]+)"
POINT = r"(?:个\s*)?(?:连续)?(?:采样点|样本点?|时次|观测点|点|帧)"
POINT_LABEL = r"(?:连续|最少|至少)(?:连续)?(?:采样点数|点数|样本数|时次数|帧数)"
MIN_POINTS = re.compile(
    rf"(?:至少|最少|连续|持续|保留|不少于)(?:连续|持续|点数|样本数|不少于|至少)?\s*(?:为|{CHANGE_TO})?\s*"
    rf"({COUNT})\s*{POINT}")
NAMED_POINTS = re.compile(rf"{POINT_LABEL}\s*(?:为|:|=|{CHANGE_TO})?\s*({COUNT})")
TIME_AMOUNT = r"(?:半|\d+(?:\.\d+)?|[一二两三四五六七八九十]+)"
DURATION = re.compile(rf"(?:连续|最少|至少|持续|不少于)(?:持续|连续|至少|最少|不少于)?(?:时间|时长)?\s*"
                      rf"(?:为|{CHANGE_TO})?\s*({TIME_AMOUNT})\s*(?:个)?(分钟|小时)")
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
METRIC_FOOTER = re.compile(
    r"\s*;?\s*export\s+function\s+metric\s*\(\s*low\s*,\s*high\s*,\s*dz\s*\)\s*"
    r"\{\s*return\s+([^;{}]+?)\s*;?\s*\}\s*;?\s*"
    r"export\s+function\s+run\s*\(\s*bundle\s*\)\s*\{\s*return\s+analyze\s*"
    r"\(\s*bundle\s*,\s*spec\s*,\s*metric\s*\)\s*;?\s*\}\s*;?\s*")
OPERATORS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
MATH_ARITY = {"abs": 1, "sqrt": 1, "hypot": None, "min": None, "max": None}


class CompileError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def parse_formula(text):
    """把两个运行端共用的 JS 算术子集变成 JSON 数组。原始表达式从不送入解释器执行。"""
    if not isinstance(text, str) or not 0 < len(text) <= 500:
        raise ValueError("计算公式应为 1–500 字的算术表达式。")
    if not re.fullmatch(r"[A-Za-z0-9.,+*/()\s-]+", text):
        raise ValueError("公式可使用数值、low、high、dz、四则运算和支持的 Math 函数。")
    try:
        parsed = ast.parse(text.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise ValueError("公式的数值、括号或运算符语法有误。") from exc

    def visit(node):
        if isinstance(node, ast.Name) and node.id in ("low", "high", "dz"):
            return node.id
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            try:
                number = float(node.value)
            except OverflowError:
                number = math.inf
            if math.isfinite(number):
                return node.value if abs(number) <= 2**53 else number
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return [OPERATORS[type(node.op)], visit(node.left), visit(node.right)]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return ["neg", visit(node.operand)]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            func = node.func
            if (isinstance(func.value, ast.Name) and func.value.id == "Math" and
                    func.attr in MATH_ARITY and not node.keywords and node.args):
                count = MATH_ARITY[func.attr]
                if count is None or len(node.args) == count:
                    return [func.attr] + [visit(arg) for arg in node.args]
        raise ValueError("函数体仅支持 low、high、dz、四则运算和 Math.abs/sqrt/hypot/min/max。")

    return visit(parsed)


def formula_text(expr, precedence=0):
    if not isinstance(expr, list):
        return str(expr)
    op, *args = expr
    if op in ("+", "-", "*", "/"):
        level = 1 if op in ("+", "-") else 2
        words = f"{formula_text(args[0], level)} {op} {formula_text(args[1], level+1)}"
        return "(" + words + ")" if level < precedence else words
    if op == "neg":
        return "-(" + formula_text(args[0]) + ")"
    return "Math." + op + "(" + ", ".join(formula_text(arg) for arg in args) + ")"


def emit_source(spec):
    fields = json.dumps(spec, ensure_ascii=False, indent=2, allow_nan=False)
    if spec["metric"] == "formula":
        metric = f"export function metric(low, high, dz) {{\n  return {spec['formula']};\n}}"
        run = "export function run(bundle) {\n  return analyze(bundle, spec, metric);\n}"
        return f"{IMPORT}\n\nexport const spec = {fields};\n\n{metric}\n\n{run}\n"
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
    if isinstance(spec, dict) and spec.get("metric") == "formula":
        metric = METRIC_FOOTER.fullmatch(source[end:])
        if not metric:
            raise ValueError("公式应用需导出 metric(low, high, dz) 的算术函数，并让 run 返回 analyze(bundle, spec, metric)。")
        expression = parse_formula(metric.group(1))
        if ("expression" in spec and spec["expression"] != expression or
                "formula" in spec and parse_formula(spec["formula"]) != expression):
            raise ValueError("spec 中的公式与实际 metric 函数不一致。可省略 formula 和 expression，由编译器从函数生成。")
        spec.update(expression=expression, formula=formula_text(expression))
        return spec, emit_source(spec)
    if not FOOTER.fullmatch(source[end:]):
        raise ValueError("run(bundle) 的返回值应绑定 analyze(bundle, spec)，请删除其他语句。")
    return spec, source + "\n"


def _clock(hour, minute):
    if int(hour) > 23 or int(minute) > 59:
        raise CompileError("invalid_time", "时刻应在 00:00–23:59 之间。")
    return f"{int(hour):02d}:{int(minute):02d}"


ZH_TIME = r"(凌晨|清晨|上午|中午|下午|傍晚|晚上)?\s*(\d{1,2})\s*[点时](半|\d{1,2}分)?"


def _zh_range(match):
    first_period = match.group(1)
    clocks = []
    for period, hour, minute in (match.groups()[:3], match.groups()[3:]):
        hour = int(hour)
        if (period or first_period) in ("下午", "傍晚", "晚上") and hour < 12:
            hour += 12
        clocks.append(_clock(hour, 30 if minute == "半" else int((minute or "0").rstrip("分"))))
    return "至".join(clocks)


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


def _formula_bindings(text, previous, metric_text):
    marker = re.search(r"(?:计算公式|公式)\s*(?:设为|改为|改成|为|是|:|=)?\s*(?=[A-Za-z0-9(.-])", text)
    explicit = ""
    if marker:
        # 中文需求的下一句在公式后，保留函数调用内的逗号和未知运算符供语法检验。
        explicit = re.split(r"[;。\n]|,\s*(?=[\u3400-\u9fff])|\s+(?=单位|阈值|名称|指标名)",
                            text[marker.end():], maxsplit=1)[0].strip()
    label = re.search(r"(?:指标名称|指标名|名称|称为|命名为|名为)\s*(?:为|是|:|=)?\s*"
                      r"[「“\"]?([^,;。:「」“”\"\s]{1,50})", text)
    unit = re.search(r"(?:输出单位|指标单位|单位)(?!质量)\s*(?:为|是|:|=)?\s*"
                     r"([A-Za-z%°][A-Za-z0-9%°·/^*-]*|[\u4e00-\u9fff]+(?:/[\u4e00-\u9fff]+)?)", text)
    fields = {}
    prior_pressure = (previous or {}).get("formula_unit") == "Pa" and "动压" in previous.get("formula_label", "")
    if "动压" in metric_text or ("密度" in text and prior_pressure):
        density = re.search(rf"(?:空气)?密度\s*(?:取|设为|改为|改成|调至|调到|为|=)?\s*({NUMBER})"
                            r"\s*(?:kg/m\^?3|千克/立方米|千克每立方米)", text, re.I)
        if not density and not explicit:
            if prior_pressure and "密度" not in text:
                fields["formula"] = previous["formula"]
            else:
                raise CompileError("missing_density", "请给出空气密度及单位，例如“空气密度 1.225 kg/m³”。")
        if density:
            rho = float(density.group(1))
            if not math.isfinite(rho) or rho <= 0:
                raise CompileError("invalid_density", "动压需要正的有限空气密度，单位 kg/m³。")
            fields["formula"] = f"0.5 * {rho} * low * low"
        fields.update(formula_label=previous["formula_label"] if prior_pressure else "动压", formula_unit="Pa")
    elif re.search(r"单位质量(?:的)?动能|比动能", metric_text):
        fields.update(formula="0.5 * low * low", formula_label="单位质量动能", formula_unit="J/kg")
    derived = re.search(r"公式(?!的?(?:阈值|门限|门槛))|均方根|平方|立方|开方|次方|自定义指标|新指标", metric_text)
    # Wind speed may be an input to a calculation rather than the result. Leave the
    # requested arithmetic to the model instead of binding an unrelated single layer.
    derived_wind = ("风速" in metric_text and not re.search("切变|风矢量差|单层(?:水平)?风速", metric_text)
                    and (PAIR.search(metric_text) or
                         re.search(r"(?:两|双|上下)层|风速(?:来|用于)?(?:计算|求|换算|推算)", metric_text)))
    is_formula = fields or explicit or derived or derived_wind or (label and unit)
    if not is_formula:
        return {}
    fields["metric"] = "formula"
    if explicit:
        fields["formula"] = explicit
    if label:
        fields["formula_label"] = label.group(1)
    if unit:
        fields["formula_unit"] = unit.group(1)
    if "formula" in fields:
        try:
            expr = parse_formula(fields["formula"])
        except ValueError as exc:
            raise CompileError("invalid_formula", str(exc)) from exc
        fields.update(formula=formula_text(expr), expression=expr)
        if not re.search(r"\b(?:high|dz)\b", fields["formula"]):
            fields["upper_m"] = None
    return fields


def _normalize_request(prompt, previous=None):
    text = unicodedata.normalize("NFKC", prompt).replace("–", "-").replace("—", "-").replace("−", "-")
    text = re.sub(r"(\d+(?:\.\d+)?)\s*×\s*10\s*\^?\s*([+-]\d+)", r"\1e\2", text)
    # The UI displays instrument timestamps with seconds. A minute-resolution rule can
    # consume :00, but must not reinterpret minutes and seconds as hours and minutes.
    text = re.sub(r"(?<![\d:])(\d{1,2}:\d\d):00(?![\d.])", r"\1", text)
    if re.search(r"\d:\d+:\d|\d{3,}:\d|\d:\d{3,}|\d:\d(?!\d)", text):
        raise CompileError("invalid_time", "时窗精度为分钟，请用 HH:MM 或 HH:MM:00 指定时刻。")
    text = re.sub(ZH_TIME + r"\s*[-~至到]\s*" + ZH_TIME, _zh_range, text)
    def single(match):
        period, hour, minute = match.groups()
        hour = int(hour)
        if period in ("下午", "傍晚", "晚上") and hour < 12:
            hour += 12
        return _clock(hour, 30 if minute == "半" else int((minute or "0").rstrip("分")))
    text = re.sub(ZH_TIME + r"(?=\s*(?:开始|起|以后|之后|以前|之前|结束|为止))", single, text)
    # Remove the old operand of an explicit A → B edit before extracting quantities.
    # The action and the type of B distinguish a replacement from “提高 10%”.
    for pattern in (TIME_RANGE.pattern, PAIR.pattern, HEIGHT.pattern, rf"{COUNT}\s*{POINT}",
                    rf"{TIME_AMOUNT}\s*个?(?:分钟|小时)"):
        text = re.sub(rf"(?:(?:从|由)\s*)?(?:{pattern})\s*(?={CHANGE_TO}\s*(?:{pattern}))", "", text, flags=re.I)
    text = re.sub(rf"({POINT_LABEL})\s*[从由]?\s*{COUNT}\s*(?:{POINT})?\s*(?={CHANGE_TO}\s*{COUNT})", r"\1", text)
    old_unit = rf"(?:{THRESHOLD_UNIT}|[A-Za-z%°][A-Za-z0-9%°·/^*-]*)"
    old = rf"(?:从|由|原来是|原为|为|是|:|=)?\s*-?{NUMBER}\s*(?:{old_unit})?\s*(?:,\s*)?(?:现在)?{CHANGE_TO}\s*"
    text = re.sub(rf"{THRESHOLD_LABEL}\s*{old}(?=-?{NUMBER})", "阈值 ", text, flags=re.I)
    if previous:
        # A bare edit must occupy its own clause, so a change of height or
        # continuous sample count cannot take the place of the threshold.
        unit = re.escape(_unit_key(previous.get("formula_unit", "")))
        units = rf"(?:{THRESHOLD_UNIT}|{unit})" if unit else THRESHOLD_UNIT
        end = rf"(?=-?{NUMBER}\s*(?:{units})?\s*(?:$|[,;。?]|呢|试试))"
        text = re.sub(rf"(^|[,;。])\s*(?:把|将)?\s*{old}{end}", r"\1阈值 ", text, flags=re.I)
    return text


def _prompt_bindings(prompt, previous, step_seconds):
    text = _normalize_request(prompt, previous)
    if re.search(r"(?:忽略|跳过|跨越|填补|插值).{0,5}缺测|缺测.{0,6}(?:连续|不断|继续)", text):
        raise CompileError("missing_rule", "复盘时缺测会中断连续事件，无法跨缺测计数。")
    if re.search(r"(?:不长于|不要长于|最多|不多于|至多|短于|不超过)\s*(?:连续|持续)?\s*\d+\s*(?:个|分|小时|点|时次)", text):
        raise CompileError("duration_limit", "目前只能指定最少连续点数或最短持续时间，不能限制最长时段。")
    if re.search(r"(?:夜里|夜间|白天|清晨|凌晨|晚上|上午|中午|下午|傍晚)(?!\s*\d)", text):
        raise CompileError("ambiguous_time", "请给出明确的同日时窗，例如 18:00–23:59。")
    if re.search(r"风向.{0,5}(?:为|是|等于|大于|小于|介于|范围|角度)|[东南西北]风(?:时|的)|排除.{0,6}风向", text):
        raise CompileError("direction_filter", "风向参与矢量切变计算，暂不支持按风向筛选时次。")
    if re.search(r"(?:阈值|门槛)(?:以|之)下|(?:优先|排序|倒序).{0,5}(?:展示|显示|排列|筛选)", text):
        raise CompileError("unsupported_request", "当前按时间顺序列出达到阈值的连续事件。")
    if re.search(r"导出.{0,4}(?:xlsx?|excel|pdf|word)", text, re.I):
        raise CompileError("unsupported_format", "支持单文件 HTML、值班简报和逐时次 CSV，暂不支持指定的文档格式。")
    if re.search(r"恢复默认|重置所有", text):
        raise CompileError("reset", "可在本次修订里打开原版本，或选择重新生成并写下新需求。")
    if re.search(r"昨天|明天|后天|上周|下周", text):
        raise CompileError("ambiguous_date", "请按所选观测文件给出明确日期和时段，例如 9月2日 03:00–05:00。")
    if re.search(r"(?:只|仅)(?:看|保留|显示|要|取|选).{0,6}(?:最长|最强|最大|最短|最弱|前[一二三四五六七八九十\d])", text):
        raise CompileError("unsupported_ranking", "当前生成全部达阈事件。复盘页会标示最长段，可点击该段查看观测。")
    if re.search(r"小于|低于|严格大于|大于(?!或?等于)|(?<!或)超过|>(?!=)|<", text.replace("不低于", "")):
        raise CompileError("unsupported_comparison", "当前复盘按“达到或超过（≥）”筛选。请确认采用这一口径并重述阈值。")
    if re.search(r"降水|降雨|湿度|气温|温度|气压|预测|反演|降雪|能见度|台风路径", text):
        raise CompileError("unsupported_request", "本工作台以实测风速、风向和层距为输入，可计算风速、切变和派生指标。" + EXAMPLE)
    prior_custom = (previous or {}).get("metric") == "formula"
    # Referring to an existing named quantity is not a request to redefine it.
    intent = text.replace(unicodedata.normalize("NFKC", previous["formula_label"]), "") if prior_custom else text
    targets = re.findall(r"(?:切换|换|改)(?:成|为|到|看)\s*([^,;。]+)", intent)
    target = next((part for part in reversed(targets) if re.search("切变|风矢量差|风速|风力|动压|动能", part)), "")
    metric_text = target or intent
    fields = _formula_bindings(text, previous, metric_text)
    select_builtin = not prior_custom or target or re.search(r"单层(?:水平)?风速", metric_text)
    if not fields and select_builtin and re.search("切变|风矢量差", metric_text):
        fields["metric"] = "vector_shear"
    elif not fields and select_builtin and re.search("风速|风力", metric_text):
        fields["metric"] = "wind_speed"
    metric = fields.get("metric", (previous or {}).get("metric"))
    if metric != "formula" and re.search(r"(?:阈值|至少|连续)[^\d，。]{0,6}-\s*\d", text):
        raise CompileError("invalid_binding", "阈值应为非负数，连续点数应为正整数。")

    pair = PAIR.search(text)
    heights = HEIGHT.findall(text)
    if pair and (PAIR.search(text, pair.end()) or HEIGHT.search(text[:pair.start()]) or HEIGHT.search(text[pair.end():])):
        raise CompileError("ambiguous_height", "一次只能分析一组高度，请注明唯一的下层和上层。")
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
    if times and (re.search(CLOCK, text[:times.start()]) or re.search(CLOCK, text[times.end():])):
        raise CompileError("ambiguous_time", "请为一次复盘指定唯一一段同日时窗。")
    if times:
        fields["start_time"] = _clock(*times.groups()[:2])
        fields["end_time"] = _clock(*times.groups()[2:])
    else:
        for clock in re.finditer(CLOCK, text):
            prefix = text[:clock.start()].rstrip()
            suffix = text[clock.end():].lstrip()
            if prefix.endswith(("从", "起始", "开始")) or suffix.startswith(("开始", "起", "之后", "以后")):
                fields["start_time"] = _clock(*clock.groups())
            elif prefix.endswith(("截至", "截止", "结束", "到", "至")) or suffix.startswith(("结束", "为止", "以前", "之前")):
                fields["end_time"] = _clock(*clock.groups())
            else:
                raise CompileError("ambiguous_time", "请给出开始与结束时刻，例如 03:50–04:40。")

    multiple = MIN_POINTS.search(text) or NAMED_POINTS.search(text)
    if not multiple and previous:
        multiple = re.fullmatch(rf"\s*(?:只)?(?:{CHANGE_TO})?\s*({COUNT})\s*{POINT}[。?]?\s*", text)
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
        units = THRESHOLD_UNIT
        if previous.get("formula_unit"):
            units = rf"(?:{units}|{re.escape(_unit_key(previous['formula_unit']))})"
        threshold = re.fullmatch(rf"\s*(?:把它|那|再)?(?:{CHANGE_TO})?\s*"
                                 rf"(-?{NUMBER})\s*({units})?\s*(?:呢|试试)?[。?？]?\s*", text, re.I)
    delta = DELTA.search(text)
    if delta:
        new_formula = fields.get("metric") == "formula" and fields.get("formula") != (previous or {}).get("formula")
        if not previous or metric != previous["metric"] or new_formula:
            raise CompileError("relative_threshold", "相对调整需要已有同指标的阈值，请先设置绝对阈值。")
        threshold = None
        direction, raw, unit = delta.groups()
        amount = float(raw)
        if unit == "%":
            amount *= abs(previous["threshold"]) / 100
        elif metric == "formula":
            _formula_threshold_unit(unit, text[delta.end():], previous["formula_unit"])
        elif unit:
            amount = _threshold_value(amount, unit, metric)
        if direction in ("减小", "减少", "降低", "调低", "下调"):
            amount = -amount
        fields["threshold"] = round(previous["threshold"] + amount, 12)
    if threshold:
        if re.match(r"\s*(?:×|\*|\^|[eE][+-])", text[threshold.end():]):
            raise CompileError("invalid_threshold", "请用小数或科学计数法表示阈值，例如 0.020 或 2e-2。")
        unit = threshold.group(2)
        if metric == "formula":
            declared = (fields.get("formula_unit") if fields.get("metric") == "formula"
                        else (previous or {}).get("formula_unit"))
            unit = _formula_threshold_unit(unit, text[threshold.end():], declared)
            if not declared and unit:
                fields["formula_unit"] = unit
            fields["threshold"] = float(threshold.group(1))
        elif not unit and re.match(r"\s*(?:[a-zA-Z%/]|公里|千米|摄氏|节|秒)", text[threshold.end():]):
            raise CompileError("wrong_unit", "可用阈值单位为 m/s、km/h 或 s⁻¹，请核对数值后的单位。")
        else:
            fields["threshold"] = _threshold_value(float(threshold.group(1)), unit, metric)
    if fields.get("metric") == "wind_speed":
        if pair:
            raise CompileError("ambiguous_height", "单层风速只需要一个目标高度；两层间的梯度请选风切变。")
        fields["upper_m"] = None
    title = re.search(r"(?:命名为|标题(?:改为|设为)|名为)[“「\"]([^”」\"]+)[”」\"]", text)
    if not title:
        title = re.search(r"标题(?:改为|改成|设为|换成)\s*([^,。;\n]+)", text)
    if title:
        fields["title"] = title.group(1).strip("「」“” ")
    return fields


def _threshold_value(value, unit, metric):
    unit = (unit or "").lower().replace(" ", "")
    speed_units = {"m/s", "米/秒", "米每秒", "km/h", "公里/小时", "公里每小时"}
    if unit and metric and (unit in speed_units) != (metric == "wind_speed"):
        raise CompileError("wrong_unit", "风速阈值使用 m/s，风切变阈值使用 s⁻¹，请核对指标和单位。")
    return value / 3.6 if unit in {"km/h", "公里/小时", "公里每小时"} else value


def _unit_key(unit):
    return unicodedata.normalize("NFKC", unit).replace("−", "-").replace(" ", "")


def _formula_threshold_unit(unit, tail, declared):
    # The native threshold regex can match only the prefix m/s in m/s².
    suffix = re.match(r"[A-Za-z0-9%°·/^*-]*" if unit else r"\s*[A-Za-z%°][A-Za-z0-9%°·/^*-]*", tail)
    actual = (unit or "") + (suffix.group().strip() if suffix else "")
    if declared and actual and _unit_key(actual) != _unit_key(declared):
        raise CompileError("wrong_unit", f"本指标阈值单位为 {declared}，请核对 {actual}。")
    return actual


def _verify_date(prompt, times):
    dates = {str(t)[:10] for t in times if re.match(r"\d{4}-\d\d-\d\d", str(t))}
    requested = re.findall(r"(?:(\d{4})[-年])?(\d{1,2})月(\d{1,2})[日号]", prompt)
    requested += re.findall(r"(\d{4})-(\d{2})-(\d{2})", prompt)
    requested += re.findall(r"(?<![\d/])(?:(\d{4})/)?(\d{1,2})/(\d{1,2})(?=\s*(?:[日号的]|数据|测风|廓线))", prompt)
    for year, month, day in requested:
        tail = f"-{int(month):02d}-{int(day):02d}"
        if len(dates) != 1 or not next(iter(dates)).endswith((year or "") + tail):
            raise CompileError("dataset_date", "需求日期与当前数据范围不一致，请先选择对应日期的廓线数据集。")


def sample_interval(bundle):
    declared = bundle.get("step_sec") or bundle.get("stats", {}).get("step_sec")
    synthetic_builtin = bundle.get("origin") == "builtin" and bundle.get("meta", {}).get("synthetic")
    if declared and declared > 0 and not synthetic_builtin:
        return declared
    stamps = []
    for value in bundle.get("times", []):
        try:
            stamps.append(datetime.fromisoformat(payload.parse_time(value)).timestamp())
        except (ValueError, OverflowError, OSError):
            stamps.append(None)
    steps = sorted(b - a for a, b in zip(stamps, stamps[1:]) if a is not None and b is not None and b > a)
    return steps[(len(steps) - 1) // 2] if steps else declared


def validate_spec(spec, heights=None):
    if not isinstance(spec, dict):
        raise ValueError("应用 spec 应为对象。")
    custom = spec.get("metric") == "formula"
    if set(spec) != (set(LABELS) | (set(FORMULA_FIELDS) if custom else set())):
        raise ValueError("应用字段应完整且仅包含 " + "、".join(LABELS) + "。")
    if not isinstance(spec["title"], str) or not spec["title"].strip() or len(spec["title"]) > 100:
        raise ValueError("应用名称应为 1–100 字。")
    if not isinstance(spec["metric"], str) or (spec["metric"] not in TITLES and not custom):
        raise ValueError("支持的指标为 vector_shear、wind_speed 和 formula。")
    if custom:
        for key in ("formula_label", "formula_unit"):
            if not isinstance(spec[key], str) or not spec[key].strip() or len(spec[key]) > 80:
                raise ValueError("请给出简短明确的" + FORMULA_FIELDS[key] + "。")
        if parse_formula(spec["formula"]) != spec["expression"]:
            raise ValueError("公式与解析后的表达式不一致。")
        if spec["upper_m"] is None and re.search(r"\b(?:high|dz)\b", spec["formula"]):
            raise ValueError("公式读取 high 或 dz，请指定两个真实高度层。")
    for key in ("threshold", "lower_m", "upper_m"):
        if key == "upper_m" and spec["metric"] == "wind_speed":
            if spec[key] is not None:
                raise ValueError("单层风速的 upper_m 为 null。")
            continue
        if key == "upper_m" and custom and spec[key] is None:
            continue
        val = spec[key]
        if (type(val) not in (int, float) or not abs(val) <= sys.float_info.max or
                (val < 0 and not (custom and key == "threshold"))):
            raise ValueError(LABELS[key] + "需要有限非负数值。")
        if key != "threshold" and heights is not None and val not in heights:
            nearby = sorted(heights, key=lambda h: abs(h - val))[:3]
            raise ValueError(f"当前廓线没有 {val:g} m，高度可选 " + "、".join(f"{h:g} m" for h in sorted(nearby)) + "。")
    if spec["upper_m"] is not None and spec["upper_m"] <= spec["lower_m"]:
        raise ValueError("上层高度必须大于下层高度。")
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
        for key in FORMULA_FIELDS:
            spec.pop(key, None)
    if previous and previous["metric"] == "formula" and fields.get("metric") == "formula":
        if _unit_key(fields.get("formula_unit", previous["formula_unit"])) != _unit_key(previous["formula_unit"]):
            spec.pop("threshold", None)
            if "formula_label" not in fields:
                spec.pop("formula_label", None)
        if "formula_label" in fields and spec["title"] == previous["formula_label"] + "事件复盘":
            spec.pop("title")
        if "formula" not in fields and fields.get("formula_label", previous["formula_label"]) != previous["formula_label"]:
            spec.pop("formula", None)
            spec.pop("expression", None)
    spec.update(fields)
    if spec.get("metric") in TITLES:
        spec.setdefault("title", TITLES[spec["metric"]])
    required = ["metric", "lower_m", "threshold"]
    if spec.get("metric") == "vector_shear":
        required.append("upper_m")
    if spec.get("metric") == "formula":
        required += ["formula_label", "formula_unit", "formula", "expression"]
        spec.setdefault("upper_m", None)
        if spec.get("formula_label"):
            spec.setdefault("title", spec["formula_label"] + "事件复盘")
    missing = [(LABELS.get(key) or FORMULA_FIELDS[key]) for key in required if spec.get(key) is None]
    if missing:
        raise ValueError("请补充" + "、".join(missing) + "。" + EXAMPLE)
    return spec


def _model_messages(prompt, previous, heights, step_seconds, fields):
    # Small local models often copy the shape of the example, especially upper_m
    # and the entry point. Pick the correct interface, using unrelated sample inputs.
    metric = fields.get("metric") or (previous or {}).get("metric") or "vector_shear"
    template = {"title": TITLES.get(metric, "示例指标复盘"), "metric": metric,
                "lower_m": 50, "upper_m": 80, "threshold": 0.02, "min_samples": 1,
                "start_time": "", "end_time": ""}
    if metric == "wind_speed":
        template.update(upper_m=None, threshold=5)
    elif metric == "formula":
        paired = fields.get("upper_m", (previous or {}).get("upper_m")) is not None
        template.update(upper_m=80 if paired else None, threshold=4, formula_unit="m/s",
                        formula_label="示例指标", formula="0.8 * low + 0.2 * high" if paired else "1.1 * low")
    example = emit_source(template)
    instruction = (
        "你是气象复盘应用代码生成器。只输出一个 ES module，遵守示例的 import、export 与 run 函数。"
        "两层水平风矢量切变为 vector_shear，阈值 s⁻¹；"
        "单层风速为 wind_speed，阈值 m/s 且 upper_m 为 null。比较采用 ≥。"
        "实际高度必须精确存在。时窗可空，非空使用 HH:MM，最少连续样本数默认为 1。"
        "如果有上一版，保留用户未要求变化的参数。更换指标必须使用相应量纲的阈值。"
        "若需求是由实测风速派生的新指标，请亲自编写 metric:'formula' 应用。spec 额外填写"
        " formula_label、formula_unit，名称与单位须来自问题或已知物理量。可省略 formula 和 expression，由编译器生成。"
        "在 spec 后生成 export function metric(low, high, dz) { return 算术表达式; }，"
        "再生成 export function run(bundle) { return analyze(bundle, spec, metric); }。"
        "low、high 为两层实际水平风速(m/s)，dz 为高度差(m)。单层仅用 low 且 upper_m=null。"
        "表达式支持有限数值、+ - * / 括号、一元负号、Math.abs/sqrt/hypot/min/max。"
        "只返回一条 return，不声明其他变量，不使用幂运算；平方使用 x * x。"
        "如提供了须保持的公式请保留其运算顺序。参数使用双引号严格 JSON。"
        "缺少必要输入或无法满足需求时只返回“无法生成：”加具体原因，禁止编造参数。\n"
        "示例代码（数值仅供语法示例）\n" + example
    )
    # Large radar files include hundreds of gates. Keep the exact requested/nearby
    # gates in context; validate the answer against the full gate list after inference.
    mentioned = [float(m.group(1)) for m in HEIGHT.finditer(unicodedata.normalize("NFKC", prompt))]
    for pair in PAIR.finditer(unicodedata.normalize("NFKC", prompt).replace("–", "-")):
        mentioned.extend(map(float, pair.groups()))
    if previous:
        mentioned.extend(x for x in (previous["lower_m"], previous["upper_m"]) if x is not None)
    if len(heights) > 40:
        nearby = {h for target in mentioned for h in sorted(heights, key=lambda x: abs(x - target))[:3]}
        available = {"节选": sorted(nearby | set(heights[:3]) | set(heights[-2:])), "总层数": len(heights)}
    else:
        available = heights
    bindings = {k: v for k, v in fields.items() if k not in ("formula", "expression")}
    request = {"需求": prompt, "上版": previous, "可用实际高度_m": available, "采样间隔_秒": step_seconds,
               "必须保持的参数": bindings}
    if fields.get("formula"):
        request["metric 函数的 return 表达式"] = fields["formula"]
    return [{"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]


def _check(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def compile_app(prompt, bundle, previous=None, *, local_only=False):
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2000:
        raise CompileError("invalid_prompt", "需求应为 1–2000 字。")
    heights = bundle.get("heights") or []
    if bundle.get("kind") != "dbs" or not heights or not bundle.get("metrics", {}).get("wind"):
        raise CompileError("dataset_kind", "请先选择带风速和实际高度层的廓线数据集。")
    if previous is not None:
        validate_spec(previous)
    _verify_date(prompt, bundle.get("times", []))
    step_seconds = sample_interval(bundle)
    fields = _prompt_bindings(prompt, previous, step_seconds)
    ready, reason = (False, "已选择本地规则。") if local_only else agent.llm_ready()
    checks = []
    source, model, mode, notice = "", "", "local", ""
    if ready:
        messages = _model_messages(prompt, previous, heights, step_seconds, fields)
        for attempt in (1, 2):
            label = f"模型生成 · 第 {attempt} 轮"
            try:
                response = agent.call_llm(messages, timeout=48)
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
                if previous and fields and (fields.get("metric") != "formula" or "formula" in fields):
                    expected = local_spec(fields, previous)
                for key, value in expected.items():
                    if (key == "formula_unit" and fields.get("metric") == "formula" and
                            _unit_key(spec.get(key, "")) == _unit_key(value)):
                        continue
                    if spec.get(key) != value:
                        label_name = LABELS.get(key) or FORMULA_FIELDS[key]
                        raise ValueError(f"{label_name}应为 {value}，模型生成了 {spec.get(key)}。")
                detail = "自定义 metric 函数通过算术语法、观测变量和运行入口校验。" if spec["metric"] == "formula" else "ES 模块语法、组件绑定和参数通过校验。"
                checks.append(_check(label, "passed", detail))
                source, mode = program, "model"
                break
            except CompileError:
                raise
            except ValueError as exc:
                notice = str(exc)
                checks.append(_check(label, "failed", notice))
                messages.extend([{"role": "assistant", "content": candidate},
                                 {"role": "user", "content": "编译错误：" + notice + " 请修正后返回完整模块。"}])
    if not source:
        mode = "local_fallback" if ready else "local"
        if fields.get("metric") == "formula" and "formula" not in fields:
            raise CompileError("formula_required", "这次需求要生成新的计算公式。请启用可用的模型，或给出指标名、单位和使用 low/high/dz 的显式公式。"
                               + ((" 模型诊断：" + notice) if notice else ""))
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
    return _compiled(spec, source, mode, model, checks, notice, previous)


def retune(bundle, previous, parameters):
    """Direct manipulation uses validated bindings without asking a model to reinterpret a number."""
    validate_spec(previous)
    allowed = {"lower_m", "upper_m", "threshold", "min_samples", "start_time", "end_time"}
    if not isinstance(parameters, dict) or not parameters or set(parameters) - allowed:
        raise ValueError("对照实验仅可修改高度、阈值、连续点数和时窗。")
    spec = dict(previous, **parameters)
    if (spec["upper_m"] is None) != (previous["upper_m"] is None):
        raise ValueError("对照实验必须保留指标原有的高度层数。")
    if bundle.get("kind") != "dbs" or not (bundle.get("metrics") or {}).get("wind"):
        raise ValueError("请选择带风速矩阵的 DBS 数据。")
    if spec["metric"] == "vector_shear" and not bundle["metrics"].get("dir"):
        raise ValueError("矢量风切变需要风向。")
    validate_spec(spec, bundle["heights"])
    source = emit_source(spec)
    read_source(source)
    checks = [_check("对照实验", "passed", "保留原指标和函数，在当前数据上核对实际层高、阈值与时窗。"),
              _check("本地编译", "passed", "已重新绑定计算模块并回读源码。")]
    return _compiled(spec, source, "tuned", "", checks, "手动参数试算，未请求模型。", previous)


def _compiled(spec, source, mode, model, checks, notice, previous):
    shown_fields = dict(LABELS, formula_label="指标名称", formula_unit="指标单位", formula="计算公式")
    changes = [{"field": key, "label": label, "before": previous.get(key), "after": spec.get(key)}
               for key, label in shown_fields.items() if previous and previous.get(key) != spec.get(key)]
    return {"spec": spec, "source": source, "mode": mode, "model": model,
            "checks": checks, "changes": changes, "notice": notice}
