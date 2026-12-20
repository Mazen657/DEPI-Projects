@echo off
cd /d %~dp0
if not exist .venv (py -3.11 -m venv .venv)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-api.txt
uvicorn api:app --host 127.0.0.1 --port 8000
pause
