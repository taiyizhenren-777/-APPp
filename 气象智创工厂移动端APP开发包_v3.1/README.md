# 气象工作台 v3.1
> **v3.1**：干净机器可运行——可选依赖改为延迟导入，启动脚本首次自动检查/安装依赖，PDF 上传限制修正。详见 [CHANGES_v3.1.md](CHANGES_v3.1.md)。

> **v3.0**：对象存储、多实例准备、Android 发布清单与隐私说明。详见 [CHANGES_v3.0.md](CHANGES_v3.0.md)。

> **v2.9**：Web Push 浏览器推送、2.5D 风场。详见 [CHANGES_v2.9.md](CHANGES_v2.9.md)。

> **v2.8**：两步验证（TOTP）、PDF 文本解析、企业微信告警。详见 [CHANGES_v2.8.md](CHANGES_v2.8.md)。

> **v2.7 精选提升**：页面转场/骨架屏/数字滚动、时间播放器增强、数据集对比、
> 图表十字光标/图层/放大、AI 打字与引用、搜索收藏筛选、单位与主题切换。
> 详见 [IMPROVEMENTS_v2.7.md](IMPROVEMENTS_v2.7.md)。

> **v2.6**：修复跨用户泄露、并发双管理员、500 泄露、登录限流、请求体限制、备份恢复、和风天气单位、代理、时区等；详见 [FIXES_v2.6.md](FIXES_v2.6.md)。


> 一个有登录、云数据库、联网取数、手机端和 RadarScope 风格界面的气象工作台。
> 本机 SQLite 直接跑；云端用 PostgreSQL + Docker 一键部署。

---

## 1. v2 新增了什么

| 能力 | 说明 |
|---|---|
| 多用户 | 注册 / 登录 / 退出；每个账号的数据集、计划、应用、工作流、对话完全隔离 |
| 云数据库 | 支持 PostgreSQL；本机默认 SQLite，设置 `DATABASE_URL` 即切换 |
| 一键部署 | `Dockerfile` + `docker-compose.yml`（app + Postgres）；见 [deploy/README.md](deploy/README.md) |
| 手机端 | 响应式布局 + PWA，可添加到主屏、全屏使用 |
| 联网取数 | 首页实况、从网址导入数据、助手按指令自动拉取城市风温并入库分析 |
| 视觉重做 | RadarScope 风格：近黑底、磷光绿、等宽数字、雷达扫描 |
| 启动动画 | 雷达光晕 + 扫描扇区 + 标志弹出，约 2 秒，可点击跳过 |

## 2. 本机运行（最快）

要求：Windows 10/11、Python 3.8+、Chrome/Edge。

```bat
双击 启动.bat
```

浏览器打开 `http://127.0.0.1:17650/`：

1. 点「注册」，创建**第一个账号**（管理员，会自动接管旧版本数据）。
2. 之后可以继续注册其它账号，数据互相隔离。
3. 内置 12 个数据集会自动载入到每个新账号。

> 旧版本升级：`data/app.db` 会自动迁移到 v2（加用户字段），第一次注册的账号接管原有数据。

## 3. 手机端

- 手机与电脑在同一网络时，本机版默认只监听 127.0.0.1，手机访问不到——手机端请用**云端部署**（见第 5 节）或临时用 `python app/server.py --host 0.0.0.0`。
- 云部署后用手机浏览器打开 `https://你的域名/`：
  - iOS Safari：分享 → 添加到主屏幕
  - Android Chrome：菜单 → 安装应用
- 打开后是全屏 PWA，底部导航、单列布局、图表自适应。

## 4. 联网取数

### 4.1 首页实况

首页顶部「联网实况」会显示 `设置 → 首页城市` 的实时气温、湿度、10m 风速、阵风、气压、风向，来源 Open-Meteo，可点刷新。

### 4.2 从网址导入

数据管理 → **从网址导入**：填 CSV / JSON / XLSX 公网直链，自动识别格式、列和缺测，直接入库。

- 只允许公网 HTTP(S)，拒绝内网/本机地址（防 SSRF）
- 单文件 ≤ 50MB
- 也支持助手直接发链接：「把这个 https://… 导入并分析」

### 4.3 助手自动拉数

对助手说：

> 帮我导入青岛风温数据并分析

它会调用 Open-Meteo 拉取未来 48 小时 10m 风温，保存成数据集、设为当前，然后基于新数据回答。也可以说「拉取上海洋山港的实况」「下载青岛的风场数据」。

### 4.4 联网开关

设置 → 联网开关：实时天气 / 文献百科 / 数据源检索，可分别关闭。关掉后助手不再发对应请求。

## 5. 云端部署

完整步骤见 **[deploy/README.md](deploy/README.md)**，最短路径：

```bash
cp .env.example .env        # 改 POSTGRES_PASSWORD
docker compose up -d --build
```

- 应用：`http://服务器IP:8080/`
- 数据库：容器内 PostgreSQL，首次启动自动建表
- 域名 + HTTPS：Caddy/Nginx 反代后把 `COOKIE_SECURE=1`
- 云数据库也可用 Supabase / Neon，仅设置 `DATABASE_URL` 即可

## 6. AI 助手

设置 → AI 服务：

- 自定义 OpenAI 兼容服务（DeepSeek、通义等）、本地 Ollama、关闭
- Key 按账号保存在本机 `data/secrets.json`，不写日志、不进数据库、不进备份
- 没有 Key 时输出本地数据摘要，并标注「未联网」

## 7. 数据与备份

| 模式 | 数据位置 | 备份方式 |
|---|---|---|
| 本机 SQLite | `data/app.db` + `data/datasets/` | 设置页一键备份 / 恢复（仅管理员） |
| 云端 PostgreSQL | 数据库 + `/app/data` 卷 | `pg_dump` + 备份 `appdata` 卷（见部署文档） |

- 备份只对管理员开放；普通账号看不到备份入口。
- 恢复不会覆盖 AI Key。
- 数据集文件（原文件与解析结果）必须跟数据库一起备份。

## 8. 账号与权限

- 第一个注册的账号是 `owner`（管理员）：可备份/恢复。
- 后续账号是普通用户：只能看到自己的数据，不能备份整个实例。
- 所有 API 都要求登录（除健康检查、注册、登录）。
- 会话 30 天，Cookie `HttpOnly + SameSite=Lax`，HTTPS 下加 `Secure`。

## 9. 界面

- 11 个页面：首页、今日计划、驾驶舱、业务应用、数据管理、AI 生成、组件库、工作流、应用预览、运行日志、设置。
- 左侧 AI 助手、底部状态条；移动端改为底部导航。
- 配色与图表色标按雷达风格重做；启动时播放一次扫描动画（点击可跳过，`prefers-reduced-motion` 自动简化）。

## 10. 测试

```bat
python tests\run_all.py
```

覆盖：数据、解析、导入、计划、生成、工作流、助手、联网工具、备份、迁移、多用户隔离、安全、性能、浏览器端到端、登录界面、手机端、PWA、PostgreSQL 全链路。

- 浏览器测试需要 Chrome 与 Node；缺少会自动跳过 UI 组。
- PostgreSQL 集成测试需要一个可达的库：默认 `postgresql://ws:ws@127.0.0.1:5432/weather?sslmode=disable`，可用 `WS_PG_URL` 覆盖；不可达时该组会跳过。

## 11. 目录

```
启动.bat / 停止.bat
Dockerfile / docker-compose.yml / requirements.txt
app/                 # 服务端与前端
├─ auth.py           # 注册/登录/会话
├─ db.py             # SQLite + PostgreSQL、多用户隔离
├─ netdata.py        # 联网取数（实况、URL 导入、城市风温）
├─ agent.py          # AI 助手与联网工具
├─ datasets.py / plans.py / generate.py / backup.py
├─ seed/             # 内置数据与组件注册表
└─ web/              # 页面、主题、PWA
data/                # 本机数据（首次启动创建）
deploy/              # 部署文档与反代示例
tests/               # 自动化测试与验收清单
```

## 12. 已知边界

- 云端为**单 app 实例**设计：数据集文件在本地卷，多副本需要对象存储（未实现）。
- 云模式不支持应用内 zip 备份，请用 `pg_dump`。
- AI 生成仍是本地模板化流水线，不是任意代码生成。
- 真实大模型需要你自己的 Key；仓库用本地 mock 验证过调用链路。
- 不做原生 iOS/Android 安装包，手机端走 PWA。
- 原交付包的设备平台页（三维风场、设备总览等）不包含在内。