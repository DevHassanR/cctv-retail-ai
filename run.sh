#!/usr/bin/env bash
# One-click start for macOS / Linux.  First run installs everything (a few minutes), then opens the web UI.
#   ./run.sh                     -> web UI at http://127.0.0.1:7860
#   ./run.sh --source 0          -> straight to the webcam (any app.py options work)
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python || true)
if [ -z "$PY" ]; then echo "Python 3.9+ is needed: https://www.python.org/downloads/"; exit 1; fi
if [ ! -d .venv ]; then
  echo "First run: setting up (this happens once)..."
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
command -v ffmpeg >/dev/null 2>&1 || echo "Tip: install ffmpeg for YouTube live links (mac: brew install ffmpeg, Ubuntu: sudo apt install ffmpeg)."
if [ $# -eq 0 ]; then exec .venv/bin/python app.py --web; else exec .venv/bin/python app.py "$@"; fi
