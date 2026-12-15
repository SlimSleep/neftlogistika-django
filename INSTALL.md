# Инструкция по запуску «НефтеЛогистика»

Проект: Django 5.2 + SQLite + Bootstrap 5. Проверен на Python 3.14, также работает на Python 3.10+.

## Что понадобится

- Python 3.10 или новее.
- Git (необязательно, проект можно скачать ZIP-архивом).
- Интернет при первом запуске — для установки зависимостей. Bootstrap подключён через CDN, Chart.js лежит локально.

## Быстрый старт

### Windows

1. Установите Python с [python.org](https://www.python.org/downloads/windows/). При установке обязательно отметьте **Add python.exe to PATH**.
2. Скачайте проект:
   - через Git:
     ```bat
     git clone https://github.com/SlimSleep/neftlogistika-django.git
     cd neftlogistika-django
     ```
   - или скачайте ZIP на GitHub и распакуйте.
3. Дважды щёлкните `start.bat`.
   Скрипт сам создаст окружение `venv`, установит зависимости, применит миграции, создаст демо-данные и запустит сервер.

Откройте в браузере: **http://127.0.0.1:8080**

Если запускаете вручную:

```bat
py -3 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python manage.py migrate
python seed_data.py
python manage.py runserver 127.0.0.1:8080
```

Если PowerShell не разрешает активацию окружения:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

После этого снова выполните `venv\Scripts\activate`.

### Linux

Установите Python и Git.

Arch Linux:

```bash
sudo pacman -S python git
```

Ubuntu / Debian:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip git
```

Fedora:

```bash
sudo dnf install python3 git
```

Скачайте проект и запустите:

```bash
git clone https://github.com/SlimSleep/neftlogistika-django.git
cd neftlogistika-django
chmod +x start.sh
./start.sh
```

Откройте в браузере: **http://127.0.0.1:8080**

Или вручную:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python manage.py migrate
python seed_data.py
python manage.py runserver 127.0.0.1:8080
```

### macOS

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python seed_data.py
python manage.py runserver 127.0.0.1:8080
```

## Последующие запуски

Windows:

```bat
venv\Scripts\activate
python manage.py runserver 127.0.0.1:8080
```

Linux / macOS:

```bash
source venv/bin/activate
python manage.py runserver 127.0.0.1:8080
```

Или снова запустите `start.bat` / `./start.sh` — повторный запуск безопасен.

## Тестовые аккаунты

Создаются командой `python seed_data.py`.

| Логин | Пароль | Роль |
|-------|--------|------|
| `admin` | `admin123` | Директор |
| `logist` | `logist123` | Логист |
| `operator` | `oper123` | Оператор АЗС |
| `buhgalter` | `buh123` | Бухгалтер |

Админка Django: **http://127.0.0.1:8080/admin/** (аккаунт `admin`).

## Демо-данные

`seed_data.py` создаёт 698 записей: 6 АЗС, 12 резервуаров, 6 марок топлива, 8 поставщиков, 120 поставок, 202 продажи, 10 топливных карт, 10 водителей, 8 бензовозов, 60 рейсов и 252 показания датчиков. Генерация детерминированная, повторный запуск не создаёт дубликатов. Для пересоздания набора используйте `python seed_data.py --reset`.

## Полезные команды

```bash
# Проверка проекта
python manage.py check

# Тесты (32 штуки)
python manage.py test core

# Обновить проект после изменений
git pull
python manage.py migrate
python seed_data.py

# Полностью сбросить демо-данные и заполнить заново
python seed_data.py --reset
# или удалить базу целиком:
# Linux / macOS: rm db.sqlite3 && python manage.py migrate && python seed_data.py
# Windows (cmd): del db.sqlite3 && python manage.py migrate && python seed_data.py
```

## Обновление на Windows

Остановите сервер клавишами `Ctrl+C`, откройте `cmd.exe` в папке проекта и выполните:

```bat
git pull
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe manage.py migrate
venv\Scripts\python.exe seed_data.py
start.bat
```

Если проект был скачан ZIP-архивом без папки `.git`, обновление через `git pull`
выполнить нельзя: скачайте новую версию ZIP с GitHub в отдельную папку или установите
Git и заново клонируйте репозиторий командой `git clone https://github.com/SlimSleep/neftlogistika-django.git`.

## Возможные проблемы

**`python` не найден**
- Windows: используйте `py -3` вместо `python`.
- Linux/macOS: используйте `python3`.

**`No module named django`**
- Активируйте окружение: `venv\Scripts\activate` (Windows) или `source venv/bin/activate` (Linux/macOS).
- Установите зависимости: `python -m pip install -r requirements.txt`.

**Порт 8080 занят**
```bash
python manage.py runserver 127.0.0.1:8081
```

**Не отображаются прогресс-бары или графики**
- Обновите страницу с очисткой кэша: `Ctrl+F5`.
- Проверьте интернет: Bootstrap CSS/JS и иконки загружаются с CDN. Chart.js подключён локально.

**Windows: `start.bat` закрывается с ошибкой**
- Проверьте, что Python 3.10+ установлен и команда `py -3 --version` работает.
- Запустите `start.bat` из проводника или командной строки, чтобы увидеть текст ошибки.

**Нужен доступ с другого компьютера**
```bash
python manage.py runserver 0.0.0.0:8080
```
и разрешите порт 8080 в файрволе. Учтите, что `DEBUG=True` и демо-пароли не предназначены для публичного продакшена.
