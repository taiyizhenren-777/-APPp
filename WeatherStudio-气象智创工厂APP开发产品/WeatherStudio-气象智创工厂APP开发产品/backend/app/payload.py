"""数据载荷的公共处理：缺测判断、时间解析、统计计算。"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

MISSING_VALUES = {999.0, -999.0}
TIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y%m%d%H%M%S",
    "%Y%m%d",
)


def is_missing(value, extra_tokens=None) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        text = value.strip()
        if extra_tokens and text in extra_tokens:
            return True
        if text == "" or text.lower() in ("nan", "null", "none", "na", "n/a"):
            return True
        try:
            number = float(text)
        except ValueError:
            return True
        return is_missing(number, extra_tokens)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return True
    return not math.isfinite(number) or number in MISSING_VALUES or number <= -999


def to_number(value):
    if is_missing(value):
        return 999.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 999.0
    return number


def excel_serial_to_datetime(serial: float) -> datetime:
    return datetime(1899, 12, 30) + timedelta(days=float(serial))


def parse_time(value):
    """把各种时间写法转成 `YYYY-MM-DD HH:MM:SS`；失败则原样返回。"""
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        number = None
    if number is not None and 20000 <= number <= 80000:
        return excel_serial_to_datetime(number).strftime("%Y-%m-%d %H:%M:%S")
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    # 兼容 “2026-09-02 00:00:00.000”
    if "." in text:
        head = text.split(".", 1)[0]
        for fmt in TIME_FORMATS:
            try:
                return datetime.strptime(head, fmt).strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
    return text


def time_key(value: str) -> datetime:
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime(1970, 1, 1)


def infer_step(times) -> int:
    if len(times) < 2:
        return 0
    diffs = []
    previous = time_key(times[0])
    for item in times[1:]:
        current = time_key(item)
        delta = int((current - previous).total_seconds())
        if delta > 0:
            diffs.append(delta)
        previous = current
    if not diffs:
        return 0
    diffs.sort()
    # Match the studio engines' lower median. One missed sample must not make
    # 00:00 → 00:10 → 00:30 look like a regular 20-minute sequence.
    return diffs[(len(diffs) - 1) // 2]


def primary_metric(payload: dict) -> str | None:
    metrics = payload.get("metrics") or {}
    if "wind" in metrics:
        return "wind"
    return next(iter(metrics), None)


def compute_stats(payload: dict) -> dict:
    kind = payload.get("kind")
    times = payload.get("times") or []
    stats = {
        "rows": len(times),
        "cols": 0,
        "time_start": times[0] if times else "",
        "time_end": times[-1] if times else "",
        "step_sec": infer_step(times),
        "height_min": None,
        "height_max": None,
        "missing_rate": 0.0,
        "missing": 0,
        "total": 0,
    }

    if kind == "dbs":
        heights = payload.get("heights") or []
        stats["cols"] = len(heights)
        stats["height_min"] = heights[0] if heights else None
        stats["height_max"] = heights[-1] if heights else None
        wind = (payload.get("metrics") or {}).get("wind") or []
        total = sum(len(row) for row in wind)
        missing = sum(1 for row in wind for value in row if is_missing(value))
        stats["total"] = total
        stats["missing"] = missing
        stats["missing_rate"] = round(missing / total, 4) if total else 0.0
        values = [float(v) for row in wind for v in row if not is_missing(v)]
        stats["wind_mean"] = round(sum(values) / len(values), 2) if values else None
        stats["wind_max"] = round(max(values), 2) if values else None
    elif kind == "scan":
        azimuths = payload.get("azimuths") or []
        gates = payload.get("gates") or []
        stats["cols"] = len(gates)
        stats["height_min"] = gates[0] if gates else None
        stats["height_max"] = gates[-1] if gates else None
        wind = (payload.get("metrics") or {}).get("wind") or []
        total = sum(len(row) for row in wind)
        missing = sum(1 for row in wind for value in row if is_missing(value))
        stats["total"] = total
        stats["missing"] = missing
        stats["missing_rate"] = round(missing / total, 4) if total else 0.0
        stats["rows"] = len(azimuths)
    elif kind == "series":
        series = payload.get("series") or {}
        stats["cols"] = len(series)
        total = 0
        missing = 0
        for values in series.values():
            total += len(values)
            missing += sum(1 for value in values if is_missing(value))
        stats["total"] = total
        stats["missing"] = missing
        stats["missing_rate"] = round(missing / total, 4) if total else 0.0
    return stats


def compact(payload: dict) -> dict:
    """去掉内部辅助字段后落盘。"""
    return {key: value for key, value in payload.items() if not key.startswith("_")}
