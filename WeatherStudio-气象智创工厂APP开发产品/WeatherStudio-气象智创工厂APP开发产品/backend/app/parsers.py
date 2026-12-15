"""CSV / Excel / JSON 解析与列映射。"""

from __future__ import annotations

import csv
import io
import json
import math
from datetime import datetime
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
        obj = _load_json(path)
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


def _load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return json.load(fh, parse_constant=lambda v: None)
    except (ValueError, RecursionError) as exc:
        raise ParseError("请使用有效的 UTF-8 JSON 文件") from exc


def _json_rows(obj):
    if isinstance(obj, list):
        if not obj:
            raise ParseError("JSON 数组为空")
        if isinstance(obj[0], dict):
            headers = []
            for item in obj:
                if not isinstance(item, dict):
                    raise ParseError("JSON 表格每行应为对象")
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
            if not isinstance(obj["headers"], list) or not isinstance(obj["rows"], list) or not all(
                    isinstance(r, list) for r in obj["rows"]):
                raise ParseError("JSON 表头和行应为数组")
            rows = [list(obj["headers"])] + [list(r) for r in obj["rows"]]
            return _clean_rows(rows), list(obj["headers"])
        raise ParseError("JSON 需为对象数组，或 {headers, rows} 结构，或规范化数据集")
    raise ParseError("无法识别的 JSON 结构")


def parse_height(text: str) -> float:
    # In ws-127m the hyphen delimits the field name. A leading minus still means
    # a negative height and must be rejected like long-table and JSON inputs.
    header = re.sub(r"(?<=[A-Za-z\u4e00-\u9fff])-(?=\d)", "_", str(text).replace("−", "-"))
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*(km|cm|mm|ft|公里|千米|厘米|毫米|英尺)?", header, re.I)
    if not match:
        raise ParseError("无法从表头识别高度：%r" % text)
    if match[2]:
        raise ParseError("宽表里的高度需以米为单位：%s" % text)
    return _profile_height(match[1])


def _direction_header(header):
    return bool(re.search(r"风向|(?<![a-z])(?:wd|dir|(?:wind[_ -]?)?direction)(?![a-z])", header, re.I))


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
        rest = [i for i in range(len(headers)) if i not in (azimuth, distance)]
        value = next((i for i in rest if re.search(r"径向|风速|wind|velocity|value", lowered[i])),
                     rest[0] if rest else 0)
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

    # Long profiles must bind direction separately. Never infer direction from speed.
    fields = [re.split(r"[(（\[]", h)[0].strip().replace(" ", "_") for h in lowered]
    def column(names):
        return next((headers[i] for i, key in enumerate(fields) if key in names), None)
    height = column({"高度", "海拔", "离地高度", "height", "height_m", "altitude", "z"})
    wind = column({"水平风速", "风速", "wind", "wind_speed", "windspeed", "speed", "ws", "wind_speed_ms"})
    direction = column({"水平风向", "风向", "dir", "direction", "wind_direction", "wind_dir", "wd", "wind_direction_deg"})
    if height and wind:
        mapping = {"time_col": headers[time_col], "height_col": height, "value_col": wind}
        if direction:
            mapping["direction_col"] = direction
        return {"kind": "dbs_long", "mapping": mapping}

    heights = []
    try:
        for index in range(len(headers)):
            if index == time_col:
                continue
            heights.append(parse_height(headers[index]))
    except ParseError:
        heights = []
    # A lone numeric suffix such as PM2.5 is not enough to infer a wind profile.
    if heights and len(heights) == len(headers) - 1 and (len(heights) >= 2 or
            re.fullmatch(r"(?:ws[_-]?|风速)?\d+(?:\.\d+)?\s*(?:m|米)?", lowered[1 - time_col])):
        directions = [h for i, h in enumerate(headers) if i != time_col and _direction_header(h)]
        return {"kind": "dbs_wide", "mapping": {
            "time_col": headers[time_col],
            "metric": "dir" if len(directions) == len(heights) else "wind",
        }}

    return {"kind": "series", "mapping": {
        "time_col": headers[time_col],
        "value_cols": [headers[i] for i in range(len(headers)) if i != time_col][:8],
    }}


def preview_file(path: str) -> dict:
    if path.lower().endswith(".json"):
        obj = _load_json(path)
        if isinstance(obj, dict) and obj.get("kind") == "scan":
            data = _scan_json(obj)
            return {
                "filename": os.path.basename(path), "size": os.path.getsize(path),
                "encoding": "PPI JSON", "delimiter": "JSON", "total_rows": len(data["azimuths"]),
                "headers": ["方位角 °"] + [f"{g:g} m" for g in data["gates"]],
                "sample": [[a, *r[:14]] for a, r in zip(data["azimuths"][:5], data["metrics"]["wind"])],
                "suggested": {"kind": "scan_json", "mapping": {}},
                "metrics": list(data["metrics"]), "synthetic": bool(data["meta"].get("synthetic")),
            }
        if isinstance(obj, dict) and obj.get("kind") == "dbs":
            data = _profile_json(obj)
            heights = data["heights"]
            return {
                "filename": os.path.basename(path), "size": os.path.getsize(path),
                "encoding": "DBS JSON", "delimiter": "JSON", "total_rows": len(data["times"]),
                "headers": ["时间"] + [f"{h:g} m" for h in heights],
                "sample": [[t, *r[:14]] for t, r in zip(data["times"][:5], data["metrics"]["wind"])],
                "suggested": {"kind": "dbs_json", "mapping": {}},
                "metrics": list(data["metrics"]), "synthetic": bool(data["meta"].get("synthetic")),
            }
        rows, _ = _json_rows(obj)
        encoding, delimiter = "json", "JSON"
    else:
        rows, encoding, delimiter = read_rows(path, limit=12)
    if not rows:
        raise ParseError("文件没有可读取的内容")
    headers = rows[0]
    sample = rows[1:7]
    size = os.path.getsize(path)
    total = len(rows) - 1 if encoding == "json" else -1
    if encoding != "json" and size < 8 * 1024 * 1024:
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


def parse_dbs_wide(rows, mapping):
    headers = rows[0]
    time_idx = col_index(headers, mapping.get("time_col", 0), "时间")
    metric = str(mapping.get("metric") or "wind")
    # Pair ws-127m / wd-127m by height, independently of the column order.
    columns = {}
    for i, header in enumerate(headers):
        if i == time_idx:
            continue
        name = "dir" if metric == "wind" and _direction_header(header) else metric
        if name == "wind" and re.search(r"km/h|kmh|kph|kt\b|knot|公里[每/]小时|节|mph", header, re.I):
            raise ParseError(f"{header} 的风速请先转换为 m/s")
        if name == "dir" and re.search(r"rad|弧度", header, re.I):
            raise ParseError(f"{header} 的风向请先转换为度")
        z = parse_height(header)
        group = columns.setdefault(name, {})
        if z in group:
            raise ParseError(f"宽表中 {name} 在 {z:g} 米有重复列，请先去重")
        group[z] = i
    if not columns or metric not in columns:
        raise ParseError("没有可用于该指标的高度列")
    heights = sorted(columns[metric])
    if len(columns) > 1 and set(columns["dir"]) != set(heights):
        raise ParseError("风速和风向列的高度不一致。请按高度配对，缺测值留空。")
    samples = {}
    for i, row in enumerate(rows[1:], 2):
        stamp = _profile_time(row[time_idx] if time_idx < len(row) else "")
        if stamp in samples:
            raise ParseError(f"第 {i} 行重复观测 {stamp}，请先去重")
        samples[stamp] = row
    if not samples:
        raise ParseError("没有解析出有效的数据行")
    times = sorted(samples)
    metrics = {}
    for name, group in columns.items():
        order = [group[z] for z in heights]
        metrics[name] = [[P.to_number(row[i]) if i < len(row) else 999.0 for i in order]
                         for row in (samples[t] for t in times)]
    payload = {
        "schema": 1,
        "kind": "dbs",
        "layout": "wide",
        "times": times,
        "heights": heights,
        "metrics": metrics,
        "series": {},
        "obtainRates": [],
        "meta": {"synthetic": False, "source": "import", "metric": metric},
    }
    payload["stats"] = P.compute_stats(payload)
    payload["step_sec"] = payload["stats"]["step_sec"]
    return payload


def _profile_time(value):
    stamp = P.parse_time(value)
    try:
        return datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError) as exc:
        raise ParseError(f"无法解析廓线时间 {str(value)[:40]}，请提供完整日期和时刻") from exc


def _profile_height(value):
    try:
        h = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ParseError("高度应为以米为单位的数值") from exc
    if isinstance(value, bool) or not math.isfinite(h) or h < 0:
        raise ParseError("离地高度应为非负有限数")
    return h


def _numbers(row, size, label):
    if not isinstance(row, list) or len(row) != size:
        raise ParseError(f"{label} 应包含 {size} 个数值")
    for i, value in enumerate(row):
        if isinstance(value, (dict, list, bool)):
            raise ParseError(f"{label} 含有非数值单元格")
        row[i] = P.to_number(value)
    return row


def _matrices(metrics, rows, columns):
    for key, matrix in metrics.items():
        if (not isinstance(matrix, list) or len(matrix) != rows
                or any(not isinstance(row, list) or len(row) != columns for row in matrix)):
            raise ParseError(f"指标 {key} 的矩阵尺寸应为 {rows} × {columns}")
        for row in matrix:
            _numbers(row, columns, f"指标 {key}")


def _scan_number(raw, label, minimum, maximum=None):
    try:
        value = float(raw)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ParseError(f"{label} 应为有限数值") from exc
    if isinstance(raw, bool) or not math.isfinite(value) or value < minimum or (
            maximum is not None and value > maximum):
        raise ParseError(f"{label} 超出范围")
    return value


def _scan_json(obj):
    azimuths, gates, metrics = (obj.get(k) for k in ("azimuths", "gates", "metrics"))
    if (not isinstance(azimuths, list) or not azimuths or not isinstance(gates, list) or not gates
            or not isinstance(metrics, dict) or "wind" not in metrics):
        raise ParseError("PPI JSON 需要 azimuths、gates 和 metrics.wind 矩阵")
    azimuths = [_scan_number(a, "方位角 (°)", 0, 360) for a in azimuths]
    gates = [_scan_number(g, "距离 (m)", 0) for g in gates]
    if gates[-1] == 0 or any(a >= b for a, b in zip(gates, gates[1:])):
        raise ParseError("距离门请按米严格递增排列，最远距离应大于零")
    _matrices(metrics, len(azimuths), len(gates))
    meta = obj.get("meta") or {}
    if not isinstance(meta, dict):
        raise ParseError("meta 应为对象")
    data = {"schema": 1, "kind": "scan", "layout": "scan_json", "origin": "import",
            "pitch": _scan_number(obj.get("pitch", 0), "仰角 (°)", -90, 90),
            "time": str(obj.get("time") or ""), "azimuths": azimuths, "gates": gates, "times": [],
            "metrics": metrics, "meta": dict(meta, source="import")}
    data["stats"] = P.compute_stats(data)
    return data


def _profile_json(obj):
    times, heights, metrics = (obj.get(k) for k in ("times", "heights", "metrics"))
    if (not isinstance(times, list) or not times or not isinstance(heights, list) or not heights
            or not isinstance(metrics, dict) or "wind" not in metrics):
        raise ParseError("DBS JSON 需要 times、heights 和 metrics.wind 矩阵")
    if not all(isinstance(t, str) for t in times):
        raise ParseError("廓线时间必须为日期时间字符串")
    times = [_profile_time(t) for t in times]
    heights = [_profile_height(h) for h in heights]
    for axis, name in ((times, "时间"), (heights, "高度")):
        if any(a >= b for a, b in zip(axis, axis[1:])):
            raise ParseError(name + "需要严格递增，不能有重复项")
    _matrices(metrics, len(times), len(heights))
    series = obj.get("series", {})
    if not isinstance(series, dict):
        raise ParseError("series 应为按时次排列的观测序列对象")
    for key, values in series.items():
        _numbers(values, len(times), key)
    rates = obj.get("obtainRates", [])
    if rates != []:
        _numbers(rates, len(heights), "各层获取率")
    meta = obj.get("meta") or {}
    if not isinstance(meta, dict):
        raise ParseError("meta 应为对象")
    data = {"schema": 1, "kind": "dbs", "layout": "dbs_json", "origin": "import",
            "date": times[0][:10], "times": times, "heights": heights, "metrics": metrics,
            "meta": dict(meta, source="import"), "series": series, "obtainRates": rates}
    stats = data["stats"] = P.compute_stats(data)
    step = obj.get("step_sec")
    if step is not None:
        if type(step) not in (int, float) or step < 0 or not math.isfinite(step):
            raise ParseError("采样间隔应为非负秒数")
        if step:
            stats["step_sec"] = step
    data["step_sec"] = stats["step_sec"]
    return data


def parse_dbs_long(rows, mapping):
    headers = rows[0]
    time_idx = col_index(headers, mapping.get("time_col", 0), "时间")
    height_idx = col_index(headers, mapping.get("height_col", 1), "高度")
    value_idx = col_index(headers, mapping.get("value_col", 2), "数值")
    metric = str(mapping.get("metric") or "wind")
    columns = {metric: value_idx}
    if mapping.get("direction_col") not in (None, ""):
        if metric != "wind":
            raise ParseError("风向列需要与风速列配对")
        columns["dir"] = col_index(headers, mapping["direction_col"], "风向")
    indices = [time_idx, height_idx, *columns.values()]
    if len(set(indices)) != len(indices):
        raise ParseError("时间、高度、风速和风向需要分别指定列")
    for i, units, expected in [(height_idx, {"m", "米"}, "米"),
                               (value_idx, {"m/s", "米/秒", "米每秒", "m·s⁻¹"}, "m/s"),
                               (columns.get("dir"), {"deg", "°", "度", "degrees"}, "度")]:
        if i is None or (i == value_idx and metric != "wind"):
            continue
        unit = re.search(r"[(（\[](.+?)[)）\]]", headers[i])
        if unit and unit[1].lower().replace(" ", "") not in units:
            raise ParseError(f"{headers[i]} 的单位不符，请先转换为{expected}")
    pivot = {}
    for idx, row in enumerate(rows[1:], 2):
        if len(row) <= max(time_idx, height_idx):
            raise ParseError(f"第 {idx} 行缺少时间或高度")
        stamp = _profile_time(row[time_idx])
        height = _profile_height(row[height_idx])
        at_time = pivot.setdefault(stamp, {})
        if height in at_time:
            raise ParseError(f"第 {idx} 行重复观测 {stamp}、{height:g} m，请先去重")
        at_time[height] = row
    if not pivot:
        raise ParseError("没有解析出有效的数据行")
    times = sorted(pivot)
    heights = sorted({h for values in pivot.values() for h in values})
    # Sparse long tables expand into dense time × height matrices.
    if len(times) * len(heights) * len(columns) > 10_000_000:
        raise ParseError("展开后超过一千万个数据单元，请分段导入或核对高度列")
    def sample(row, column):
        return P.to_number(row[column]) if row and column < len(row) else 999.0
    metrics = {name: [[sample(pivot[t].get(h), col) for h in heights] for t in times]
               for name, col in columns.items()}
    data = {"schema": 1, "kind": "dbs", "layout": "long", "times": times, "heights": heights,
            "metrics": metrics, "series": {}, "obtainRates": [],
            "meta": {"synthetic": False, "source": "import", "metric": metric}}
    data["stats"] = P.compute_stats(data)
    data["step_sec"] = data["stats"]["step_sec"]
    return data


def parse_scan(rows, mapping):
    headers = rows[0]
    data = rows[1:]
    azimuth_idx = col_index(headers, mapping.get("azimuth_col", 0), "方位角")
    distance_idx = col_index(headers, mapping.get("distance_col", 1), "距离")
    value_idx = col_index(headers, mapping.get("value_col", 2), "数值")

    if len({azimuth_idx, distance_idx, value_idx}) != 3:
        raise ParseError("请分别指定方位角、距离和径向风速列")
    if re.search(r"(?:km|千米|公里)", headers[distance_idx], re.I):
        raise ParseError("距离列应使用米，请先把千米转换为米")
    grid = {}
    azimuths = set()
    gates = set()
    for index, row in enumerate(data, 2):
        if len(row) <= max(azimuth_idx, distance_idx):
            raise ParseError(f"第 {index} 行缺少方位角或距离")
        azimuth = _scan_number(row[azimuth_idx], f"第 {index} 行方位角 (°)", 0, 360)
        gate = _scan_number(row[distance_idx], f"第 {index} 行距离 (m)", 0)
        azimuths.add(azimuth)
        gates.add(gate)
        grid.setdefault(azimuth, {})[gate] = P.to_number(row[value_idx] if value_idx < len(row) else None)
    if not grid:
        raise ParseError("没有解析出有效的扫描数据")
    if max(gates) <= 0:
        raise ParseError("最远距离应大于零")
    if len(azimuths) * len(gates) > 10_000_000:
        raise ParseError("展开后超过一千万个数据单元，请核对方位角与距离门或分段导入")
    azimuth_list = sorted(azimuths)
    gate_list = sorted(gates)
    matrix = [[grid.get(a, {}).get(g, 999.0) for g in gate_list] for a in azimuth_list]
    payload = {
        "schema": 1,
        "kind": "scan",
        "pitch": _scan_number(mapping.get("pitch") or 0, "仰角 (°)", -90, 90),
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
        obj = _load_json(path)
        if isinstance(obj, dict) and obj.get("kind") == "dbs":
            return _profile_json(obj)
        if isinstance(obj, dict) and obj.get("kind") == "scan":
            return _scan_json(obj)
        if isinstance(obj, dict) and obj.get("kind") == "series" and "metrics" in obj:
            if "stats" not in obj:
                obj["stats"] = P.compute_stats(obj)
            return obj
    rows, _encoding, _delimiter = read_rows(path)
    if not rows:
        raise ParseError("文件没有可读取的内容")
    if kind not in PARSERS:
        raise ParseError("不支持的数据类型：%s" % kind)
    return PARSERS[kind](rows, mapping)
