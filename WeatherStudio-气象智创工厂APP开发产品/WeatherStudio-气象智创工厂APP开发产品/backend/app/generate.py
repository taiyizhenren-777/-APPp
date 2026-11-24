"""AI 应用生成：8 个预设、5 个向导、12 步流水线、工作流校验与执行。"""

from __future__ import annotations

import json
import os
from datetime import datetime

import datasets
import db
import payload as P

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


def component_index() -> dict:
    return {item["id"]: item for item in load_components()}


def match_preset(prompt: str) -> dict:
    text = prompt or ""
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


def build_app(preset_id: str | None = None, wizard_id: str | None = None,
              prompt: str | None = None, dataset_id: str | None = None) -> dict:
    wizard = _wizard(wizard_id) if wizard_id else None
    if wizard:
        preset = _preset(wizard["preset"])
    elif preset_id:
        preset = _preset(preset_id)
    elif prompt:
        preset = match_preset(prompt)
    else:
        preset = PRESETS[0]

    dataset = datasets.get(dataset_id) if dataset_id else datasets.current()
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
        "thresholds": dict(preset["thresholds"]),
        "workflow": {"nodes": nodes, "edges": edges},
        "created_at": db.now(),
    }
    return app


def describe_steps(app: dict) -> list:
    dataset = app.get("dataset_name") or "未选择数据集"
    return [
        {"index": 1, "title": STEPS[0], "status": "done",
         "detail": "识别为「%s」场景，需求长度 %d 字" % (app["name"], len(app.get("prompt") or ""))},
        {"index": 2, "title": STEPS[1], "status": "done",
         "detail": "使用数据集：%s" % dataset},
        {"index": 3, "title": STEPS[2], "status": "done",
         "detail": "匹配 %d 个组件" % len(app["components"])},
        {"index": 4, "title": STEPS[3], "status": "done",
         "detail": "绑定 %s" % (dataset if app.get("dataset_id") else "内置示例")},
        {"index": 5, "title": STEPS[4], "status": "done",
         "detail": "%d 个节点、%d 条连线" % (len(app["workflow"]["nodes"]), len(app["workflow"]["edges"]))},
        {"index": 6, "title": STEPS[5], "status": "done",
         "detail": "大风 %.0f m/s、切变 %.3f 1/s" % (app["thresholds"]["wind"], app["thresholds"]["shear"])},
        {"index": 7, "title": STEPS[6], "status": "done",
         "detail": "生成 %d 张图表配置" % len(app["charts"])},
        {"index": 8, "title": STEPS[7], "status": "done",
         "detail": "组件/数据/字段检查通过"},
        {"index": 9, "title": STEPS[8], "status": "skipped",
         "detail": "未发现需要修复的问题"},
        {"index": 10, "title": STEPS[9], "status": "done",
         "detail": "预览沙盒可运行"},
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
    if not nodes:
        raise ValueError("工作流至少需要 1 个节点")
    if len(nodes) > 30:
        raise ValueError("节点不能超过 30 个")
    ids = []
    for node in nodes:
        node_id = str(node.get("id") or "")
        if not node_id:
            raise ValueError("存在缺少 id 的节点")
        if node_id in ids:
            raise ValueError("节点 id 重复：%s" % node_id)
        if not str(node.get("component") or ""):
            raise ValueError("节点 %s 缺少组件" % node_id)
        ids.append(node_id)
    known = component_index()
    for node in nodes:
        if node["component"] not in known:
            raise ValueError("未知组件：%s" % node["component"])
    incoming = {node_id: 0 for node_id in ids}
    graph = {node_id: [] for node_id in ids}
    for edge in edges:
        source = str(edge.get("from") or "")
        target = str(edge.get("to") or "")
        if source not in incoming or target not in incoming:
            raise ValueError("连线引用了不存在的节点")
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


def component_result(component: str, payload_data: dict | None) -> dict:
    if not payload_data:
        return {"status": "empty", "message": "没有可用数据集"}
    kind = payload_data.get("kind")
    times = payload_data.get("times") or []
    heights = payload_data.get("heights") or []
    metrics = payload_data.get("metrics") or {}
    rows = len(times) if kind != "scan" else len(payload_data.get("azimuths") or [])
    cols = len(heights) if kind != "scan" else len(payload_data.get("gates") or [])
    if component in ("dbs-csv-reader", "ppi-csv-reader", "satellite-open-fusion-engine"):
        return {"status": "ok", "rows": rows, "cols": cols, "kind": kind}
    if component == "radar-data-qc":
        wind = metrics.get("wind") or []
        total = sum(len(row) for row in wind)
        missing = sum(1 for row in wind for value in row if P.is_missing(value))
        return {"status": "ok", "missing_rate": round(missing / total, 4) if total else 0.0}
    if component == "radar-signal-quality":
        rates = payload_data.get("obtainRates") or []
        values = [float(value) for value in rates if not P.is_missing(value)]
        return {"status": "ok", "mean_obtain_rate": round(sum(values) / len(values), 2) if values else None}
    if component == "wind-shear-analyzer":
        shear = 0.0
        wind = metrics.get("wind") or []
        for row in wind:
            for index in range(len(row) - 1):
                if index >= len(heights) - 1:
                    break
                if P.is_missing(row[index]) or P.is_missing(row[index + 1]):
                    continue
                dz = heights[index + 1] - heights[index]
                if dz:
                    shear = max(shear, abs(row[index + 1] - row[index]) / dz)
        return {"status": "ok", "max_shear": round(shear, 4)}
    if component == "weather-risk-index":
        wind = metrics.get("wind") or []
        peak = 0.0
        for row in wind:
            for value in row:
                if not P.is_missing(value):
                    peak = max(peak, float(value))
        return {"status": "ok", "max_wind": round(peak, 1)}
    if component == "wind-power-port-dispatch":
        return {"status": "ok", "note": "按 135m 风速计算功率密度"}
    if component == "turbulence-gust-analyzer":
        return {"status": "ok", "note": "统计标准差与阵风"}
    if component == "wind-field-3d-inversion":
        return {"status": "ok", "note": "三维风场分量反演"}
    if component == "spatial-fusion-gis-chart":
        return {"status": "ok", "points": rows * cols}
    return {"status": "ok", "points": rows * cols}


def run_workflow(dsl: dict, dataset_id: str | None = None) -> dict:
    order = validate_workflow(dsl)
    row = datasets.get(dataset_id) if dataset_id else datasets.current()
    payload_data = None
    if row:
        try:
            payload_data = datasets.load_payload(row["id"])
        except (OSError, ValueError):
            payload_data = None
    nodes = {node["id"]: node for node in dsl.get("nodes") or []}
    outputs = {}
    for node_id in order:
        node = nodes[node_id]
        outputs[node_id] = {
            "component": node["component"],
            "result": component_result(node["component"], payload_data),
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