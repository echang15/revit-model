@echo off
rem Start the Markup -> Specs web app on http://127.0.0.1:8766
cd /d "%~dp0.."
start "" http://127.0.0.1:8766
".venv\Scripts\python.exe" -m uvicorn spec_app.app:app --host 127.0.0.1 --port 8766
