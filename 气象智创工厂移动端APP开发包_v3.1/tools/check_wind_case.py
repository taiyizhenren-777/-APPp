"""从雷达 JSON 独立复算矢量风切变，供现场与浏览器交叉核对。"""

import argparse
import json
import math
import sys
from datetime import datetime
from pathlib import Path


DEFAULT_DATA = Path(__file__).resolve().parents[1] / "app/seed/dbs_2026-09-02.json"


def observation(speed, direction):
    if not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed < 0 or speed == 999:
        return None
    if speed == 0:
        return (0, 0)
    if not isinstance(direction, (int, float)) or not 0 <= direction <= 360:
        return None
    return (speed, math.radians(direction))


def check(bundle, lower, upper, threshold, start, end, min_samples):
    heights = bundle["heights"]
    if lower >= upper or lower not in heights or upper not in heights:
        raise ValueError("请指定文件中存在且由低到高的两个高度")
    low, high = heights.index(lower), heights.index(upper)
    interval = bundle["step_sec"]
    winds, directions = bundle["metrics"]["wind"], bundle["metrics"]["dir"]
    valid = selected = hits = 0
    groups = []
    active = []
    previous_time = None
    for when, speeds, angles in zip(bundle["times"], winds, directions):
        stamp = datetime.fromisoformat(when)
        if not start <= stamp.strftime("%H:%M") <= end:
            continue
        selected += 1
        a = observation(speeds[low], angles[low])
        b = observation(speeds[high], angles[high])
        value = None
        if a is not None and b is not None:
            valid += 1
            # 极坐标的弦长公式。浏览器分别计算东西与南北分量。
            delta = 2 * math.sqrt(a[0] * b[0]) * math.sin((a[1] - b[1]) / 2)
            value = math.hypot(b[0] - a[0], delta) / (upper - lower)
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
        "最长事件": max(events, key=len, default=[]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=DEFAULT_DATA, help="工作台导出的标准 DBS JSON")
    parser.add_argument("--levels", type=float, nargs=2, default=(127, 142), metavar=("LOW", "HIGH"))
    parser.add_argument("--threshold", type=float, default=0.020, help="s⁻¹，按未舍入值比较")
    parser.add_argument("--window", nargs=2, default=("00:00", "23:59"), metavar=("START", "END"))
    parser.add_argument("--min-samples", type=int, default=1)
    args = parser.parse_args()
    try:
        start, end = (datetime.strptime(t, "%H:%M").strftime("%H:%M") for t in args.window)
        if start > end or args.min_samples < 1 or not math.isfinite(args.threshold) or args.threshold < 0:
            raise ValueError("请使用日内正序时间窗、非负阈值及正整数持续点数")
        bundle = json.loads(args.file.read_text(encoding="utf-8-sig"))
        result = check(bundle, *args.levels, args.threshold, start, end, args.min_samples)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
