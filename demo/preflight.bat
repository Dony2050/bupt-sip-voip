@echo off
setlocal
python -B -X utf8 "%~dp0preflight.py" %*
set "result=%errorlevel%"
if "%~1"=="" pause
exit /b %result%
