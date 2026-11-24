# 气象工作台 v3.1 — APK 打包脚本
# 用法: .\build_apk.ps1 [debug|release]

param(
    [ValidateSet("debug", "release")]
    [string]$Mode = "debug"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path $MyInvocation.MyCommand.Path -Parent
$Gradlew = if ($IsWindows) { "$ProjectRoot\gradlew.bat" } else { "$ProjectRoot\gradlew" }

Write-Host "=== 气象工作台 APK 打包 ===" -ForegroundColor Cyan
Write-Host "项目目录: $ProjectRoot"
Write-Host "模式: $Mode`n" -ForegroundColor Yellow

# 检查 Android SDK
if (-not (Test-Path "$env:ANDROID_HOME") -and -not (Test-Path "$env:ANDROID_SDK_ROOT")) {
    Write-Host "[错误] 未找到 ANDROID_HOME 或 ANDROID_SDK_ROOT" -ForegroundColor Red
    Write-Host "请确保已安装 Android Studio 并配置好环境变量。"
    exit 1
}

# 检查 Gradle Wrapper
if (-not (Test-Path $Gradlew)) {
    Write-Host "[错误] 找不到 gradlew 脚本" -ForegroundColor Red
    exit 1
}

# 执行构建
Write-Host "[1/2] 正在构建 $Mode APK..." -ForegroundColor Green
& $Gradlew assemble$Mode.Replace("debug","Debug").Replace("release","Release") --no-daemon

if ($LASTEXITCODE -ne 0) {
    Write-Host "`n[错误] 构建失败，退出码: $LASTEXITCODE" -ForegroundColor Red
    exit $LASTEXITCODE
}

# 查找输出文件
$outputDir = "$ProjectRoot\app\build\outputs\apk\$($Mode.Replace('debug','debug').Replace('release','release'))"
$apkFiles = Get-ChildItem $outputDir -Filter "*.apk" -ErrorAction SilentlyContinue

if ($apkFiles) {
    foreach ($apk in $apkFiles) {
        Write-Host "`n[✓] APK 生成成功:" -ForegroundColor Green
        Write-Host "    路径: $($apk.FullName)" -ForegroundColor White
        Write-Host "    大小: $([math]::Round($apk.Length / 1MB, 2)) MB" -ForegroundColor White
    }
    
    Write-Host "`n下一步:" -ForegroundColor Cyan
    Write-Host "  1. Debug APK: 直接传送到手机安装即可（需在设置中允许未知来源）"
    Write-Host "  2. Release APK: 需先配置签名密钥库，见 ANDROID_PACKAGING_GUIDE.md"
    Write-Host "  3. 上传到蒲公英/fir.im 等平台方便内测分发"
} else {
    Write-Host "`n[警告] 未找到生成的 APK 文件" -ForegroundColor Yellow
}
