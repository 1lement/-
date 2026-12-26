@echo off
chcp 65001 >nul
setlocal
pushd "%~dp0" || exit /b 1
:menu
cls
echo BUNKER  /  Локальный запуск
echo.
echo 1. Установить или обновить зависимости
echo 2. Демо сайта без Discord
echo 3. Тестовый Discord-бот
echo 4. Бот и веб-панель
echo 5. Диагностика
echo 6. Остановить локальную копию
echo 7. Настроить .env.pc
echo 0. Выход
choice /c 12345670 /n /m "Выберите режим: "
set "item=%errorlevel%"
if "%item%"=="8" goto done
if "%item%"=="1" call INSTALL-PC.bat
if "%item%"=="2" call START-WEB.bat
if "%item%"=="3" call START-BOT.bat
if "%item%"=="4" call START-ALL.bat
if "%item%"=="5" call DIAGNOSTICS.bat
if "%item%"=="6" call STOP-PC.bat
if "%item%"=="7" (
  if not exist ".env.pc" copy /y ".env.pc.example" ".env.pc" >nul
  notepad.exe ".env.pc"
)
goto menu
:done
popd
exit /b 0
