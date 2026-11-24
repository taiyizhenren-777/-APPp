@echo off
chcp 65001 >nul
echo [Meteorological-AI-Studio] Stopping radar_server.py on port 8080...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8080') do taskkill /f /pid %%a 2>nul
echo Done.
