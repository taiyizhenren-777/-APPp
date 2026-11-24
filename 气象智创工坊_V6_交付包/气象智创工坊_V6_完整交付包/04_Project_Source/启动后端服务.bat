@echo off
chcp 65001 >nul
title 气象智创工坊 V6 - 后端微服务启动器 (端口 8080)
echo [1/2] 正在启动气象雷达微服务 (API: http://127.0.0.1:8080/health)
echo [2/2] 启动后浏览器打开 http://127.0.0.1:8080/ 即为完整 Web 应用（同一模块同时提供 UI 与 API）...
python "%~dp0backend\radar_server.py" --host 127.0.0.1 --port 8080
pause
