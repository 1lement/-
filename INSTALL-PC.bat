@echo off
chcp 65001 >nul
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "V=.venv-pc\Scripts\python.exe"
if exist "%V%" (
  "%V%" -c "import sys;sys.exit(sys.version_info[:2]!=(3,12))" && goto install
)
py -3.12 -V >nul 2>nul && goto launcher
python -c "import sys;sys.exit(sys.version_info[:2]!=(3,12))" >nul 2>nul && goto direct
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" goto localpy
choice /c YN /m "Не найден Python 3.12. Установить через winget? Y/N"
if errorlevel 2 goto fail
winget install --id Python.Python.3.12 --exact --scope user || goto fail
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" goto localpy
:launcher
py -3.12 -m venv ".venv-pc" || goto fail
goto install
:direct
python -m venv ".venv-pc" || goto fail
goto install
:localpy
"%LocalAppData%\Programs\Python\Python312\python.exe" -m venv ".venv-pc" || goto fail
:install
"%V%" -m pip install -r requirements-pc.txt || goto fail
"%V%" -m pip check || goto fail
if not exist ".env.pc" copy /y ".env.pc.example" ".env.pc" >nul || goto fail
echo Установка завершена. Для демо откройте START-WEB.bat.
echo Для бота заполните .env.pc по инструкции START-PC.md.
pause
popd
exit /b 0
:fail
echo Установка не завершена. Проверьте Python 3.12 x64, интернет и права записи.
echo https://www.python.org/downloads/windows/
pause
popd
exit /b 1
