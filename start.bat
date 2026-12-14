@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Создаю виртуальное окружение...
    py -3 -m venv venv 2>nul
    if errorlevel 1 python -m venv venv
)

echo Устанавливаю зависимости...
"venv\Scripts\python.exe" -m pip install --upgrade pip
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error

echo Применяю миграции...
"venv\Scripts\python.exe" manage.py migrate
if errorlevel 1 goto error

echo Заполняю демо-данные...
"venv\Scripts\python.exe" seed_data.py
if errorlevel 1 goto error

echo.
echo Проект доступен по адресу: http://127.0.0.1:8080
echo Остановить сервер: Ctrl+C
echo.
"venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8080
goto end

:error
echo.
echo Ошибка запуска. Проверьте, что установлен Python 3.10+ и добавлен в PATH.
pause

:end
pause
