# 团队新增 12 个参赛 AI Skill 差集举证与清单

## 一、差集计算脚本与真实运行输出（官方 59 个唯一名 vs 本包 71 个唯一名 → 新增 12 个）

### 1. 差集验证脚本

```bash
python3 -c '
import os, zipfile

z2 = "题目二资料包 2号.zip"
prefix = "题目二资料包/harness工程示例/leice-scaffold-export/leice-scaffold-export/.harness/"
with zipfile.ZipFile(z2, "r") as zf:
    off_skills = [n[len(prefix):] for n in zf.namelist() if n.startswith(prefix) and n.endswith("/SKILL.md")]
off_names = {os.path.basename(os.path.dirname(p)) for p in off_skills}

v6_harness = "04_Project_Source/.harness"
v6_skills = []
for root, _, files in os.walk(v6_harness):
    if "SKILL.md" in files:
        v6_skills.append(os.path.relpath(os.path.join(root, "SKILL.md"), v6_harness).replace("\\", "/"))
v6_names = {os.path.basename(os.path.dirname(p)) for p in v6_skills}

diff_new = sorted(v6_names - off_names)
print(f"Official SKILL.md files: {len(off_skills)} | Official unique names: {len(off_names)}")
print(f"V6 .harness SKILL.md files: {len(v6_skills)} | V6 unique names: {len(v6_names)}")
print(f"Set difference count (V6 - Official): {len(diff_new)}")
for i, name in enumerate(diff_new, 1):
    print(f"  [{i:02d}] {name}")
'
```

### 2. 真实终端输出

```text
Official SKILL.md files: 63 | Official unique names: 59
V6 .harness SKILL.md files: 75 | V6 unique names: 71
Set difference count (V6 - Official): 12
  [01] ai-app-generator
  [02] radar-data-quality
  [03] radar-hazard-algorithm
  [04] satellite-ocean-data-spec
  [05] weather-api-contract-dev
  [06] weather-app-generator
  [07] weather-code-validator
  [08] weather-component-selector
  [09] weather-data-parser
  [10] weather-data-standard-spec
  [11] weather-test-repair
  [12] weather-workflow-builder
```

> **核查结论**：官方 `.harness` 原件包含 **63 个 `SKILL.md` 文件**（其中 `base-map`、`device-markers`、`wind-barb`、`wind-particle` 在 `leice-map-2d` 与 `leice-map-3d` 各出现一次，故官方唯一目录名为 **59 个**）。团队在完整保留全部 63 个官方 `SKILL.md` 的基础上，新增 **12 个气象专有参赛 Skill**（每个均在 YAML frontmatter 显式标注 `origin: 新增参赛Skill`），合计 **75 个 `SKILL.md` 文件 / 71 个唯一目录名**，与题目给出名单 100% 吻合，无任何出入。

## 二、12 个新增参赛 Skill 逐行举证对照表

| 序号 | Skill 名 | 官方是否已有 | 实体路径 | 适用场景 | 输入信息 | 输出内容 | 验证方式 | 对应组件 |
|---|---|---|---|---|---|---|---|---|
| 1 | `ai-app-generator` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/frontend/skills/ai-app-generator/SKILL.md` | 面向低空飞行保障、港口强风防阵风调度、风电场轮毂功率推演和城市大风预警场景，当用户输... | 用户自然语言指令 `prompt`（字符串）、目标数据源标识（如 `2026... | 12 步流水线状态数组、匹配的组件 ID 列表、Kahn 拓扑排序后的工作流... | 检查生成代码是否包含 `export default` 且不含 `<scri... | `wind-profile-chart, barb-thi-chart, ppi-scan-chart, weather-risk-index` |
| 2 | `radar-data-quality` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/backend/skills/radar-data-quality/SKILL.md` | 在后端服务或数据管道读取 DBS5 平均风廓线与 PPI 径向扫描 CSV 时，需要... | 原始 CSV 单元格文本或数值矩阵，包含 `127m WindSpeed`、... | 完成质控清洗的二维数值矩阵 `values[timeIdx][heightI... | 断言 `isMissing(0) === false` 且 `isMissi... | `radar-data-qc, radar-signal-quality` |
| 3 | `radar-hazard-algorithm` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/backend/skills/radar-hazard-algorithm/SKILL.md` | 在低空飞行走廊适飞研判、港口集装箱岸桥防阵风停机告警、风电场 135m 轮毂切出保护... | 清洗后的高度数组 `heightArr`（127m~4292m）及对应实测列... | 风切变矩阵 `windShear`（单位 `1/s`）、湍流强度序列、综合风... | 验证当相邻层存在 `999` 缺测时切变率不发生伪极值；验证相同输入下 `j... | `wind-shear-analyzer, turbulence-gust-analyzer, weather-risk-index, wind-field-3d-inversion, wind-power-port-dispatch` |
| 4 | `satellite-ocean-data-spec` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/data/skills/satellite-ocean-data-spec/SKILL.md` | 响应赛题二加分项 3（结合气象卫星数据和开源数据开发），在将激光雷达数据与卫星 TB... | 主办方激光雷达实测序列（含 `127m WindSpeed`、`Max Wi... | 带显式真实性元数据标签（`isSynthetic: true/false`）... | 检查全部 6 个合成 CSV 是否包含 `SYNTHETIC-DEMO` 与... | `satellite-open-fusion-engine, spatial-fusion-gis-chart` |
| 5 | `weather-api-contract-dev` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/backend/skills/weather-api-contract-dev/SKILL.md` | 在 Python 或其他技术栈中实现 `.harness/backend/refer... | HTTP GET 请求路径（`/radar/series/dbs/*` 或 ... | 严格符合官方契约字段名与缺测值（`999`）约定的 JSON 响应报文。... | 使用 `curl` 实测全部 6 个 GET 端点返回 HTTP 200、`... | `dbs-csv-reader, ppi-csv-reader, radar-data-qc` |
| 6 | `weather-app-generator` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/frontend/skills/weather-app-generator/SKILL.md` | 在确定应用场景与所需组件列表后，生成包含时间轴回放、高度层切换、KPI 卡片、告警列... | 场景标识（`lowalt / port / windpower / publ... | 可直接挂载运行的 Vue 3 选项式单文件组件（`.vue`）或离线 Can... | 检查生成的 `.vue` 文件不含 `<script setup>`、不含非... | `wind-profile-chart, barb-thi-chart, vertical-wind-thi, ppi-scan-chart, temp-humidity-dual-line` |
| 7 | `weather-code-validator` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/frontend/skills/weather-code-validator/SKILL.md` | 在 AI 代码生成流水线的第 8 步（CodeCheck），对生成的 Vue 组件、... | 待检查的源码字符串、工作流 JSON DSL 以及 `.harness/fr... | 逐条静态检查结果报告（`PASSED / FAILED`）、违规行号定界及修... | 注入 `<script setup>`、中文注释与未过滤 `999` 的缺陷... | `radar-data-qc, weather-risk-index` |
| 8 | `weather-component-selector` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/frontend/skills/weather-component-selector/SKILL.md` | 当用户提出特定行业气象需求或选定选题向导方向时，从 `.harness/compon... | 业务需求关键词、目标观测要素（如 `127m WindSpeed`、`Max... | 无悬空依赖的组件 ID 有序列表及端口映射关系表。... | 断言返回的组件 ID 100% 存在于 `registry.json` 中，... | `dbs-csv-reader, ppi-csv-reader, satellite-open-fusion-engine, barb-thi-chart, ppi-scan-chart, spatial-fusion-gis-chart` |
| 9 | `weather-data-parser` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/backend/skills/weather-data-parser/SKILL.md` | 在构建离线数据包或后端微服务按需读取主办方 158 个原始雷达 CSV 文件（2 个... | 原始雷达 CSV 文件路径（`avewind/*.csv` 或 `PPIwi... | 零降采样、零插值的全分辨率结构化 JSON 对象（DBS 144×294，P... | 断言 DBS 输出 `144` 帧 × `294` 层（末帧 `23:50:... | `dbs-csv-reader, ppi-csv-reader, satellite-open-fusion-engine` |
| 10 | `weather-data-standard-spec` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/data/skills/weather-data-standard-spec/SKILL.md` | 在跨组件、跨前后端传输雷达测量数组或撰写数据审计报告时，统一物理量单位、缺测值定义和... | 原始 CSV 表头定义、《激光雷达CSV文件格式说明README.md》与 ... | 标准化字段字典、单位双口径映射表与数据质量审计断言规则。... | 核查 `127m WindSpeed`、`Max WindSpeed`、`Z... | `dbs-csv-reader, ppi-csv-reader, radar-data-qc, radar-signal-quality` |
| 11 | `weather-test-repair` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/backend/skills/weather-test-repair/SKILL.md` | 在 AI 生成流水线第 9~10 步（AutoTest & SelfRepair）或... | 待测应用 DOM / 内存对象 `REAL_DATA`、离线测试脚本 `ru... | 修复后的合规源码、实时断言通过率报告及离线 `26/26`（带 `--dat... | 断言应用内全部测试项与离线 `run_all_tests.py` 退出码均为... | `radar-data-qc, wind-shear-analyzer, weather-risk-index` |
| 12 | `weather-workflow-builder` | 否（官方无，含 `origin: 新增参赛Skill`） | `.harness/frontend/skills/weather-workflow-builder/SKILL.md` | 在可视化工作流画布中新增、删除、连接气象组件节点，并在运行前验证端口契约与无环拓扑顺... | 工作流节点数组 `workflowNodes`（含 `nodeId`、`co... | 6 项契约预检状态列表、Kahn 拓扑排序执行序列 `topological... | 在正常 6 节点 DAG 上验证 `hasCycle === false` ... | `dbs-csv-reader, ppi-csv-reader, radar-data-qc, wind-shear-analyzer, weather-risk-index, barb-thi-chart` |
