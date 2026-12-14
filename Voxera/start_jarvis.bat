@echo off
cd /d "%~dp0"
echo Starting Jarvis 3.0 on http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"
".venv\Scripts\uvicorn.exe" app.server:app --host 127.0.0.1 --port 8000
pause
