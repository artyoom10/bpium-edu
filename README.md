# Bpium Edu

Учебная платформа по Bpium для индивидуального проекта КГЭУ.
Требования: [spec/PROJECT_SPEC.md](spec/PROJECT_SPEC.md), правила: [spec/AGENTS.md](spec/AGENTS.md).

Работают Streamlit/FastAPI и локальный PostgreSQL; backend регистрации, входа,
сессий и ролей проверен на настоящей БД. UI входа и учебный цикл — следующий этап.
ML пока не подключён. [Состояние](spec/PROGRESS.md) · [Аудит](docs/research/initial-audit.md).

## Установка (PowerShell)

Нужны Git и [uv](https://docs.astral.sh/uv/getting-started/installation/).
Все команды выполняются из D:\bpium-edu. Python 3.12 устанавливается uv при необходимости.

```powershell
uv sync --locked
```

На этом ПК `.env` и БД уже созданы — не перезаписывать. Запустить БД:
`uv run python scripts/local_db.py start`.
Для чистой установки: [инструкция локального PostgreSQL](docs/local-database.md).
`uv.lock` фиксирует версии; `requirements.txt` экспортирован для платформ с pip.
После изменения зависимостей: `uv lock`, затем
`uv export --no-dev --no-editable --no-hashes --output-file requirements.txt`.

В одном терминале:

```powershell
uv run uvicorn bpium_edu.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

В другом:

```powershell
uv run streamlit run streamlit_app.py
```

UI: http://localhost:8501 · API docs: http://127.0.0.1:8000/docs.
Открыть в UI «Состояние системы»: выполняется настоящий HTTP-запрос.
`GET /health` — только liveness, `GET /ready` проверяет реальную БД (200/503).
Это не признак готовности всего продукта. Без БД работает обзор UI; веса ML не нужны.

## Проверки

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest --cov=bpium_edu --cov-report=term-missing
uv run python scripts/check_secrets.py
```

TestClient проверяет API in-process; integration tests запускают отдельный uvicorn
на свободном порту; AppTest проверяет Streamlit и обращается к настоящему API.
HTTP MockTransport используется только для негативных unit cases, не для демонстрации.
Проверка секретов читает Git index: перед push сначала `git add` только нужных файлов,
затем scan, `git diff --cached --check`, review diff/status. Сканер не заменяет review.

## Структура и безопасность

- `src/bpium_edu/api` — HTTP endpoints.
- `src/bpium_edu/core` — конфигурация, безопасность, JSON logs.
- `src/bpium_edu/schemas` — API contracts; `ui` — HTTP client.
- `tests` — unit, integration, Streamlit AppTest.
- `spec` — исходные требования и журнал состояния; `docs/research` — исследования.

Не устанавливать ML-библиотеки в основное окружение, не коммитить веса/БД/секреты.
Для production нужен BPIUM_API_TOKEN длиной ≥32, явные HTTPS CORS origins;
ключ задаётся в secrets UI и env backend. Это ключ связи сервисов, не роль пользователя.
Пользовательская авторизация — отдельные opaque bearer sessions. Не открывать development API
через публичный туннель. Raw URL, заголовки и тела запросов не пишутся в JSON logs.

Публичный deploy пока не выполнен. Выбор бесплатных сервисов и ограничения:
[hosting-options](docs/research/hosting-options.md). Облачные аккаунты/ресурсы
и платный ML автоматически не создаются.
