# 从本机到公网 Web + 安卓 App：一步一步操作手册

> 适用项目：气象工作台 v2（本工作区）
> 你的资源：腾讯云账号、Android Studio
> 本文只写操作步骤，不改项目代码。文中出现的代码，都是你在腾讯云/Android Studio 里新建或粘贴的。
> 建议顺序：先按第 1–4 章把网站跑起来，再做第 5–7 章的安卓 App。不要跳步。

---

## 0. 先选路线（5 分钟）

### 0.1 两条路线

| 路线 | 适合 | 优点 | 缺点 |
|---|---|---|---|
| A. 腾讯云轻量服务器（大陆） | 主要在国内用、要快 | 延迟低、备案后稳定 | 域名必须 ICP 备案，1–3 周 |
| B. 腾讯云香港/新加坡轻量 | 不想备案、先跑起来 | 不用备案，当天可用 | 延迟高一些，价格略高 |

**建议**：如果你能等 2 周，选 A；如果这周就想用，选 B。两条路的部署命令完全一样，只是地域和域名解析不同。

### 0.2 手机 App 路线

不要一上来做原生重写。你的网页已经是响应式 + PWA，最省事、最稳的是：

> **Android Studio 建一个 WebView 壳 App**，打开 `https://你的域名/`。
> 这样网页更新，App 不用重新发版；登录、上传、下载、图表都能用。

应用商店（应用宝/Google Play）是可选的，个人用直接装 APK 即可。第 6 章会给两条分发路径。

### 0.3 你需要准备的东西

- 腾讯云账号（已实名）
- 一个域名（腾讯云购买，几十元/年）
- 一张能付服务器费用的银行卡/余额
- 手机（Android 7 以上，建议 Android 10+）
- Android Studio（已装）
- 一台 Windows 电脑（就是现在这台）

### 0.4 预算与时间

| 项目 | 费用（参考） | 时间 |
|---|---|---|
| 轻量应用服务器 2核2G 4M | ¥60–120/月 | 10 分钟开通 |
| 域名 | ¥30–80/年 | 10 分钟 |
| ICP 备案（大陆） | 免费 | 1–3 周 |
| SSL 证书 | 免费（Caddy 自动申请） | 5 分钟 |
| 部署 + 调试 | 0 | 1–2 小时 |
| Android App 打包 | 0 | 2–4 小时 |
| 应用宝上架（可选） | 免费，需软著等材料 | 1–4 周 |

---

## 1. 腾讯云：买服务器（约 10 分钟）

### 1.1 选产品

腾讯云控制台 → **轻量应用服务器**（比 CVM 简单，自带防火墙和流量包）。

- 地域：大陆选「上海/广州/北京」；不备案选「中国香港」或「新加坡」
- 镜像：**Ubuntu 22.04 LTS**
- 套餐：**2 核 2G、4M 带宽、60G SSD** 起步（够 3–10 人用）
- 时长：先买 1 个月试用

### 1.2 开放端口（防火墙）

控制台 → 轻量服务器 → 你的实例 → **防火墙** → 添加规则：

| 端口 | 协议 | 用途 | 是否对公网 |
|---|---|---|---|
| 22 | TCP | SSH 登录 | 是（建议限制来源 IP） |
| 80 | TCP | HTTP / 证书验证 | 是 |
| 443 | TCP | HTTPS | 是 |
| 8080 | TCP | 临时调试 | **只在首次部署时开，之后关掉** |

> 不要开放 5432（PostgreSQL）。数据库只在 Docker 内网。

### 1.3 记下三样东西

- 公网 IP
- 登录用户名：Ubuntu 镜像通常是 `ubuntu`（CVM 是 `root`）
- 初始密码/密钥（控制台可重置密码）

---

## 2. 登录服务器并装 Docker（约 10 分钟）

### 2.1 登录

Windows 打开 PowerShell：

```powershell
ssh ubuntu@你的公网IP
```

第一次会问 `yes/no`，输入 `yes`，再输入密码（输入时不显示，正常）。

> 如果连不上：检查 22 端口是否开放、IP 是否写对、服务器是否运行中。

### 2.2 更新系统

```bash
sudo apt update && sudo apt upgrade -y
```

### 2.3 安装 Docker 与 Compose

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo systemctl enable --now docker
sudo docker version
sudo docker compose version
```

看到版本号即成功。后面命令如果不想每次加 `sudo`：

```bash
sudo usermod -aG docker $USER
# 退出 SSH 重新登录一次
```

### 2.4 配置国内镜像加速（大陆服务器建议）

```bash
sudo mkdir -p /etc/docker
sudo tee /etc/docker/daemon.json >/dev/null <<'EOF'
{
  "registry-mirrors": ["https://mirror.ccs.tencentyun.com"]
}
EOF
sudo systemctl restart docker
```

### 2.5 检查点

```bash
docker run --rm hello-world
```

能打印 `Hello from Docker!` 就继续。

---

## 3. 上传项目并启动（约 30 分钟）

### 3.1 在 Windows 上打包项目

只传运行需要的文件，**不要传** `data/`（那是你本机的数据）、`.git/`、`tests/`、`tools/`。

在项目根目录打开 PowerShell：

```powershell
Compress-Archive -Path app,Dockerfile,docker-compose.yml,requirements.txt,.env.example,deploy -DestinationPath weather-studio.zip -Force
```

### 3.2 上传

```powershell
scp .\weather-studio.zip ubuntu@你的公网IP:/home/ubuntu/
```

### 3.3 服务器上解压

```bash
sudo apt install -y unzip
mkdir -p /opt/weather-studio
cd /opt/weather-studio
unzip /home/ubuntu/weather-studio.zip
ls
# 应该看到 app/ Dockerfile docker-compose.yml requirements.txt deploy/
```

### 3.4 配置环境变量

```bash
cp .env.example .env
nano .env
```

改成（示例）：

```ini
POSTGRES_PASSWORD=换成一串很长的随机密码
APP_PORT=8080
COOKIE_SECURE=0
```

保存：`Ctrl+O` 回车，`Ctrl+X` 退出。

> 这个密码只给数据库用，不要和你的登录密码一样。记到密码管理器里。

### 3.5 启动

```bash
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs -f app
```

看到类似：

```
气象工作台已启动: http://127.0.0.1:8080/
数据后端: postgres
```

按 `Ctrl+C` 退出日志（不会停服务）。

### 3.6 首次访问与注册

先临时允许 8080（防火墙规则里已开的话）：

浏览器打开：

```
http://你的公网IP:8080/
```

1. 点「注册」，创建**第一个账号**（管理员）。
2. 进入首页，确认 12 个数据集、图表、助手都在。
3. 再注册一个测试账号，确认看不到第一个账号的数据。

> 这一步完成后，**马上把 8080 从防火墙移除**，只留 80/443。8080 只用于内网反代。

### 3.7 常见错误

| 现象 | 处理 |
|---|---|
| `docker compose` 报 `permission denied` | 命令前加 `sudo`，或重新登录使 docker 组生效 |
| 卡在 `pip install` / 拉镜像 | 检查 2.4 镜像加速；重试 `docker compose build` |
| 容器起来但访问不了 | `docker compose logs app`；确认 8080 防火墙开放 |
| 注册 500 | `docker compose logs app` 看数据库连接；确认 `.env` 密码与 compose 一致 |
| `port is already allocated` | 改 `.env` 的 `APP_PORT=8081`，同步改防火墙/反代 |

### 3.8 检查点

```bash
curl http://127.0.0.1:8080/api/health
```

返回 JSON 且 `"version":"2.0.0"`，`"backend":"postgres"`。

---

## 4. 域名、备案、HTTPS（大陆 1–3 周；香港当天）

### 4.1 买域名与解析

腾讯云 → 域名注册 → 买一个域名（如 `example.com`）。

控制台 → 云解析 DNS → 添加记录：

| 主机记录 | 类型 | 值 |
|---|---|---|
| `weather` | A | 你的服务器公网 IP |

最终地址：`https://weather.example.com`。

### 4.2 ICP 备案（仅大陆服务器）

大陆服务器 + 域名，必须备案，否则 80/443 会被拦截。

1. 腾讯云控制台 → **备案** → 开始备案。
2. 选择「网站备案」，主体填个人，上传身份证、人脸核验。
3. 网站信息：
   - 网站名称：气象工作台（不要写"博客/论坛"等敏感词）
   - 域名：`weather.example.com`
   - 服务器：选这台轻量服务器
   - 服务内容：其他（或工具类），如实填写
4. 提交后腾讯云初审（1–2 天），管局审核（约 1–3 周）。
5. 通过后会收到备案号，按要求在网站底部展示（本应用可在登录页加一行，或先不改）。
6. 备案通过后 30 天内做**公安备案**（腾讯云备案控制台有入口）。

> 香港/新加坡服务器：跳过 4.2，直接 4.3。

### 4.3 安装 Caddy 做 HTTPS 反向代理

Caddy 会自动申请 Let's Encrypt 证书，比 Nginx + certbot 简单。

```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update
sudo apt install -y caddy
```

编辑配置：

```bash
sudo nano /etc/caddy/Caddyfile
```

内容：

```caddyfile
weather.example.com {
    encode gzip
    reverse_proxy 127.0.0.1:8080
}
```

重载：

```bash
sudo systemctl reload caddy
sudo systemctl status caddy
```

首次访问 `https://weather.example.com` 时 Caddy 会自动申请证书（需要 80 端口可达、DNS 已生效）。

### 4.4 打开 Secure Cookie 并关掉 8080

编辑 `.env`：

```ini
COOKIE_SECURE=1
```

重启：

```bash
cd /opt/weather-studio
sudo docker compose up -d
```

防火墙：删除 8080 的公网规则，只保留 22/80/443。

### 4.5 验证 HTTPS

浏览器打开 `https://weather.example.com`：

- 地址栏小锁正常
- 登录后刷新不掉线
- 手机浏览器也能打开

### 4.6 常见问题

| 现象 | 处理 |
|---|---|
| 证书申请失败 | 确认 80 端口开放、域名解析到本机、备案已通过 |
| 打开是 502 | `docker compose ps` 看 app 是否运行；`curl 127.0.0.1:8080/api/health` |
| 登录后马上退出 | `COOKIE_SECURE=1` 但用的是 http；改用 https |
| 域名打不开、IP 能开 | 大陆未备案被拦；先备案或用香港服务器 |

---

## 5. 运维：备份、升级、安全（约 30 分钟，一次配好）

### 5.1 目录约定

```bash
sudo mkdir -p /opt/backups
```

### 5.2 每日备份脚本

```bash
sudo nano /opt/backup-weather.sh
```

内容：

```bash
#!/usr/bin/env bash
set -e
DATE=$(date +%F)
cd /opt/weather-studio
mkdir -p /opt/backups

# 数据库
sudo docker compose exec -T db pg_dump -U weather weather > /opt/backups/db-$DATE.sql

# 数据集文件卷
sudo docker run --rm \
  -v weather-studio_appdata:/data \
  -v /opt/backups:/backup \
  alpine tar czf /backup/appdata-$DATE.tgz -C /data .

# 只保留 14 天
find /opt/backups -type f -mtime +14 -delete
```

赋权并加入定时任务：

```bash
sudo chmod +x /opt/backup-weather.sh
sudo crontab -e
```

加一行（每天 03:10）：

```
10 3 * * * /opt/backup-weather.sh >> /opt/backups/backup.log 2>&1
```

### 5.3 恢复演练（重要）

```bash
# 停应用
cd /opt/weather-studio
sudo docker compose stop app

# 恢复数据库
cat /opt/backups/db-2026-11-05.sql | sudo docker compose exec -T db psql -U weather weather

# 恢复文件卷
sudo docker run --rm \
  -v weather-studio_appdata:/data \
  -v /opt/backups:/backup \
  alpine sh -c "rm -rf /data/* && tar xzf /backup/appdata-2026-11-05.tgz -C /data"

sudo docker compose start app
```

### 5.4 升级应用

```powershell
# Windows 本地重新打包上传
Compress-Archive -Path app,Dockerfile,docker-compose.yml,requirements.txt,.env.example,deploy -DestinationPath weather-studio.zip -Force
scp .\weather-studio.zip ubuntu@你的IP:/home/ubuntu/
```

```bash
cd /opt/weather-studio
sudo /opt/backup-weather.sh          # 先备份
unzip -o /home/ubuntu/weather-studio.zip
sudo docker compose up -d --build
```

数据库结构变更会在启动时自动迁移。

### 5.5 安全清单

- [ ] 数据库密码 20 位以上，未暴露 5432
- [ ] 防火墙只开 22/80/443
- [ ] SSH 禁止密码登录，改用密钥（可选但推荐）
- [ ] 安装 fail2ban：`sudo apt install fail2ban`
- [ ] 注册入口：创建完自己的账号后，若不希望别人注册，可在 Caddy 里限制 `/api/auth/register`（进阶）
- [ ] 每周看一次 `docker compose logs --tail=200 app`
- [ ] 每月做一次恢复演练

---

## 6. Android Studio：把网页装进手机 App（约 2–4 小时）

> 目标：一个自己的 APK，打开就是你的网站，支持登录、文件上传、下载、返回键。
> 先确认第 4 章 HTTPS 已经可用，否则 App 里会白屏。

### 6.1 新建工程

Android Studio → **New Project** → **Empty Views Activity**：

| 项 | 填法 |
|---|---|
| Name | 气象工作台 |
| Package name | `com.你的名字.weatherstudio`（必须唯一，建议用自己的拼音） |
| Save location | 默认 |
| Language | Kotlin |
| Minimum SDK | API 24（Android 7） |
| Build configuration | Kotlin DSL 或 Groovy 都行 |

等待 Gradle 同步完成。

### 6.2 放图标

1. 右键 `app/src/main/res` → **New → Image Asset**。
2. Icon Type 选 Launcher Icons。
3. Source Asset 选 **Image**，选本项目的 `app/web/icons/icon-512.png`。
4. 生成后，把 `ic_launcher` 相关资源保留。

### 6.3 改 Manifest

打开 `app/src/main/AndroidManifest.xml`，替换成：

```xml
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />

    <application
        android:allowBackup="true"
        android:icon="@mipmap/ic_launcher"
        android:label="气象工作台"
        android:supportsRtl="true"
        android:theme="@style/Theme.WeatherStudio"
        android:usesCleartextTraffic="false">

        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:configChanges="orientation|screenSize|keyboardHidden"
            android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
```

### 6.4 改主题（深色，避免启动白屏）

`app/src/main/res/values/themes.xml`：

```xml
<resources xmlns:tools="http://schemas.android.com/tools">
    <style name="Theme.WeatherStudio" parent="Theme.Material3.DayNight.NoActionBar">
        <item name="android:windowBackground">#04070A</item>
        <item name="android:statusBarColor">#04070A</item>
        <item name="android:navigationBarColor">#04070A</item>
        <item name="android:windowLightStatusBar">false</item>
    </style>
</resources>
```

`values-v31/themes.xml`（Android 12+ 启动画面）：

```xml
<resources>
    <style name="Theme.WeatherStudio" parent="Theme.Material3.DayNight.NoActionBar">
        <item name="android:windowBackground">#04070A</item>
        <item name="android:windowSplashScreenBackground">#04070A</item>
        <item name="android:windowSplashScreenAnimatedIcon">@mipmap/ic_launcher</item>
        <item name="android:statusBarColor">#04070A</item>
        <item name="android:navigationBarColor">#04070A</item>
    </style>
</resources>
```

### 6.5 布局

`app/src/main/res/layout/activity_main.xml`：

```xml
<?xml version="1.0" encoding="utf-8"?>
<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:background="#04070A">

    <WebView
        android:id="@+id/webView"
        android:layout_width="match_parent"
        android:layout_height="match_parent" />
</FrameLayout>
```

### 6.6 MainActivity.kt（完整代码）

把 `MainActivity.kt` 整个替换为下面内容，**只改第一行域名**：

```kotlin
package com.example.weatherstudio

import android.annotation.SuppressLint
import android.app.Activity
import android.app.DownloadManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {

    companion object {
        // ↓↓↓ 改成你的域名（不要带 https:// 和结尾斜杠）
        private const val DOMAIN = "weather.example.com"
        private const val START_URL = "https://$DOMAIN/"
    }

    private lateinit var webView: WebView
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val fileChooserLauncher =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            val callback = filePathCallback ?: return@registerForActivityResult
            filePathCallback = null
            if (result.resultCode == Activity.RESULT_OK) {
                val data = result.data
                val uris: Array<Uri> = when {
                    data?.clipData != null ->
                        Array(data.clipData!!.itemCount) { data.clipData!!.getItemAt(it).uri }
                    data?.data != null -> arrayOf(data.data!!)
                    else -> emptyArray()
                }
                callback.onReceiveValue(uris)
            } else {
                callback.onReceiveValue(null)
            }
        }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        webView = findViewById(R.id.webView)

        val settings = webView.settings
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.databaseEnabled = true
        settings.loadWithOverviewMode = true
        settings.useWideViewPort = true
        settings.setSupportZoom(false)
        settings.builtInZoomControls = false
        settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        settings.userAgentString = settings.userAgentString + " WeatherStudioApp/2.0"

        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true)

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?
            ): Boolean {
                val url = request?.url ?: return false
                val host = url.host ?: return true
                return if (host == DOMAIN || host.endsWith(".$DOMAIN")) {
                    false
                } else {
                    openExternal(url)
                    true
                }
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>?,
                fileChooserParams: FileChooserParams?
            ): Boolean {
                this@MainActivity.filePathCallback?.onReceiveValue(null)
                this@MainActivity.filePathCallback = filePathCallback
                val intent = fileChooserParams?.createIntent()
                    ?: Intent(Intent.ACTION_GET_CONTENT).apply { type = "*/*" }
                return try {
                    fileChooserLauncher.launch(intent)
                    true
                } catch (e: ActivityNotFoundException) {
                    this@MainActivity.filePathCallback = null
                    false
                }
            }
        }

        webView.setDownloadListener { url, _, contentDisposition, mimeType, _ ->
            download(url, contentDisposition, mimeType)
        }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) webView.goBack() else finish()
            }
        })

        if (savedInstanceState == null) {
            webView.loadUrl(START_URL)
        } else {
            webView.restoreState(savedInstanceState)
        }
    }

    private fun openExternal(url: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, url))
        } catch (e: ActivityNotFoundException) {
            Toast.makeText(this, "没有可打开该链接的应用", Toast.LENGTH_SHORT).show()
        }
    }

    private fun download(url: String, contentDisposition: String?, mimeType: String?) {
        try {
            val fileName = URLUtil.guessFileName(url, contentDisposition, mimeType)
            val request = DownloadManager.Request(Uri.parse(url))
            CookieManager.getInstance().getCookie(url)?.let {
                request.addRequestHeader("Cookie", it)
            }
            request.setMimeType(mimeType)
            request.setTitle(fileName)
            request.setNotificationVisibility(
                DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
            )
            request.setDestinationInExternalFilesDir(
                this, Environment.DIRECTORY_DOWNLOADS, fileName
            )
            val manager = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
            manager.enqueue(request)
            Toast.makeText(this, "开始下载：$fileName", Toast.LENGTH_SHORT).show()
        } catch (e: Exception) {
            Toast.makeText(this, "下载失败：${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onDestroy() {
        webView.destroy()
        super.onDestroy()
    }
}
```

### 6.7 把域名改成你的

- `DOMAIN = "weather.example.com"` 换成第 4 章的域名。
- `START_URL` 会自动拼成 `https://.../`。

### 6.8 手机调试

1. 手机打开「开发者选项」→「USB 调试」。
2. 数据线连电脑，Android Studio 顶部设备列表选你的手机。
3. 点绿色 ▶ Run。
4. 首次打开如果白屏：
   - 确认手机能浏览器打开 `https://你的域名`
   - 看 Logcat 里的 `net::ERR_...`
   - 确认 Manifest 有 INTERNET 权限、HTTPS 地址正确

### 6.9 关键功能自测

在手机上依次确认：

- [ ] 登录、刷新后仍保持登录
- [ ] 首页、驾驶舱、业务应用能打开，图表正常
- [ ] 数据管理 → 导入数据 → 选手机里的 CSV（文件选择器能弹出）
- [ ] 从网址导入
- [ ] 助手发消息
- [ ] 点击外部链接会跳到浏览器
- [ ] 返回键能返回上一页，而不是直接退出
- [ ] 日志导出/下载（如果 401，见 6.12）

### 6.10 生成签名的 Release APK

1. Android Studio 菜单 **Build → Generate Signed Bundle / APK**。
2. 选 **APK** → Next。
3. **Create new…** 新建 keystore：
   - Key store path：`D:\keys\weatherstudio.jks`（**不要放在项目目录里**）
   - Password：设置并记牢
   - Alias：`weather`
   - Validity：25 年
4. 填 keystore 密码、alias、密码 → Next。
5. Build Variant 选 **release**，勾选 **V1 + V2** 签名。
6. Finish。

产物：

```
app/build/outputs/apk/release/app-release.apk
```

**立刻备份**：`.jks` 文件 + 两组密码。丢了就无法覆盖升级已安装的 App。

### 6.11 安装到手机

方式 A：数据线

```powershell
adb install -r app-release.apk
```

方式 B：把 APK 发到微信/QQ/网盘，手机点击安装，允许「安装未知应用」。

### 6.12 已知小问题与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| 日志 CSV 下载 401 | WebView 的 HttpOnly Cookie 不传给 DownloadManager | 用手机浏览器打开该页下载；或后续加"导出到剪贴板" |
| 上传文件没反应 | 文件选择器回调 | 确认 6.6 的 `onShowFileChooser` 代码完整 |
| 白屏 | 域名/HTTPS 不对 | 先用手机浏览器确认能打开 |
| 返回键直接退出 | 没加 OnBackPressedCallback | 检查 6.6 代码 |
| 外链在 App 内打开 | 域名判断没写对 | 检查 `DOMAIN` 与 `endsWith` |

### 6.13 版本更新

每次重新打包前，在 `app/build.gradle.kts` 改：

```kotlin
versionCode = 3          // 每次 +1
versionName = "2.0.2"
```

然后重新生成签名 APK，覆盖安装即可，登录状态和数据都在。

> 网页功能更新不需要重新发 APK；只有壳代码、图标、域名变化才需要。

---

## 7. 分发：让别人/自己下载安装

### 7.1 最简单：自建下载页

在服务器上建目录：

```bash
sudo mkdir -p /var/www/download
# 把 app-release.apk 上传到这里，改名
sudo mv /home/ubuntu/app-release.apk /var/www/download/weather-studio.apk
```

Caddyfile 增加：

```caddyfile
weather.example.com {
    encode gzip

    handle_path /download/* {
        root * /var/www/download
        file_server
    }

    reverse_proxy 127.0.0.1:8080
}
```

重载：

```bash
sudo systemctl reload caddy
```

下载地址：

```
https://weather.example.com/download/weather-studio.apk
```

可以生成二维码（草料二维码等）贴在电脑上，手机扫码下载。

### 7.2 应用宝（可选，国内）

腾讯应用宝开放平台：<https://open.qq.com/>

大致流程：

1. 注册开发者，实名认证（个人/企业）。
2. 准备材料：
   - 软件著作权证书（或电子版权认证）
   - 隐私政策链接（可放在你的网站 `/privacy`）
   - App 图标、截图、简介
   - 签名 APK
   - ICP 备案号（网站/应用相关）
3. 创建应用 → 上传 APK → 填资料 → 提交审核（1–3 个工作日）。
4. 审核通过后上架，用户可在应用宝搜索/下载。

> 个人开发者审核较严，软著办理约 1–4 周。只是自己用的话，7.1 足够，不必上架。

### 7.3 Google Play（可选，海外）

- 开发者账号 $25 一次性
- 需要隐私政策、Data safety 表单
- 目标 API 级别要符合当年要求
- 国内访问需要特殊网络环境，通常不作为首选

### 7.4 隐私政策最小内容

如果上架，至少要有一页说明：

- 收集哪些数据：账号名、密码哈希、你导入的气象数据、对话记录
- 存储位置：你的服务器/数据库
- 是否共享：不共享给第三方（联网查询会访问 Open-Meteo 等公开接口）
- 联系方式
- 删除方式：删除账号/联系管理员

---

## 8. 总验收清单

### 8.1 Web

- [ ] `https://域名` 打开有证书锁
- [ ] 注册第一个账号，12 个数据集出现
- [ ] 第二个账号看不到第一个账号的数据
- [ ] 首页联网实况正常
- [ ] 从网址导入一个公开 CSV
- [ ] 助手拉取城市风温并入库
- [ ] 手机浏览器访问正常
- [ ] 8080 已从公网关闭
- [ ] 备份脚本跑通，恢复演练成功

### 8.2 Android

- [ ] Release APK 安装成功
- [ ] 登录状态保持
- [ ] 图表、业务大屏正常
- [ ] 手机文件上传正常
- [ ] 外链跳浏览器
- [ ] 返回键正常
- [ ] 启动画面是深色，无白屏闪烁
- [ ] 升级版本后数据还在

---

## 9. 常见问题汇总

1. **一定要备案吗？**
   大陆服务器 + 域名必须；香港/新加坡不用。
2. **能不能不买域名，直接用 IP？**
   可以临时用 `http://IP:8080`，但 HTTPS 证书、PWA 安装、Secure Cookie 都不行；长期不建议。
3. **服务器 2核2G 够吗？**
   自己 + 几个朋友够。数据文件会占磁盘，60G 起步；定期清理旧备份。
4. **数据库要不要单独买？**
   不需要。compose 里的 PostgreSQL 容器够用；数据量大了再迁 TencentDB。
5. **App 能不能直接套 PWA 不加壳？**
   可以"添加到主屏幕"，但不是可下载的 APK；要 APK 就按第 6 章做 WebView 壳。
6. **App 上架后网页更新要重新发版吗？**
   不用。网页在服务器更新，App 打开就是新的；只有壳代码变才重新打包。
7. **证书过期怎么办？**
   Caddy 自动续期；`systemctl status caddy` 能看到续期日志。
8. **换服务器怎么迁移？**
   旧机 `pg_dump` + 打包 `appdata` 卷 → 新机恢复 → 改 DNS → 重新申请证书。

---

## 10. 一页速查（贴在手边）

```bash
# 登录
ssh ubuntu@IP

# 部署/更新
cd /opt/weather-studio
sudo docker compose up -d --build

# 看日志
sudo docker compose logs -f app

# 备份
sudo /opt/backup-weather.sh

# 反代
sudo systemctl reload caddy
```

```powershell
# 上传新代码
Compress-Archive -Path app,Dockerfile,docker-compose.yml,requirements.txt,.env.example,deploy -DestinationPath weather-studio.zip -Force
scp .\weather-studio.zip ubuntu@IP:/home/ubuntu/
```

```text
Android 产物：app/build/outputs/apk/release/app-release.apk
下载地址：https://你的域名/download/weather-studio.apk
```

---

## 11. 建议的执行顺序（照着打勾）

1. 买轻量服务器（Ubuntu 22.04，2C2G）
2. 开 22/80/443/8080
3. SSH 登录，装 Docker
4. 上传项目，配 `.env`，`docker compose up -d --build`
5. 用 `IP:8080` 注册管理员，验收
6. 买域名，解析到 IP
7. 大陆：提交 ICP 备案；香港：跳过
8. 装 Caddy，配 HTTPS
9. `COOKIE_SECURE=1`，重启，关 8080
10. 配每日备份 + 恢复演练
11. Android Studio 建 WebView 工程，填域名
12. 真机调试，跑通登录/上传/图表
13. 生成签名 Release APK，安装到手机
14. 上传 APK 到 `/var/www/download/`，做下载页/二维码
15. （可选）应用宝上架

完成 1–10，你就有公网 Web；完成 11–14，你就有可下载的安卓 App。