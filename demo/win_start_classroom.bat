@echo off
setlocal
set "CLIENT=%~dp0..\release-windows\BUPT-SipPhone-win64\BUPT-SipPhone.exe"
if not exist "%CLIENT%" (
  echo Extract BUPT-SipPhone-win64 first.
  pause
  exit /b 1
)
start "BUPT-SIP-Server (0.0.0.0:5060)" cmd /k "cd /d ""%~dp0..\server"" && python -u sip_server\bupt_sip_server.py --host 0.0.0.0 --port 5060"
timeout /t 2 /nobreak >nul
start "" "%CLIENT%" --data-dir "%USERPROFILE%\.bupt_sipphone\demo\profiles" --profile 3001 --local-demo --user 3001 --local-ip 127.0.0.1 --server-port 5060 --port 0
start "" "%CLIENT%" --data-dir "%USERPROFILE%\.bupt_sipphone\demo\profiles" --profile 3002 --local-demo --user 3002 --local-ip 127.0.0.1 --server-port 5060 --port 0 --studio-cam --null-audio
