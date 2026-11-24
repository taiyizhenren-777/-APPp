@echo off
chcp 65001 >nul
call "%~dp0气象智创工厂移动端APP开发包_v3.1\启动.bat" %*
exit /b %errorlevel%
