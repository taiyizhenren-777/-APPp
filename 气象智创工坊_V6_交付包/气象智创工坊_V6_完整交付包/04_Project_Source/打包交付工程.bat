@echo off
chcp 65001 >nul
echo [Meteorological-AI-Studio] Running offline self-checks before packaging...
python tests\run_all_tests.py
