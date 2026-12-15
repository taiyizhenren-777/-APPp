# 气象智创工厂 Android 客户端 3.3

[下载调试版 APK](../../参赛演示/Android/WeatherStudio-3.3-debug.apk)　[演示手册](../../参赛演示/演示手册.md)　[回到项目](../../README.md)

手机上的 WebView 连接工坊服务，使用同一套数据、计算程序和页面。首次连接、登录和新建应用需要手机能访问服务。可通过 Android 系统文件选择器导入本机观测文件，另存独立 HTML、逐时次 CSV 和工作流 JSON。离开现场后可在电脑浏览器单独打开 HTML 复算。

## 连接工坊

有团队部署的服务时，填写其 HTTPS 根地址。开发联调时可在本目录运行下面的命令，在可信局域网内临时提供服务。标准库可运行本地工坊，需要 PostgreSQL、PDF 等可选功能时再安装 `backend/requirements.txt`。电脑便携版仅监听本机，不能直接用作手机局域网服务。

```powershell
python backend/app/server.py --host 0.0.0.0 --port 8080 --no-browser
```

- **同一局域网内的手机**　输入电脑实际的局域网地址和启动窗口显示的端口，例如 `http://192.168.1.100:8080`。本地 HTTP 联调应使用测试账号。请勿将临时服务直接暴露到公网。
- **Android 官方模拟器**　可在电脑以 `--host 127.0.0.1` 启动服务。模拟器通过 `http://10.0.2.2:8080` 访问宿主机的回环地址。若服务器自动改用其他端口，请同步调整。
- 点「连接工坊」。客户端检查 `/api/health`，成功后记住该地址。若提示不支持，请更新 Android System WebView 或 Chrome。文件保存请求仅从所连接服务的主页面受理，用户点开的外部网页交给系统浏览器。

## 构建与安装

工程使用 JDK 17、Android SDK Platform 35、Build Tools 和自带的 Gradle Wrapper。设置 `ANDROID_HOME`，或在本地 `local.properties` 中指定 `sdk.dir`。首次构建需下载依赖，缓存齐全后可运行 `.\build_apk.ps1 debug -Offline`。

```powershell
.\build_apk.ps1 debug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

调试版采用开发机的 debug 签名。若设备上已有另一签名的同包名应用，系统可能拒绝覆盖，请先保留原应用所需资料并改用独立测试设备或模拟器。正式发布使用团队自己的发布签名。客户端安装包只包含客户端，后端按需独立更新。仓库根目录运行 `python tools/sync_android_backend.py --check` 可检查两套服务源码是否一致。

## 现场核对

1. 在工坊选择 9 月 2 日，生成 127–142 米、0.020 s⁻¹ 矢量风切变，核对 26 个达阈时次与 15 段事件。
2. 点「下载单文件 HTML」，在系统另存窗口先取消，再返回保存一次。将 HTML 复制到电脑，断网打开并运行 5 项算法验算。
3. 另存逐时次 CSV，核对 144 行数据。在工作流中载入分支示例，导出 DSL，再从系统文件选择器选回 JSON。
4. 在数据管理中选择带风速和风向的长表，先预览再导入，返回工坊检查原始高度和方向。

在 Android 15 模拟器上已验证生成、对照试算、长表导入、系统保存取消与重试，以及 HTML、CSV、JSON 导出。客户端单次保存限制为 16 MB。工作流重新导入在桌面浏览器验证。比赛使用的实体手机、WebView 版本和局域网仍需在现场设备上预演。
