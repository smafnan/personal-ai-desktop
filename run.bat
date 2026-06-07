@echo off
REM ===== Cloud Student Version - run from source (for testing) =====
echo Installing dependencies (first time only)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Starting Cloud Student Version...
python app.py
pause
