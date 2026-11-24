# 气象工作台 — 微信云托管部署完整指南

## 前置条件

- [x] 腾讯云账号（已实名认证）
- [x] 微信云托管服务已开通
- [x] Docker 已安装（用于本地构建镜像）

---

## 第一步：在腾讯云创建云托管环境

1. 登录 [腾讯云控制台](https://console.cloud.tencent.com/)
2. 进入「云开发」→「云托管」
3. 点击「新建环境」，选择：
   - 环境名称：weather-studio
   - 计费模式：按量付费（有免费额度）
4. 记录环境 ID（如 nv-xxxxxx）

---

## 第二步：配置后端

### 2.1 修改数据库配置

打开 ackend/deploy/.env（如果没有则复制 .env.example）：

`ash
DATABASE_URL=postgresql://weather:你的密码@内部地址:5432/weather
COOKIE_SECURE=1
`

> 注：微信云托管会自动提供数据库连接信息，可在环境变量中配置。

### 2.2 配置 wechatcloud.yaml

编辑 deploy/wechatcloud.yaml，确认以下内容：

`yaml
name: weather-studio
runtime: python3.12
instances: 1
memory_mb: 512
`

---

## 第三步：部署到云托管

### 方式 A：通过命令行（推荐）

`powershell
# 安装 tcb CLI
npm install -g @tencentcloud/tcb-cli

# 登录
tcb login

# 部署
cd deploy
tcb cloudrun deploy --config wechatcloud.yaml --dir ../backend
`

### 方式 B：通过控制台上传

1. 压缩 ackend/ 目录为 zip 文件
2. 进入云托管控制台 → 选择服务 →「部署」
3. 上传 zip 文件并确认配置

---

## 第四步：获取访问域名

部署成功后，在云托管控制台查看服务的**公网访问域名**，格式类似：

`
https://weather-studio-xxxxxx.run.apps.wechatapp.com
`

---

## 第五步：修改 Android APP 地址

打开 pp/src/main/java/com/taiyi/weather/MainActivity.kt，修改第 26 行：

`kotlin
// 原来的
const val DEFAULT_SERVER_URL = "https://YOUR_CLOUD_APP.wechatapp.com"

// 改为你的实际域名
const val DEFAULT_SERVER_URL = "https://weather-studio-xxxxxx.run.apps.wechatapp.com"
`

---

## 第六步：编译 APK

`powershell
cd D:\codex的子宫\WeatherStudio_App
.\build_apk.ps1 debug
`

生成的 APK 在：
`
app/build/outputs/apk/debug/app-debug.apk
`

传到手机即可安装！

---

## 常见问题

### Q: 云端数据库怎么用？
A: 微信云托管支持挂载 PostgreSQL，在控制台「数据库」页面创建实例后，将连接串填入 DATABASE_URL。

### Q: 免费额度够吗？
A: 云托管每月提供 100 万次请求 + 720 小时运行的免费额度，个人使用足够。

### Q: 如何更新版本？
A: 修改代码后重新执行部署命令即可，旧版本自动回滚保护。
