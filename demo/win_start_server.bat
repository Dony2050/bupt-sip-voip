@echo off
setlocal
cd /d "%~dp0..\server"
python -u sip_server\bupt_sip_server.py --host 127.0.0.1 --port 5060
if errorlevel 1 pause
