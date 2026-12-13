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

rem ---- 1. Python 3.11 ------------------------------------------------------------------------
set "PY="
call :find311
if defined PY goto havepython

echo   [1/3] Python 3.11 was not found. Installing it now...
where winget >nul 2>&1
if not errorlevel 1 winget install -e --id Python.Python.3.11 --scope user --silent --accept-package-agreements --accept-source-agreements
call :find311
if defined PY goto havepython

call :find310
if defined PY (
  echo   Python 3.11 could not be installed, so the older Python 3.10 will be used. MapleAI works with it, only a bit slower.
  goto havepython
)

echo.
echo   Python 3.11 could not be installed by itself.
echo   The download page will open now. Install Python 3.11, and on the first screen tick
echo   "Add python.exe to PATH". Then run this file again.
start "" "https://www.python.org/downloads/release/python-3119/"
echo.
pause
exit /b 1

:havepython
for /f "delims=" %%v in ('%PY% -c "import sys;print(str(sys.version_info[0])+chr(46)+str(sys.version_info[1]))"') do set "PYV=%%v"
echo   [1/3] Python %PYV% found.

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
%PY% -m compileall -q main.py src >nul 2>&1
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

:find311
py -3.11 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.11"
if defined PY goto :eof
python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,11) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :eof
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set PY="%LocalAppData%\Programs\Python\Python311\python.exe"
goto :eof

:find310
py -3.10 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.10"
if defined PY goto :eof
python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :eof
if exist "%LocalAppData%\Programs\Python\Python310\python.exe" set PY="%LocalAppData%\Programs\Python\Python310\python.exe"
goto :eof
