"""AI 应用生成：8 个预设、5 个向导、12 步流水线、工作流校验与执行。"""

from __future__ import annotations

import json
import math
import os
import re
import statistics
from datetime import datetime

import datasets
import db
import payload as P
import studio_metric

APP_DIR = os.path.dirname(os.path.abspath(__file__))
COMPONENTS_PATH = os.path.join(APP_DIR, "seed", "components.json")

STEPS = [
    "解析需求", "识别数据源", "匹配组件", "绑定数据集", "构建工作流", "配置阈值",
    "生成页面配置", "完整性自检", "自动修复", "运行验证", "产出应用", "完成",
]

CHART_MAP = {
    "barb-thi-chart": ("barb", "风羽时高图"),
    "vertical-wind-thi": ("zwind", "垂直风速时高图"),
    "temp-humidity-dual-line": ("temp", "地面温湿双轴"),
    "ppi-scan-chart": ("scan", "PPI 扫描"),
    "wind-shear-analyzer": ("shear", "风切变矩阵"),
    "weather-risk-index": ("risk", "风险指数"),
    "wind-profile-chart": ("profile", "风廓线"),
    "spatial-fusion-gis-chart": ("spatial", "空间热力图"),
    "wind-power-port-dispatch": ("power", "功率推演"),
    "turbulence-gust-analyzer": ("gust", "湍流阵风"),
    "satellite-open-fusion-engine": ("fusion", "多源融合"),
    "wind-field-3d-inversion": ("inversion", "三维风场反演"),
}

THRESHOLD_COMPONENTS = {"weather-risk-index": "wind", "wind-shear-analyzer": "shear"}

PRESETS = [
    {
        "id": "lowalt", "title": "低空多高度监测", "scenario": "lowalt",
        "prompt": "生成一个低空气象监测系统，展示不同高度的风速、风向、垂直风速、雷达扫描和温湿度。",
        "components": ["dbs-csv-reader", "ppi-csv-reader", "radar-data-qc", "barb-thi-chart",
                       "vertical-wind-thi", "ppi-scan-chart", "temp-humidity-dual-line",
                       "wind-shear-analyzer", "weather-risk-index"],
        "thresholds": {"wind": 12, "shear": 0.02},
    },
    {
        "id": "shear", "title": "风切变与湍流分析", "scenario": "lowalt",
        "prompt": "生成一个垂直风切变与大气湍流监测应用，展示切变率矩阵和风险等级。",
        "components": ["dbs-csv-reader", "radar-data-qc", "turbulence-gust-analyzer",
                       "wind-shear-analyzer", "weather-risk-index"],
        "thresholds": {"wind": 12, "shear": 0.02},
    },
    {
        "id": "ppi", "title": "PPI 扫描与质控", "scenario": "port",
        "prompt": "构建多仰角 PPI 扫描与信噪比质控分析系统，支持仰角切换。",
        "components": ["ppi-csv-reader", "radar-data-qc", "radar-signal-quality", "ppi-scan-chart"],
        "thresholds": {"wind": 15, "shear": 0.02},
    },
    {
        "id": "signal", "title": "探测性能诊断", "scenario": "public",
        "prompt": "生成激光雷达探测性能诊断应用，展示各层获取率、信噪比与地面温湿压。",
        "components": ["dbs-csv-reader", "radar-signal-quality", "temp-humidity-dual-line"],
        "thresholds": {"wind": 15, "shear": 0.02},
    },
    {
        "id": "history", "title": "历史廓线对比", "scenario": "windpower",
        "prompt": "构建边界层风廓线历史对比与回放应用，支持多日切换。",
        "components": ["dbs-csv-reader", "wind-profile-chart", "barb-thi-chart", "vertical-wind-thi"],
        "thresholds": {"wind": 12, "shear": 0.02},
    },
    {
        "id": "port", "title": "港口强风预警", "scenario": "port",
        "prompt": "融合 PPI 扫描与多源数据，生成港口岸桥防阵风与航道横风调度应用。",
        "components": ["ppi-csv-reader", "satellite-open-fusion-engine", "wind-power-port-dispatch",
                       "spatial-fusion-gis-chart", "ppi-scan-chart"],
        "thresholds": {"wind": 15, "shear": 0.02},
    },
    {
        "id": "windpower", "title": "风电功率推演", "scenario": "windpower",
        "prompt": "基于轮毂高度风廓线，构建风电功率密度推演与极端阵风切出保护应用。",
        "components": ["dbs-csv-reader", "radar-data-qc", "wind-field-3d-inversion",
                       "turbulence-gust-analyzer", "wind-power-port-dispatch", "wind-profile-chart"],
        "thresholds": {"wind": 12, "shear": 0.02},
    },
    {
        "id": "public", "title": "城市公共服务", "scenario": "public",
        "prompt": "结合边界层风温湿与开源数据，生成城市大风分级预警与公众出行提示应用。",
        "components": ["dbs-csv-reader", "satellite-open-fusion-engine", "temp-humidity-dual-line",
                       "weather-risk-index", "barb-thi-chart"],
        "thresholds": {"wind": 15, "shear": 0.02},
    },
]

WIZARDS = [
    {
        "id": "w-port", "title": "港口强风预警与岸桥调度", "preset": "port",
        "pain": "岸桥在瞬时阵风下易滑移，地面站测风高度不够。",
        "metric": "127–352m 风速、阵风系数、海面 PPI 径向风与有效波高。",
        "data": "激光雷达 DBS/PPI + 合成多源数据。",
    },
    {
        "id": "w-wind", "title": "风电场轮毂功率推演", "preset": "windpower",
        "pain": "轮毂高度达 120–160m，测风塔高度不足。",
        "metric": "135m 轮毂风速、功率密度、切变指数与切出保护。",
        "data": "DBS 294 层廓线 + 再分析气压。",
    },
    {
        "id": "w-lowalt", "title": "低空飞行安全走廊", "preset": "lowalt",
        "pain": "低空无人机/eVTOL 易受切变与下击暴流影响。",
        "metric": "127–600m 切变率、垂直速度、低空风险指数。",
        "data": "DBS 平均风 + 六仰角 PPI 扫描。",
    },
    {
        "id": "w-city", "title": "城市边界层与通风扩散", "preset": "public",
        "pain": "高空作业、赛事保障与污染扩散依赖边界层结构。",
        "metric": "大风等级、逆温强度、边界层高度与出行舒适度。",
        "data": "DBS 温湿风廓线 + 开源城市气象数据。",
    },
    {
        "id": "w-fusion", "title": "星-地-海多源融合", "preset": "port",
        "pain": "单一激光雷达探测范围有限，需要云系与海况配合。",
        "metric": "卫星 TBB、浮标波高与三维风切变联合监测。",
        "data": "雷达 CSV + 卫星 TBB + 海洋浮标。",
    },
]


def load_components() -> list:
    with open(COMPONENTS_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def saved_metrics() -> list:
    """每份已保存的工坊应用提供一个选中版本，只向当前账号返回可移植的指标参数。"""
    rows = db.query("SELECT id, config_json, dataset_id FROM apps WHERE user_id = ? ORDER BY created_at DESC",
                    (db.current_user_id(),))
    items = []
    for row in rows:
        try:
            app = json.loads(row["config_json"])
            if app["kind"] != "studio":
                continue
            current = app["studio_current"]
            revisions = app["studio_versions"]
            if type(current) is not int or current < 0 or not isinstance(revisions, list):
                continue
            params = {"version": current + 1, "spec": revisions[current]["spec"]}
            studio_metric.validate(params)
        except (ValueError, KeyError, IndexError, TypeError, OverflowError, RecursionError):
            # 跳过没有有效指标的旧版应用，其余项目仍可使用。
            continue
        items.append({"id": row["id"], "dataset_id": row["dataset_id"], "params": params})
    return items


def component_index() -> dict:
    return {item["id"]: item for item in load_components()}


def match_preset(prompt: str) -> dict:
    text = prompt or ""
    for preset in PRESETS:
        if text.strip().startswith((preset["title"], preset["prompt"].rstrip("。"))):
            return preset
    if any(word in text for word in ("港口", "岸桥", "航运", "横风")):
        return _preset("port")
    if any(word in text for word in ("风电", "轮毂", "功率", "切出")):
        return _preset("windpower")
    if any(word in text for word in ("城市", "公众", "公共服务", "通风")):
        return _preset("public")
    if any(word in text for word in ("切变", "湍流", "阵风")):
        return _preset("shear")
    if any(word in text for word in ("ppi", "PPI", "扫描", "仰角")):
        return _preset("ppi")
    if any(word in text for word in ("信号", "获取率", "信噪比")):
        return _preset("signal")
    if any(word in text for word in ("历史", "对比", "回放")):
        return _preset("history")
    return _preset("lowalt")


def _preset(preset_id: str) -> dict:
    for item in PRESETS:
        if item["id"] == preset_id:
            return item
    return PRESETS[0]


def _wizard(wizard_id: str):
    for item in WIZARDS:
        if item["id"] == wizard_id:
            return item
    return None


class UnsupportedTemplate(ValueError):
    """模板无法实现的约束，保留原文供应用工坊使用。"""


def template_rules(prompt, preset, wizard):
    thresholds = dict(preset["thresholds"])
    operators = {"wind": "≥", "shear": "≥"}
    remaining = (prompt or "").strip()
    phrases = [preset["prompt"].rstrip("。"), preset["title"]]
    if wizard:
        phrases.extend([wizard["pain"].rstrip("。"), wizard["title"]])
    for phrase in phrases:
        remaining = remaining.replace(phrase, "")
    seen = set()
    unknown = []
    for clause in re.split(r"[，,。；;\n]+|并且|同时", remaining):
        clause = clause.strip(" 、")
        if not clause:
            continue
        if preset["id"] == "port" and re.fullmatch(r"(?:帮我)?(?:做一个|生成)?港口(?:岸桥)?(?:防风|强风)预警", clause):
            continue
        match = re.fullmatch(
            r"(?:把|将)?(大风|风速|(?:垂直)?(?:风)?切变(?:率)?)\s*(?:阈值|门限)?\s*"
            r"(设为|改为|改成|达到|为|超过|高于|大于|>=|≥|>|[=：:])?\s*"
            r"(\d+(?:\.\d+)?|\.\d+)\s*(m\s*/\s*s|米/秒|米每秒|1\s*/\s*s|s⁻¹|s\^?-1)"
            r"(?:\s*(?:就|时)?(?:提示|预警|告警))?", clause, re.I)
        if match:
            metric = "shear" if "切变" in match[1] else "wind"
            unit_is_wind = match[4].lower().startswith(("m", "米"))
            value = float(match[3])
            if unit_is_wind == (metric == "wind") and metric not in seen and math.isfinite(value):
                seen.add(metric)
                thresholds[metric] = value
                operators[metric] = ">" if match[2] in (">", "超过", "高于", "大于") else "≥"
                continue
        unknown.append(clause)
    return thresholds, operators, unknown


def threshold_readback(bundle, thresholds, operators):
    """以各时次的全廓线最大风速、相邻层最大风速梯度判定。"""
    heights = bundle.get("heights") or []
    wind = (bundle.get("metrics") or {}).get("wind") or []
    summary = {key: {"valid": 0, "hits": 0, "peak": None} for key in thresholds}
    if bundle.get("kind") == "scan":
        return summary
    for row in wind:
        speeds = [float(v) if not P.is_missing(v) and math.isfinite(float(v)) else None for v in row]
        gradients = (abs(b - a) / (z2 - z1) for a, b, z1, z2 in
                     zip(speeds, speeds[1:], heights, heights[1:])
                     if a is not None and b is not None and z2 > z1)
        maxima = {"wind": max((v for v in speeds if v is not None), default=None),
                  "shear": max(gradients, default=None)}
        for key, peak in maxima.items():
            if peak is None:
                continue
            item = summary[key]
            item["valid"] += 1
            hit = peak > thresholds[key] if operators[key] == ">" else peak >= thresholds[key]
            item["hits"] += int(hit)
            if item["peak"] is None or peak > item["peak"]:
                item["peak"] = peak
    return summary


def build_app(preset_id: str | None = None, wizard_id: str | None = None,
              prompt: str | None = None, dataset_id: str | None = None, *, strict=False) -> dict:
    if prompt is not None and not isinstance(prompt, str):
        raise ValueError("需求须为文本")
    wizard = _wizard(wizard_id) if wizard_id else None
    if wizard:
        preset = _preset(wizard["preset"])
    elif preset_id:
        preset = _preset(preset_id)
    elif prompt:
        preset = match_preset(prompt)
    else:
        preset = PRESETS[0]

    if (preset_id and not wizard and preset_id != preset["id"]) or (wizard_id and not wizard):
        raise ValueError("找不到所选场景模板或向导")
    thresholds, operators, unknown = template_rules(prompt, preset, wizard)
    if unknown and strict:
        raise UnsupportedTemplate("模板未覆盖「%s」。可修改需求或带到应用工坊。" % "；".join(unknown))
    dataset = datasets.get(dataset_id) if dataset_id else datasets.current()
    if dataset_id and not dataset:
        raise ValueError("找不到所选数据集")
    components = list(preset["components"])
    index = component_index()
    missing = [item for item in components if item not in index]
    if missing:
        raise ValueError("组件不存在：%s" % ",".join(missing))

    charts = []
    for component in components:
        spec = CHART_MAP.get(component)
        if spec:
            charts.append({"type": spec[0], "title": spec[1], "component": component})

    nodes = [
        {"id": "n%d" % (position + 1), "component": component, "params": {}}
        for position, component in enumerate(components)
    ]
    edges = [
        {"from": "n%d" % (position + 1), "to": "n%d" % (position + 2)}
        for position in range(len(nodes) - 1)
    ]
    for node in nodes:
        key = THRESHOLD_COMPONENTS.get(node["component"])
        if key:
            node["params"] = {"threshold": thresholds[key], "operator": operators[key]}

    name = (wizard["title"] if wizard else preset["title"])
    app = {
        "schema": 1,
        "name": name,
        "preset_id": preset["id"],
        "scenario": preset["scenario"],
        "prompt": prompt or (wizard["pain"] if wizard else preset["prompt"]),
        "dataset_id": dataset["id"] if dataset else "",
        "dataset_name": dataset["name"] if dataset else "",
        "components": components,
        "charts": charts,
        "thresholds": thresholds,
        "operators": operators,
        "unsupported": unknown,
        "workflow": {"nodes": nodes, "edges": edges},
        "created_at": db.now(),
    }
    validate_workflow(app["workflow"])
    if dataset:
        try:
            bundle = datasets.load_payload(dataset["id"])
        except (OSError, ValueError):
            raise ValueError("数据集文件无法读取，请重新导入或切换数据集") from None
        app["threshold_check"] = threshold_readback(bundle, thresholds, operators)
    return app


def describe_steps(app: dict) -> list:
    dataset = app.get("dataset_name") or "未选择数据集"
    operators = app.get("operators") or {"wind": "≥", "shear": "≥"}
    return [
        {"index": 1, "title": STEPS[0], "status": "done",
         "detail": "识别为「%s」场景，需求长度 %d 字" % (app["name"], len(app.get("prompt") or ""))},
        {"index": 2, "title": STEPS[1], "status": "done" if app.get("dataset_id") else "skipped",
         "detail": "使用数据集：%s" % dataset},
        {"index": 3, "title": STEPS[2], "status": "done",
         "detail": "匹配 %d 个组件" % len(app["components"])},
        {"index": 4, "title": STEPS[3], "status": "done" if app.get("dataset_id") else "skipped",
         "detail": dataset},
        {"index": 5, "title": STEPS[4], "status": "done",
         "detail": "%d 个节点、%d 条连线" % (len(app["workflow"]["nodes"]), len(app["workflow"]["edges"]))},
        {"index": 6, "title": STEPS[5], "status": "done",
         "detail": "风速 %s %g m/s，相邻层风速梯度 %s %g s⁻¹" % (
             operators["wind"], app["thresholds"]["wind"], operators["shear"], app["thresholds"]["shear"])},
        {"index": 7, "title": STEPS[6], "status": "done",
         "detail": "生成 %d 张图表配置" % len(app["charts"])},
        {"index": 8, "title": STEPS[7], "status": "done",
         "detail": "已验证组件编号、节点、连线和无环拓扑"},
        {"index": 9, "title": STEPS[8], "status": "skipped",
         "detail": "本次模板编排未执行自动修复"},
        {"index": 10, "title": STEPS[9], "status": "done" if app.get("threshold_check") else "skipped",
         "detail": "按绑定数据核算风速与相邻层梯度，可用时次与命中数见下方" if app.get("threshold_check") else "缺少数据集"},
        {"index": 11, "title": STEPS[10], "status": "done",
         "detail": "应用配置已生成"},
        {"index": 12, "title": STEPS[11], "status": "done",
         "detail": "可保存并导出 JSON"},
    ]


# ---------------------------------------------------------------------------
# 工作流
# ---------------------------------------------------------------------------

def validate_workflow(dsl: dict) -> list:
    nodes = dsl.get("nodes") or []
    edges = dsl.get("edges") or []
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError("节点和连线应为列表")
    if not nodes:
        raise ValueError("工作流至少需要 1 个节点")
    if len(nodes) > 30:
        raise ValueError("节点不能超过 30 个")
    ids = []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str):
            raise ValueError("节点 id 需要字符串")
        if not isinstance(node.get("params", {}), dict):
            raise ValueError("节点参数应为对象")
        node_id = node["id"]
        if not node_id:
            raise ValueError("存在缺少 id 的节点")
        if node_id in ids:
            raise ValueError("节点 id 重复：%s" % node_id)
        if not isinstance(node.get("component"), str) or not node["component"]:
            raise ValueError("节点 %s 缺少组件" % node_id)
        ids.append(node_id)
    known = component_index()
    for node in nodes:
        if node["component"] == studio_metric.COMPONENT:
            studio_metric.validate(node.get("params"))
        elif node["component"] not in known:
            raise ValueError("未知组件：%s" % node["component"])
    incoming = {node_id: 0 for node_id in ids}
    graph = {node_id: [] for node_id in ids}
    for edge in edges:
        if not isinstance(edge, dict) or any(not isinstance(edge.get(k), str) for k in ("from", "to")):
            raise ValueError("连线需要起点和终点 id")
        source, target = edge["from"], edge["to"]
        if source not in incoming or target not in incoming:
            raise ValueError("连线引用了不存在的节点")
        if target in graph[source]:
            raise ValueError("请移除重复连线")
        graph[source].append(target)
        incoming[target] += 1
    queue = [node_id for node_id in ids if incoming[node_id] == 0]
    order = []
    while queue:
        current = queue.pop(0)
        order.append(current)
        for nxt in graph[current]:
            incoming[nxt] -= 1
            if incoming[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(ids):
        raise ValueError("工作流存在环，无法运行")
    return order


def component_result(component: str, payload_data: dict | None, params=None) -> dict:
    if not payload_data:
        return {"status": "empty", "message": "没有可用数据集"}
    if component == studio_metric.COMPONENT:
        return studio_metric.run(payload_data, params)
    kind = payload_data.get("kind")
    times = payload_data.get("times") or []
    heights = payload_data.get("heights") or []
    metrics = payload_data.get("metrics") or {}
    rows = len(times) if kind != "scan" else len(payload_data.get("azimuths") or [])
    cols = len(heights) if kind != "scan" else len(payload_data.get("gates") or [])
    if component in ("dbs-csv-reader", "ppi-csv-reader", "satellite-open-fusion-engine"):
        needs = {"dbs-csv-reader": "dbs", "ppi-csv-reader": "scan"}.get(component)
        if needs and kind != needs:
            return {"status": "skipped", "message": f"此节点需要 {needs} 数据，保留上游输入。"}
        if not needs and not payload_data.get("meta", {}).get("synthetic"):
            return {"status": "skipped", "message": "请选择合成多源样本，当前输入原样传递。"}
        result = {"status": "ok", "rows": rows, "cols": cols, "kind": kind}
        if not needs:
            series = payload_data.get("series", {})
            result.update(synthetic=True, fields={name: sum(not P.is_missing(v) for v in values)
                                                  for name, values in series.items()},
                          note="按该示例自身的时次统计地面序列，不与其他日期的实测廓线拼接。")
        return result
    if component == "radar-data-qc":
        wind = metrics.get("wind") or []
        total = sum(len(row) for row in wind)
        missing = sum(1 for row in wind for value in row if P.is_missing(value))
        return {"status": "ok" if total > missing else "empty",
                "missing_rate": round(missing / total, 4) if total else None}
    if component == "radar-signal-quality":
        rates = payload_data.get("obtainRates") or []
        values = [float(value) for value in rates if not P.is_missing(value)]
        return {"status": "ok" if values else "empty",
                "mean_obtain_rate": round(statistics.fmean(values), 2) if values else None}
    if component in THRESHOLD_COMPONENTS:
        key = THRESHOLD_COMPONENTS[component]
        thresholds = dict(PRESETS[0]["thresholds"])
        operators = {"wind": "≥", "shear": "≥"}
        if params:
            if not isinstance(params, dict):
                raise ValueError("阈值节点参数格式错误")
            value = params.get("threshold", thresholds[key])
            operator = params.get("operator", "≥")
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or operator not in ("≥", ">"):
                raise ValueError("阈值需为非负有限数，比较符可用 ≥ 或 >")
            thresholds[key], operators[key] = value, operator
        check = threshold_readback(payload_data, thresholds, operators)[key]
        peak = check["peak"]
        return {"status": "ok" if peak is not None else "empty", "threshold": thresholds[key],
                "operator": operators[key], "valid": check["valid"], "hits": check["hits"],
                "max_" + key: round(peak, 4 if key == "shear" else 1) if peak is not None else None}
    if component in ("wind-power-port-dispatch", "turbulence-gust-analyzer", "wind-field-3d-inversion"):
        if kind != "dbs" or not heights:
            return {"status": "empty", "message": "此节点需要垂直风廓线"}
        # A QC window can place a chosen actual layer first. Never substitute a nominal hub height.
        wind = metrics.get("wind") or []
        samples = [(i, float(r[0])) for i, r in enumerate(wind) if r and not P.is_missing(r[0]) and float(r[0]) >= 0]
        speeds = [v for _, v in samples]
        info = {"status": "ok" if speeds else "empty", "height_m": heights[0], "valid": len(speeds)}
        if not speeds:
            return info
        if component == "wind-power-port-dispatch":
            return dict(info, air_density_kg_m3=1.225,
                        mean_power_density_w_m2=round(statistics.fmean(.5 * 1.225 * v**3 for v in speeds), 3),
                        note="最低保留层有效时次的平均风功率密度，采用固定空气密度，未推算机组发电量。")
        if component == "turbulence-gust-analyzer":
            mean = statistics.fmean(speeds)
            sigma = statistics.pstdev(speeds)
            return dict(info, mean_ms=round(mean, 4), population_std_ms=round(sigma, 4),
                        coefficient_of_variation=round(sigma / mean, 4) if mean and len(speeds) > 1 else None,
                        note="最低保留层采样风速的离散程度，采样间隔内的瞬时阵风未知。")
        directions = metrics.get("dir") or []
        vertical = metrics.get("zwind") or []
        for i, speed in reversed(samples):
            bearing = directions[i][0] if i < len(directions) and directions[i] else None
            if speed and (P.is_missing(bearing) or not 0 <= float(bearing) <= 360):
                continue
            theta = math.radians(float(bearing)) if speed else 0
            w = vertical[i][0] if i < len(vertical) and vertical[i] else None
            return dict(info, time=times[i], u_ms=round(-speed * math.sin(theta), 4),
                        v_ms=round(-speed * math.cos(theta), 4), w_ms=None if P.is_missing(w) else float(w),
                        note="最低保留层末次有效风矢量，垂直分量来自观测，无空间插值。")
        return {"status": "empty", "message": "没有可配对的风向"}
    if component == "spatial-fusion-gis-chart":
        if kind != "scan":
            return studio_metric.shear_map(payload_data)
        points = sum(not P.is_missing(v) for row in metrics.get("wind", []) for v in row)
        return {"status": "ok" if points else "empty", "points": points,
                "note": "按扫描方位角和实测距离门显示径向风，无绝对地理坐标。"}
    if component == "temp-humidity-dual-line":
        series = payload_data.get("series") or {}
        points = sum(not P.is_missing(x) and not P.is_missing(y) for x, y in
                     zip(series.get("temperature", []), series.get("humidity", [])))
    else:
        field = "zwind" if component == "vertical-wind-thi" else "wind"
        matrix = metrics.get(field) or []
        if (component == "ppi-scan-chart") != (kind == "scan"):
            return {"status": "skipped", "message": "当前数据与图表坐标类型不一致。"}
        points = sum(not P.is_missing(v) for r in matrix for v in r)
    return {"status": "ok" if points else "empty", "points": points, "note": "可用绘图采样点"}


def _height_slice(data, params):
    low, high = params.get("min_height_m"), params.get("max_height_m")
    if low is None and high is None:
        return data
    if not data or data.get("kind") != "dbs":
        raise ValueError("高度筛选需要 DBS 垂直风廓线")
    for value in (low, high):
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
            raise ValueError("筛选高度需为非负有限数，单位为米")
    heights = data["heights"]
    indices = [i for i, z in enumerate(heights) if (low is None or z >= low) and (high is None or z <= high)]
    if not indices:
        raise ValueError("所选高度区间没有观测层，请核对上下限")
    if len(indices) == len(heights):
        return data
    def sliced(row):
        return [row[i] if i < len(row) else None for i in indices]
    metrics = {name: [sliced(row) for row in matrix] for name, matrix in data["metrics"].items()}
    result = dict(data, heights=sliced(heights), metrics=metrics, obtainRates=sliced(data.get("obtainRates") or []))
    result["stats"] = P.compute_stats(result)
    return result


def run_workflow(dsl: dict, dataset_id: str | None = None) -> dict:
    order = validate_workflow(dsl)
    row = datasets.get(dataset_id) if dataset_id else datasets.current()
    if dataset_id and not row:
        raise ValueError("工作流指定的数据集已不可用")
    try:
        payload_data = datasets.load_payload(row["id"]) if row else None
    except (OSError, ValueError) as exc:
        raise ValueError("工作流数据文件不可读，请更换数据集") from exc
    nodes = {node["id"]: node for node in dsl.get("nodes") or []}
    upstream = {key: [] for key in order}
    for edge in dsl.get("edges") or []:
        upstream[edge["to"]].append(edge["from"])
    outputs, streams = {}, {}
    for node_id in order:
        node = nodes[node_id]
        parents = upstream[node_id]
        data = streams[parents[0]] if parents else payload_data
        # Observers pass their input through. The only transform is height selection,
        # so equal retained gates imply identical matrices from the same source.
        if any(streams[key] is not data and streams[key]["heights"] != data["heights"] for key in parents[1:]):
            raise ValueError(f"节点 {node_id} 收到不同的高度范围，无法合并")
        if node["component"] == "radar-data-qc":
            data = _height_slice(data, node.get("params", {}))
        streams[node_id] = data
        heights = data.get("heights", []) if data else []
        outputs[node_id] = {
            "component": node["component"], "upstream": parents, "layers": len(heights),
            "height_range_m": [min(heights), max(heights)] if heights else [],
            "result": component_result(node["component"], data, node.get("params")),
        }
    return {
        "order": order,
        "outputs": outputs,
        "dataset_id": row["id"] if row else None,
        "dataset_name": row["name"] if row else None,
    }


def save_app(app: dict, name: str | None = None) -> dict:
    app_id = db.new_id("app")
    app = dict(app, id=app_id, name=name or app.get("name") or "未命名应用")
    stamp = db.now()
    db.execute(
        "INSERT INTO apps(id, user_id, name, config_json, dataset_id, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (app_id, db.current_user_id(), app["name"],
         json.dumps(app, ensure_ascii=False), app.get("dataset_id") or "", stamp, stamp),
    )
    db.log("INFO", "generate", "保存应用", "ok", 0, app["name"])
    return app


def save_workflow(name: str, dsl: dict) -> dict:
    validate_workflow(dsl)
    workflow_id = db.new_id("wf")
    stamp = db.now()
    db.execute(
        "INSERT INTO workflows(id, user_id, name, dsl_json, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?)",
        (workflow_id, db.current_user_id(), name or "未命名工作流",
         json.dumps(dsl, ensure_ascii=False), stamp, stamp),
    )
    db.log("INFO", "workflow", "保存工作流", "ok", 0, name)
    return {"id": workflow_id, "name": name, "dsl": dsl, "created_at": stamp}
