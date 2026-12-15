"""从雷达 JSON 独立复算矢量风切变，供现场与浏览器交叉核对。"""

import argparse
import json
import math
import sys
from datetime import datetime
from pathlib import Path


DEFAULT_DATA = Path(__file__).resolve().parents[1] / "app/seed/dbs_2026-09-02.json"


def observation(speed, direction):
    if type(speed) not in (int, float) or not math.isfinite(speed) or speed < 0 or speed == 999:
        return None
    if speed == 0:
        return (0, 0)
    if type(direction) not in (int, float) or not 0 <= direction <= 360:
        return None
    # 与工坊的极坐标弦长算法交叉核对。这里把气象来向分解成向东和向北的风速分量。
    bearing = math.radians(direction % 360)
    return -speed * math.sin(bearing), -speed * math.cos(bearing)


def adjacent(bundle, start, end):
    heights = bundle["heights"]
    if len(heights) < 2 or any(a >= b for a, b in zip(heights, heights[1:])):
        raise ValueError("需要至少两个严格递增的观测高度")
    metrics = bundle["metrics"]
    valid = 0
    peak = None
    for time, speeds, angles in zip(bundle["times"], metrics["wind"], metrics["dir"], strict=True):
        if not start <= datetime.fromisoformat(time).strftime("%H:%M") <= end:
            continue
        if len(speeds) != len(heights) or len(angles) != len(heights):
            raise ValueError("风速和风向列数应与高度数一致")
        vectors = [observation(s, d) for s, d in zip(speeds, angles)]
        for j, (a, b) in enumerate(zip(vectors, vectors[1:])):
            if a is None or b is None:
                continue
            valid += 1
            value = math.dist(a, b) / (heights[j + 1] - heights[j])
            if peak is None or value > peak["切变_s-1"]:
                peak = {"切变_s-1": value, "时刻": time, "高度_m": heights[j:j + 2],
                        "风速_m/s": speeds[j:j + 2], "来向_度": angles[j:j + 2]}
    return {"相邻层对数": len(heights) - 1, "有效观测对数": valid, "时窗峰值": peak}


def check(bundle, lower, upper, threshold, start, end, min_samples):
    heights = bundle["heights"]
    if lower >= upper or lower not in heights or upper not in heights:
        raise ValueError("请指定文件中存在且由低到高的两个高度")
    low, high = heights.index(lower), heights.index(upper)
    interval = bundle["step_sec"]
    winds, directions = bundle["metrics"]["wind"], bundle["metrics"]["dir"]
    valid = selected = hits = 0
    groups = []
    peak = None
    active = []
    previous_time = None
    for when, speeds, angles in zip(bundle["times"], winds, directions, strict=True):
        stamp = datetime.fromisoformat(when)
        if not start <= stamp.strftime("%H:%M") <= end:
            continue
        selected += 1
        a = observation(speeds[low], angles[low])
        b = observation(speeds[high], angles[high])
        value = None
        if a is not None and b is not None:
            valid += 1
            value = math.dist(a, b) / (upper - lower)
            if peak is None or value > peak["切变_s-1"]:
                peak = {"切变_s-1": value, "时刻": when}
        hit = value is not None and value >= threshold
        contiguous = previous_time is not None and (stamp - previous_time).total_seconds() == interval
        if active and (not hit or not contiguous):
            groups.append(active)
            active = []
        if hit:
            hits += 1
            active.append(when)
        previous_time = stamp
    if active:
        groups.append(active)
    events = [group for group in groups if len(group) >= min_samples]
    return {
        "有效对数": valid, "窗口点数": selected, "缺测点数": selected - valid,
        "达到阈值点数": hits, "连续事件数": len(events),
        "最长事件": max(events, key=len, default=[]), "时窗峰值": peak,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=DEFAULT_DATA, help="工作台导出的标准 DBS JSON")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--levels", type=float, nargs=2, default=(127, 142), metavar=("LOW", "HIGH"))
    mode.add_argument("--adjacent", action="store_true", help="统计所有相邻高度层的有效对数与峰值，跳过阈值判定")
    parser.add_argument("--threshold", type=float, default=0.020, help="s⁻¹，按未舍入值比较")
    parser.add_argument("--window", nargs=2, default=("00:00", "23:59"), metavar=("START", "END"))
    parser.add_argument("--min-samples", type=int, default=1)
    args = parser.parse_args()
    try:
        start, end = (datetime.strptime(t, "%H:%M").strftime("%H:%M") for t in args.window)
        if start > end or args.min_samples < 1 or not math.isfinite(args.threshold) or args.threshold < 0:
            raise ValueError("请使用日内正序时间窗、非负阈值及正整数持续点数")
        bundle = json.loads(args.file.read_text(encoding="utf-8-sig"))
        result = adjacent(bundle, start, end) if args.adjacent else check(
            bundle, *args.levels, args.threshold, start, end, args.min_samples)
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
