#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PORT="${AI_ANKI_PORT:-18766}"

if [[ -x ".venv/bin/python" ]]; then
  PY_CMD=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PY_CMD="python"
else
  echo "[ERROR] Python 3.11+ not found. Please install Python 3.11+ first." >&2
  exit 1
fi

mkdir -p cards
if [[ ! -f "config.toml" && -f "config.example.toml" ]]; then
  cp config.example.toml config.toml
  echo "[INIT] Created config.toml from config.example.toml"
fi

if ! "$PY_CMD" -c "import genanki, markdown, PIL, requests" >/dev/null 2>&1; then
  echo "[SETUP] Installing Python dependencies from requirements.txt..."
  "$PY_CMD" -m pip install -r requirements.txt
fi

if "$PY_CMD" -c "import socket, sys; s = socket.socket(); s.settimeout(0.6); rc = s.connect_ex(('127.0.0.1', int('${PORT}'))); s.close(); sys.exit(0 if rc == 0 else 1)"; then
  echo "[INFO] AI_to_Anki Web Studio is already running: http://127.0.0.1:${PORT}"
  if command -v open >/dev/null 2>&1; then
    open "http://127.0.0.1:${PORT}" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "http://127.0.0.1:${PORT}" >/dev/null 2>&1 || true
  fi
  exit 0
fi

exec "$PY_CMD" -m ai_anki ui --host 0.0.0.0 --port "$PORT" --open "$@"
