# Android 发布准备清单（v3.0）

> 这里只准备材料和步骤，不代替你提交应用商店。

## 1. 签名

```bash
keytool -genkeypair -v -keystore weather-release.jks \
  -alias weather -keyalg RSA -keysize 2048 -validity 10000
```

`build.gradle`：

```gradle
android {
    compileSdk 35
    defaultConfig {
        applicationId "com.taiyi.weather"
        minSdk 24
        targetSdk 35
        versionCode 30
        versionName "3.0.0"
    }
    signingConfigs {
        release {
            storeFile file("../weather-release.jks")
            storePassword System.getenv("WEATHER_STORE_PASSWORD")
            keyAlias "weather"
            keyPassword System.getenv("WEATHER_KEY_PASSWORD")
        }
    }
    buildTypes {
        release {
            signingConfig signingConfigs.release
            minifyEnabled false
        }
    }
}
```

生成 AAB：

```bash
./gradlew bundleRelease
```

输出：`app/build/outputs/bundle/release/app-release.aab`

## 2. 必备材料

- [ ] 应用名称：气象工作台
- [ ] 图标：512×512 PNG
- [ ] 截图：手机 3–5 张
- [ ] 隐私政策：见 `PRIVACY.md`
- [ ] 数据安全表：说明收集/存储/删除
- [ ] 权限说明：网络、通知（如启用推送）
- [ ] 目标 API 35、64 位
- [ ] 包名唯一，签名文件离线备份

## 3. 风险

### Apple App Store

纯 WebView 壳很可能按 **4.2 Minimum Functionality** 被拒。建议至少加入：

- 离线缓存/本地数据
- 推送
- 定位或相机
- 原生导航/分享

### Google Play

可能按“低质量/重复内容”审核；需要：

- 隐私政策 URL
- Data safety 表单
- 真实功能截图
- 不能只有登录页

### 国内商店

通常需要：

- 软件著作权
- ICP 备案/主体资质
- 隐私政策与权限清单
- 部分商店要求企业主体

## 4. 建议

短期：APK 内测/官网下载。
中期：加原生能力后再上架。
不要用“纯网页套壳”直接投 Apple。

## 5. 打包命令（本机）

```bat
cd taiyitaibaigongcl_v3.0
启动.bat
```

Android 工程在单独的 WebView 项目里，把 `DOMAIN` 指向你的 HTTPS 后端即可。