@echo off
cd /d "%~dp0"
python -m ai_anki ui --host 0.0.0.0 --port 18766 --open
pause
