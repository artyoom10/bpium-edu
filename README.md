# Bpium Edu

Учебная платформа по Bpium для индивидуального проекта КГЭУ.

**Бизнес-процессы в Bpium** — 6 кейсов и 18 заданий по закупкам, складу,
сверке поступлений, логистике, маржинальности и возвратам. В каждом кейсе выберите
два решения и самостоятельно рассчитайте показатель. Для записи попыток в профиль
откройте «Курсы» после входа. Для тренировки без регистрации выберите «Бизнес-кейсы».
Условия синтетические, числовые ответы проверяются по ключу, без обращения к LLM.

После входа откройте «Курсы» и включите «Подобрать задание по моим попыткам».
Приложение покажет одно задание и объяснит выбор. После ответа нажмите
«Обновить рекомендацию». Выключите переключатель для ручного выбора темы.

**Конструктор** работает без регистрации. Соберите схему согласования закупки
или исправьте ошибку на границе 100 000 ₽. Доступны шесть упражнений, проверка
восьми критериев и скачивание схемы. [Правила и источники](docs/research/purchase-scenario.md).
После входа в полную версию нажмите «Проверить» → «Отправить в мой профиль».
FastAPI пересчитает балл. Найти сохранённую схему можно в разделе «Мой прогресс».

**Разбор решения** показывает, как Qwen сравнивает письменное обоснование
с тремя критериями кейса. Доступны 18 сохранённых примеров и режим «Своё решение»
с ручным обменом через [Colab](https://colab.research.google.com/github/artyoom10/bpium-edu/blob/main/notebooks/Bpium_Edu_Reasoning.ipynb).
В [эксперименте](docs/research/reasoning.md) 52 из 54 пунктов потребовали
ручной сверки. Этот раздел предназначен для тренировки и не меняет прогресс.

**Гостевой практикум** работает без регистрации, ключей, API и БД. Для запуска
после `uv sync --locked` выполните `uv run streamlit run public_app.py --server.address 127.0.0.1 --server.port 8502`.
В полной версии тот же урок доступен через «Гостевая практика». Три вопроса
диагностики определяют порядок трёх практических заданий. Результаты остаются
в текущей сессии. [Как показать проект по ссылке](spec/DEPLOYMENT.md).

[Открыть эксперимент Qwen в Colab](https://colab.research.google.com/github/artyoom10/bpium-edu/blob/main/notebooks/Bpium_Edu_QLoRA.ipynb)
или [прочитать ноутбук](notebooks/Bpium_Edu_QLoRA.ipynb).
Пилот использует 6 вопросов и бесплатную среду GPU при её доступности.
[Результаты запуска на Tesla T4](docs/research/colab-pilot.md) доступны
в разделе «Эксперимент Qwen» без подключения к Colab. Онлайн-генерации пока нет.
[Сценарий показа на пять минут](docs/defense-demo.md).
Чтобы составить один новый вопрос без обучения, откройте «Проверка заданий»
→ «Генерация в Colab» и [ноутбук одного вопроса](https://colab.research.google.com/github/artyoom10/bpium-edu/blob/main/notebooks/Bpium_Edu_Generate.ipynb).
Обмен ручной, нужен доступ к бесплатному GPU. [Порядок действий](docs/question-review.md).
Для показа без GPU доступен [фактический результат](content/colab-fields-v2.json)
с ошибкой модели, которую можно разобрать при проверке задания.
Требования: [spec/PROJECT_SPEC.md](spec/PROJECT_SPEC.md), правила: [spec/AGENTS.md](spec/AGENTS.md).

Работает учебный цикл Streamlit → FastAPI → локальный PostgreSQL: регистрация,
вход, два курса, девять тем, 24 задания, проверка ответов, история и прогресс.
Администратор создаёт, редактирует и снимает с публикации курсы и темы.
Администратор также может [проверить вопрос из Colab](docs/question-review.md),
исправить его и опубликовать либо отклонить.
[Состояние](spec/PROGRESS.md) · [Аудит](docs/research/initial-audit.md).

## Установка (PowerShell)

Нужны Git и [uv](https://docs.astral.sh/uv/getting-started/installation/).
Все команды выполняются из D:\bpium-edu. Python 3.12 устанавливается uv при необходимости.

```powershell
uv sync --locked
```

На этом ПК `.env` и БД уже созданы — не перезаписывать. Запустить приложение:

```powershell
uv run python -m scripts.start_app
```

Команда запускает локальную БД, FastAPI и Streamlit в фоне, печатает PID процессов.
Если порт занят, существующий процесс не заменяется. Журналы — `.local/*.log`.
Для остановки UI/API используйте `Stop-Process -Id <PID>`, подставив только PID,
напечатанный командой запуска; затем `uv run python scripts/local_db.py stop`.
Для чистой установки: [инструкция локального PostgreSQL](docs/local-database.md).
`uv.lock` фиксирует версии; `requirements.txt` экспортирован для платформ с pip.
После изменения зависимостей: `uv lock`, затем
`uv export --no-dev --no-editable --no-hashes --output-file requirements.txt`.

Для разработки вместо фонового запуска — БД через `scripts/local_db.py start`,
затем API в одном терминале:

```powershell
uv run uvicorn bpium_edu.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

В другом:

```powershell
uv run streamlit run streamlit_app.py
```

UI: http://localhost:8501 · API docs: http://127.0.0.1:8000/docs.
В разделе «Вход» создайте учебный аккаунт, войдите и откройте «Курсы».
Предустановленного пароля администратора нет. После регистрации назначить роль
существующему логину можно локальной командой владельца БД:

```powershell
uv run python -m scripts.manage_users <логин> admin
```

После применения всех миграций, включая 007, загрузите оба курса.
`uv run python -m scripts.seed_content`. Повторный запуск сохраняет существующие записи.
Контент и источники: [provenance](docs/research/content-provenance.md).
После обновления проекта запустите БД и примените новые миграции
через `uv run python scripts/local_db.py migrate` перед стартом API.
В разделе «Поиск» можно найти фрагменты по словам и перейти к источнику.
[Методика проверки](docs/research/retrieval.md).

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
