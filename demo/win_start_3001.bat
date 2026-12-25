@echo off
chcp 65001 >nul
set ROOT=%~dp0..
start "" "%ROOT%\release-windows\BUPT-SipPhone-win64\BUPT-SipPhone.exe" --data-dir "%ROOT%\demo\profiles" --profile 3001
