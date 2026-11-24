# 零基础走完路线 B：Docker + 阿里云 ACR + 函数计算 FC

> 这条路有 4 个新名词，但每一步都只有 1–3 个动作。照着做，约 40 分钟。

---

## 0. 先用 30 秒搞懂 4 个名词

| 名词 | 一句话解释 | 类比 |
|---|---|---|
| **Docker** | 把「程序 + 运行环境」装进一个盒子的工具 | 把菜和锅一起打包，到哪都能热 |
| **镜像（Image）** | 这个盒子本身（只读模板） | 冷冻好的半成品 |
| **容器（Container）** | 盒子跑起来的实例 | 微波炉加热后的那份菜 |
| **ACR** | 阿里云的「镜像仓库」，存盒子用的 | 快递柜，存你的盒子等人来取 |
| **函数计算 FC** | 阿里云帮你运行盒子的服务，按用量计费 | 代客加热，你只管吃 |

我们要做的事：**做盒子 → 存到快递柜 → 让 FC 取出来运行 → 拿到网址**。

---

## 1. 装 Docker（Windows）

1. 打开 <https://www.docker.com/products/docker-desktop/>，下载 **Docker Desktop for Windows**；
2. 双击安装，安装时勾选 **Use WSL 2 instead of Hyper-V**（本机已有 WSL，能用）；
3. 装完重启电脑，从开始菜单启动 **Docker Desktop**；
4. 等右下角鲸鱼图标变绿（首次启动会要你同意协议，可跳过登录）。

**验证**（打开 PowerShell）：

```powershell
docker version
```

看到 `Client:` 和 `Server:` 两段都输出版本号，就成功了。
只看到 `Client` 没有 `Server` = Docker Desktop 没启动，打开它等绿。

### 国内网络加速（强烈建议）

Docker Hub 拉 `python:3.11-slim` 可能很慢。设置 → Docker Engine，把内容改成：

```json
{
  "registry-mirrors": ["https://docker.m.daocloud.io", "https://dockerproxy.com"]
}
```

点 **Apply & restart**。

---

## 2. 在 ACR 建一个仓库（网页操作）

1. 打开 <https://cr.console.aliyun.com>，首次进入点「开通」，选 **个人版**（免费）；
2. 左侧「命名空间」→ 创建命名空间，填 `leice`（小写，全阿里云唯一）；
3. 左侧「镜像仓库」→ 创建镜像仓库：
   - 仓库名称：`leice-ai-studio`
   - 命名空间：`leice`
   - 仓库类型：**私有**（演示够用）
4. 进入刚建的仓库 → 左侧「访问凭证」→ **设置固定密码**（记住它，这就是 `docker login` 的密码，不是阿里云登录密码）。

**验收点**：仓库详情页能看到完整镜像地址，形如
`registry.cn-hangzhou.aliyuncs.com/leice/leice-ai-studio`

---

## 3. 在本机构建并推送镜像

打开 PowerShell，进入交付包根目录（**不是** `04_Project_Source`）：

```powershell
cd "C:\Users\太白金星\Desktop\气象智创工坊_V6_完整交付包"
```

### 3.1 登录 ACR

```powershell
docker login registry.cn-hangzhou.aliyuncs.com
```

- 用户名：你的阿里云账号全名（形如 `leice@1234567890`，ACR 页面会显示）
- 密码：第 2 步设置的**固定密码**

看到 `Login Succeeded` 即可。

### 3.2 构建镜像

```powershell
docker build -f 04_Project_Source/Dockerfile -t registry.cn-hangzhou.aliyuncs.com/leice/leice-ai-studio:6.2 .
```

第一次会下载基础镜像，约 2–5 分钟；之后几十秒。
**验收点**：最后出现 `naming to registry.cn-hangzhou.aliyuncs.com/leice/leice-ai-studio:6.2` 与 `DONE`。

### 3.3 本地先跑一次（很重要，先确认盒子是好的）

```powershell
docker run -d --name leice -p 8086:8080 registry.cn-hangzhou.aliyuncs.com/leice/leice-ai-studio:6.2
```

浏览器打开 <http://127.0.0.1:8086/>，能出 11 页应用就说明镜像没问题。
再打开 <http://127.0.0.1:8086/health>，应看到 `"uiServed": true`。

确认后清理：

```powershell
docker rm -f leice
```

### 3.4 推送

```powershell
docker push registry.cn-hangzhou.aliyuncs.com/leice/leice-ai-studio:6.2
```

**验收点**：ACR 网页里「镜像版本」出现 `6.2`，大小约 150 MB。

---

## 4. 在函数计算 FC 部署

1. 打开 <https://fc.console.aliyun.com>，首次进入点「开通」（按量付费，有免费额度）；
2. **地域必须选华东1（杭州）**，与 ACR 仓库一致，否则拉不到镜像；
3. 左侧「函数」→ 创建函数 → 选择 **自定义容器**（有的界面叫「容器镜像」）；
4. 填写：

| 配置项 | 填什么 |
|---|---|
| 函数名称 | `leice-ai-studio` |
| 镜像 | `registry.cn-hangzhou.aliyuncs.com/leice/leice-ai-studio:6.2` |
| 监听端口 | **8080**（镜像里写死的端口） |
| 规格 | 0.5 vCPU / 512 MB |
| 超时时间 | **60 秒**（默认 3 秒，页面 5 MB，必须改大） |
| 内存 | 512 MB |
| 实例并发 | 10 |

5. 创建后，进入函数 → 「触发器」→ 创建触发器：
   - 类型：**HTTP 触发器**
   - 认证方式：**无需认证**（演示用）
   - 请求方法：全部
6. 保存后，触发器列表会给出公网地址，形如
   `https://leice-ai-studio-xxxx.cn-hangzhou.fcapp.run`

**验收点**：浏览器打开该地址 → 11 页应用；地址后加 `/health` → `"uiServed": true`。

---

## 5. 常见卡点（按出现频率排序）

| 现象 | 原因 | 解决 |
|---|---|---|
| `docker: command not found` | Docker Desktop 没启动 | 打开它，等鲸鱼变绿 |
| 构建时卡在 `FROM python:3.11-slim` | 拉基础镜像慢 | 配镜像加速（第 1 步末尾） |
| `unauthorized: authentication required` | 没登录或密码错 | `docker login`，用**固定密码** |
| `denied: requested access to the resource is denied` | 命名空间/仓库名写错 | 对照 ACR 页面上的完整地址复制 |
| FC 报「镜像拉取失败」 | 地域不一致 / 仓库私有但没授权 | 都选杭州；FC 首次使用会提示授予 ACR 权限，点同意 |
| 打开网址 502 / 超时 | 监听端口不是 8080 | 函数配置里把端口改成 8080 |
| 首次访问很慢（5–10 秒） | 冷启动 | 正常现象，第二次就快 |
| 页面能开但 `/health` 404 | 镜像里缺 UI 或旧版本 | 用本包 Dockerfile 重新构建 |

---

## 6. 不想装 Docker 的替代方案

在阿里云 **ECS**（Ubuntu 22.04）上构建推送，命令完全一样，只是把 PowerShell 换成 SSH：

```bash
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker
# 然后把代码传上去，重复第 3 步
```

---

## 7. 一句话总结

**路线 B = 装 Docker（1 次）→ 建仓库（网页 3 下）→ build/push（2 条命令）→ FC 建函数（网页 5 下）→ 拿到网址。**
如果只是想演示，路线 A（ECS + `deploy_ecs.sh`）只要 3 条命令，不用装任何软件。
