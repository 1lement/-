@echo off
chcp 65001 >nul
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
if not exist ".venv-pc\Scripts\python.exe" (
  echo Сначала запустите INSTALL-PC.bat.
  pause
  popd
  exit /b 1
)
".venv-pc\Scripts\python.exe" -X utf8 -B -u pc.py check
set "rc=%errorlevel%"
pause
popd
exit /b %rc%
