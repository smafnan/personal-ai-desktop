@echo off
REM ===== Build Personal AI as a shareable Windows INSTALLER =====
REM Needs: Python 3.10+  and  Inno Setup 6 (https://jrsoftware.org/isdl.php)

echo [1/3] Installing dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo [2/3] Building the app .exe with PyInstaller...
pyinstaller --onefile --windowed --name "PersonalAI" --icon icon.ico --collect-all webview app.py
if errorlevel 1 ( echo PyInstaller failed & pause & exit /b 1 )

echo.
echo [3/3] Building the installer with Inno Setup...
set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files\Inno Setup 6\ISCC.exe"
%ISCC% installer.iss
if errorlevel 1 ( echo Inno Setup failed - is it installed? & pause & exit /b 1 )

echo.
echo DONE. Your shareable installer is:  Output\PersonalAI-Setup.exe
pause
