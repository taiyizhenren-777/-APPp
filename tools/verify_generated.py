"""离线回放本地模型编译记录。Python 独立验算，Node 运行经校验并重新签发的标准模块。"""
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "气象智创工厂移动端APP开发包_v3.1" / "app"
sys.path.insert(0, str(APP))
import studio  # noqa: E402
import studio_metric  # noqa: E402

NODE = """
import { readFileSync } from "node:fs";
const { modules, path } = JSON.parse(readFileSync(0, "utf8"));
const day = JSON.parse(readFileSync(path, "utf8"));
const runs = [];
for (const source of modules) {
  const url = "data:text/javascript;base64," + Buffer.from(source).toString("base64");
  const { run } = await import(url);
  const { samples, events } = run(day);
  runs.push({ values: samples.map(s => s.value), hits: samples.filter(s => s.hit).map(s => s.index),
              spans: events.map(e => [e.startIndex, e.endIndex]) });
}
process.stdout.write(JSON.stringify(runs));
"""


def uv(speed, direction):
    theta = math.radians(direction)
    return -speed * math.sin(theta), -speed * math.cos(theta)


def reference(day):
    """仅针对这一天两层完整的观测。风切变用东西、南北分量复算。"""
    lower, upper = [day["heights"].index(h) for h in (127, 142)]
    wind, direction = [day["metrics"][key] for key in ("wind", "dir")]
    if len(wind) != 144 or len(direction) != 144:
        raise ValueError("主办方 9 月 2 日数据应包含 144 个采样点")
    for speeds, directions in zip(wind, direction):
        a, b = speeds[lower], speeds[upper]
        shear = math.dist(uv(a, directions[lower]), uv(b, directions[upper])) / 15
        yield [shear, shear, a, 1.225 * a**2 / 2, math.hypot(a, b) / math.sqrt(2), abs(a - b), (a + b) / 2]


def main():
    seed = APP / "seed/dbs_2026-09-02.json"
    day = json.loads(seed.read_text(encoding="utf-8"))
    records = json.loads((ROOT / "参赛演示/本地模型生成记录.json").read_text(encoding="utf-8"))
    cases = [("矢量风切变", .020, 1), ("阈值追问", .030, 1), ("单层风速", 8, 2),
             ("动压", 40, 1), ("双层均方根", 8, 2), ("风速差绝对值", 1, 1), ("双层均速", 9, 1)]
    if len(records) != len(cases):
        raise ValueError("本次验算需要七份生成记录")
    modules, nodes = [], []
    for entry in records:
        if entry["mode"] != "model":
            raise ValueError("出现非模型记录")
        spec, _ = studio.read_source(entry["source"])
        studio.validate_spec(spec, day["heights"])
        # Never evaluate raw model text. Re-emit only the whitelisted spec and arithmetic expression.
        nodes.append(studio_metric.run(day, {"version": 1, "spec": spec}))
        source = studio.emit_source(spec)
        modules.append(source.replace("./studio-engine.js", (APP / "web/js/studio-engine.js").as_uri(), 1))
    process = subprocess.run(["node", "--input-type=module", "-e", NODE], check=True, timeout=30,
                             input=json.dumps({"modules": modules, "path": str(seed)}).encode(), stdout=subprocess.PIPE)
    runs = json.loads(process.stdout)
    columns = list(zip(*reference(day)))
    for i, (name, threshold, minimum) in enumerate(cases):
        run, expected = runs[i], columns[i]
        if len(run["values"]) != len(expected):
            raise ValueError(f"{name} 时次数不符")
        for t, (actual, value) in enumerate(zip(run["values"], expected)):
            if actual is None or not math.isclose(actual, value, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError(f"{name} 第 {t + 1} 个时次不符，实算 {actual}，复算 {value}")
        hits = [t for t, value in enumerate(expected) if value >= threshold]
        spans = []
        for t in hits:
            if spans and spans[-1][1] == t - 1:
                spans[-1][1] = t
            else:
                spans.append([t, t])
        spans = [s for s in spans if s[1] - s[0] + 1 >= minimum]
        if run["hits"] != hits or run["spans"] != spans:
            raise ValueError(f"{name} 达阈时次或事件边界不符")
        node = nodes[i]
        if (node["valid"] != len(expected) or node["hits"] != len(hits) or node["spans"] != spans
                or not math.isclose(node["peak"], max(expected), rel_tol=1e-12, abs_tol=1e-12)):
            raise ValueError(f"{name} 工作流复用结果不符")
        print(f"{name}　{len(expected)} 点一致　达阈 {len(hits)}　事件 {len(spans)}　工作流复核通过")


if __name__ == "__main__":
    main()
