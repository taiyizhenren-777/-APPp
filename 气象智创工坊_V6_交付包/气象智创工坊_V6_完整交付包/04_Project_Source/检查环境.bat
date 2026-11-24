@echo off
chcp 65001 >nul
title 气象智创工坊 V6 - 环境自检
echo [检查 1] Python 3.8+ 环境:
python --version
echo [检查 2] 微服务脚本与独立应用完整性:
if exist "%~dp0backend\radar_server.py" (echo   [通过] backend\radar_server.py 存在) else (echo   [缺失] backend\radar_server.py)
if exist "%~dp0..\01_Standalone_App\Meteorological_AI_Studio_Agent_Canvas_App.html" (echo   [通过] 独立应用 HTML 存在)
pause
