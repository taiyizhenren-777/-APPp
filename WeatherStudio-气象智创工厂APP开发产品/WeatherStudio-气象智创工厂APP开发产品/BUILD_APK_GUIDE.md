# 比赛用 APK 的构建、安装和首次连接

手头已有队友提供的 APK，可以直接从第二步开始。手机上的「气象智创工厂」连接团队运行的工坊服务，首次安装的地址栏为空。

## 1. 在电脑构建调试包

在 Android Studio 选择 **File → Open**，打开本指南所在的目录。目录中应同时看到 `settings.gradle.kts`、`app/` 和 `build_apk.ps1`。安装 Android SDK Platform 35、Build Tools 和 Platform Tools，Gradle 使用 JDK 17。首次同步需要联网下载依赖。

在这个目录的 PowerShell 终端运行下列命令。命令行构建时，让 `JAVA_HOME` 指向 JDK 17，或确认 `java -version` 输出版本为 17。

```powershell
.\build_apk.ps1 debug
```

构建成功后，脚本会打印 APK 的位置，通常是 `app/build/outputs/apk/debug/app-debug.apk`。依赖已缓存时可运行 `.\build_apk.ps1 debug -Offline`。首次配置 SDK、使用 IDE 菜单构建或需要团队发布签名时，见[工程与签名指南](./ANDROID_PACKAGING_GUIDE.md)。

## 2. 安装到手机

手机需使用 Android 7.0（API 24）或以上版本。将 APK 复制到手机，在文件管理器中点开并按系统提示安装。也可以开启 USB 调试、在手机上确认电脑授权，然后用 Android SDK Platform Tools 的 `adb` 运行下列命令。

```powershell
adb devices
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## 3. 连接本场演示的工坊

已有团队部署的服务时，向负责后端的队友取本场使用的 HTTPS 地址。用自己的电脑提供服务时，可用 Python 3.12 在本指南所在目录运行以下命令，并在演示期间保持终端开启。

```powershell
python -m pip install -r backend/requirements.txt
python backend/app/server.py --host 0.0.0.0 --port 8080 --no-browser
```

| 演示设备 | 在客户端「工坊服务器」中填写 |
| --- | --- |
| 真机与电脑连同一 Wi-Fi | `http://<电脑的局域网 IPv4>:8080`，将占位符改为电脑实际地址，可用 `ipconfig` 查看 |
| Android Studio 官方模拟器 | `http://10.0.2.2:8080` |
| 已部署的工坊 | 团队提供的完整服务根地址，保留 `https://` |

端口以启动终端实际显示的数字为准。点击「连接工坊」，客户端会检查 `/api/health`，连接成功后记住地址。首次使用可注册账号，再进入工坊。若连接失败，先在**同一台手机的浏览器**访问服务器地址加 `/api/health`。应能看到 `ok` 为 `true`，且 `data.db.ok` 为 `true`。局域网访问还需电脑防火墙允许所用端口的专用网络入站连接。

## 4. 赛前验收

在工坊选「矢量风切变」示例，生成后点「下载单文件 HTML」，在 Android 系统保存窗口选择文件夹。把保存的 HTML 复制到电脑并用浏览器打开，确认能看到观测时次和事件列表。若客户端提示更新 WebView，更新 Android System WebView 或 Chrome 后重试。
