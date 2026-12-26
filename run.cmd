@echo off
setlocal DisableDelayedExpansion
title FitGirl Downloader - aria2c
cls
if not "%~1"=="" (
    echo Save your links in links.txt, then open run.cmd on its own.
    exit /b 1
)
python.exe -B -u "%~dp0main.py"
set "result=%errorlevel%"
echo.
echo Press any key to close this window...
pause >nul
exit /b %result%
