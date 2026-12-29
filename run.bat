@echo off
cd /d "%~dp0"
if not exist .venv (
  py -3.10 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python -m pip install -q -r requirements.txt || exit /b 1
.venv\Scripts\python -m coach %*
