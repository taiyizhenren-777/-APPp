# 气象智创工坊（Meteorological AI Studio）V6

> 揭榜挂帅赛「题目二：气象软件应用生成 AI 平台及组件库」参赛作品
> 基于主办方 Harness 工程构建：**16 个标准化组件 + 75 个 AI Skill + 11 页完整 Web 应用 + 单体微服务模块**

一个包同时给出两种交付形态，均满足说明书二(一)与二(二)：

- **方向一（组件 + AI Skill）**：`.harness/` 完整工程（455 个官方原件 + 12 个新增 Skill + 1 份组件注册表），组件带统一 I/O 契约；
- **方向二（完整 APP + 微服务）**：11 页单文件 Web 应用，附 Python 标准库微服务，UI 与官方契约 API 同容器部署。

---

## 一、交付物五项

| 交付项 | 位置 | 说明 |
|---|---|---|
| 前端页面（HTML/CSS/JS） | `01_Standalone_App/Meteorological_AI_Studio_Agent_Canvas_App.html` | 5.4 MB 单文件，零 CDN，双击即用 |
| 前端组件源码（Vue 3） | `04_Project_Source/frontend/` | 18 个 `.vue`（16 组件 + 2 共享渲染器）+ `api/` + `utils/` |
| 后端接口 | `04_Project_Source/backend/radar_server.py` | 官方契约 6 端点 + `/api/v1/*` + 静态 UI |
| 配置文件 | `04_Project_Source/{Dockerfile,docker-compose.yml,requirements.txt,AGENTS.md,TASKS.md}` | 镜像、编排、依赖、AI 开发规范 |
| 依赖包说明 | `requirements.txt` + `05_Reports/04_开源合规授权清单_SBOM.md` | 零第三方 pip 依赖 |
| 部署脚本 | `start.sh` / `stop.sh` / `04_Project_Source/*.bat` | Linux 与 Windows 双套 |

---

## 二、快速开始（四种方式，任选其一）

**方式 A：只想看界面（零安装）**

双击 `01_Standalone_App/Meteorological_AI_Studio_Agent_Canvas_App.html`，浏览器直接打开 11 页应用。

**方式 B：本机起服务（推荐演示）**

```bash
# Linux / macOS
bash start.sh                 # 默认 http://127.0.0.1:8080/
bash start.sh -d              # 后台运行，PID 写入 .run/server.pid
bash stop.sh                  # 停止后台实例
```

```bat
REM Windows
04_Project_Source\启动后端服务.bat
```

浏览器打开 <http://127.0.0.1:8080/> —— 这就是**由微服务发出的**完整 Web 应用。

**方式 C：Docker（服务器部署）**

```bash
cd 04_Project_Source
docker compose up -d --build
# 打开 http://<服务器IP>:8080/
```

**方式 D：克隆后运行**

```bash
git clone <本仓库地址> meteorological-ai-studio
cd meteorological-ai-studio
bash start.sh
```

无需 `pip install`、无需 `npm install`、无需数据库。

---

## 三、环境变量与启动参数

**结论：没有任何必需的环境变量。** 三个变量均可选，命令行参数优先级高于同名环境变量。

| 环境变量 | 对应参数 | 默认值 | 说明 |
|---|---|---|---|
| `LEICE_HOST` | `--host` | `127.0.0.1` | 监听地址；容器内或对外服务用 `0.0.0.0` |
| `LEICE_PORT` | `--port` | `8080` | 服务端口 |
| `LEICE_DATA_DIR` | `--data-dir` | 包内 `.harness/.../samples` | 雷达原始 CSV 目录；不设置则用内置样例，接口仍可用 |

示例：

```bash
LEICE_PORT=9090 LEICE_HOST=0.0.0.0 bash start.sh
python3 04_Project_Source/backend/radar_server.py --port 9090 --host 0.0.0.0
```

运行时依赖：**Python 3.8+（仅标准库）**；或 Docker 20.10+。不需要 Node、不需要 JDK、不需要外网。

---

## 四、目录结构

```text
.
├── 00_README_QuickStart.md      四行速览版快速启动
├── README.md                    本文件
├── start.sh / stop.sh           Linux 启停脚本
├── 01_Standalone_App/           单文件 Web 应用（11 页）
├── 02_Data/                     数据审计摘要与来源声明
├── 02_Synthetic_Datasets/       6 个合成示意 CSV（已标注 SYNTHETIC-DEMO）
├── 03_Components_and_Skills/    组件 I/O 契约、Skill 核查表、新增 Skill 清单（镜像层）
├── 04_Project_Source/           源码
│   ├── .harness/                官方 Harness 工程（468 文件 / 75 SKILL.md / 14 条规则）
│   ├── backend/radar_server.py  微服务（契约 + UI + API）
│   ├── frontend/                Vue 组件与请求封装
│   └── tests/run_all_tests.py   26 项离线自检
├── 05_Reports/                  12 份交付与举证报告
└── 06_Demo_Guide/               演示脚本、答辩问答、PPT 大纲、提交清单
```

---

## 五、接口

| 路径 | 说明 |
|---|---|
| `GET /` | 返回完整 Web 应用（`text/html`） |
| `GET /health` | 健康检查，含 `uiServed`、组件数、Skill 数 |
| `GET /radar/series/dbs/wind-profile?file=...` | DBS 风廓线 |
| `GET /radar/series/dbs/vertical-wind?file=...` | 垂直风速 |
| `GET /radar/series/dbs/snr?file=...` | 信噪比 |
| `GET /radar/series/dbs/temperature-humidity?file=...` | 温湿度 |
| `GET /radar/series/dbs/height-obtain-rate?file=...` | 高度获取率 |
| `GET /radar/series/ppi/scan?file=...&product=wind` | PPI 扫描 |

响应信封统一为 `{"code":200,"msg":"...","data":{...}}`；失败时 HTTP 仍为 200，业务码写在 `code`，`data` 为 `null`。

---

## 六、验证

```bash
python3 04_Project_Source/tests/run_all_tests.py            # 26 项离线自检
python3 04_Project_Source/tests/run_all_tests.py --data-dir <原始CSV目录>   # 追加 762,048 格逐格复算
```

页面内「8. 测试与验证」另有 **44 项**应用内断言，可现场点击运行。

---

## 七、部署到服务器

```bash
docker compose up -d --build     # 单容器，无外部依赖
curl http://localhost:8080/health
```

云平台逐步操作：**阿里云** 见 `deploy/aliyun/README_阿里云部署.md`（含一键脚本 `deploy_ecs.sh`、systemd 单元、Nginx 反代、ACR 构建推送脚本）；腾讯云 / Azure 同理，均支持「一台云主机」或「自定义容器」两种形态。

> 服务端已兼容 PaaS 通用约定：存在 `PORT` 环境变量时自动监听 `0.0.0.0:$PORT`。

systemd 方式（不用 Docker 时）：

```ini
[Unit]
Description=Meteorological AI Studio Microservice
After=network.target

[Service]
WorkingDirectory=/opt/meteorological-ai-studio
Environment=LEICE_HOST=0.0.0.0
Environment=LEICE_PORT=8080
ExecStart=/usr/bin/python3 04_Project_Source/backend/radar_server.py

[Install]
WantedBy=multi-user.target
```

如需 HTTPS 与域名，前置 Nginx 反代到 `127.0.0.1:8080` 即可，应用本身不依赖具体域名。

---

## 八、常见问题

| 现象 | 处置 |
|---|---|
| `Address already in use` | 换端口：`LEICE_PORT=18080 bash start.sh` |
| 没有 Python | 直接双击 HTML，界面完全一致（只是地址栏为 `file://`） |
| 没有 Docker | 用 `bash start.sh`，功能相同 |
| 契约接口返回 `code=400 Missing required parameter: file` | 按契约必须带 `?file=<csv文件名>`，属正常校验 |
| 能见度显示「无实测（不推算）」 | 原始数据无该列，刻意不推算，属数据诚实性设计 |

---

## 九、数据与授权

- 实测数据来源于主办方提供的测风激光雷达 CSV（DBS 2 个文件 / PPI 156 个文件），已内嵌并做哈希校验；
- `02_Synthetic_Datasets/` 下 6 个文件为**合成示意数据**，文件名与内容均标注 `SYNTHETIC-DEMO`，仅用于演示外部数据接入格式；
- 未使用任何真实个人信息；申报统计表中的身份字段为 `【请填写】` 占位，由参赛队自行填写；
- `.harness/` 为赛事提供的 Harness 工程，其基础部分知识产权归主办方，仅限本次赛事提交与评审使用，不对外发布。
