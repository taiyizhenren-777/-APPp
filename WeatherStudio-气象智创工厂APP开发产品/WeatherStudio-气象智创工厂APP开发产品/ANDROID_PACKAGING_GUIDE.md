# Android 工程与发布签名

比赛用手机安装和服务器地址填写见[首次安装指南](./BUILD_APK_GUIDE.md)。本页供负责构建、签名和后续更新 APK 的队友使用。

## 在 Android Studio 打开工程

1. 选择 **File → Open**，打开本文件所在目录，以同级的 [settings.gradle.kts](./settings.gradle.kts) 为工程入口。
2. 在 **SDK Manager** 安装 Android SDK Platform 35、Build Tools 和 Platform Tools。Gradle JDK 选择 JDK 17，使用工程自带的 Gradle Wrapper，完成同步。命令行构建可通过 `ANDROID_HOME` 或本地 `local.properties` 的 `sdk.dir` 指定 SDK。
3. 在运行配置中选择 **app**，选择已授权 USB 调试的真机，或创建 Android 7.0（API 24）以上的模拟器，点击 **Run** 安装并启动。首次连接的工坊地址由演示团队填写。
4. 需要把调试 APK 发给其他队友时，选择 `debug` 构建变体，然后使用 **Build → Generate Bundle(s) / APK(s) → Generate APK(s)**。也可在本目录执行 `.\build_apk.ps1 debug`。构建通知中的链接和 `app/build/outputs/apk/debug/` 都可找到产物。[Android 官方构建说明](https://developer.android.com/build/build-for-release)

## 生成团队签名的发布包

1. 选择 **Build → Generate Signed Bundle / APK**。给评委或队友直接安装时选 **APK**。交付要求 Android App Bundle 的发布渠道时选 **Android App Bundle**。
2. 选择模块 **app**。已有团队签名时，选用对应的密钥库、别名和密码。首次建立签名可在此点击 **Create new**，将密钥库保存在仓库之外，由团队备份并管理密码。
3. 选择 **release** 构建变体，确认输出目录并完成向导。用向导通知中的 **Locate** 找到签名产物。项目的 [Gradle 配置](./app/build.gradle.kts) 只包含构建变体，`.\build_apk.ps1 release` 单独执行会得到待签名的 release APK。
4. 使用 SDK Build Tools 中的 `apksigner` 核对 APK 签名，并记录证书 SHA-256 摘要。后续向比赛设备分发更新时，使用同一应用 ID 和签名证书。[Android 官方签名说明](https://developer.android.com/studio/publish/app-signing)

```powershell
apksigner verify --verbose --print-certs "<签名 APK 的实际路径>"
adb install -r "<签名 APK 的实际路径>"
```

调试包与团队发布包一般使用不同证书。若测试机提示 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`，可换一台未装旧版的设备验证，或改用与已装版本相同的签名。安装完成后，用[首次安装指南的赛前验收步骤](./BUILD_APK_GUIDE.md#4-赛前验收)检查登录、生成和文件保存。
