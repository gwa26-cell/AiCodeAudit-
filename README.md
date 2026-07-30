# AiCodeAudit — аудит кода + Docker

Домашнее задание: аудит переданного Python-кода с помощью ИИ (Cursor), применение правок, проверка запуска, README, зависимости, Dockerfile, локальный запуск контейнера.

Исходный «ломаный» код: [`legacy/buggy_users.py`](legacy/buggy_users.py)  
Исправленная логика: [`app/users.py`](app/users.py)  
HTTP API (FastAPI + OpenAPI): [`app/main.py`](app/main.py)

---

## Что нашёл

В переданном фрагменте было несколько классов проблем: безопасность, корректность API функций, утечки ресурсов и плохие практики Python.

1. **SQL-инъекция** — имя пользователя и теги вставлялись в запрос через f-string (`INSERT ... '{name}'`), а не через параметры.
2. **Небезопасное «хеширование» пароля** — пароль просто переворачивался (`password[::-1]`), это обратимо и не является хешем.
3. **Пароли писались в текстовый файл** `passwords.txt` без нормального закрытия файла при ошибках.
4. **Мутабельный аргумент по умолчанию** — `def add_user(name, tags=[])`: один и тот же список живёт между вызовами.
5. **Побочный эффект** — `tags.append("new")` менял список у вызывающего кода.
6. **Утечка SQLite-соединения** — `connect()` без `with`/`finally`, при исключении соединение могло остаться открытым.
7. **Нет инициализации схемы** — таблица `users` нигде не создавалась, первый запуск падал.
8. **Ошибка типов** — docstring обещал `int`, а код делал `lastrowid + ""` (в Python 3 это `TypeError`).
9. **Глобальный `CACHE = {}`** — скрытое общее состояние, риск гонок при многопоточности, в коде фактически не использовался осмысленно.
10. **Мёртвый код** — импорты `threading` и `time` не нужны.
11. **Слабая документация** — контракт функции (что возвращает, что делает с `tags`) не совпадал с реализацией.

---

## Что исправил

1. Все записи в БД — через **параметризованные запросы** `?`.
2. Пароли — **PBKDF2-HMAC-SHA256** с солью и проверкой через `hmac.compare_digest`.
3. Хеш пароля хранится в колонке `password_hash` в SQLite, файл `passwords.txt` не используется.
4. Сигнатура `add_user(name, tags=None)` + **копия** списка тегов (входной список не мутируется).
5. Соединение с БД обёрнуто в **`contextmanager connect()`** (commit/rollback/close).
6. Добавлен **`init_db()`** с `CREATE TABLE IF NOT EXISTS`.
7. `add_user` возвращает настоящий **`int`** (`lastrowid`).
8. Глобальный `CACHE` и лишние импорты убраны.
9. Поверх исправленного модуля поднят **FastAPI**-сервис с `/health`, CRUD-подобными эндпоинтами и автогенерацией OpenAPI (`/docs`, `/openapi.json`).
10. Добавлены `requirements.txt`, `Dockerfile`, том `/data` для БД в контейнере.

---

## Структура

```
AiCodeAudit/
├── app/
│   ├── main.py          # FastAPI
│   └── users.py         # исправленная логика
├── legacy/
│   └── buggy_users.py   # исходный код с багами (для сравнения)
├── requirements.txt
├── Dockerfile
├── .dockerignore
└── README.md
```

## Локальный запуск (без Docker)

```bash
python -m venv .venv
# Windows:
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

Проверка:

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/users -H "Content-Type: application/json" -d "{\"name\":\"Alice\",\"tags\":[\"admin\"],\"password\":\"secret12\"}"
curl http://127.0.0.1:8000/users
```

- OpenAPI UI: http://127.0.0.1:8000/docs  
- Схема: http://127.0.0.1:8000/openapi.json

## Docker

```bash
docker build -t aicodeaudit:latest .
docker run --rm -p 8000:8000 -v aicodeaudit_data:/data --name aicodeaudit aicodeaudit:latest
```

Проверка контейнера:

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/users -H "Content-Type: application/json" -d "{\"name\":\"Bob\",\"password\":\"secret12\"}"
```

Остановка: `docker stop aicodeaudit`

### Проверено локально

- unit-проверки модуля `users` (создание пользователя, PBKDF2, немутабельность `tags`)
- uvicorn: `/health`, создание пользователя, `/openapi.json`
- Docker-образ собран и контейнер отвечает на HTTP (порт `8001` при занятом `8000`)

## По желанию: Docker Hub

```bash
docker tag aicodeaudit:latest <dockerhub_user>/aicodeaudit:latest
docker push <dockerhub_user>/aicodeaudit:latest
```

На сервере:

```bash
docker pull <dockerhub_user>/aicodeaudit:latest
docker run -d -p 8000:8000 -v aicodeaudit_data:/data --name aicodeaudit <dockerhub_user>/aicodeaudit:latest
```
