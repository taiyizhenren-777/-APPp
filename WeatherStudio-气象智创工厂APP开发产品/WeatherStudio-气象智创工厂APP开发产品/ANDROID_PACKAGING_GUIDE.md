# 气象工作台 v3.1 — Android APP 打包指南

## 一、前置条件

| 工具 | 要求 |
|---|---|
| Android Studio | 最新稳定版（含 JDK 17） |
| Python 3.8+ | 用于运行后端服务 |
| 电脑与手机 | 同一 Wi-Fi 局域网（真机调试时） |

---

## 二、导入 Android Studio

1. 打开 Android Studio → **File → Open**
2. 选择目录：
   ```
   C:\Users\太白金星\.codex\visualizations\2026\11\09\01a1bf8b-6dc3-7ab2-9fc3-d5addfa54221\WeatherStudio_Android
   ```
3. 等待 Gradle 同步完成（首次约 2~5 分钟）

---

## 三、启动后端服务（电脑端）

Android APP 是一个 WebView 壳，需要后端 API 提供数据。两种方式任选：

### 方式 A：本地直连（模拟器 / USB 调试真机）
```bat
cd C:\Users\太白金星\Desktop\taiyitaibaigongcl_v3.1
双击 启动.bat
```
服务会在 `http://127.0.0.1:17650` 启动。

### 方式 B：局域网访问（手机同 Wi-Fi）
```bat
cd C:\Users\太白金星\Desktop\taiyitaibaigongcl_v3.1
python app/server.py --host 0.0.0.0 --port 8080
```
然后手机上浏览器输入 `http://<电脑IP>:8080` 确认能访问。

---

## 四、运行 APP

### 用模拟器
1. Android Studio → **Run → Run ``app``**
2. 选择任意 API 24+ 虚拟设备
3. 默认已填入 `http://10.0.2.2:8080`（模拟器专用回环地址，指向主机）
4. 点「连接」进入主界面

### 用真机
1. 手机开启开发者模式 + USB 调试
2. 电脑确认 `adb devices` 能看到设备
3. 修改 APP 里默认的服务器地址：
   - 把 `http://10.0.2.2:8080` 改为电脑的局域网 IP
   - 例如：`http://192.168.1.100:8080`
4. **重要**：确保手机和电脑在同一个 Wi-Fi 下，且电脑防火墙允许该端口
5. Run → Run ``app``

---

## 五、关键配置说明

### 服务器地址对照表
| 场景 | 填什么 URL |
|---|---|
| Android 模拟器 | `http://10.0.2.2:8080`（默认值，无需改） |
| 真机 + 电脑同 Wi-Fi | `http://<电脑IPv4>:8080` |
| 云端部署（有域名） | `https://你的域名` |

### 查看电脑 IP
```bat
ipconfig | findstr "IPv4"
```

### 防火墙
Windows 防火墙需放行 Python 的入站规则，或临时关闭测试：
```
设置 → 隐私和安全性 → Windows 安全中心 → 防火墙 → 允许应用通过防火墙 → Python
```

---

## 六、打包签名 APK/AAB

### 生成密钥库
```bat
keytool -genkeypair -v ^
  -keystore weather-release.jks ^
  -alias weather ^
  -keyalg RSA -keysize 2048 ^
  -validity 10000
```
记住密码！

### 修改 app/build.gradle.kts 添加签名配置
在 `android { }` 块内追加：
```kotlin
signingConfigs {
    release {
        storeFile file("../weather-release.jks")
        storePassword = "你的密钥库密码"
        keyAlias = "weather"
        keyPassword = "你的密钥密码"
    }
}
buildTypes {
    release {
        signingConfig = signingConfigs.release
    }
}
```

### 生成发布包
```
Build → Generate Signed Bundle / APK
→ 选择 JKS 文件 → 选 APK 或 AAB → 完成
```

输出位置：`app/build/outputs/apk/release/app-release.apk`

---

## 七、上架注意事项（来自项目 ANDROID_RELEASE.md）

| 商店 | 风险 | 建议 |
|---|---|---|
| Google Play | "低质量/重复内容"审核 | 需隐私政策 URL + Data safety 表单 + 真实功能截图 |
| Apple App Store | 4.2 最低功能性拒绝 | 纯 WebView 壳大概率被拒，需加原生能力 |
| 国内安卓市场 | 需软著 + ICP 备案 | 企业主体材料齐全 |

短期方案：APK 内测分发 / 官网下载，暂不上架。

---

## 八、工程文件结构

```
WeatherStudio_Android/
├── app/
│   ├── src/main/
│   │   ├── java/com/taiyi/weather/
│   │   │   └── MainActivity.kt       # WebView 主 Activity
│   │   ├── res/
│   │   │   ├── layout/activity_main.xml
│   │   │   ├── values/{strings,colors,themes}.xml
│   │   │   └── xml/network_security_config.xml
│   │   └── AndroidManifest.xml
│   └── build.gradle.kts
├── gradle/libs.versions.toml
├── build.gradle.kts
└── settings.gradle.kts
```

后端代码不动，保持原样运行即可。