@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "PORT=%AI_ANKI_PORT%"
if "%PORT%"=="" set "PORT=18766"

set "PY_CMD="
if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY_CMD=python"
    ) else (
        where py >nul 2>nul
        if %errorlevel%==0 (
            set "PY_CMD=py -3"
        )
    )
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.11+ was not found in PATH or .venv.
    echo Please install Python 3.11+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist "cards\" mkdir "cards"
if not exist "config.toml" (
    if exist "config.example.toml" (
        copy /Y "config.example.toml" "config.toml" >nul
        echo [INIT] Created config.toml from config.example.toml
    )
)

%PY_CMD% -c "import genanki, markdown, PIL, requests" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Installing Python dependencies from requirements.txt...
    %PY_CMD% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed.
        pause
        exit /b 1
    )
)

%PY_CMD% -c "import socket, sys; s = socket.socket(); s.settimeout(0.6); rc = s.connect_ex(('127.0.0.1', %PORT%)); s.close(); sys.exit(0 if rc == 0 else 1)"
if %errorlevel%==0 (
    echo [INFO] AI_to_Anki Web Studio is already running on http://127.0.0.1:%PORT%
    start "" "http://127.0.0.1:%PORT%"
    exit /b 0
)

echo [START] Starting AI_to_Anki Web Studio on port %PORT%...
%PY_CMD% -m ai_anki ui --host 0.0.0.0 --port %PORT% --open %*
if errorlevel 1 pause
