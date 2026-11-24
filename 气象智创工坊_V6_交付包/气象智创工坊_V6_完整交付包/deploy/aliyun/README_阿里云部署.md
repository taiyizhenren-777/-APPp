# 阿里云部署：两条路线，任选其一

> 目标：让 `http://<公网IP>:8080/` 打开完整 Web 应用，`/health` 返回 `uiServed: true`。
> 全流程约 10 分钟（路线 A）或 20 分钟（路线 B，含镜像构建推送）。

前置：阿里云账号已完成实名认证；本地已装 Docker（仅路线 B 需要）。

---

## 路线 A：ECS 或轻量应用服务器（推荐，最省事）

### A1. 买机器（控制台）

| 项 | 建议值 |
|---|---|
| 产品 | 轻量应用服务器（或 ECS 通用型） |
| 地域 | 华东1（杭州）／离你近的 |
| 镜像 | **Ubuntu 22.04**（自带 python3.10） |
| 规格 | 2 核 2 GB 足够（应用常驻内存约 120 MB） |
| 带宽 | 1–5 Mbps |

### A2. 放行端口（必做，否则浏览器打不开）

控制台 → 该实例 → **防火墙 / 安全组** → 添加规则：

| 方向 | 协议 | 端口 | 授权对象 |
|---|---|---|---|
| 入方向 | TCP | **8080** | 0.0.0.0/0 |

### A3. 上传代码（本机执行）

```bash
# 方式一：有代码仓库
ssh root@<公网IP>
git clone <你的仓库地址> /opt/meteorological-ai-studio

# 方式二：直接传压缩包
scp 气象智创工坊_V6_交付包_邮箱版.zip root@<公网IP>:/opt/
ssh root@<公网IP>
cd /opt && unzip -q 气象智创工坊_V6_交付包_邮箱版.zip
mv 气象智创工坊_V6_完整交付包 meteorological-ai-studio
```

### A4. 一键部署（服务器上执行）

```bash
cd /opt/meteorological-ai-studio
bash deploy/aliyun/deploy_ecs.sh
```

脚本会：检查 python3 → 停旧进程 → 后台启动 `0.0.0.0:8080` → 健康检查 20 次 → 打印公网地址。

**预期输出**：

```
==> 1/5 检查 Python
    python3: Python 3.10.12
==> 2/5 检查代码
==> 3/5 停止旧实例
==> 4/5 后台启动 (0.0.0.0:8080)
    pid=12345  日志=/var/log/leice-ai-studio.log
==> 5/5 健康检查

===============================================
 部署成功
   Web 应用 : http://47.x.x.x:8080/
   健康检查 : http://47.x.x.x:8080/health
   契约接口 : http://47.x.x.x:8080/radar/series/
===============================================
```

### A5. 浏览器验收（本机执行）

1. 打开 `http://<公网IP>:8080/` → 应看到 11 页应用，地址栏是 http 而不是 file://
2. 打开 `http://<公网IP>:8080/health` → 应看到 `"uiServed": true`
3. 打开 `http://<公网IP>:8080/radar/series/dbs/wind-profile?file=dbs-sample.csv` → 应返回 `{"code":200,...}`

### A6. 开机自启（可选）

```bash
cp deploy/aliyun/leice.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now leice
systemctl status leice
```

### A7. 用 80 端口 + 域名（可选）

```bash
apt-get install -y nginx
cp deploy/aliyun/nginx.conf /etc/nginx/conf.d/leice.conf
nginx -t && nginx -s reload
```

之后 `http://<公网IP>/` 即访问应用，无需带 `:8080`。

---

## 路线 B：容器（ACR + 函数计算 FC / 云托管）

### B1. 本机构建并推送（在仓库根目录）

```bash
bash deploy/aliyun/build_and_push_acr.sh \
  registry.cn-hangzhou.aliyuncs.com <你的命名空间> leice-ai-studio 6.2
```

脚本内部就是：

```bash
docker login registry.cn-hangzhou.aliyuncs.com
docker build -f 04_Project_Source/Dockerfile -t registry.cn-hangzhou.aliyuncs.com/<命名空间>/leice-ai-studio:6.2 .
docker push registry.cn-hangzhou.aliyuncs.com/<命名空间>/leice-ai-studio:6.2
```

### B2. 函数计算 FC 部署（自定义容器）

控制台 → 函数计算 FC → 创建函数 → **自定义容器**：

| 配置项 | 值 |
|---|---|
| 镜像 | 上一步推送的 ACR 镜像地址 |
| 监听端口 | **8080** |
| 实例规格 | 0.5 vCPU / 512 MB 起 |
| 触发器 | HTTP 触发器，认证方式按需（演示可「无需认证」） |

创建后拿到公网访问地址，`GET /health` 应返回 200。

### B3. 或 云托管 / ACK

同一镜像，服务端口填 8080，健康检查路径填 `/health`，即可。

> 镜像内已同时包含 `04_Project_Source/`（API）与 `01_Standalone_App/`（UI），
> 启动命令 `python3 .../radar_server.py --host 0.0.0.0 --port 8080`，无需额外配置。

---

## 排错

| 现象 | 原因 | 处置 |
|---|---|---|
| 浏览器超时 | 安全组未放行 8080 | 控制台加规则，见 A2 |
| `Connection refused` | 进程未启动 | `tail -n 50 /var/log/leice-ai-studio.log` |
| `python3: command not found` | 镜像太精简 | `apt-get install -y python3` 或换 Ubuntu 22.04 |
| `/health` 通、`/` 404 | 镜像内缺 `01_Standalone_App` | 用仓库自带 Dockerfile 构建（已 COPY 该目录） |
| 契约接口返回 `code=400` | 未带 `?file=` 参数 | 按契约加参数，如 `?file=dbs-sample.csv` |
| FC 自定义容器健康检查失败 | 端口不是 8080 | 函数配置里把监听端口改成 8080 |

---

## 资源与成本参考（按量/按月，示意）

| 形态 | 规格 | 参考价 |
|---|---|---|
| 轻量应用服务器 | 2 核 2G / 3M | 约 60–90 元/月 |
| ECS 通用型 | 2 核 4G | 约 150–250 元/月 |
| 函数计算 FC | 0.5 vCPU、按调用 | 演示量级近乎免费（有免费额度） |

演示阶段最省的方式：轻量应用服务器按量付费，用完释放。
