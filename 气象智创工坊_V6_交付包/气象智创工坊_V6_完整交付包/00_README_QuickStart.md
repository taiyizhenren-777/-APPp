# 气象智创工坊 (Meteorological AI Studio) V6 —— 揭榜挂帅赛「题目二」完整交付包

> **【运行环境四行速览】**
> 1. **操作系统与浏览器**：支持 Windows 10/11 x64、macOS、Linux；浏览器需 Edge 100+ 或 Chrome 100+（单文件 HTML **零外部 CDN 请求**，断网双击直开）。
> 2. **后端与测试环境**：Python 3.8+ **零第三方 pip 依赖**（纯标准库实现），默认监听 `127.0.0.1:8080`（可通过 `--port` 修改）。
> 3. **三条启动路径**：① 双击 `01_Standalone_App/Meteorological_AI_Studio_Agent_Canvas_App.html`；② 双击 `04_Project_Source/启动后端服务.bat`；③ 启动 `04_Project_Source/启动后端服务.bat` 后浏览器打开 `http://127.0.0.1:8080/`（**同一模块同时提供 UI 与 API**）；④ `docker compose up --build` 后打开 `http://localhost:8080/`。
> 4. **断网可用与降级**：断网下 **11 个核心页面**、全量 `144×294` DBS 与 `6×84×229` PPI 实测数据、第 11 页业务应用 APP（F1–F9）、44 项应用内断言与 26/27 项离线测试 **100% 可用**。

## 一、交付包目录结构（7 大标准分区，含完整官方 `.harness` 基线与源码）

- `00_README_QuickStart.md`：本快速启动与全局口径说明
- `01_Standalone_App/Meteorological_AI_Studio_Agent_Canvas_App.html`：独立免安装单文件全功能平台（**11 个页面**，内嵌全量 `144×294` DBS 与 `6×84×229` PPI 实测数据，零外部 CDN 依赖）
- `02_Data/`：主办方 158 个实测雷达 CSV 的落盘审计摘要 `data_audit_summary.json` 与 `数据来源与合成声明.md`
- `02_Synthetic_Datasets/`：6 个多源拓展演示 CSV（全部显式标注 `DatasetSource=SYNTHETIC-DEMO`、`License=N/A - synthetic demo`，合成示意，非实测）
- `03_Components_and_Skills/`：团队按 Harness 机制自建的 **16 个标准化组件注册表镜像** `registry_16_components.json`、`README_索引.md`、`新增Skill清单_12.md`、`Skill_规范核查_75.md`、`Skill说明书_12新增.md`、`IO_Contract_16.md`、`组件说明书_16.md`（注：**75 个 `SKILL.md` 实体文件**统一存放于 `04_Project_Source/.harness/` 下）
- `04_Project_Source/`：
  - `.harness/`：完整并入官方基线 **455 个原件文件**（63 个官方 `SKILL.md`、14 个 `.mdc` 规则、322 个 `frontend/widgets` 文件、`leice-radar-series` 参考实现与 `samples/`）+ 团队新增 **12 个参赛 `SKILL.md`**（合计 **75 个 `SKILL.md` / 71 个唯一目录名**）+ 自建 `.harness/components/registry.json`
  - `backend/radar_server.py`：Python 3.8+ 标准库 HTTP 微服务（完整实现官方 `/radar/series` **6 个 GET 契约端点** + `/api/v1/*` 扩展端点）
  - `frontend/components/`：遵循 Vue 3 Options API 的标准化气象组件（`LeiceWindProfileChart.vue`、`LeiceWindShearMatrix.vue`）
  - `tests/run_all_tests.py`：自包含自动化验证脚本（无参运行 **26/26 PASSED**，传入 `--data-dir` 原始 CSV 目录运行 **27/27 PASSED**）
  - `启动后端服务.bat` / `运行测试.bat` / `检查环境.bat` / `Dockerfile` / `docker-compose.yml` / `AGENTS.md` / `TASKS.md`
- `05_Reports/`：数据真实性声明、应用内断言与离线自检报告、系统架构与微服务说明、SBOM 合规清单、四大业务场景价值专篇、Harness 规范符合性举证（07）、运行环境与现场演示手册（08）、知识产权与授权说明（09）、官方契约符合性对照（10）、以及保留 7 处待填占位符的 `申报作品统计表_已填完版.docx`
- `06_Demo_Guide/`：现场演示脚本（01）、评委高频追问与标准回答（02）、业务 APP 演示脚本（03）、提交清单与命名规范（04）、答辩 PPT 大纲与逐页文案（05）

## 二、全局唯一核定数字口径

- **官方 `.harness` 原件基线**：`455` 个文件 / `63` 个官方 `SKILL.md`（`59` 个唯一目录名）/ `14` 个 `.mdc` 规则文件（4 后端 + 10 前端）/ `322` 个 `frontend/widgets` 文件
- **本包 `.harness` 技能总数**：`75` 个 `SKILL.md` 文件（官方 `63` 个 + 团队新增 `12` 个参赛 Skill，共 `71` 个唯一目录名）
- **标准化气象组件**：`16` 个（数据读取解析 `3` + 数据质量控制 `2` + 图表与可视化 `6` + 数值计算与风险 `5`；`7` 个继承既有能力 + `9` 个新增组件；15 字段元规范 `16/16` 达标，0 悬挂依赖）
- **平台页面总数**：`11` 个核心页面（Page 0 轻量意图路由网络 ~ Page 9 项目管理 + **新增第 11 页「10. 业务应用 APP：低空飞行保障与港口作业气象平台」F1–F9 九项硬性交付物**）
- **实测雷达数据规模**：DBS `2` 个文件 × `144` 帧（10min 步长，`00:00:00`~`23:50:00`）× `294` 层（`127m~4292m`）= 每指标 `42,336` 格、9 指标 `381,024` 格/文件；PPI `156` 个文件（内嵌 `6` 个仰角代表时次 × `84` 射线 × `229` 距离库 `300m~34500m`，其余 `150` 个由微服务按需读取）
- **自动化验证断言**：应用内实时内存断言 **`44/44 PASSED`**；离线自检脚本 **`26/26 PASSED`**（加 `--data-dir` 全量 CSV 复算 **`27/27 PASSED`**）
