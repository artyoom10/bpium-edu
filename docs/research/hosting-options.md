# Размещение и инфраструктура

## Уточнение от 12 декабря 2026 года

[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud)
предлагает бесплатное развёртывание из GitHub. Для [формы запуска](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
выбран Python 3.12. [Приоритет зависимостей](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
отдаётся uv.lock перед requirements.txt в корне. После [12 часов без посещений](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
приложение засыпает, посетитель может его разбудить. Для гостевой версии выбран
public_app.py, [секреты](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
ей не нужны. Работа хостинга из сети КГЭУ пока не проверена.

[Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
даёт временный URL без регистрации и домена для разработки. Адрес меняется с каждым
запуском, до 200 одновременных запросов. По умолчанию доступ имеет любой знающий
URL. Это кандидат только для ограниченной по времени проверки защищённого FastAPI.
Для постоянного адреса потребуется другая конфигурация. Туннель не запускался.

После D-019 PostgreSQL работает на ПК, варианты с Supabase ниже относятся к первичному аудиту.
Обучение и демонстрация Qwen выполняются в интерактивном Colab. Весов на ПК нет.
[HF Inference Providers](https://huggingface.co/docs/inference-providers/pricing)
не включает ежемесячные кредиты для Free. Отдельное исключение для
[Gradio ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu) допускает до двух
пространств для личного аккаунта с подтверждённой почтой старше 30 дней и хорошей
репутацией. Есть квоты и очередь. Через [Gradio API](https://huggingface.co/docs/hub/spaces-api-endpoints)
это кандидат для отдельного ML-сервиса. Доступ конкретного аккаунта не проверялся,
Space не создавался. Обычный Docker Space для FastAPI под исключение не попадает.

Проверено 2026-12-07 по официальным страницам. Условия провайдеров могут измениться.
Ресурсы и платные аккаунты не создавались; доступность из сети КГЭУ не проверена.

| Вариант | Ресурсы и ограничения | Хранение / сеть / секреты | Решение |
|---|---|---|---|
| Streamlit Community Cloud | Бесплатный UI. Документация приводит ориентиры февраля 2024: CPU 0.078–2, RAM 690 MB–2.7 GB; это не гарантия | GitHub repo, branch, entrypoint, фиксированные зависимости; secrets в настройках; возможен sleep, постоянное хранение вынесено в Supabase | Основной UI, без LLM внутри rerun |
| Render Free Web Service | 750 часов на workspace в месяц; сон через 15 минут; пробуждение около минуты | Эфемерный диск, TLS, env vars. Трафик и build minutes имеют лимиты аккаунта. При отсутствии payment method превышение ведёт к приостановке | Основной кандидат FastAPI; только Free, без карты и платных дополнений |
| Hugging Face Docker Space CPU Basic | 2 vCPU / 16 GB / 50 GB ephemeral, почасовая цена CPU Basic нулевая, НО создание compute Space требует paid plan | Secrets; публичный Space публикует код; внешний HTTPS endpoint | Не подходит для нового аккаунта с нулевым бюджетом |
| Google Cloud Run | Serverless containers, scale-to-zero; free tier вычитается из потребления, остальное тарифицируется | HTTPS, эфемерный диск, billing account; дополнительно возможны расходы build/registry/egress | Не создавать: риск списаний |
| Локальный FastAPI + Cloudflare Quick Tunnel | Ресурсы локального ПК; работает только при включённом ПК и процессе; development-only | Временный HTTPS URL. По умолчанию URL общедоступен: нужен backend token; email Access неудобен для server-to-server UI | Резерв демонстрации после защиты API |

Для Streamlit → FastAPI используется серверный HTTP-клиент, поэтому CORS не заменяет
авторизацию. Нужны ограниченные тайм-ауты, сообщение о cold start и ручное повторение;
автоматически повторять POST с записью данных нельзя. RAM/CPU Render и точные квоты
трафика/build следует повторно прочитать в выбранном workspace перед созданием:
не переносить устаревшие числа из сторонних статей. Никаких keep-alive обходов сна.

## Supabase Free

500 MB БД, shared CPU / 500 MB RAM, 1 GB файлов, 5 GB egress и отдельно 5 GB cached
egress, 50 000 MAU, максимум два активных проекта; пауза после недели неактивности.
Этого достаточно для пилотной учебной базы, но embeddings, попытки и журналы нужно
ограничивать. Не рассчитывать на managed backups платного тарифа; перед защитой
проверить пробуждение и сделать собственную разрешённую резервную копию.

PostgreSQL поддерживает Auth, RLS и pgvector. Пользовательские запросы — с JWT
пользователя, а не service-role: последний обходит RLS. Роль хранится в защищённой
таблице, не в редактируемом user_metadata. Начальная схема маленькая, миграции
добавляются последовательно. pgvector включать на T04; 500 MB включают индексы.
HTTP Data API позволяет избежать проблем прямого IPv6 подключения с хостинга.

## ML-инференс и Colab

HF Inference Providers сейчас НЕ предоставляет бесплатные кредиты Free users;
нужна покупка credits или paid plan. Поэтому он не выбран бесплатным backend.
Colab подходит для интерактивного обучения/оценки, GPU и длительность не гарантированы.
В бесплатном runtime запрещён основной доступ в обход notebook через web UI.
Режим `colab` остаётся в контракте, но публичный сервер из бесплатного Colab не запускаем.

Первый кандидат для измерений — отдельный локальный llama.cpp service с официальным
Qwen2.5-1.5B GGUF. На ПК обнаружено около 7.7 GiB RAM: ограничить контекст, concurrency=1,
не загружать модель в UI/API. Качество и скорость пока НЕ измерены. Публичный ML без
включённого ПК и без бюджета остаётся открытой проблемой; учебный контур должен
продолжать работать при отключённой модели. Mock допустим только в тестах.

## Источники

- [Streamlit limits](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- [Streamlit deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app)
- [Streamlit settings/secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-settings)
- [Render free: sleep, quotas, billing](https://render.com/docs/free)
- [Render pricing](https://render.com/pricing)
- [HF Spaces: paid-plan prerequisite](https://huggingface.co/docs/hub/spaces-overview)
- [Cloud Run pricing](https://cloud.google.com/run/pricing)
- [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- [Supabase pricing](https://supabase.com/pricing)
- [RLS](https://supabase.com/docs/guides/database/postgres/row-level-security)
- [pgvector](https://supabase.com/docs/guides/database/extensions/pgvector)
- [HF inference pricing](https://huggingface.co/docs/inference-providers/pricing)
- [Colab FAQ and restrictions](https://research.google.com/colaboratory/faq.html)
