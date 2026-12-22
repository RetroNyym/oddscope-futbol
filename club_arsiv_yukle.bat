@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
py -3 club_archive.py --download
if errorlevel 1 (
    echo.
    echo Arsiv yuklenemedi. Eski arsiv varsa korunmustur.
    pause
    exit /b 1
)
echo.
echo Club Football arsivi hazir.
py -3 main.py
if errorlevel 1 pause
