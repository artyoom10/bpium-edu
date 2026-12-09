# CHANGELOG.md

## 2026-12-07 — Initial documentation baseline
- Зафиксировано название Bpium Edu.
- Подготовлено ТЗ.
- Зафиксированы Streamlit, FastAPI и Supabase.
- Определён ML Gateway local / Colab / external API.
- Зафиксирован план LoRA/QLoRA для генерации заданий.
- Описан мини-конструктор сценариев.
- Описан адаптивный профиль компетенций.
- Добавлены правила автономной работы Codex.
- Зафиксирован индивидуальный формат.
- Добавлены критерии приёмки, roadmap, deployment и test report.

## 2026-12-07 — T00 audit
- Проверены пустой remote и исходные документы, инициализирована main/origin.
- Записаны сравнение хостингов/моделей, риски, технический план.
- Добавлена предоставленная пользователем рубрика 20/20/20/40.
- Выявлены ограничения бесплатных HF/Colab; стек сохранён.

## 2026-12-07 — T01 engineering foundation
- Созданы Python package, uv environment/lock, FastAPI и Streamlit.
- Добавлены typed config/contracts, HTTP timeout, API key, CORS, JSON request logs.
- Настроены Ruff, 28 локально прошедших тестов, CI Windows/Linux и index safety scan.
- README содержит воспроизводимые PowerShell команды; готовность БД/ML не имитируется.

## 2026-12-07 — T02 local PostgreSQL
- По решению пользователя Supabase заменён локальным PostgreSQL (D-019).
- Установлен изолированный кластер, подготовлены миграции и безопасный runtime role.
- Реализованы auth sessions/Argon2, роли, RLS и admin создания курса.
- 36 тестов прошли, включая реальные PostgreSQL проверки; данные и секреты вне Git.

## 2026-12-09 — T03 learning cycle
- Подтверждён успешный T02 GitHub CI для Windows, Linux и PostgreSQL.
- Добавлены вход/регистрация Streamlit, каталог, материалы и 6 проверенных вопросов.
- Серверная оценка, идемпотентные попытки, история и обновление профиля компетенций.
- Admin CRUD курсов/тем с мягким снятием с публикации; CLI назначения роли и запуска.
- Проверены 43 теста, включая сквозные learner/admin UI → HTTP API → PostgreSQL.
- Документы согласованы с локальной БД и реальным состоянием; ML не имитируется.
