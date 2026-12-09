# Локальный PostgreSQL

Основной режим с 2026-12-07 по решению пользователя (D-019). Supabase не требуется.
PostgreSQL 17.12 установлен без системной службы в `.local/pgsql`; кластер —
`.local/pgdata`, слушает только `127.0.0.1:55432`. shared_buffers=64 MB,
max_connections=30. Бинарники, данные, журнал и `.env` исключены из Git.

## На этом компьютере

База уже инициализирована. Не выполнять init повторно. Из корня проекта:

```powershell
uv run python scripts/local_db.py status
uv run python scripts/local_db.py start
uv run python scripts/local_db.py migrate
```

Остановка, когда приложение не используется:

```powershell
uv run python scripts/local_db.py stop
```

Не удалять `.local/pgdata` и не заменять `.env`: это постоянные данные и пароли.
Перезагрузка Windows останавливает БД; start запускает её снова без потери данных.

## На чистом Windows checkout

```powershell
uv sync --locked
uv run python scripts/install_postgres.py
uv run python scripts/local_db.py init
```

Перед init НЕ копировать `.env.example`: init сам создаёт `.env` с уникальными
случайными секретами и отказывается перезаписывать существующие данные/настройки.
Скрипт скачивает официальный EDB ZIP, сверяет закреплённый SHA256, извлекает только
bin/lib/share. Системные PATH, службы и firewall не меняются.

Если init прерван уже после создания кластера и `.env`, сначала start, затем
`uv run python scripts/local_db.py provision`. Команда не меняет существующие пароли,
создаёт отсутствующие роли/БД и применяет только новые миграции.

Источники: [PostgreSQL Windows](https://www.postgresql.org/download/windows/),
[EDB binaries](https://www.enterprisedb.com/download-postgresql-binaries),
[контрольная сумма 17.12](https://get.enterprisedb.com/postgresql/postgresql-17.12-3-windows-x64-binaries.zip.sha256).

## Данные и права

- `bpium_edu` — приложение; `bpium_test` — только автоматически созданные тестовые записи.
- `bpium_owner` — миграции/обслуживание. Не используется HTTP-запросами.
- `bpium_app` — runtime без superuser/BYPASSRLS, прямого доступа к private.accounts/sessions.
- Пароли пользователей — Argon2; opaque bearer session действует 30 минут. В БД
  только SHA256 токена; logout отзывает сессию. Self-registration создаёт learner.
- RLS фильтрует курсы/темы и личный прогресс. Права admin проверяются backend и SQL.
  Прямое изменение роли или балла learner запрещено.
- Вход и регистрация доступны в Streamlit. Начальный курс загружается командой
  `uv run python -m scripts.seed_content` после миграций; на этом ПК уже загружен.
- API курсов/тем, отправки ответов, истории и прогресса описан в `/docs`.
  Оценка вычисляется SQL-функцией; клиент не передаёт балл. Одновременный повтор
  запроса с тем же request_id не создаёт вторую попытку.
- Назначение роли существующему учебному логину: `uv run python -m scripts.manage_users <логин> admin`.
  Команда использует локальный owner; через регистрацию получить admin нельзя.
- `/ready` проверяет реальное соединение и наличие схемы. Это готовность зависимости,
  а не заявление о завершении учебных функций. ML по-прежнему не подключён.

Auth endpoints ограничены 20 попытками в минуту на IP, request body ≤16 KiB.
Один worker для локального режима; перед публичным масштабированием нужен общий limiter.
Регистрация не подтверждает email и не содержит восстановления пароля — логины учебные,
восстановление потребуется отдельным сценарием. Секреты не отправлять в чат/GitHub.

## Проверки и резервное копирование

`uv run pytest` автоматически использует **только** локальную `bpium_test` из .env;
fixture отказывается работать с другим именем/не-loopback адресом. Без БД интеграционные
тесты отмечаются SKIPPED, а не PASS. CI содержит отдельный PostgreSQL job.
SQL migration runner хранит checksum и отказывается молча менять уже применённую миграцию.

Перед важными изменениями сделать pg_dump в локальную папку `.local/backups`;
автоматический backup/restore ещё не реализован и не проверен. Не копировать работающий
pgdata как единственную резервную копию. Диск ПК — единственный текущий источник данных.
Для внешней демонстрации держать ПК включённым и публиковать HTTPS UI/API через
защищённый туннель. PostgreSQL-порт не публиковать. Публичный deploy пока не выполнен.
