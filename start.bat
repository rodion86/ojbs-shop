@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Создаю виртуальное окружение...
    python -m venv .venv || goto :fail
    ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
    ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto :fail
)

if not exist ".env" (
    echo [2/3] Первичная настройка...
    ".venv\Scripts\python.exe" tools\quickstart.py || goto :fail
)

echo [3/3] Запускаю бота...
".venv\Scripts\python.exe" run.py
goto :eof

:fail
echo.
echo Что-то сломалось. Читай сообщение выше.
pause
