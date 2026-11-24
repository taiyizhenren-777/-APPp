"""CSV / Excel / JSON 解析与列映射。"""

from __future__ import annotations

import csv
import io
import json
import os
import re

import payload as P
import xlsx_lite


class ParseError(Exception):
    pass


def decode_bytes(raw: bytes):
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8(replace)"


def detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:12])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        counts = {sep: sample.count(sep) for sep in (",", ";", "\t", "|")}
        best = max(counts, key=counts.get)
        return best if counts[best] else ","


def _clean_rows(rows):
    cleaned = []
    for row in rows:
        cells = [("" if cell is None else str(cell)).strip() for cell in row]
        if any(cells):
            cleaned.append(cells)
    return cleaned


def read_rows(path: str, limit=None):
    """返回 (rows, encoding, delimiter)。rows[0] 是表头。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        rows = _clean_rows(xlsx_lite.read_xlsx(path))
        if limit:
            rows = rows[: limit + 1]
        return rows, "xlsx", ""
    if ext == ".json":
        with open(path, "r", encoding="utf-8-sig") as fh:
            obj = json.load(fh)
        rows, _headers = _json_rows(obj)
        if limit:
            rows = rows[: limit + 1]
        return rows, "json", ""
    with open(path, "rb") as fh:
        raw = fh.read()
    text, encoding = decode_bytes(raw)
    delimiter = detect_delimiter(text)
    rows = []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    for index, row in enumerate(reader):
        rows.append(row)
        if limit and index >= limit:
            break
    return _clean_rows(rows), encoding, delimiter


def _json_rows(obj):
    if isinstance(obj, list):
        if not obj:
            raise ParseError("JSON 数组为空")
        if isinstance(obj[0], dict):
            headers = []
            for item in obj:
                for key in item.keys():
                    if key not in headers:
                        headers.append(key)
            rows = [headers]
            for item in obj:
                rows.append([item.get(key, "") for key in headers])
            return _clean_rows(rows), headers
        rows = [["value"]] + [[item] for item in obj]
        return _clean_rows(rows), ["value"]
    if isinstance(obj, dict):
        if "headers" in obj and "rows" in obj:
            rows = [list(obj["headers"])] + [list(r) for r in obj["rows"]]
            return _clean_rows(rows), list(obj["headers"])
        raise ParseError("JSON 需为对象数组，或 {headers, rows} 结构，或规范化数据集")
    raise ParseError("无法识别的 JSON 结构")


def parse_height(text: str) -> float:
    match = re.search(r"-?\d+(?:\.\d+)?", str(text))
    if not match:
        raise ParseError("无法从表头识别高度：%r" % text)
    return float(match.group())


def looks_like_time(text) -> bool:
    value = str(text or "").strip()
    return bool(re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", value)) or bool(
        re.match(r"^\d{8}$", value)
    ) or bool(re.match(r"^\d{4}-\d{2}-\d{2}T", value))


def col_index(headers, spec, name: str) -> int:
    if isinstance(spec, int):
        if 0 <= spec < len(headers):
            return spec
        raise ParseError("%s 列索引越界：%r" % (name, spec))
    text = str(spec or "").strip()
    if text.isdigit():
        index = int(text)
        if 0 <= index < len(headers):
            return index
        raise ParseError("%s 列索引越界：%r" % (name, spec))
    if text in headers:
        return headers.index(text)
    raise ParseError("找不到%s列：%r" % (name, text))


def _numeric_columns(headers, rows):
    result = []
    for index in range(len(headers)):
        values = [row[index] for row in rows[:8] if index < len(row) and str(row[index]).strip()]
        numeric = 0
        for value in values:
            try:
                float(value)
                numeric += 1
            except ValueError:
                pass
        if values and numeric >= max(1, len(values) - 1):
            result.append(index)
    return result


def suggest(headers, rows):
    lowered = [str(item).strip().lower() for item in headers]
    azimuth = next((i for i, h in enumerate(lowered)
                    if "azimuth" in h or "方位" in h or "角度" in h), None)
    distance = next((i for i, h in enumerate(lowered)
                     if "distance" in h or "距离" in h or "range" in h or "gate" in h), None)
    if azimuth is not None and distance is not None:
        value = next((i for i in range(len(headers)) if i not in (azimuth, distance)), 0)
        return {"kind": "scan", "mapping": {
            "azimuth_col": headers[azimuth],
            "distance_col": headers[distance],
            "value_col": headers[value],
        }}

    time_col = next((i for i, h in enumerate(lowered)
                     if "time" in h or "时间" in h or "date" in h or "日期" in h), None)
    if time_col is None and rows and looks_like_time(rows[0][0] if rows[0] else ""):
        time_col = 0
    if time_col is None:
        return {"kind": "series", "mapping": {"time_col": 0}}

    heights = []
    try:
        for index in range(len(headers)):
            if index == time_col:
                continue
            heights.append(parse_height(headers[index]))
    except ParseError:
        heights = []
    if heights and len(heights) == len(headers) - 1 and len(heights) >= 2:
        return {"kind": "dbs_wide", "mapping": {"time_col": headers[time_col], "metric": "wind"}}

    return {"kind": "series", "mapping": {
        "time_col": headers[time_col],
        "value_cols": [headers[i] for i in range(len(headers)) if i != time_col][:8],
    }}


def preview_file(path: str) -> dict:
    rows, encoding, delimiter = read_rows(path, limit=12)
    if not rows:
        raise ParseError("文件没有可读取的内容")
    headers = rows[0]
    sample = rows[1:7]
    size = os.path.getsize(path)
    total = -1
    if size < 8 * 1024 * 1024:
        total = max(0, len(read_rows(path)[0]) - 1)
    suggestion = suggest(headers, sample)
    return {
        "filename": os.path.basename(path),
        "size": os.path.getsize(path),
        "encoding": encoding,
        "delimiter": delimiter or "(Excel)",
        "headers": headers,
        "sample": sample,
        "total_rows": total,
        "suggested": suggestion,
    }


def _metric_matrix(rows, time_idx, height_indices):
    times = []
    matrix = []
    for row in rows:
        time_value = row[time_idx] if time_idx < len(row) else ""
        times.append(P.parse_time(time_value))
        matrix.append([P.to_number(row[i]) if i < len(row) else 999.0 for i in height_indices])
    return times, matrix


def parse_dbs_wide(rows, mapping):
    headers = rows[0]
    data = rows[1:]
    time_idx = col_index(headers, mapping.get("time_col", 0), "时间")
    height_indices = [i for i in range(len(headers)) if i != time_idx]
    if not height_indices:
        raise ParseError("没有可用于高度层的列")
    heights = []
    for index in height_indices:
        heights.append(parse_height(headers[index]))
    order = sorted(range(len(heights)), key=lambda k: heights[k])
    heights = [heights[k] for k in order]
    height_indices = [height_indices[k] for k in order]

    times, matrix = _metric_matrix(data, time_idx, height_indices)
    if len(times) != len(matrix):
        raise ParseError("时间列与数据行数不一致")
    # 按时间升序（时间可解析时）
    pairs = list(zip(times, matrix))
    pairs.sort(key=lambda item: P.time_key(item[0]))
    times = [item[0] for item in pairs]
    matrix = [item[1] for item in pairs]
    metric = str(mapping.get("metric") or "wind")
    payload = {
        "schema": 1,
        "kind": "dbs",
        "layout": "wide",
        "times": times,
        "heights": heights,
        "metrics": {metric: matrix},
        "series": {},
        "obtainRates": [],
        "meta": {"synthetic": False, "source": "import", "metric": metric},
    }
    payload["stats"] = P.compute_stats(payload)
    return payload


def parse_dbs_long(rows, mapping):
    headers = rows[0]
    data = rows[1:]
    time_idx = col_index(headers, mapping.get("time_col", 0), "时间")
    height_idx = col_index(headers, mapping.get("height_col", 1), "高度")
    value_idx = col_index(headers, mapping.get("value_col", 2), "数值")

    pivot = {}
    for row in data:
        if len(row) <= max(time_idx, height_idx, value_idx):
            continue
        time_value = P.parse_time(row[time_idx])
        try:
            height_value = float(row[height_idx])
        except ValueError:
            continue
        pivot.setdefault(time_value, {})[height_value] = P.to_number(row[value_idx])
    if not pivot:
        raise ParseError("没有解析出有效的数据行")
    times = sorted(pivot.keys(), key=P.time_key)
    heights = sorted({height for values in pivot.values() for height in values})
    matrix = [[pivot.get(time, {}).get(height, 999.0) for height in heights] for time in times]
    metric = str(mapping.get("metric") or "wind")
    payload = {
        "schema": 1,
        "kind": "dbs",
        "layout": "long",
        "times": times,
        "heights": heights,
        "metrics": {metric: matrix},
        "series": {},
        "obtainRates": [],
        "meta": {"synthetic": False, "source": "import", "metric": metric},
    }
    payload["stats"] = P.compute_stats(payload)
    return payload


def parse_scan(rows, mapping):
    headers = rows[0]
    data = rows[1:]
    azimuth_idx = col_index(headers, mapping.get("azimuth_col", 0), "方位角")
    distance_idx = col_index(headers, mapping.get("distance_col", 1), "距离")
    value_idx = col_index(headers, mapping.get("value_col", 2), "数值")

    grid = {}
    azimuths = set()
    gates = set()
    for row in data:
        if len(row) <= max(azimuth_idx, distance_idx, value_idx):
            continue
        try:
            azimuth = float(row[azimuth_idx])
            gate = float(row[distance_idx])
        except ValueError:
            continue
        azimuths.add(azimuth)
        gates.add(gate)
        grid.setdefault(azimuth, {})[gate] = P.to_number(row[value_idx])
    if not grid:
        raise ParseError("没有解析出有效的扫描数据")
    azimuth_list = sorted(azimuths)
    gate_list = sorted(gates)
    matrix = [[grid.get(a, {}).get(g, 999.0) for g in gate_list] for a in azimuth_list]
    payload = {
        "schema": 1,
        "kind": "scan",
        "pitch": float(mapping.get("pitch") or 0),
        "time": str(mapping.get("time") or ""),
        "azimuths": azimuth_list,
        "gates": gate_list,
        "times": [],
        "metrics": {"wind": matrix},
        "meta": {"synthetic": False, "source": "import"},
    }
    payload["stats"] = P.compute_stats(payload)
    return payload


def parse_series(rows, mapping):
    headers = rows[0]
    data = rows[1:]
    time_idx = col_index(headers, mapping.get("time_col", 0), "时间")
    specs = mapping.get("value_cols") or []
    if isinstance(specs, str):
        specs = [item.strip() for item in specs.split(",") if item.strip()]
    if not specs:
        specs = [headers[i] for i in _numeric_columns(headers, data) if i != time_idx][:8]
    value_indices = [col_index(headers, spec, "数值") for spec in specs]
    if not value_indices:
        raise ParseError("没有可用的数值列")
    times = []
    series = {headers[index]: [] for index in value_indices}
    for row in data:
        if len(row) <= time_idx:
            continue
        times.append(P.parse_time(row[time_idx]))
        for index in value_indices:
            series[headers[index]].append(P.to_number(row[index]) if index < len(row) else 999.0)
    payload = {
        "schema": 1,
        "kind": "series",
        "times": times,
        "metrics": {},
        "series": series,
        "meta": {"synthetic": False, "source": "import"},
    }
    payload["stats"] = P.compute_stats(payload)
    return payload


PARSERS = {
    "dbs_wide": parse_dbs_wide,
    "dbs_long": parse_dbs_long,
    "scan": parse_scan,
    "series": parse_series,
}


def parse_file(path: str, kind: str, mapping: dict | None = None) -> dict:
    mapping = mapping or {}
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8-sig") as fh:
            obj = json.load(fh)
        if isinstance(obj, dict) and obj.get("kind") in ("dbs", "scan", "series") and "metrics" in obj:
            if "stats" not in obj:
                obj["stats"] = P.compute_stats(obj)
            return obj
    rows, _encoding, _delimiter = read_rows(path)
    if not rows:
        raise ParseError("文件没有可读取的内容")
    if kind not in PARSERS:
        raise ParseError("不支持的数据类型：%s" % kind)
    return PARSERS[kind](rows, mapping)