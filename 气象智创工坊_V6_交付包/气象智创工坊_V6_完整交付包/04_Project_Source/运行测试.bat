@echo off
chcp 65001 >nul
title 气象智创工坊 V6 - 自动化验收测试套件
echo 正在运行自包含回归测试脚本 (04_Project_Source\tests\run_all_tests.py)...
python "%~dp0tests\run_all_tests.py" %*
pause
