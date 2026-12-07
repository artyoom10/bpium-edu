# TEST_REPORT.md — журнал проверок

## Начальное состояние
Дата: 2026-12-07. Код приложения ещё не реализован; тесты приложения не запускались.

| Проверка | Статус | Доказательство |
|---|---|---|
| Unit tests | NOT_STARTED | Код отсутствует |
| Integration tests | NOT_STARTED | Код отсутствует |
| Streamlit UI | NOT_STARTED | UI отсутствует |
| FastAPI | NOT_STARTED | API отсутствует |
| Supabase/RLS | NOT_STARTED | Схема не создана |
| ML baseline | NOT_STARTED | Модель не выбрана |
| LoRA/QLoRA | NOT_STARTED | Notebook не выполнен |
| Scenario validator | NOT_STARTED | Реализации нет |
| GitHub Actions | NOT_STARTED | Workflow отсутствует |
| Cloud deployment | NOT_STARTED | Не выполнялось |

## Формат записи
Для каждого запуска: дата, commit SHA, окружение, точная команда, число passed/failed/skipped, ошибки, ссылка на CI/артефакт и вывод.

Для AI evaluation дополнительно: модель/revision, provider, prompt version, dataset version, параметры, метрики, экспертная разметка и примеры ошибок.

Не записывать PASS, если тест не выполнялся. Mock-инференс не доказывает работу реальной модели.

## T00 — 2026-12-07
- Git remote: ls-remote exit=0, refs отсутствуют; GitHub API size=0, public.
- LMS: пять HTTP GET перенаправлены на login/index.php; рубрика получена от пользователя.
- Тесты приложения не запускались: кода ещё нет.
