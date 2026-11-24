# 气象智创工厂 Android 客户端

Android 客户端连接团队部署的工坊服务。可在手机里生成与修改应用、选择本机观测文件，并通过系统“另存为”保存自包含 HTML。保存的 HTML 包含该版观测和计算程序，可复制到电脑浏览器离线复算。

## 连接工坊

已部署服务可直接使用其 HTTPS 地址。本机联调时，在这个项目的目录运行以下命令。在同一 Wi-Fi 的手机上填写电脑的局域网地址，例如 `http://192.168.1.100:8080`。Android 官方模拟器使用 `http://10.0.2.2:8080`。

```powershell
python -m pip install -r backend/requirements.txt
python backend/app/server.py --host 0.0.0.0 --port 8080 --no-browser
```

点击“连接工坊”，客户端检查该地址的 `/api/health`，随后进入应用工坊。连接成功的地址会保存在本机。使用受支持的 Android System WebView 或 Chrome 版本，系统文件选择器负责文件导入和保存。项目从用户指定地址的主页面受理 HTML 保存请求，外部链接在系统浏览器中打开。

## 构建与安装

使用 JDK 17、Android SDK Platform 35、Build Tools 和项目自带的 Gradle Wrapper。在 Android Studio 安装 SDK 后设置 `ANDROID_HOME`，或在本地 `local.properties` 中设置 `sdk.dir`。首次构建需要下载 Gradle 和依赖。

```powershell
.\build_apk.ps1 debug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

开发构建使用本机生成的 Android debug 签名。发布渠道应使用团队自己管理的发布签名。依赖已缓存时可运行 `.\build_apk.ps1 debug -Offline`。HTML 下载流程可用一次完整操作验证：在工坊选择“矢量风切变”，生成后点击“下载单文件 HTML”，在系统保存窗口选择目录；取消会返回原页面，可以再次保存。
