"""将已保存的工坊指标作为数值组件使用。只接收声明式参数，不导入或解释用户提供的代码。"""

from __future__ import annotations

import math
import operator
from datetime import datetime

import studio

COMPONENT = "studio-metric"
OPS = {
    "+": operator.add, "-": operator.sub, "*": operator.mul, "neg": operator.neg,
    "abs": abs, "sqrt": math.sqrt, "hypot": math.hypot,
    "min": lambda *args: min(args), "max": lambda *args: max(args),
}


def validate(params):
    if not isinstance(params, dict) or set(params) != {"version", "spec"}:
        raise ValueError("工坊指标需要版本号与完整的指标定义。")
    if type(params["version"]) is not int or not 1 <= params["version"] <= 2**53 - 1:
        raise ValueError("工坊指标的版本号应为正整数。")
    studio.validate_spec(params["spec"])


def _divide(a, b):
    # 与 JS 一致，允许 min/max 等外层运算消掉一个无穷大。
    if b:
        return a / b
    if not a or math.isnan(a):
        return math.nan
    return math.copysign(math.inf, a * math.copysign(1, b))


def _formula(tree):
    variables = set()

    def visit(expr):
        if isinstance(expr, str):
            variables.add(expr)
            return lambda data: data[expr]
        if not isinstance(expr, list):
            return lambda data: float(expr)
        op, *args = expr
        fn = _divide if op == "/" else OPS[op]
        parts = [visit(arg) for arg in args]

        def apply(data):
            values = [f(data) for f in parts]
            if op in ("min", "max") and any(math.isnan(v) for v in values):
                return math.nan
            if op == "sqrt" and values[0] < 0:
                return math.nan
            return fn(*values)

        return apply

    evaluate = visit(tree)
    return lambda data: evaluate(data) if all(data[v] is not None for v in variables) else None


def _read(matrix, i, j):
    if j is None or i >= len(matrix) or j >= len(matrix[i]):
        return None
    value = matrix[i][j]
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if math.isfinite(value) and 0 <= value != 999 else None


def _measure(bundle, spec):
    heights = bundle["heights"]
    wind = bundle["metrics"].get("wind") or []
    directions = bundle["metrics"].get("dir") or []
    low = heights.index(spec["lower_m"])
    high = heights.index(spec["upper_m"]) if spec["upper_m"] is not None else None
    dz = heights[high] - heights[low] if high is not None else None
    if spec["metric"] == "wind_speed":
        return lambda i: _read(wind, i, low)
    if spec["metric"] == "formula":
        calculate = _formula(spec["expression"])
        return lambda i: calculate({"low": _read(wind, i, low), "high": _read(wind, i, high), "dz": dz})

    return lambda i: _shear(wind, directions, i, low, high, dz)


def _shear(wind, directions, i, low, high, dz):
    a, b = _read(wind, i, low), _read(wind, i, high)
    if a is None or b is None:
        return None
    da = _read(directions, i, low) if a else 0
    db = _read(directions, i, high) if b else 0
    if da is None or db is None or max(da, db) > 360:
        return None
    angle = abs(db - da)
    cross = 2 * math.sqrt(a * b) * math.sin(min(angle, 360 - angle) * math.pi / 360)
    return math.hypot(b - a, cross) / dz



def shear_map(bundle):
    """相邻实测层的矢量切变，与任意双层指标使用相同的观测和缺测规则。"""
    heights = bundle.get("heights") or []
    wind = bundle.get("metrics", {}).get("wind") or []
    directions = bundle.get("metrics", {}).get("dir") or []
    if len(heights) < 2 or not directions or not wind:
        return {"status": "skipped", "message": "请提供有风速和风向的两层以上 DBS 廓线。"}
    count = 0
    peak = None
    for i, time in enumerate(bundle["times"]):
        for j in range(len(heights) - 1):
            dz = heights[j + 1] - heights[j]
            if dz <= 0:
                continue
            value = _shear(wind, directions, i, j, j + 1, dz)
            if value is not None and math.isfinite(value):
                count += 1
                if peak is None or value > peak["value"]:
                    peak = {"value": value, "time": time, "pair_m": heights[j:j + 2]}
    return {"status": "ok" if count else "empty", "points": count, "peak": peak, "unit": "s⁻¹"}


def run(bundle, params):
    """在上游实际保留的层上运行。输出按原文件行号标记的事件，缺测或时间跳跃断段。"""
    spec = params["spec"]
    if bundle.get("kind") != "dbs" or not bundle.get("metrics", {}).get("wind"):
        return {"status": "skipped", "message": "此指标需要带风速的 DBS 廓线。"}
    missing = [z for z in (spec["lower_m"], spec["upper_m"]) if z is not None and z not in bundle["heights"]]
    if missing:
        return {"status": "skipped", "message": "输入缺少 " + "、".join(f"{z:g} m" for z in missing)
                + "，请核对数据和上游高度筛选。"}
    if spec["metric"] == "vector_shear" and not bundle["metrics"].get("dir"):
        return {"status": "skipped", "message": "输入缺少风向，无法计算矢量风切变。"}
    measure = _measure(bundle, spec)
    start, end = spec["start_time"] or "00:00", spec["end_time"] or "23:59"
    step = studio.sample_interval(bundle)
    unit = spec.get("formula_unit", "s⁻¹" if spec["metric"] == "vector_shear" else "m/s")
    spans = []
    valid = hits = eligible = 0
    peak = last_hit = None
    for index, time in enumerate(bundle["times"]):
        try:
            stamp = datetime.fromisoformat("1970-01-01T" + time if time[2:3] == ":" else time)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"第 {index + 1} 条观测时间无效，请检查廓线。") from exc
        if not start <= stamp.strftime("%H:%M") <= end:
            continue
        eligible += 1
        value = measure(index)
        if value is None or not math.isfinite(value):
            continue
        valid += 1
        if peak is None or value > peak:
            peak = value
        if value < spec["threshold"]:
            continue
        hits += 1
        if (last_hit and step and spans[-1][1] + 1 == index and
                (stamp - last_hit).total_seconds() == step):
            spans[-1][1] = index
        else:
            spans.append([index, index])
        last_hit = stamp
    spans = [span for span in spans if span[1] - span[0] + 1 >= spec["min_samples"]]
    return {
        "status": "ok" if valid else "empty", "version": params["version"],
        "label": spec.get("formula_label", spec["title"]), "unit": unit,
        "threshold": spec["threshold"], "operator": "≥", "valid": valid, "eligible": eligible,
        "hits": hits if valid else None, "events": len(spans) if valid else None,
        "spans": spans, "peak": peak,
    }
