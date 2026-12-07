# PROGRESS.md — текущее состояние

Дата: 2026-12-07. Репозиторий: https://github.com/artyoom10/bpium-edu, ветка main.

## Состояние этапов
- T00: исследование выполнено, рубрика 20/20/20/40 получена цитатой пользователя.
  Прямой доступ к шаблонам и примеру LMS BLOCKED авторизацией.
- T01: IMPLEMENTED, локальная проверка пройдена; ожидается первый GitHub Actions run.
- T02–T12: NOT_STARTED. Следующий этап — миграции, Supabase Auth и RLS.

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
Supabase, пользовательская авторизация и роли, курсы, прогресс, RAG, ML baseline,
fine-tuning, конструктор, публичный deploy, итоговый отчёт/презентация.
API key не является авторизацией learner/admin. AppTest не заменяет проверку
адаптивной вёрстки в браузере. Model evaluation не выполнялась.

## Следующий шаг
Дождаться и исправить CI T01; затем T02. Настроить Supabase Free должен пользователь,
секреты только в .env/provider secrets. Платные ресурсы не создавались.
