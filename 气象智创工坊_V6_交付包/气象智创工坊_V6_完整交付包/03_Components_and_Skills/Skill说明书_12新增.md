# 气象智创工坊 V6 —— 新增 12 个参赛 AI Skill 详细说明书（五要素 + 真实列应用示例）

本说明书依据《题目二说明书》第五(一)条与《Harness学习指南（精简版）》编写，完整列出团队新增 12 个参赛 Skill 的五要素（适用场景、输入信息、执行步骤、输出内容、验证要求）与基于主办方真实雷达列名（`127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）的应用示例。

## 1. `ai-app-generator`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/frontend/skills/ai-app-generator/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：将自然语言气象业务需求转化为完整可运行的多组件应用配置与代码。需要在前端把用户输入拆解为12步生成流水线并挂载真实雷达数据时使用。
- **关联气象组件**：`wind-profile-chart, barb-thi-chart, ppi-scan-chart, weather-risk-index`
- **一、适用场景**：面向低空飞行保障、港口强风防阵风调度、风电场轮毂功率推演和城市大风预警场景，当用户输入自然语言需求并要求一键生成完整应用页面与工作流配置时触发。
- **二、输入信息**：用户自然语言指令 `prompt`（字符串）、目标数据源标识（如 `2026-09-02`）、可用组件注册表 `.harness/components/registry.json`（16项）及真实雷达列名（`127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）。
- **三、执行步骤**：1. 解析自然语言中的场景关键词与高度范围；2. 检索 16 个标准化组件并校验输入输出契约；3. 生成 DAG 节点连接拓扑并执行 Kahn 无环检查；4. 绑定实测列名并生成 Vue 3 Options API 组件源码；5. 执行静态规范检查与沙箱挂载预览。
- **四、输出内容**：12 步流水线状态数组、匹配的组件 ID 列表、Kahn 拓扑排序后的工作流 JSON DSL、符合 `.harness/frontend/rules/vue-options-api.mdc` 的 Vue 3 页面代码。
- **五、验证要求**：检查生成代码是否包含 `export default` 且不含 `<script setup>`；检查工作流节点全部存在于 16 组件白名单内；检查绑定字段仅引用真实列且对 `999` 缺测值做了跳过处理。
- **六、应用示例（真实雷达列）**：输入需求：「生成低空 127m~600m 风速与垂直风监测应用」。技能自动绑定 DBS 实测列 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 及 PPI 列 `SpectralWidth`，输出 `['dbs-csv-reader', 'radar-data-qc', 'barb-thi-chart', 'vertical-wind-thi', 'weather-risk-index']` 5 节点 DAG 与 Vue 3 Options API 代码。

## 2. `radar-data-quality`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/backend/skills/radar-data-quality/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：对激光雷达 DBS 与 PPI 测量数据执行缺测值归一化、真实零值保护与信噪比质量控制。需要在解析测量文件或组装绘图数组前清洗异常值时使用。
- **关联气象组件**：`radar-data-qc, radar-signal-quality`
- **一、适用场景**：在后端服务或数据管道读取 DBS5 平均风廓线与 PPI 径向扫描 CSV 时，需要对缺测标记、越界值、成对风羽有效性以及信噪比/获取率口径进行标准化质控时使用。
- **二、输入信息**：原始 CSV 单元格文本或数值矩阵，包含 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 等列。
- **三、执行步骤**：1. 扫描单元格：将空串、`NaN`、`999` 或 `<= -999` 统一编码为缺测值 `999`；2. 保护真实零值：对精确等于 `0` 或 `0.00` 的静风/零垂直速度观测严格保留为 `0.0`（`isMissing(0) === false`）；3. 风羽成对校验：`WindSpeed` 与 `WindDirection` 任一侧为 `999` 时两侧同步置为 `999`；4. 原始量纲保护：`MeanSNR(dB)` 与 `SpectralWidth` 保留原始工程值不做未授权换算。
- **四、输出内容**：完成质控清洗的二维数值矩阵 `values[timeIdx][heightIdx]`，以及各指标有效格数 `validCells`、缺测格数 `missingCells`、真实零值格数 `zeroCells` 统计字典。
- **五、验证要求**：断言 `isMissing(0) === false` 且 `isMissing(999) === true`；断言 2026-09-01 文件 `validCells(178,911) + missingCells(202,113) === 381,024` 且 `zeroCells === 26,807`。
- **六、应用示例（真实雷达列）**：读取 `2026-09-02` 第 0 帧时，`127m WindSpeed` 为 `9.2 m/s`（有效保留），`4292m` 处 `WindSpeed` 为 `999`（判定缺测），`ZWind` 中出现的 `0.00 m/s` 完整保留为 `0.0`，`MeanSNR(dB)` 与 `SpectralWidth` 原样输出。

## 3. `radar-hazard-algorithm`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/backend/skills/radar-hazard-algorithm/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：基于激光雷达多高度层实测风廓线计算垂直风切变率、湍流强度、阵风因子与低空适航风险指数。需要量化评估低空飞行、港口作业或风电切出风险时使用。
- **关联气象组件**：`wind-shear-analyzer, turbulence-gust-analyzer, weather-risk-index, wind-field-3d-inversion, wind-power-port-dispatch`
- **一、适用场景**：在低空飞行走廊适飞研判、港口集装箱岸桥防阵风停机告警、风电场 135m 轮毂切出保护等场景下，需根据相邻高度层风速差和脉动标准差计算物理危险指标时使用。
- **二、输入信息**：清洗后的高度数组 `heightArr`（127m~4292m）及对应实测列 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`。
- **三、执行步骤**：1. 遍历相邻高度层计算垂直风切变率 $S = |\Delta V| / \Delta z$（任一侧为 `999` 则结果置 `999`）；2. 读取 `Max WindSpeed` 与平均风速计算阵风系数及湍流强度 $TI = \sigma / V$；3. 将水平风速、风切变率、垂直气流 `ZWind` 与获取率输入纯函数 `judgeWindow(sample)`；4. 输出 0~100 综合风险分与 `GO / CAUTION / NOGO` 三态判定及触发规则明细。
- **四、输出内容**：风切变矩阵 `windShear`（单位 `1/s`）、湍流强度序列、综合风险评分 `riskScore`（0~100）、适飞等级 `grade` 及超阈值告警列表。
- **五、验证要求**：验证当相邻层存在 `999` 缺测时切变率不发生伪极值；验证相同输入下 `judgeWindow(sample)` 恒返回相同等级与相同规则顺序。
- **六、应用示例（真实雷达列）**：当某高度层实测 `127m WindSpeed` 达 `12.5 m/s`、`Max WindSpeed` 达 `16.2 m/s`、垂直气流 `ZWind` 为 `-0.71 m/s`、且结合 `MeanSNR(dB)` 与 `SpectralWidth` 质控有效时，纯函数判定输出 `NOGO（禁飞）` 并列出超阈值规则依据。

## 4. `satellite-ocean-data-spec`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/data/skills/satellite-ocean-data-spec/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：规范气象卫星云顶亮温、开源再分析边界层与海洋浮标数据的时间对齐及诚实来源标注。需要接入多源气象海洋数据或区分实测数据与合成示意数据时使用。
- **关联气象组件**：`satellite-open-fusion-engine, spatial-fusion-gis-chart`
- **一、适用场景**：响应赛题二加分项 3（结合气象卫星数据和开源数据开发），在将激光雷达数据与卫星 TBB、ERA5 边界层高度、海浪浮标有效波高协同展示时使用。
- **二、输入信息**：主办方激光雷达实测序列（含 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）及 `02_Synthetic_Datasets/` 下的多源数据文件。
- **三、执行步骤**：1. 以激光雷达 10 分钟时间步长（144 帧）为基准对齐时间轴；2. 核查外部数据集来源属性：凡属合成示意文件，强制写入 `DatasetSource = SYNTHETIC-DEMO` 与 `License = N/A - synthetic demo`；3. 对由实测风场时间相位推演的展示量（如 TBB、波高、云量）强制附加“推演/非实测”标签；4. 对无实测列的要素（如能见度）严格显示“无实测（不推算）”。
- **四、输出内容**：带显式真实性元数据标签（`isSynthetic: true/false`）的多源时空对齐序列与空间分布叠加矩阵。
- **五、验证要求**：检查全部 6 个合成 CSV 是否包含 `SYNTHETIC-DEMO` 与 `N/A - synthetic demo`；检查界面能见度锚点绝不编造数值且显示“无实测（不推算）”。
- **六、应用示例（真实雷达列）**：在星-地-海联合视图中，底层读取实测列 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 与 `SpectralWidth`，叠加层读取合成示意 CSV 并显式标注 `SYNTHETIC-DEMO（合成示意，非实测）`。

## 5. `weather-api-contract-dev`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/backend/skills/weather-api-contract-dev/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：按官方 series-api-contract.md 实现或校验 /radar/series 六个标准 GET 端点。需要开发后端雷达数据服务、统一响应信封或处理 X-Lang 本地化时使用。
- **关联气象组件**：`dbs-csv-reader, ppi-csv-reader, radar-data-qc`
- **一、适用场景**：在 Python 或其他技术栈中实现 `.harness/backend/references/series-api-contract.md` 规定的 6 个标准雷达序列接口，确保前端图表组件零适配直接取数时使用。
- **二、输入信息**：HTTP GET 请求路径（`/radar/series/dbs/*` 或 `/radar/series/ppi/scan`）、查询参数 `file` 与 `product`、请求头 `X-Lang`（`Cn` 或其他）。
- **三、执行步骤**：1. 使用 `safe_join` 校验 `file` 参数防止目录穿越（越界或缺失返回 HTTP 200 + `code: 400` + `data: null`）；2. 动态解析 CSV 表头提取 `heightArr` 并转换时间格式为 `YYYY-MM-DD HH:mm:ss`；3. 按契约组装 `times`、`heightArr`、`values`、`dirs`、`angles`、`pitch`、`unit`；4. 读取 `X-Lang` 头设置中英文 `msg` 并封装为 `{code, msg, data}`。
- **四、输出内容**：严格符合官方契约字段名与缺测值（`999`）约定的 JSON 响应报文。
- **五、验证要求**：使用 `curl` 实测全部 6 个 GET 端点返回 HTTP 200、`code === 200`，且缺失 `file` 或传入 `../` 时返回 HTTP 200、`code === 400`、`data === null`。
- **六、应用示例（真实雷达列）**：请求 `GET /radar/series/dbs/wind-profile?file=avewind/...csv`（头 `X-Lang: Cn`），服务提取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`，校验 PPI `SpectralWidth`，返回 `{code: 200, msg: '操作成功', data: {times, heightArr, values, dirs, unit: 'm/s'}}`。

## 6. `weather-app-generator`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/frontend/skills/weather-app-generator/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：根据场景模板与组件契约组装气象监测应用界面与交互逻辑。需要生成符合 Vue 3 选项式 API 规范的业务监测页面时使用。
- **关联气象组件**：`wind-profile-chart, barb-thi-chart, vertical-wind-thi, ppi-scan-chart, temp-humidity-dual-line`
- **一、适用场景**：在确定应用场景与所需组件列表后，生成包含时间轴回放、高度层切换、KPI 卡片、告警列表与多图表联动的完整前端业务页面时使用。
- **二、输入信息**：场景标识（`lowalt / port / windpower / public`）、组件列表及数据源字段映射（`127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）。
- **三、执行步骤**：1. 按照 `.harness/frontend/rules/vue-options-api.mdc` 构建 `export default { data(), computed: {}, methods: {} }` 骨架；2. 通过 `@/utils/request` 请求 `/radar/series/*` 接口获取绘图数组；3. 将返回数组绑定至风羽图、垂直风时高图、PPI 扫描图与温湿双轴图；4. 添加缺测值 `999` 渲染跳过守卫与英文 ASCII 注释。
- **四、输出内容**：可直接挂载运行的 Vue 3 选项式单文件组件（`.vue`）或离线 Canvas 2D 交互视图。
- **五、验证要求**：检查生成的 `.vue` 文件不含 `<script setup>`、不含非 ASCII 源码注释、且所有图表在遇到 `999` 时正确断线跳过。
- **六、应用示例（真实雷达列）**：生成低空保障页面时，脚本在 `methods.loadAllSeries()` 中请求风廓线与垂直风接口，绑定 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 与 PPI `SpectralWidth`，驱动 6 幅图表同步回放。

## 7. `weather-code-validator`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/frontend/skills/weather-code-validator/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：对生成的气象前后端源码执行 Harness 规则静态检查与数据契约核验。需要在代码生成后验证是否违反 Options API、UTF-8 ASCII 注释或安全规则时使用。
- **关联气象组件**：`radar-data-qc, weather-risk-index`
- **一、适用场景**：在 AI 代码生成流水线的第 8 步（CodeCheck），对生成的 Vue 组件、JS 脚本和后端代码进行自动化合规审查时触发。
- **二、输入信息**：待检查的源码字符串、工作流 JSON DSL 以及 `.harness/frontend/rules/*.mdc` 与 `.harness/backend/rules/*.mdc` 共 14 个规则文件。
- **三、执行步骤**：1. 检查 Vue 组件是否误用 `<script setup>` 或组合式 API；2. 扫描源码注释是否包含非 ASCII 字符（遵循 `utf8-generation.mdc`）；3. 检查是否包含真实 IP/密钥（遵循 `no-real-environment-data.mdc`）或危险函数 `eval()`；4. 检查计算逻辑是否在引用 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 前过滤了 `999` 缺测值。
- **四、输出内容**：逐条静态检查结果报告（`PASSED / FAILED`）、违规行号定界及修复建议指令。
- **五、验证要求**：注入 `<script setup>`、中文注释与未过滤 `999` 的缺陷样本时，验证器必须 100% 检出并报错阻断。
- **六、应用示例（真实雷达列）**：当检测到代码对含 `999` 的 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 或 `SpectralWidth` 数组直接求均值且使用了 `<script setup>` 时，立即输出 3 条违规项并移交自愈模块修复。

## 8. `weather-component-selector`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/frontend/skills/weather-component-selector/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：从 16 个标准化气象组件注册表中检索匹配业务需求的最小完备组件子集。需要根据物理量列名或图表类型自动选型并验证依赖闭包时使用。
- **关联气象组件**：`dbs-csv-reader, ppi-csv-reader, satellite-open-fusion-engine, barb-thi-chart, ppi-scan-chart, spatial-fusion-gis-chart`
- **一、适用场景**：当用户提出特定行业气象需求或选定选题向导方向时，从 `.harness/components/registry.json` 中检索组件并验证输入输出端口类型匹配时使用。
- **二、输入信息**：业务需求关键词、目标观测要素（如 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）及 16 组件注册表。
- **三、执行步骤**：1. 解析需求涉及的数据源类型（DBS / PPI / 卫星海洋融合）；2. 匹配数据读取解析层（3个）、质量控制层（2个）、数值计算与风险层（5个）、图表可视化层（6个）组件；3. 递归补齐每个组件的 `dependencies` 依赖项；4. 验证全部选中组件的 `inputs` 与 `outputs` 契约字段完整闭合。
- **四、输出内容**：无悬空依赖的组件 ID 有序列表及端口映射关系表。
- **五、验证要求**：断言返回的组件 ID 100% 存在于 `registry.json` 中，且任意组件的 `dependencies` 均在选中集合或注册表内（0 悬挂）。
- **六、应用示例（真实雷达列）**：针对「多仰角 PPI 扫描与信噪比质控」需求，根据 `MeanSNR(dB)`、`SpectralWidth`、`127m WindSpeed`、`Max WindSpeed`、`ZWind` 字段特征，自动选出 `['ppi-csv-reader', 'radar-data-qc', 'radar-signal-quality', 'ppi-scan-chart']`。

## 9. `weather-data-parser`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/backend/skills/weather-data-parser/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：全量解析脉冲相干测风激光雷达 DBS5 风廓线与 PPI 径向扫描 CSV 文件。需要动态提取 294 个高度层、229 个距离门或归一化时间戳时使用。
- **关联气象组件**：`dbs-csv-reader, ppi-csv-reader, satellite-open-fusion-engine`
- **一、适用场景**：在构建离线数据包或后端微服务按需读取主办方 158 个原始雷达 CSV 文件（2 个 DBS + 156 个 PPI）时使用。
- **二、输入信息**：原始雷达 CSV 文件路径（`avewind/*.csv` 或 `PPIwind/*.csv`）。
- **三、执行步骤**：1. 读取表头行，用正则 `^(\d+)m\s+(.+)$` 动态提取全部高度层（127m~4292m 共 294 层）或距离门（300m~34500m 共 229 库），绝不硬编码分辨率；2. 用正则 `^(\d{4})-?(\d{2})-?(\d{2})\s+(\d{1,2}):(\d{1,2}):(\d{1,2})` 修复带尾随点号的时间戳为 `YYYY-MM-DD HH:mm:ss`；3. 按时间或方位角升序去重排列；4. 全量提取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 等列。
- **四、输出内容**：零降采样、零插值的全分辨率结构化 JSON 对象（DBS 144×294，PPI 84×229）及落盘审计摘要 `data_audit_summary.json`。
- **五、验证要求**：断言 DBS 输出 `144` 帧 × `294` 层（末帧 `23:50:00`，顶层 `4292m`），PPI 输出 `84` 射线 × `229` 距离门（`300m~34500m`）。
- **六、应用示例（真实雷达列）**：解析 `CDL_3D10K_..._20260902 000002.csv` 与 `PitchAngle2.81` PPI CSV，动态提取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 及 `SpectralWidth`，并将损坏时间 `20260831 08:02:9.` 修复为 `2026-08-31 08:02:09`。

## 10. `weather-data-standard-spec`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/data/skills/weather-data-standard-spec/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：定义激光雷达观测数据的字段命名、单位口径、缺测编码与真实零值保护标准。需要核查数据说明书与接口契约差异或统一前后端数据口径时使用。
- **关联气象组件**：`dbs-csv-reader, ppi-csv-reader, radar-data-qc, radar-signal-quality`
- **一、适用场景**：在跨组件、跨前后端传输雷达测量数组或撰写数据审计报告时，统一物理量单位、缺测值定义和获取率换算规则时使用。
- **二、输入信息**：原始 CSV 表头定义、《激光雷达CSV文件格式说明README.md》与 `.harness/backend/references/series-api-contract.md`。
- **三、执行步骤**：1. 统一缺测值标准：仅 `999`、`<= -999`、`NaN`、空串判为缺测；真实 `0.0` 严格作为有效观测保留；2. 明确 `DataObtainRate` 口径：原始列为 `0~1` 小数，展示与高度获取率接口统一转换为 `[0, 100]%`；3. 明确单位差异披露：`SpectralWidth` 在 README 为 `m/s`、在契约为 `MHz`，`MeanSNR(dB)` 原始值达 `4034~26549`，未获公式前保留原值并双口径标注；4. 明确空间边界：测量文件无经纬度，严禁虚构地理坐标。
- **四、输出内容**：标准化字段字典、单位双口径映射表与数据质量审计断言规则。
- **五、验证要求**：核查 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 五类字段在前端展示与后端接口中的单位及缺测处理 100% 一致。
- **六、应用示例（真实雷达列）**：审计 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 与 `SpectralWidth` 时，按本规范保留 `2026-09-01` 中的 `26,807` 个真实 `0.0` 格，并将 `MeanSNR(dB)` 高值显式标注“原始列值，未做 dB 换算”。

## 11. `weather-test-repair`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/backend/skills/weather-test-repair/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：执行自动化断言测试并对检出的代码或数据契约违规项进行自愈修复与复验。需要运行应用内实时断言、离线全量复算脚本或自动修复违规代码时使用。
- **关联气象组件**：`radar-data-qc, wind-shear-analyzer, weather-risk-index`
- **一、适用场景**：在 AI 生成流水线第 9~10 步（AutoTest & SelfRepair）或工程交付门禁验收阶段，执行内存断言与原始 CSV 逐格复算并修复异常时使用。
- **二、输入信息**：待测应用 DOM / 内存对象 `REAL_DATA`、离线测试脚本 `run_all_tests.py` 及静态检查报错日志。
- **三、执行步骤**：1. 运行应用内全部实时内存断言函数 `window.TESTS`（校验数据维度、缺测守卫、组件闭包、Kahn 排序、业务 APP 九项交付物）；2. 若检出 `<script setup>`、中文注释或未过滤 `999` 等错误，自动重写为合规的 Options API 与缺测过滤代码；3. 重新执行静态检查与断言测试直至 100% 通过；4. 导出含实际测量值 `actual` 与耗时 `elapsedMs` 的 JSON 验证报告。
- **四、输出内容**：修复后的合规源码、实时断言通过率报告及离线 `26/26`（带 `--data-dir` 为 `27/27`）复算终端输出。
- **五、验证要求**：断言应用内全部测试项与离线 `run_all_tests.py` 退出码均为 `0`，无任何硬编码静态 `PASSED`。
- **六、应用示例（真实雷达列）**：针对引用 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 的生成代码，自动修复缺测漏检并复验通过全部应用内断言与 762,048 格原始 CSV 逐格复算。

## 12. `weather-workflow-builder`（新增参赛 Skill）

- **实体文件路径**：`04_Project_Source/.harness/frontend/skills/weather-workflow-builder/SKILL.md`
- **来源标识（origin）**：`新增参赛Skill`
- **触发描述（description）**：构建低代码可视化有向无环图(DAG)工作流并执行 Kahn 拓扑排序与 6 项运行前契约预检。需要编排多组件数据流或拦截循环依赖时使用。
- **关联气象组件**：`dbs-csv-reader, ppi-csv-reader, radar-data-qc, wind-shear-analyzer, weather-risk-index, barb-thi-chart`
- **一、适用场景**：在可视化工作流画布中新增、删除、连接气象组件节点，并在运行前验证端口契约与无环拓扑顺序时使用。
- **二、输入信息**：工作流节点数组 `workflowNodes`（含 `nodeId`、`compId`、`params`、`inputFrom`、`outputType`）及 16 组件注册表。
- **三、执行步骤**：1. 执行节点存在性检查（全部 `compId` 在注册表中）；2. 执行参数 Schema 与必填项完整性检查；3. 执行上下游端口连接与组件 `dependencies` 闭合检查；4. 运行 `runKahnTopologicalSort(nodes)` 计算入度表与队列，若访问节点数小于总节点数则判定存在环路（`hasCycle: true`）并阻断执行；5. 输出结构化工作流 JSON DSL。
- **四、输出内容**：6 项契约预检状态列表、Kahn 拓扑排序执行序列 `topologicalExecutionOrder` 及可导出的工作流 JSON DSL。
- **五、验证要求**：在正常 6 节点 DAG 上验证 `hasCycle === false` 且输出完整拓扑序列；在注入环路（如 `node_1` 依赖 `node_6`）时验证 `hasCycle === true` 并 100% 拦截报错。
- **六、应用示例（真实雷达列）**：将读取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 的 `dbs-csv-reader` 与读取 `SpectralWidth` 的 `ppi-csv-reader` 接入 `radar-data-qc` -> `wind-shear-analyzer` -> `weather-risk-index`，Kahn 拓扑排序输出 `node_1 -> node_2 -> node_3 -> node_4 -> node_5 -> node_6`。

