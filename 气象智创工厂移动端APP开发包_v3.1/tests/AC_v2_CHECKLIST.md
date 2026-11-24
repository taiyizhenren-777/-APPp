# v2 验收清单（登录 / 云 / 手机 / 联网 / 视觉）

> 对照需求：联网取数、多用户登录、云数据库、部署、手机端、RadarScope 风格、启动动画。
> 环境：Windows 11 · Python 3.13 · Chrome · Node 24 · PostgreSQL 12（WSL）
> 命令：`python tests\run_all.py`

| 编号 | 验收项 | 结果 | 证据 |
|---|---|---|---|
| V2-01 | 注册/登录/退出；首用户接管旧数据 | ✅ | `test_auth_ui` 登录界面与登录流程；`test_migration` 旧库迁移并接管；`test_auth` 注册/登录/登出 |
| V2-02 | 多用户数据隔离（SQLite 与 PostgreSQL） | ✅ | `test_auth.test_data_isolation`（计划、数据集互不可见）；`test_postgres.test_second_user_isolated_on_postgres` |
| V2-03 | 云数据库全链路 | ✅ | `test_postgres.test_full_api_on_postgres`：注册、12 数据集、计划、生成、工作流、助手、日志、导入、备份拒绝 |
| V2-04 | 一键部署包 | ✅（配置） | `Dockerfile`、`docker-compose.yml`（YAML 解析通过）、`deploy/README.md`、反代示例；本机无 Docker，镜像构建需上服务器执行 |
| V2-05 | 远程访问 | ✅ | `--host 0.0.0.0` + 局域网 IP：健康检查、注册、12 数据集均正常 |
| V2-06 | 手机端响应式 | ✅ | `test_mobile_layout_and_pwa`：390×844 底部导航显示、桌面导航隐藏、无横向溢出、驾驶舱 6 图可渲染 |
| V2-07 | PWA 可安装/离线壳 | ✅ | `test_mobile.test_pwa_files`：manifest、SW、图标；HTTPS 下可添加到主屏 |
| V2-08 | 启动动画 | ✅ | 启动页 DOM 存在，约 2.1 秒后自动移除；点击可跳过；CDP 实测 900ms 时可见、2.4s 时已消失 |
| V2-09 | RadarScope 风格界面 | ✅ | 深黑底 `#04070a`、磷光绿 `#39ff88`、锐角卡片、等宽数字、雷达色标；截图 18,640 色、图表区 10,672 色 |
| V2-10 | 首页联网实况 | ✅ | 真实 Open-Meteo：气温/湿度/10m 风速/阵风/气压/风向 6 项 + 来源链接 |
| V2-11 | 从网址导入 | ✅ | 真实 jsDelivr CSV 导入 240 行；`test_netdata.test_import_from_url`；SSRF 规则测试 |
| V2-12 | 助手自动拉数并分析 | ✅ | 真实指令「帮我导入青岛风温数据并分析」→ 48 小时数据入库、设为当前、回答带说明与来源 |
| V2-13 | 联网开关 | ✅ | `test_agent.test_network_off_does_not_call_http`；设置页三组开关 |
| V2-14 | 原 v1 功能回归 | ✅ | 全量 120 项测试通过（驾驶舱、业务应用、生成、工作流、备份、持久化等） |
| V2-15 | 安全 | ✅ | 仅本机/远程模式区分、Host/Origin 校验、登录鉴权、SSRF 拦截、密钥按用户存储且不进日志/备份 |

## 结论

- 自动化：**120 项全部通过**（含 SQLite 与 PostgreSQL、浏览器端到端、登录 UI、移动端/PWA、联网工具、迁移）。
- 需要你在服务器上完成的最后一步：`docker compose up -d --build`，然后注册管理员、配 HTTPS。
- 唯一环境限制：本机没有 Docker，镜像未在本机构建；其余链路均已用真实 PostgreSQL/真实网络验证。