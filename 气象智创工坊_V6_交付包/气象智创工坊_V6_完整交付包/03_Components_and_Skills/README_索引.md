# 03_Components_and_Skills 组件注册表与 AI Skill 索引说明

## 一、重要声明（组件注册表与 SKILL.md 实体归属）

1. **组件注册表自建声明**：**官方未提供组件注册表；本表为团队按 Harness 组件管理机制自建的 16 条注册表，继承官方 41 个绘图/地图 widget 能力。**
   - 主文件路径：`04_Project_Source/.harness/components/registry.json`
   - 镜像文件路径：`03_Components_and_Skills/registry_16_components.json`
   - 两份文件字节与 SHA256 哈希完全一致（`d3bb9febc6fb2a51eac02cdec16f949d17b50c45bd522153074a40f7d4324477`）。
2. **SKILL.md 实体唯一存放原则**：
   - 全部 **75 个 `SKILL.md`** 实体文件（含官方 63 个 `SKILL.md` + 团队新增 12 个 `SKILL.md`，共 **71 个唯一技能目录名**）仅存放于 `04_Project_Source/.harness/` 对应分区目录下，本 `03_Components_and_Skills/` 目录不再重复存放 `SKILL.md` 副本，彻底消除双份维护不一致风险。

## 二、双交付形式与技术栈中立声明（响应赛题说明书第五条）

1. **双交付形式齐备**：
   - **完整 Harness 工程交付**：位于 `04_Project_Source/.harness/`，完整包含官方基线 **455 个原件文件**（63 个官方 `SKILL.md`、14 个 `.mdc` 规则文件、322 个 `frontend/widgets` 文件、Java 参考实现与 `samples/` 样例集）+ 团队自建 **16 条组件注册表**（`.harness/components/registry.json`）+ 团队新增 **12 个参赛 `SKILL.md`**（合计 **75 个 `SKILL.md`**，共 468 个 `.harness` 文件）。
   - **单体微服务与独立应用交付**：位于 `04_Project_Source/backend/radar_server.py`、`Dockerfile`、`docker-compose.yml`、`启动后端服务.bat` 以及 `01_Standalone_App/Meteorological_AI_Studio_Agent_Canvas_App.html`（11 页完整应用，含第 11 页业务应用 APP）。
2. **技术栈不受限说明**：
   - 根据 `.harness/backend/references/series-api-contract.md` 与 `.harness/backend/rules/backend-java-spring.mdc` 原文规定：**技术栈不受限：官方参考实现为 Java 17 + Spring Boot 3.2，本工程用 Python 标准库实现同一契约**（完整实现 `/radar/series` 下全部 6 个官方 GET 端点及 `/api/v1/*` 扩展端点，零第三方 pip 依赖，双击或命令即起）。

## 三、本目录文件清单

| 文件名 | 用途说明 |
|---|---|
| `registry_16_components.json` | 16 个标准化气象组件注册表镜像（与 `04_Project_Source/.harness/components/registry.json` SHA256 完全一致：`d3bb9febc6fb2a51eac02cdec16f949d17b50c45bd522153074a40f7d4324477`） |
| `README_索引.md` | 本索引文件：说明组件注册表来源、75 个 Skill 实体位置、双交付形态与技术栈说明 |
| `新增Skill清单_12.md` | 官方 59 个唯一 Skill 名与本包 71 个唯一 Skill 名的差集脚本、真实运行输出及 12 个新增 Skill 逐行举证表 |
| `Skill_规范核查_75.md` | `04_Project_Source/.harness/` 下全部 75 个 `SKILL.md`（官方 63 + 新增 12）的逐行结构与五要素合规核查表 |
| `Skill说明书_12新增.md` | 团队新增 12 个参赛 Skill 的详细五要素说明书与真实雷达列名应用示例 |
| `IO_Contract_16.md` | 16 个标准化组件的 15 字段元规范、全部输入输出参数（`name/type/unit/required/desc`）与 `missingPolicy` 契约表 |
| `组件说明书_16.md` | 16 个标准化组件的功能用途、输入输出、运行环境、示例调用及赛题六类能力点映射表 |
