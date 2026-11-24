@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "PYTHONUTF8=1"
cd /d "%~dp0"
set "PY="
for %%V in (314 313 312 311 310 39 38) do (
  if not defined PY if exist "%LocalAppData%\Programs\Python\Python%%V\python.exe" set "PY=%LocalAppData%\Programs\Python\Python%%V\python.exe"
)
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 (set "PY=py" & set "PYARGS=-3")
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERROR] Python 3.8+ not found.
  pause
  exit /b 1
)
"%PY%" %PYARGS% tools\ensure_deps.py
pause
