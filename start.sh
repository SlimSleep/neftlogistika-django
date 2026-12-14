#!/usr/bin/env bash
# Запуск проекта на Linux/macOS: создаёт venv, ставит зависимости,
# применяет миграции, заполняет демо-данные и запускает сервер.
set -e
cd "$(dirname "$0")"

if [ ! -x "venv/bin/python" ]; then
    echo "Создаю виртуальное окружение..."
    python3 -m venv venv
fi

echo "Устанавливаю зависимости..."
./venv/bin/python -m pip install --upgrade pip
./venv/bin/python -m pip install -r requirements.txt

echo "Применяю миграции..."
./venv/bin/python manage.py migrate

echo "Заполняю демо-данные..."
./venv/bin/python seed_data.py

echo
echo "Проект доступен по адресу: http://127.0.0.1:8080"
echo "Остановить сервер: Ctrl+C"
echo
./venv/bin/python manage.py runserver 127.0.0.1:8080
