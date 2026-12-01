@echo off
REM One-click start for Windows. First run installs everything (a few minutes), then opens the web UI.
REM   run.bat               -> web UI at http://127.0.0.1:7860
REM   run.bat --source 0    -> straight to the webcam (any app.py options work)
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist .venv\Scripts\python.exe (
  echo First run: setting up, this happens once...
  %PY% -m venv .venv || (echo Python 3.9+ is needed: https://www.python.org/downloads/  [tick "Add python.exe to PATH"] & pause & exit /b 1)
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r requirements.txt || (echo Install failed. & pause & exit /b 1)
)
where ffmpeg >nul 2>nul || echo Tip: for YouTube live links install ffmpeg:  winget install ffmpeg
if "%~1"=="" (.venv\Scripts\python.exe app.py --web) else (.venv\Scripts\python.exe app.py %*)
pause
