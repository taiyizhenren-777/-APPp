# 气象工作台 v3.1 — 生成 APK 完整步骤

## 前提条件
- 已安装 Android Studio（https://developer.android.com/studio）
- 你的后端已部署：https://weather-studio-342369-13-1526263202.sh.run.tcloudbase.com
- APP 地址已自动更新为你刚才的域名 ✅

---

## 第一步：用 Android Studio 打开项目

1. 打开 **Android Studio**
2. 点击 **File → Open**
3. 选择目录：D:\codex的子宫\WeatherStudio_App
4. 点击 **OK**

> ⚠️ 首次打开会提示你是否「Trust Project」，点 **Yes**
> ⚠️ 首次打开还会触发 Gradle Sync，需要联网下载依赖（约 2~5 分钟），请耐心等待

---

## 第二步：等待 Gradle Sync 完成

左下角会显示进度条，直到出现：
`
 BUILD SUCCESSFUL
`
或状态栏变成绿色 ✅

如果报错，检查：
- 网络是否正常
- 是否需要代理（公司内部网可能需要配置）

---

## 第三步：运行/编译 Debug APK

### 方式 A：直接连真机测试（推荐）
1. 手机通过 USB 连接电脑
2. 手机上开启「开发者模式 + USB 调试」
3. Android Studio 右上角选择你的设备
4. 点击绿色三角形 ▶ **Run**

APK 会自动安装到你的手机上！

### 方式 B：只生成 APK 文件（不运行）
菜单：**Build → Build Bundle(s) / APK(s) → Build APK(s)**

等待构建完成后会弹出窗口，显示：
`
APK(s) generated successfully!
`
点击 **locate** 定位生成的 APK 文件。

输出路径：pp/build/outputs/apk/debug/app-debug.apk

---

## 第四步：把 APK 传到手机

两种方式：

### 方式 A：USB 传输
直接用数据线把 pp-debug.apk 复制到手机，双击安装。

### 方式 B：微信/QQ 发送
在电脑上找到 APK 文件，用微信文件传输助手发给自己，手机端下载安装。

> ⚠️ 安装时可能提示「禁止安装未知应用」，需要在手机设置 → 安全 → 允许来源未知的应用

---

## 第五步：验证连通性

安装后打开 APP：
1. 默认地址应该是：https://weather-studio-342369-13-1526263202.sh.run.tcloudbase.com
2. 点击「连 接」
3. 如果看到登录/注册页面，说明连接成功 🎉

---

## 常见问题

| 问题 | 解决方案 |
|------|----------|
| Gradle Sync 失败 | 检查网络；如有代理需设置 Proxy |
| 手机找不到设备 | 检查 USB 调试是否开启；换根数据线 |
| 连接后端报错 | 确认域名能访问；检查后端是否还在运行 |
| 安装 APK 被拒 | 手机设置 → 安全 → 允许安装未知应用 |
| 界面空白 | 可能是后端数据库未初始化，等几秒再刷新 |
