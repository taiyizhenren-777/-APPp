# 气象工作台 v3.1 — Android APP 项目

> 完整项目：后端 Python API + Android WebView 壳应用

## 一、目录结构

```
WeatherStudio_App/
├── app/                    # Android 项目（Gradle/Kotlin）
│   ├── src/main/java/com/taiyi/weather/
│   │   └── MainActivity.kt    # WebView 主界面
│   └── build.gradle.kts
├── backend/                # 后端服务
│   ├── app/server.py       # Python HTTP 服务
│   ├── app/api.py          # API 路由
│   ├── app/db.py           # 数据库层
│   ├── requirements.txt    # Python 依赖
│   └── Dockerfile          # 容器镜像定义
├── deploy/                 # 部署配置
│   ├── wechatcloud.yaml    # 微信云托管配置
│   ├── Caddyfile           # Caddy 反向代理模板
│   └── nginx.conf          # Nginx 反向代理模板
├── build_apk.ps1          # APK 打包脚本
└── ANDROID_PACKAGING_GUIDE.md  # 详细打包指南
```

## 二、快速开始

### 1️⃣ 本地调试（电脑运行后端）
```powershell
cd backend
pip install -r requirements.txt
python app/server.py --host 0.0.0.0 --port 8080
# 然后在 Android Studio 里把默认地址改为 http://你的电脑IP:8080
```

### 2️⃣ 云端部署到微信云托管
1. 登录 [腾讯云云开发控制台](https://console.cloud.tencent.com/tcb)
2. 创建「云托管」环境，选择 Python 运行时
3. 将 `backend/` 目录上传并部署
4. 获取云托管提供的 HTTPS 域名（如 `xxx-xxx.cloudweixin.net`）
5. 修改 `app/src/main/java/com/taiyi/weather/MainActivity.kt`：
   ```kotlin
   const val DEFAULT_SERVER_URL = "https://你的云托管域名"
   ```
6. 重新编译打包 APK

### 3️⃣ 生成 APK
```powershell
.\build_apk.ps1 debug      # Debug 包，可直接安装测试
.\build_apk.ps1 release    # Release 包，需先配置签名
```

## 三、云端部署方式对比

| 方案 | 优点 | 缺点 | 推荐场景 |
|------|------|------|----------|
| **微信云托管** | 免费额度够用、HTTPS 自带、与微信小程序互通 | 冷启动稍慢 | 小程序配套 APP |
| **腾讯云 SCF（函数计算）** | 按量计费、弹性伸缩 | 有调用频率限制 | 低访问量场景 |
| **云服务器 + Docker** | 完全控制、性能最好 | 需付费、需运维 | 正式产品上架 |

## 四、Android 项目说明

这是一个 **WebView 壳应用**：
- 主界面是一个全屏 WebView
- 用户输入服务器地址后连接后端
- 支持自动全屏、通知权限请求
- 默认适配模拟器地址 `10.0.2.2` 和真机局域网地址

**后端需要满足：**
- ✅ 提供 `/api/*` RESTful 接口
- ✅ 支持 CORS（跨域请求）
- ✅ 使用 HTTPS（云端部署时）
- ✅ 端口监听 `8080`

## 五、上架相关

- **Google Play**: 需隐私政策 URL + Data safety 表单
- **国内安卓市场**: 需软著 + ICP 备案
- **内测分发**: 蒲公英/fir.im 直接传 APK

详细流程见 `ANDROID_PACKAGING_GUIDE.md`。
