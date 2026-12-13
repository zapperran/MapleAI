@echo off
setlocal EnableExtensions
title MapleAI installer
cd /d "%~dp0"

echo.
echo   MapleAI installer
echo   =================
echo   This sets up everything MapleAI needs and puts a shortcut on your desktop.
echo   It can take a few minutes the first time. You can leave this window open.
echo.

rem ---- 1. Python 3.10 ------------------------------------------------------------------------
set "PY="
call :findpython
if defined PY goto havepython

echo   [1/3] Python 3.10 was not found. Installing it now...
where winget >nul 2>&1
if not errorlevel 1 winget install -e --id Python.Python.3.10 --scope user --silent --accept-package-agreements --accept-source-agreements
call :findpython
if defined PY goto havepython

echo.
echo   Python 3.10 could not be installed by itself.
echo   The download page will open now. Install Python 3.10, and on the first screen tick
echo   "Add python.exe to PATH". Then run this file again.
start "" "https://www.python.org/downloads/release/python-31011/"
echo.
pause
exit /b 1

:havepython
echo   [1/3] Python 3.10 found.

rem ---- 2. Parts MapleAI needs ----------------------------------------------------------------
echo.
echo   [2/3] Installing the parts MapleAI needs...
%PY% -m pip install --upgrade pip >nul 2>&1
%PY% -m pip install -r requirements.txt
if not errorlevel 1 goto partsok
echo.
echo   Something could not be installed. Check your internet connection and run this file again.
echo   If it keeps failing, send a picture of this window.
echo.
pause
exit /b 1

:partsok
rem ---- 3. Desktop shortcut -------------------------------------------------------------------
echo.
echo   [3/3] Creating the desktop shortcut...
%PY% setup.py
if errorlevel 1 echo   The shortcut could not be made. You can still start MapleAI with:  %PY% main.py

echo.
echo   ------------------------------------------------------------
echo   Done. A MapleAI shortcut is on your desktop. It starts MapleAI as administrator.
echo.
echo   Before the first run: run the game windowed at 1920 x 1080 with the minimap showing in the
echo   top-left, then pick your class under Command Book and set your skill keys in Settings.
echo   ------------------------------------------------------------
echo.
set /p START=  Start MapleAI now? (Y/N): 
if /i not "%START%"=="Y" exit /b 0
powershell -NoProfile -Command "Start-Process ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'MapleAI.lnk'))"
exit /b 0

:findpython
py -3.10 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.10"
if defined PY goto :eof
python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :eof
if exist "%LocalAppData%\Programs\Python\Python310\python.exe" set PY="%LocalAppData%\Programs\Python\Python310\python.exe"
goto :eof
