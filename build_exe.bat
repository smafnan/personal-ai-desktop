@echo off
REM ============================================================
REM  Build "Personal AI" into a single Windows .exe
REM  Run this on a Windows PC that has Python 3.10+ installed.
REM  Keep app.py, requirements.txt and icon.ico in this folder.
REM ============================================================

echo [1/3] Installing dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo [2/3] Building the .exe with PyInstaller...
pyinstaller --onefile --windowed --name "PersonalAI" --icon icon.ico --collect-all webview app.py

echo.
echo [3/3] Done.
echo Your app is here:  dist\PersonalAI.exe
echo Double-click it, or share it. Each user enters their own NVIDIA key.
pause
