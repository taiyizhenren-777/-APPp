#!/usr/bin/env python3
"""从原交付包 HTML 抽取 REAL_DATA，归一化为 app/seed/*.json。

用法：
    python tools/extract_seed.py
    python tools/extract_seed.py --src <原HTML> --out app/seed
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
APP_DIR = os.path.join(PROJECT, "app")
sys.path.insert(0, APP_DIR)
from payload import infer_step
DEFAULT_OUT = os.path.join(APP_DIR, "seed")
V6 = os.path.join(os.path.dirname(PROJECT), "气象智创工坊_V6_交付包", "气象智创工坊_V6_完整交付包")
DEFAULT_SRC = os.path.join(
    V6, "01_Standalone_App", "Meteorological_AI_Studio_Agent_Canvas_App.html"
)
SYNTHETIC_DIR = os.path.join(V6, "02_Synthetic_Datasets")

DISPLAY = {
    "2026-09-02": "实测 · 强风切变过程 2026-09-02",
    "2026-09-01": "实测 · 平稳边界层过程 2026-09-01",
    "EXT_ZENODO_1475197": "合成 · 沿海风电场 WindCube8 + SCADA",
    "EXT_DATAGOV_EMPIRE_BUOY": "合成 · 漂浮式激光雷达 + 海浪浮标",
    "EXT_EU_BSH_OFFSHORE": "合成 · 海上风能多高度层",
    "EXT_NOAA_ISD_FY4B_QINGDAO": "合成 · 地面站 + FY-4B 卫星 TBB",
}
SYNTHETIC_KEYS = {
    "EXT_ZENODO_1475197", "EXT_DATAGOV_EMPIRE_BUOY",
    "EXT_EU_BSH_OFFSHORE", "EXT_NOAA_ISD_FY4B_QINGDAO",
}


def is_missing(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        text = value.strip().lower()
        return text in ("", "nan", "null", "none")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return True
    return number == 999 or number <= -999 or math.isnan(number)


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_real_data(html_path: str) -> dict:
    with open(html_path, "r", encoding="utf-8") as fh:
        text = fh.read()
    marker = "const REAL_DATA = "
    start = text.index(marker) + len(marker)
    while start < len(text) and text[start] not in "{":
        start += 1
    depth = 0
    in_string = False
    escaped = False
    end = None
    for pos in range(start, len(text)):
        char = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = pos + 1
                break
    if end is None:
        raise RuntimeError("未能定位 REAL_DATA 对象的结尾")
    return json.loads(text[start:end])


def missing_count(matrix) -> int:
    return sum(1 for row in matrix for value in row if is_missing(value))


def build_dbs(key: str, src: dict) -> dict:
    heights = [float(h) for h in src["heightArr"]]
    times = list(src["times"])
    metrics = {
        "wind": src["values"],
        "dir": src.get("dirs", []),
        "snr": src.get("snrDb", []),
        "std": src.get("stdDev", []),
        "maxw": src.get("maxWind", []),
        "minw": src.get("minWind", []),
        "zwind": src.get("zwind", []),
    }
    metrics = {name: matrix for name, matrix in metrics.items() if matrix}
    payload = {
        "schema": 1,
        "kind": "dbs",
        "key": key,
        "name": DISPLAY.get(key, key),
        "origin": "builtin",
        "source_file": src.get("file", ""),
        "date": src.get("date", ""),
        "times": times,
        "heights": heights,
        "step_sec": infer_step(times),
        "series": {
            "temperature": src.get("temperature", []),
            "humidity": src.get("humidity", []),
            "pressure": src.get("pressure", []),
        },
        "obtainRates": src.get("obtainRates", []),
        "metrics": metrics,
        "meta": {
            "badge": "合成示意（SYNTHETIC-DEMO）" if key in SYNTHETIC_KEYS else "主办方实测",
            "synthetic": key in SYNTHETIC_KEYS,
        },
    }
    payload["stats"] = build_dbs_stats(payload)
    return payload


def build_dbs_stats(payload: dict) -> dict:
    wind = payload["metrics"].get("wind", [])
    total = sum(len(row) for row in wind)
    miss = missing_count(wind)
    values = [float(v) for row in wind for v in row if not is_missing(v)]
    times = payload["times"]
    return {
        "rows": len(times),
        "cols": len(payload["heights"]),
        "time_start": times[0] if times else "",
        "time_end": times[-1] if times else "",
        "step_sec": payload["step_sec"],
        "height_min": payload["heights"][0] if payload["heights"] else None,
        "height_max": payload["heights"][-1] if payload["heights"] else None,
        "wind_total": total,
        "wind_missing": miss,
        "missing_rate": round(miss / total, 4) if total else 0.0,
        "wind_mean": round(sum(values) / len(values), 2) if values else None,
        "wind_max": round(max(values), 2) if values else None,
    }


def build_scan(src: dict) -> dict:
    metrics = {
        "wind": src.get("wind", []),
        "snr": src.get("snr", []),
        "spectralWidth": src.get("spectralWidth", []),
    }
    payload = {
        "schema": 1,
        "kind": "scan",
        "key": "PPI_%.2f" % float(src.get("pitch", 0)),
        "name": "PPI 扫描 · 仰角 %.2f° · %s" % (float(src.get("pitch", 0)), src.get("time", "")),
        "origin": "builtin",
        "pitch": float(src.get("pitch", 0)),
        "time": src.get("time", ""),
        "azimuths": src.get("azimuths", []),
        "gates": src.get("gates", []),
        "metrics": {name: matrix for name, matrix in metrics.items() if matrix},
        "meta": {"badge": "主办方实测", "synthetic": False},
    }
    payload["stats"] = {
        "rows": len(payload["azimuths"]),
        "cols": len(payload["gates"]),
        "time_start": payload["time"],
        "time_end": payload["time"],
        "height_min": payload["gates"][0] if payload["gates"] else None,
        "height_max": payload["gates"][-1] if payload["gates"] else None,
        "missing_rate": round(missing_count(payload["metrics"].get("wind", [])) /
                              max(1, sum(len(r) for r in payload["metrics"].get("wind", []))), 4),
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=DEFAULT_SRC)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--synthetic-dir", default=SYNTHETIC_DIR)
    args = parser.parse_args()

    if not os.path.isfile(args.src):
        print("[ERROR] 找不到源文件：%s" % args.src)
        return 1

    data = read_real_data(args.src)
    if "dbs" not in data or "ppi" not in data:
        print("[ERROR] REAL_DATA 结构不符合预期")
        return 1

    os.makedirs(args.out, exist_ok=True)
    entries = []

    for key, src in data["dbs"].items():
        payload = build_dbs(key, src)
        stats = payload["stats"]
        filename = "dbs_%s.json" % key.replace("/", "_")
        with open(os.path.join(args.out, filename), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
        entries.append({
            "file": filename, "name": payload["name"], "kind": "dbs", "key": key,
            "rows": stats["rows"], "cols": stats["cols"],
            "missing": stats["wind_missing"], "missing_rate": stats["missing_rate"],
        })
        print("  dbs  %-28s %3d x %-3d  缺测 %.1f%%" % (key, stats["rows"], stats["cols"],
                                                       stats["missing_rate"] * 100))

    for src in data["ppi"]:
        payload = build_scan(src)
        filename = "ppi_%.2f.json" % payload["pitch"]
        with open(os.path.join(args.out, filename), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
        entries.append({
            "file": filename, "name": payload["name"], "kind": "scan", "key": payload["key"],
            "rows": payload["stats"]["rows"], "cols": payload["stats"]["cols"],
            "missing": 0, "missing_rate": payload["stats"]["missing_rate"],
        })
        print("  scan %-28s %3d x %-3d" % (payload["key"], payload["stats"]["rows"], payload["stats"]["cols"]))

    demo_csv = []
    csv_dir = os.path.join(args.out, "csv")
    if os.path.isdir(args.synthetic_dir):
        os.makedirs(csv_dir, exist_ok=True)
        for name in sorted(os.listdir(args.synthetic_dir)):
            if not name.lower().endswith(".csv"):
                continue
            shutil.copy2(os.path.join(args.synthetic_dir, name), os.path.join(csv_dir, name))
            demo_csv.append(name)
        print("  复制合成 CSV：%d 个" % len(demo_csv))

    manifest = {
        "schema": 1,
        "extracted_at": datetime.now().isoformat(timespec="seconds"),
        "source_html": os.path.basename(args.src),
        "source_sha256": sha256_of(args.src),
        "datasets": entries,
        "demo_csv": demo_csv,
    }
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    # 硬校验
    dbs_real = [e for e in entries if e["key"] in ("2026-09-01", "2026-09-02")]
    scans = [e for e in entries if e["kind"] == "scan"]
    if len(dbs_real) != 2 or any(e["rows"] != 144 or e["cols"] != 294 for e in dbs_real):
        print("[ERROR] 实测 DBS 维度校验失败")
        return 1
    if len(scans) != 6 or any(e["rows"] != 84 or e["cols"] != 229 for e in scans):
        print("[ERROR] PPI 维度校验失败")
        return 1
    print("[OK] 共 %d 个数据集，manifest 已写入 %s" % (len(entries), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
