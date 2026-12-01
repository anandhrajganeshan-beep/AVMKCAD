@echo off
title AVMK CAD - Build
echo ===============================================
echo   AVMK CAD - Building Windows application
echo ===============================================
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python is not installed.
  echo 1. Go to https://www.python.org/downloads/
  echo 2. Install it and TICK "Add python.exe to PATH"
  echo 3. Run this file again.
  pause
  exit /b 1
)
python -m venv venv
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --noconsole --onedir --name AVMKCAD app.py
if errorlevel 1 (
  echo BUILD FAILED. Take a photo/screenshot of this window and send it.
  pause
  exit /b 1
)
echo.
echo DONE. Your program is in:  dist\AVMKCAD\AVMKCAD.exe
echo Double-click it to start. You can copy the whole AVMKCAD folder anywhere.
echo Optional: right-click AVMKCAD.exe - Send to - Desktop (create shortcut)
pause
