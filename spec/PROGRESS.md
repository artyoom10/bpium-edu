# PROGRESS.md — текущее состояние

Дата: 2026-12-07. Репозиторий: https://github.com/artyoom10/bpium-edu, ветка main.

## Состояние этапов
- T00: исследование выполнено, рубрика 20/20/20/40 получена цитатой пользователя.
  Прямой доступ к шаблонам и примеру LMS BLOCKED авторизацией.
- T01: IMPLEMENTED, локальная проверка пройдена; ожидается первый GitHub Actions run.
- T02: локальный PostgreSQL, migrations, backend auth/roles и RLS реализованы и проверены.
  Сохранение учебных попыток/прогресса через приложение — T03/T07, пока не выполнено.
- T03–T12: NOT_STARTED. Следующий шаг — UI входа и сохраняемый учебный цикл.

## Что реально работает
- .venv Python 3.12.14, uv.lock, экспорт requirements.txt.
- FastAPI /health, /docs, /api/v1/status; /ready честно возвращает 503 без БД.
- Streamlit: обзор и состояние системы через отдельный HTTP client.
- Тайм-ауты, обработка недоступности, API key между сервисами, CORS и JSON logs.
- 28 тестов: unit, настоящий uvicorn/HTTP, Streamlit AppTest; Ruff проходит.
- Реальный сервер Streamlit: /_stcore/health=200 (ok), /=200.
- CI workflow для Windows/Linux написан, удалённое исполнение ещё проверяется.
- Audit commit bf7bf7c отправлен; GitHub REST API и ls-remote подтвердили SHA.

## Что не реализовано и не проверено
UI авторизации, учебный каталог с материалами, запись прогресса, RAG, ML baseline,
fine-tuning, конструктор, публичный deploy, итоговый отчёт/презентация.
API key не является авторизацией learner/admin. AppTest не заменяет проверку
адаптивной вёрстки в браузере. Model evaluation не выполнялась.

## Следующий шаг
CI T01 run 47899631724 пока QUEUED. БД локальная по D-019, секреты созданы в .env.
Следующий шаг T03: UI регистрации/входа и учебные материалы. Платные ресурсы не создавались.

## T02 — факты 2026-12-07
- PostgreSQL 17.12: 127.0.0.1:55432; bpium_edu и отдельная bpium_test.
- 36 passed, Ruff PASS; 5 integration tests с настоящей БД.
- Регистрация learner, Argon2, сессии 30 минут/logout, admin API, RLS.
- Основная БД 8374 kB, тестовая 8534 kB; весь pgdata около 56.2 MiB.
- Бинарники 136.6 MiB, скачанный архив 368.4 MiB; всё исключено из Git.
