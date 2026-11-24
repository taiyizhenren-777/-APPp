"""首页聚合数据。"""

from __future__ import annotations

import payload as P
import datasets
import db
import plans

SCENES = [
    {"key": "lowalt", "title": "低空飞行", "icon": "🚁"},
    {"key": "port", "title": "港口作业", "icon": "⚓"},
    {"key": "windpower", "title": "风电功率", "icon": "⚡"},
    {"key": "public", "title": "公共服务", "icon": "🏙️"},
]


def _nearest(heights, target):
    if not heights:
        return None
    return min(range(len(heights)), key=lambda index: abs(heights[index] - target))


def _near(heights, target, tolerance=25):
    position = _nearest(heights, target)
    if position is None:
        return None
    return position if abs(heights[position] - target) <= tolerance else None


def latest_stats(payload: dict) -> dict | None:
    kind = payload.get("kind")
    times = payload.get("times") or []
    index = max(0, len(times) - 1)
    if kind == "dbs":
        wind = (payload.get("metrics") or {}).get("wind") or []
        dirs = (payload.get("metrics") or {}).get("dir") or []
        heights = payload.get("heights") or []
        if not wind or not heights:
            return None
        row = wind[index]
        valid = [float(v) for v in row if not P.is_missing(v)]
        stats = {
            "time": times[index] if times else "",
            "wind_max": round(max(valid), 1) if valid else None,
            "wind_mean": round(sum(valid) / len(valid), 1) if valid else None,
        }
        for target, tolerance in ((127, 25), (135, 25), (10, 3)):
            position = _near(heights, target, tolerance)
            if position is None:
                continue
            value = row[position]
            stats["wind_%d" % target] = None if P.is_missing(value) else round(float(value), 1)
        dir_position = _near(heights, 127, 25)
        if dirs and dirs[index] and dir_position is not None:
            value = dirs[index][dir_position]
            stats["dir_127"] = None if P.is_missing(value) else round(float(value), 1)
        return stats
    if kind == "scan":
        wind = (payload.get("metrics") or {}).get("wind") or []
        valid = [float(v) for row in wind for v in row if not P.is_missing(v)]
        return {
            "time": payload.get("time", ""),
            "wind_max": round(max(valid), 1) if valid else None,
            "pitch": payload.get("pitch"),
        }
    series = payload.get("series") or {}
    return {"time": times[index] if times else "", "series": list(series.keys())}


def scenario_cards(stats: dict | None) -> list[dict]:
    cards = []
    for scene in SCENES:
        card = dict(scene)
        card["metric"] = "暂无数据"
        card["level"] = "muted"
        if stats and "wind_max" in stats:
            wind_127 = stats.get("wind_127")
            wind_135 = stats.get("wind_135")
            wind_max = stats.get("wind_max")
            if scene["key"] == "lowalt":
                card["metric"] = "127m %s m/s" % wind_127 if wind_127 is not None else "127m 无实测"
                card["level"] = _level(wind_127, 8, 12)
            elif scene["key"] == "port":
                card["metric"] = "最大 %s m/s" % wind_max if wind_max is not None else "无实测"
                card["level"] = _level(wind_max, 10, 15)
            elif scene["key"] == "windpower":
                power = None
                if wind_135 is not None:
                    power = round(0.5 * 1.225 * (wind_135 ** 3))
                card["metric"] = "135m 功率密度 %s W/m²" % power if power else "135m 无实测"
                card["level"] = _level(wind_135, 8, 12)
            else:
                card["metric"] = "最大 %s m/s" % wind_max if wind_max is not None else "无实测"
                card["level"] = _level(wind_max, 10, 15)
        cards.append(card)
    return cards


def _level(value, warn, danger):
    if value is None:
        return "muted"
    if value >= danger:
        return "danger"
    if value >= warn:
        return "warn"
    return "ok"


def build_home() -> dict:
    plan_summary = plans.summary()
    current = datasets.current()
    dataset_info = None
    stats = None
    if current:
        dataset_info = {
            "id": current["id"], "name": current["name"], "kind": current["kind"],
            "rows": current["rows"], "cols": current["cols"],
            "time_start": current["time_start"], "time_end": current["time_end"],
            "height_min": current["height_min"], "height_max": current["height_max"],
            "missing_rate": current["missing_rate"], "origin": current["origin"],
        }
        try:
            stats = latest_stats(datasets.load_payload(current["id"]))
        except (OSError, ValueError):
            stats = None
    recent_rows = db.query(
        "SELECT id, name, kind, updated_at FROM datasets WHERE user_id = ? "
        "ORDER BY updated_at DESC LIMIT 3", (db.current_user_id(),)
    )
    return {
        "today": db.today(),
        "plan": plan_summary,
        "dataset": dataset_info,
        "latest": stats,
        "scenarios": scenario_cards(stats),
        "recent": [dict(row) for row in recent_rows],
        "counts": {
            "datasets": db.query_one(
                "SELECT COUNT(*) AS n FROM datasets WHERE user_id = ?",
                (db.current_user_id(),))["n"],
            "plans_today": plans.counts()["total"],
        },
    }