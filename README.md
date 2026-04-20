# FastAPI Auth App

Простое приложение на `FastAPI` с:

- регистрацией пользователей;
- сохранением пользователей в `SQLite`;
- отдельной таблицей `user_files` для загруженных файлов;
- устойчивой нумерацией загрузок через поле `upload_index` в базе;
- авторизацией через JWT-токен;
- защищенным маршрутом для получения текущего пользователя;
- HTML-страницами для регистрации, входа и управления файлами;
- загрузкой, просмотром, скачиванием и удалением своих Excel-файлов.

## Установка

Быстрый старт одной командой:

```powershell
.\scripts\bootstrap.ps1
```

Скрипт:

- создаст `.venv`, если его еще нет;
- обновит `pip`;
- установит зависимости из `requirements.txt`;
- создаст `.env` из `.env.example`, если файла еще нет.

Ручной вариант:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Настройка `.env`

Создайте файл `.env` в корне проекта и добавьте туда секретный ключ:

```env
SECRET_KEY=your-super-secret-key
```

## Запуск

```bash
uvicorn app.main:app --reload
```

Или через PowerShell-скрипт:

```powershell
.\scripts\run-app.ps1
```

После запуска приложение будет доступно по адресу:

- `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- HTML-интерфейс: `http://127.0.0.1:8000/`

## Тесты

Установка зависимостей для тестов:

```powershell
.\.venv\Scripts\pip.exe install -r requirements.txt
```

Запуск smoke-теста:

```powershell
.\scripts\run-tests.ps1
```

Или напрямую:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_app.py -q
```

## Эндпоинты

## HTML-страницы

- `/` - главная страница
- `/register-page` - форма регистрации
- `/login-page` - форма входа
- `/files-page` - кабинет пользователя для работы с файлами

### Регистрация

`POST /register`

Пример тела запроса:

```json
{
  "username": "testuser",
  "password": "secret123"
}
```

### Авторизация

`POST /login`

```json
{
  "username": "testuser",
  "password": "secret123"
}
```

В ответе вернется JWT-токен.

### Получение текущего пользователя

`GET /me`

Нужно передать заголовок:

```text
Authorization: Bearer <access_token>
```

### Загрузка Excel-файла

`POST /upload-excel`

Нужно передать:

- заголовок `Authorization: Bearer <access_token>`
- файл в поле формы `file`

Поддерживаемые форматы:

- `.xlsx`
- `.xls`
- `.xlsm`

Файлы сохраняются в папку `uploads`, внутри которой для каждого пользователя создается своя подпапка в формате `<id>_<username>`.
Информация о каждом загруженном файле сохраняется в таблицу `user_files` базы `users.db`.
Порядок загрузки хранится в поле `upload_index`, поэтому нумерация новых файлов не ломается после переименования.

Имена файлов назначаются автоматически по порядку загрузки:

- `1.xlsx`
- `2.xlsx`
- `3.xls`

### Список файлов пользователя

`GET /my-files`

Нужно передать заголовок:

```text
Authorization: Bearer <access_token>
```

В ответе вернется список Excel-файлов текущего пользователя.

### Список файлов пользователя из базы

`GET /my-files-db`

Нужно передать заголовок:

```text
Authorization: Bearer <access_token>
```

В ответе вернется список записей из таблицы `user_files`, включая:

- порядковый номер загрузки;
- сохраненное имя файла;
- исходное имя файла;
- дату и время загрузки.

### Скачивание файла

`GET /download-excel/{filename}`

Нужно передать:

- заголовок `Authorization: Bearer <access_token>`
- имя файла, например `1.xlsx`

Пользователь может скачать только файлы из своей папки.

### Переименование файла

`PUT /rename-excel/{filename}`

Нужно передать:

- заголовок `Authorization: Bearer <access_token>`
- текущее имя файла в URL, например `1.xlsx`
- новое имя файла в JSON-теле запроса

Пример тела запроса:

```json
{
  "new_filename": "report_2026.xlsx"
}
```

Переименование обновляет имя файла и на диске, и в таблице `user_files`.

### Удаление файла

`DELETE /delete-excel/{filename}`

Нужно передать:

- заголовок `Authorization: Bearer <access_token>`
- имя файла, например `2.xlsm`

Пользователь может удалить только свои файлы.

## Важно

Приложение читает `SECRET_KEY` из файла `.env`. Без него сервис не запустится.
