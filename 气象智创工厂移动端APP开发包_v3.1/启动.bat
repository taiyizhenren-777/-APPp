@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "PYTHONUTF8=1"
cd /d "%~dp0"

set "PY="
set "PYARGS="

for %%V in (314 313 312 311 310 39 38) do (
  if not defined PY (
    if exist "%LocalAppData%\Programs\Python\Python%%V\python.exe" (
      set "PY=%LocalAppData%\Programs\Python\Python%%V\python.exe"
    )
  )
)

if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 (
    set "PY=py"
    set "PYARGS=-3"
  )
)

if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)

if not defined PY (
  echo [ERROR] Python 3.8+ not found.
  echo          Tried: Python install dir, py launcher, python on PATH.
  echo          Install Python 3.8+ first: https://www.python.org/downloads/
  pause
  exit /b 1
)

"%PY%" %PYARGS% tools\ensure_deps.py
"%PY%" %PYARGS% app\server.py %*
if errorlevel 1 (
  echo.
  echo [ERROR] Server exited with an error. See messages above.
  pause
)