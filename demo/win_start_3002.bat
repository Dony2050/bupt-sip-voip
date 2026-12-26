@echo off
setlocal
set "CLIENT=%~dp0..\release-windows\BUPT-SipPhone-win64\BUPT-SipPhone.exe"
if not exist "%CLIENT%" (
  echo Extract BUPT-SipPhone-win64 first.
  pause
  exit /b 1
)
start "" "%CLIENT%" --data-dir "%USERPROFILE%\.bupt_sipphone\demo\profiles" --profile 3002 --local-demo --user 3002 --local-ip 127.0.0.1 --port 0 --studio-cam --null-audio
