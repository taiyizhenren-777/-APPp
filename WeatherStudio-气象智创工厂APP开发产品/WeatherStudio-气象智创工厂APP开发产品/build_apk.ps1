param(
    [ValidateSet("debug", "release")] [string]$Mode = "debug",
    [switch]$Offline
)
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    $java = if ($env:JAVA_HOME) { Join-Path $env:JAVA_HOME "bin/java" } else { "java" }
    $task = if ($Mode -eq "debug") { ":app:assembleDebug" } else { ":app:assembleRelease" }
    $flags = @()
    if ($Offline) { $flags += "--offline" }
    # A relative classpath also works when the Windows checkout contains Chinese characters.
    & $java -classpath "./gradle/wrapper/gradle-wrapper.jar" org.gradle.wrapper.GradleWrapperMain $task --console=plain @flags
    if ($LASTEXITCODE -ne 0) { throw "Gradle 构建失败（退出码 $LASTEXITCODE）。" }
    $apks = @(Get-ChildItem -LiteralPath "app/build/outputs/apk/$Mode" -Filter "*.apk")
    if (!$apks.Count) { throw "未找到 $Mode APK。" }
    $apks | ForEach-Object { Write-Output $_.FullName }
}
finally { Pop-Location }
