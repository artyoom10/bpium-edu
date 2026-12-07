# ARCHITECTURE.md — архитектура Bpium Edu

## 1. Принцип
Независимые слои: Streamlit UI, FastAPI, доменная логика обучения, Scenario Engine,
RAG, ML Gateway, локальный PostgreSQL и отдельная ML-модель. D-019 заменяет Supabase.

## 2. Логическая схема

```mermaid
flowchart TB
 U[Пользователь / браузер] --> S[Streamlit UI]
 S -->|HTTPS REST| API[FastAPI]
 API --> AUTH[Auth / authorization]
 API --> DB[(Локальный PostgreSQL)]
 API --> RAG[RAG service]
 RAG --> V[(pgvector / vector index)]
 RAG --> DOC[Документы Bpium]
 API --> LE[Learning Engine]
 API --> SC[Scenario Engine]
 API --> AS[Assessment Engine]
 API --> AD[Adaptive Engine]
 API --> MLG[ML Gateway]
 MLG --> LOCAL[Локальный ML service]
 MLG --> COLAB[Активная Colab session]
 MLG --> EXT[External inference API]
 COLAB -. fine-tuning .-> NB[Google Colab Notebook]
 NB --> LORA[LoRA adapter]
```

## 3. Размещение
**Streamlit:** предпочтительный публичный UI — Streamlit Community Cloud. Проверить актуальные условия, ресурсы, sleep, secrets, лимиты и доступность.

**FastAPI:** отдельный backend. Codex сравнивает минимум два провайдера, если доступны. Оценить RAM/CPU, cold start, sleep, диск, трафик, доступ из Streamlit Cloud, секреты и риск оплаты. Локальный backend через защищённый туннель — резервный демонстрационный режим. Не выбирать платный тариф без согласия.

**БД:** PostgreSQL локально на ПК, только loopback. Backend использует роль bpium_app
без BYPASSRLS, миграции — owner. Argon2 и серверные opaque sessions вместо Supabase Auth.
Для внешнего доступа нужен защищённый HTTPS API-туннель, порт PostgreSQL не публикуется.
Render остаётся результатом исследования T00, но без переноса БД туда не разворачиваем
backend: у облачного контейнера нет доступа к localhost пользовательского ПК.

**ML:** ML Gateway с режимами local/colab/external. Не запускать тяжёлую LLM в Streamlit или обычном FastAPI worker без подтверждённых ресурсов. Colab не постоянный сервер.

## 4. Слои backend
Рекомендуемые модули:
- `api/` — FastAPI routers;
- `schemas/` — Pydantic contracts;
- `domain/` — сущности и правила;
- `services/learning/`;
- `services/tasks/`;
- `services/assessment/`;
- `services/scenario/`;
- `services/adaptive/`;
- `services/rag/`;
- `services/ml_gateway/`;
- `repositories/`;
- `core/` — config, auth, logging, errors.

## 5. Потоки
### Генерация
UI → API → проверка параметров → RAG → ML Gateway → валидация JSON → статус DRAFT/REVIEWED → сохранение → UI.

### Проверка
Получить задание/rubric → детерминированная проверка структуры → LLM semantic evaluation при необходимости → программный расчёт баллов → сохранение попытки → обновление компетенций.

### Адаптация
Профиль компетенций + история → выявление слабых навыков → выбор темы/сложности → объяснение рекомендации → сохранение траектории.

## 6. Предварительные сущности БД
`profiles`, `courses`, `modules`, `topics`, `competencies`, `documents`, `document_chunks`, `tasks`, `task_rubrics`, `task_sources`, `task_attempts`, `skill_progress`, `learning_paths`, `scenario_templates`, `scenario_components`, `scenario_exercises`, `scenario_submissions`, `model_providers`, `model_runs`, `dataset_examples`, `admin_audit_log`.

Схему нормализовать и создавать миграциями. Не создавать все таблицы без тестов.

## 7. Безопасность
- RLS для пользовательских записей.
- Проверка ролей на backend, а не только скрытием UI.
- Service-role key только на сервере.
- Не отправлять секреты/конфиденциальные данные в LLM.
- Ограничить тип и размер файлов.
- Логировать provider/model/latency/status без чувствительного prompt по умолчанию.
- Rate limits на генерацию и загрузку.

## 8. Запреты
- Не делать ML-инференс внутри Streamlit rerun.
- Не хранить прогресс только в `st.session_state`.
- Не считать Colab постоянным API.
- Не помещать веса модели в Git.
- Не использовать BPMN как точный формат сценария Bpium без подтверждения.
