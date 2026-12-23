@echo off
rem Start the Markup -> Revit web app on http://127.0.0.1:8765
cd /d "%~dp0.."
start "" http://127.0.0.1:8765
".venv\Scripts\python.exe" -m uvicorn markup_app.app:app --host 127.0.0.1 --port 8765
