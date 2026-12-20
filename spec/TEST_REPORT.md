# TEST_REPORT.md — журнал проверок

## Начальное состояние (исторический снимок, не актуальный статус)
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

## T01 — 2026-12-07, рабочее дерево после bf7bf7c

Окружение: Windows, Python 3.12.14, uv 0.12.13; точные зависимости в uv.lock.
- `uv sync --locked`: успешно (среда создана через uv sync, lock проверяется в CI).
- `uv run ruff check .`: PASS; `uv run ruff format --check .`: 41 файла, PASS.
- `uv run pytest --cov=bpium_edu --cov-report=term-missing`: 28 passed, 0 failed,
  0 skipped, 17.70 s. Покрытие src 100% (126 statements); это маленький фундамент,
  показатель не относится к отсутствующим функциям или качеству модели.
- FastAPI TestClient: health/readiness, docs, API key, CORS.
- Integration: отдельный uvicorn и настоящий HTTP client; UI AppTest обращается к нему.
- UI: обзор, успешная проверка API, повтор, недоступный backend без падения.
- Реальный subprocess Streamlit: GET /_stcore/health → 200 ok, GET / → 200.
  Процесс после проверки завершён. Браузерный визуальный осмотр не выполнялся.
- Обнаруженные и исправленные проблемы: импорт scripts в pytest; новый AppTest
  разрешает относительный путь от файла теста, заменён абсолютным.
- Осталось предупреждение Starlette о переходе TestClient с httpx на httpx2;
  тесты проходят, runtime HTTP client остаётся httpx. Не скрыто фильтрами.
- Supabase/RLS, ML и облачный deploy НЕ тестировались. GitHub CI — pending.

## T02 — 2026-12-07, после 5442ee8
- `uv run pytest --cov=bpium_edu --cov-report=term-missing`: 36 passed, 0 failed/skipped, 12.80s; src coverage 97%.
- `uv run ruff check .`: PASS; format: 56 files unchanged.
- Пять реальных PostgreSQL integration tests: register/login/logout, expiry/disabled, admin и drafts, SQL RLS/запрет повышения роли, схема/подключение.
- `uv run python scripts/local_db.py migrate`: повторное применение без изменения checksum прошло.
- SHA256 ZIP проверен до извлечения; postgres --version=17.12.
- Исправлен Windows startup hang: у фонового PostgreSQL не должны наследоваться capture pipes; helper использует DEVNULL, скрытый запуск и timeout. Кластер восстановлен provision без удаления/смены секретов.
- Runtime role rolsuper=false, rolbypassrls=false. БД bpium_edu=8374 kB, bpium_test=8534 kB.
- GitHub CI T01: https://github.com/artyoom10/bpium-edu/actions/runs/47899631724 — QUEUED, не PASS.
- Новый CI job PostgreSQL подготовлен, ещё не выполнен. UI авторизации и полный учебный цикл не проверялись.

## T02 — подтверждение CI 2026-12-09
- Commit e435b70e716c2193ec42297b5e635b9c058faa07 отправлен, SHA подтверждён ls-remote.
- https://github.com/artyoom10/bpium-edu/actions/runs/48384725019 — SUCCESS:
  checks ubuntu-latest, checks windows-latest, database PostgreSQL 17 — все success.
  Это заменяет pending-статус T02, но не подтверждает ещё не отправленный T03.

## T03 — 2026-12-09, рабочее дерево после e435b70
- `uv run ruff check .`: PASS; `uv run ruff format --check .`: 66 файлов.
- `uv run pytest --cov=bpium_edu --cov-report=term-missing`: **43 passed, 0 failed,
  0 skipped**, 36.63 s; src coverage 96% (647 statements). SQL и качество модели
  этим процентом не измеряются. Окружение: Windows/Python 3.12.14/PostgreSQL 17.12.
- Две миграции применены в основной и отдельной тестовой БД; seed загружен.
- 10 DB integration tests: роли/RLS и учебный цикл, изоляция попыток, скрытые ключи,
  неправильные индексы/тип ответа, неизвестные и неопубликованные задания,
  обязательный источник для публикации, admin CRUD и запрет learner.
- Два конкурентных повтора одного request_id создают одну попытку; конфликт payload
  отклоняется. Параллельные ответы на разные вопросы сохраняют оба вклада в mastery;
  неверная повторная попытка уменьшает mastery, не накапливая ложное освоение.
- Два Streamlit AppTest с отдельным uvicorn и реальным PostgreSQL: регистрация →
  вход → курс → ответ → история → выход; admin создание/редактирование/снятие
  курса и темы с публикации с проверкой сохранённых строк SQL.
- Исправлены выбор по нестабильным объектам/одинаковым названиям и обновление списка
  после сохранения в admin UI. Списки используют ID и различимые подписи.
- `uv run python -m scripts.start_app`: реальные API/UI health=200, локальная
  страница открыта в браузере; визуально подтверждены обзор и статус API/PostgreSQL.
- ML/RAG/fine-tuning/публичный deploy не тестировались: реализации пока нет.
  T03 CI будет проверен отдельно после commit/push. Starlette warning остаётся.

## 2026-12-12 — T03 CI и T04 после 771bbef
- [CI 771bbef](https://github.com/artyoom10/bpium-edu/actions/runs/48388361896) прошёл все три задания.
- Windows, Python 3.12, PostgreSQL 17.12. `uv run pytest -q --tb=short` — 47 passed,
  0 failed/skipped, 48.07 s. Ruff check и format --check прошли. Одно предупреждение Starlette.
- `uv run pytest tests/test_search.py -q --tb=short` — 4 passed. Проверены HTTP,
  Streamlit, обновление и видимость индекса, границы запроса, Unicode и длинные фрагменты.
  Hit@3 по теме 9/9, пустая выдача 3/3 на посторонних запросах. Набор авторский.
- Миграция 004 исправила пропуск «серийный номер» в локали C без изменения
  уже применённой 003. Обе миграции выполнены на основной и тестовой БД.

## 2026-12-12 — пилот T05–T06
- [CI 4b6a1fc](https://github.com/artyoom10/bpium-edu/actions/runs/48946527963) прошёл все три задания.
- Проверены nbformat v4, компиляция ячеек, фактическое скачивание публичного
  foundation.json по фиксированному SHA Git и сверка SHA-256. Получено 2/2/2 по темам.
  Офлайн-тест повторяет сверку на файле из Git, исключает попадание эталонного
  вопроса и объяснения в запрос и проверяет отклонение некорректного индекса.
- Проверка ноутбука без CUDA не подтверждает загрузку весов или обучение.

## 2026-12-12 — фактический запуск GPU и демонстрация
- [CI 42fa0a2](https://github.com/artyoom10/bpium-edu/actions/runs/48946770324) — SUCCESS.
- Google Colab, Tesla T4. Выполнены все ячейки ноутбука 42fa0a2 и дополнительная
  сверка 112 тензоров. Две эпохи, пик 2237 МиБ, validation loss 1,5434 → 1,5234.
  Строгий JSON 0/2 в каждой группе. Один ошибочный ключ после обучения.
  [Версии, сырые выводы, ограничения и контрольные суммы](../docs/research/colab-pilot.md).
- ZIP CRC без ошибок. `uv run python -m scripts.verify_experiment .local/bpium_20261212_072647.zip`
  подтвердил одинаковые входы, метрики, разбиение и наличие адаптера. После снятия
  Markdown прошли структуру 4/4. Проверка структуры не доказывает верность ключа.
- `uv run pytest -q --tb=short` на Windows с PostgreSQL — 59 passed, без пропусков,
  45,60 с. Одно предупреждение Starlette. Ruff check и format --check прошли,
  nbformat v4 валиден. В Chrome и AppTest проверено переключение двух сравнений
  в разделе «Эксперимент Qwen». Страница показывает архивные результаты.

## 2026-12-12 — репетиция
- [CI 8a225d3](https://github.com/artyoom10/bpium-edu/actions/runs/48947817064) — все три задания SUCCESS.
- Расширенный `uv run pytest -q tests/test_learning_ui.py::test_ui_signup_login_answer_history_logout --tb=short`
  прошёл за 9,96 с. На новом учебном аккаунте в bpium_test проверены ошибка,
  новая попытка с исправлением, две записи истории, 50% освоения, поиск
  «серийный номер» и выход. Ruff и четыре локальные ссылки сценария проверены.
- Основная bpium_edu занимает 8790 kB по pg_database_size, опубликованы 1 курс,
  3 темы и 6 заданий. Размер не включает установочные файлы PostgreSQL и ML.

## 2026-12-12 — T05, модерация после 314e404
- [CI 314e404](https://github.com/artyoom10/bpium-edu/actions/runs/48948004198) — SUCCESS.
- `uv run pytest -q tests/test_review.py --tb=short -x` — 4 passed в bpium_test.
  Streamlit AppTest через локальный HTTP импортировал реальный ответ Qwen, потребовал
  сверку, сохранил замену ключа 3 → 2 и опубликовал вопрос. Отдельно проверены
  две конкурирующие публикации под разными администраторами (200 и 409, одно задание),
  оценка по исправленному ключу, защита от дубля, смена материала, отклонение,
  права API и RLS. Второй вопрос сразу изменил прогресс со 100% на 50%.
- `uv run pytest -q --tb=short` — 63 passed, предупреждение Starlette KI-010.
  Ruff check и format --check прошли. Миграция 005 применена к bpium_edu.
  После перезапуска API /ready вернул ready, OpenAPI содержит пути модерации,
  запрос очереди без пользовательской сессии получил 401, Streamlit health — 200.

## 2026-12-12 — T05, передача задания и импорт после 676352e
- [CI 676352e](https://github.com/artyoom10/bpium-edu/actions/runs/49008198108) — SUCCESS.
- `uv run pytest -q --tb=short` — 65 passed, KI-010. Ruff check и format --check
  прошли. После перезапуска API /ready вернул ready, новый путь /admin/reviews/colab
  присутствует в OpenAPI, Streamlit health — 200.
- tests/test_colab_exchange.py компилирует все ячейки, исполняет ввод и упаковку,
  сверяет материалы трёх тем и проверяет возврат в DRAFT через AppTest/HTTP/БД.
  Проверены отказ студенту, некорректный JSON вопроса, подмена модели, темы
  и статуса, смена кода после генерации. Для упаковки взят архивный текст Qwen.
  Этот прогон не проверяет GPU и качество нового промпта.

## 2026-12-12 — T05, запуск Bpium_Edu_Generate.ipynb из cd43fe6
- [CI cd43fe6](https://github.com/artyoom10/bpium-edu/actions/runs/49008769006) — SUCCESS.
- Браузер, Google Colab, Tesla T4, torch 2.14.1+cu130. Пять ячеек выполнены.
  Базовая Qwen2.5-1.5B-Instruct, NF4, версия запроса bpium-mcq-v2, поля, уровень 3.
  [Фактический вывод](../content/colab-fields-v2.json) содержит 473 символа в raw.
  JSON разобран после снятия обёртки Markdown. В вопросе пропущено условие,
  от которого зависит обязательность даты. Это не оценка качества на выборке.
- `uv run pytest -q tests/test_colab_exchange.py --tb=short -x` — 2 passed.
  В тест добавлен полученный ответ. Streamlit AppTest → HTTP → PostgreSQL
  подтвердил импорт в DRAFT и решение REJECTED с причиной. Оба исходных вопроса
  студента остались без изменений. В основной БД 6 заданий и 0 черновиков,
  размер базы по pg_database_size после миграции 005 — 8894 kB.
- При полном прогоне 64 passed, 1 failed. Старый тест искал новый черновик
  только на первой странице из 50 курсов, в bpium_test было 72 курса.
  Проверка авторизации теперь обходит страницы, UI-тест открывает страницу
  созданного курса с учётом сортировки. Данные не удалялись.
  Повторный `uv run pytest -q --tb=short` — 65 passed за 75,91 с, KI-010.
  Ruff check и format --check прошли.

## 2026-12-12 — T08/T11, гостевой режим после 2010cd3
- [CI 2010cd3](https://github.com/artyoom10/bpium-edu/actions/runs/49009702362) — SUCCESS.
- `uv run pytest -q --tb=short` — 74 passed за 71,31 с, KI-010. Ruff check
  и format --check прошли. tests/test_guest.py проверяет изоляцию сессий,
  проверку вариантов, приоритет тем, разбор и сброс, доступ к эксперименту
  без обращений к HTTP-клиенту FastAPI.
- Реальный Chrome, локальный Streamlit на 127.0.0.1:8502. Два верных ответа
  из трёх, ошибка по полям. Эта тема предложена первой, затем каталоги и связи.
  На итоговом экране видны 2 из 3 за диагностику и 3 из 3 за практику.
  В Community Cloud и с другого устройства ещё не проверялось.

## 2026-12-12 — T11, резервное копирование после a2208b3
- [CI a2208b3](https://github.com/artyoom10/bpium-edu/actions/runs/49013808278) — SUCCESS.
- `uv run python -m scripts.backup_db --verify` — архив 64 610 байт, SHA256
  сверена отдельно. Восстановлены 12 таблиц. Хеши данных без активных сессий
  и флаги RLS совпали. Таблица сессий пуста. Подключения к копии закрыты.
  Проверен git check-ignore, временных файлов доступа не осталось. /ready — ready.
- `uv run pytest -q --tb=short` — 81 passed, KI-010. Ruff check и format --check прошли.

## 2026-12-12 — T03/T07, бизнес-практика после 843b557
- [CI 843b557](https://github.com/artyoom10/bpium-edu/actions/runs/49014189082) — SUCCESS.
- `uv run pytest -q --tb=short` — 85 passed за 79,15 с, KI-010. Ruff check и
  format --check прошли. tests/test_business.py сверяет все ключи, формулы, пустые
  и ошибочные ответы, повтор с тем же UUID, историю, освоение и оба интерфейса.
  AppTest через настоящий HTTP и bpium_test проверил правильную стоимость рейсов
  94 500 ₽ и сохранение попытки. В гостевом режиме проверено исправление расчёта.
- В поиске ожидаемая тема найдена в первых трёх фрагментах по 15 из 15 запросов,
  на трёх посторонних запросах выдача пустая. Векторная модель не задействована.
- Применена миграция 006 и выполнен `uv run python -m scripts.seed_content`.
  В основной БД SQL подтвердил 6 базовых вопросов, 12 вопросов и 6 числовых
  заданий бизнес-курса с ключами. После перезапуска FastAPI /ready — ready.

## 2026-12-12 — T07, подготовка эксперимента после 0deafc2
- [CI 0deafc2](https://github.com/artyoom10/bpium-edu/actions/runs/49015017433) — SUCCESS.
- `uv run pytest tests/test_reasoning.py -q --tb=short` — 3 passed.
  Проверены границы решения, неопределённые ответы, отдельная арифметика,
  совпадение текстов в ноутбуке, привязка к версии и отказ при подмене.
  Ячейки скомпилированы, исполнена ячейка контракта без GPU. Это не оценка модели.

## 2026-12-12 — T07, разбор письменных решений
- [CI 8334437](https://github.com/artyoom10/bpium-edu/actions/runs/49015614032) — SUCCESS.
- Tesla T4, [метод и результаты](../docs/research/reasoning.md). 18 решений за 40,06 с
  и отдельный новый ответ за 1,73 с. Пик выделенной памяти 1472 МиБ.
- `uv run python -m scripts.evaluate_reasoning` — 2 совпадения, 52 спорных из 54.
- `uv run pytest tests/test_reasoning.py -q --tb=short` — 6 passed. В AppTest
  проверены оба приложения, вывод архива, импорт отдельного результата с T4,
  отказ при лишнем поле, смене текста и пересчёт при исправлении числа.
- `uv run pytest -q --tb=short` — 91 passed, предупреждение Starlette об httpx.
  `uv run ruff check .` и `uv run ruff format --check .` прошли. FastAPI /ready
  подтвердил доступность БД, Streamlit на 8501 ответил HTTP 200.

## 2026-12-13 — T07, повторная проверка ноутбука
- [CI 720059a](https://github.com/artyoom10/bpium-edu/actions/runs/49016443282) прошёл.
  [CI 55f118e](https://github.com/artyoom10/bpium-edu/actions/runs/49017558092) завершился
  ошибкой. Локально воспроизведено падение проверки пустых outputs после сохранения Colab.
- Совпали ID и исходники всех семи ячеек и пары значений с digest отдельного
  результата из теста. После очистки `uv run pytest tests/test_notebook.py tests/test_reasoning.py -q --tb=short`
  — 7 passed. Повторный запуск GPU не требовался.

## 2026-12-13 — T08, подбор по профилю
- [CI ade079b](https://github.com/artyoom10/bpium-edu/actions/runs/49148191463) прошёл.
- `uv run pytest tests/test_recommendation.py -q --tb=short` — 5 passed.
  Проверены границы 2 и 7 дней, смена уровня после ошибки, возврат к расчёту,
  изоляция профилей через PostgreSQL, запрет анонимного доступа, работа
  переключателя и обновление задания в AppTest через живой HTTP.
- `uv run pytest -q --tb=short` — 96 passed, одно предупреждение Starlette.
  Ruff check и format --check прошли. Сравнение учебного эффекта не проводилось.

## 2026-12-13 — T09, учебная схема
- [CI bbd296e](https://github.com/artyoom10/bpium-edu/actions/runs/49148575407) прошёл.
- `uv run pytest tests/test_scenario.py -q --tb=short` — 10 passed. В AppTest
  пройдены все шесть упражнений, включая сборку, проверены альтернативные
  решения, типы, дубликаты, разрывы, циклы, сброс и устаревшие оценки.
- Chrome, 127.0.0.1:8501, «Исправить ошибку». Смена > на ≥ привела к 8/8
  вместо 6/8. После просмотра ограничена ширина графа, повторно пройден AppTest.
  Порты 8501 и 8502 отдали HTTP 200, /ready подтвердил доступность PostgreSQL.
- Первый полный прогон выявил устаревшую проверку старого описания главной.
  После её актуализации `uv run pytest -q --tb=short` — 106 passed, предупреждение
  Starlette. Ruff check и format --check прошли.

## 2026-12-13 — T09, отправка схем
- [CI 07c129c](https://github.com/artyoom10/bpium-edu/actions/runs/49149518194) прошёл.
- `uv run pytest tests/test_scenario_history.py -q --tb=short` — 2 passed.
  Проверены запрет клиентского балла, повтор без дубликата, конфликт при подмене,
  история 8/8 и 6/8, изоляция второго пользователя через API и прямой SELECT
  с ролью приложения. AppTest прошёл путь до отображения схемы в профиле.
- `uv run python scripts/local_db.py migrate` применил 007 локально, повтор
  пропустил применённые миграции. После перезапуска FastAPI /ready — ready,
  в OpenAPI видны GET и POST, запрос без сессии получил 401.
- `uv run pytest -q --tb=short` — 108 passed. Одно предупреждение Starlette
  о httpx в TestClient. Ruff check и format --check прошли.

## 2026-12-13 — T04/T07, проверка локальных моделей
- [CI 7c96568](https://github.com/artyoom10/bpium-edu/actions/runs/49149930268) прошёл.
- Реально загружены и выполнены две INT8 модели. E5 вернула 384 координаты,
  MiniLM не подтвердила ни одного правильного пункта. [Измерения](../docs/research/local-models.md).
- `uv run pytest tests/test_local_models.py tests/test_safety_scan.py tests/test_reasoning.py tests/test_api.py -q --tb=short`
  — 16 passed. Ruff check и format --check прошли.

## 2026-12-13 — T04/T07, E5 в приложении
- [CI e73bdb7](https://github.com/artyoom10/bpium-edu/actions/runs/49150989457) прошёл.
- `uv run pytest tests/test_semantic.py -q -s --tb=short` — 7 passed.
  Проверены API и UI с моделью на CPU, отказ при таймауте и конкурентном запуске,
  запасной поиск, ограничение доступа и сброс результатов при изменении текста.
- [Сравнение retrieval](../docs/research/retrieval.md) по девяти темам.
  Комбинированная выдача дала 15/15 и 6/9. По предложениям — 28/35
  (`uv run python -m scripts.evaluate_e5`). [Условия](../docs/research/local-models.md).
- Запущенный локальный FastAPI /ready — ready, semantic_installed — true.
  В POST /api/v1/reasoning/passages по логистике получены три предложения за 2,14 с.
- `uv run pytest -q --tb=short` — 118 passed за 125,60 с без пропусков.
  Ruff check и format --check прошли. В CI нет весов и три проверки E5 с весами
  пропускаются. Для них выполнен локальный запуск.

## 2026-12-13 — T07, проверка обоснования
- `uv run pytest -q --tb=short` — 134 passed за 128,08 с, включая Streamlit,
  HTTP и локальные веса. После исключения повторных цитат — 15 passed
  в tests/test_coach.py без UI. Ruff check и format --check прошли.
- `uv run python -m scripts.evaluate_coach --e5` — на 42 шагах challenge
  подтверждено 17, обнаружено 13 ошибок, отложено 12, предложено два вопроса.
  [Повторная проверка на знакомых данных](../docs/research/coach.md).
- Локальный /ready вернул ready. POST /api/v1/reasoning/review с одинаковым
  итогом различил ошибку числа рейсов (2,98 с) и тарифа (2,46 с), e5_rules.

## 2026-12-13 — D-023, решения без ручных расчётов
- GitHub Actions [49153404011](https://github.com/artyoom10/bpium-edu/actions/runs/49153404011)
  прошёл для предыдущего этапа be7a269.
- `uv run pytest -q --tb=short` — 143 passed за 134,66 с после обновления
  проверки текста обзора. Ruff check и format --check прошли.
- AppTest переключил все шесть гостевых кейсов. В каждом три вопроса
  с выбором из 3, 4 и 4 вариантов и нет поля числа. В tests/test_business.py
  проверены отправка плана через HTTP, отдельный ввод суммы и история в БД.
  В tests/test_decisions.py проверен переход из логистики в разбор этой же темы.
- Через работающий POST /api/v1/reasoning/review с logic=true проверены шесть
  примеров TEXTS из tests/test_decisions.py, все 18 шагов получили supported.
  В примере с перегрузом и базовой ставкой на все рейсы получены два
  подтверждения и ошибка тарифа. В примере с двойным P17, прибавленным
  возвратом и включённым в июнь P19 получены три ошибки. Режим e5_rules.
  Это проверка конкретных сценариев без независимой оценки качества.

## 2026-12-14 — Викторина и новый интерфейс
- `uv run pytest -q --tb=short` — 145 passed за 129,96 с, Ruff check и format
  прошли. Проверены блокировка пропуска, две попытки, смена темы, история в
  PostgreSQL и самостоятельный расчёт после подсказки.
- В Chrome проверена цепочка «Обзор» → «Логистика» → неверный план → подсказка
  → верный ответ со второй попытки. Отдельно проверена кнопка «Продолжить».
  Снимки для отчёта хранятся локально. Мобильная проверка не завершена.
- GitHub Actions [49154482412](https://github.com/artyoom10/bpium-edu/actions/runs/49154482412)
  прошёл для предыдущего этапа 4389e93.

## 2026-12-14 — T12, комплект для показа версии d673d65
- `uv run pytest -q tests/test_decisions.py --tb=short` — 9 passed за 9,20 с.
  Ruff check и format --check прошли. Цели локальных Markdown-ссылок
  в обновлённых документах существуют.
- [CI 49352652779](https://github.com/artyoom10/bpium-edu/actions/runs/49352652779)
  прошёл на Windows и Linux, включая отдельную задачу с PostgreSQL 17.
- Streamlit /_stcore/health вернул ok, FastAPI /docs и /ready вернули 200.
  Для POST /api/v1/reasoning/review без ключа получен 401, с ключом для
  пустого текста получен 422. Для biz-delivery с logic=true три текста
  из [демонстрации](../docs/defense-demo.md) вернули 200. Результаты по порядку
  были supported/supported/error, три supported и три unclear.
- Отчёт создан на основе копии DOC. В Word обновлены оглавление и нумерация,
  просмотрены 15 страниц с тремя рисунками, источниками и приложением.
  В PowerPoint проверены девять слайдов в порядке шаблона. Исправлено
  кадрирование подсказки. Проверены заметки и источники каждого слайда,
  целостность обоих файлов и данные титульных листов. Файлы находятся
  в artifacts только на ПК. Это проверка материалов до выступления.

## 2026-12-14 — D-024, проверка спецификации
- Сверены входы двух событий, форматы чтения и записи в документации Bpium.
  Источники и границы приведены в [проекте кейса](../docs/research/department-approval.md).
- `uv run pytest -q tests/test_scenario.py tests/test_scenario_history.py --tb=short`
  — 12 passed за 10,83 с. Ruff check и format --check прошли.
  Тесты относятся к прежнему конструктору. Исполнение нового сценария,
  проверка объяснений и работа в реальном Bpium не проверялись.

## 2026-12-14 — D-024, данные заявки
- 29 passed за 27,68 с в test_automation, test_automation_ui, test_ui, test_quiz
  и test_learning_ui. Проверены пути, неверные типы, подсказка, попытки через
  HTTP, сохранение после нового сеанса, запрет подмены оценки и RLS в bpium_test.
- Применена миграция 008 к локальной базе. В Chrome просмотрены карта навыков
  и задание на чтение отдела. API после перезапуска содержит /api/v1/automation/attempts.
  Проверки проводились на вымышленных данных.

## 2026-12-14 — D-024, сборка сценария
- `uv run pytest -q --tb=short` — 183 passed за 143,48 с. После доработки
  отмены и сравнения повторных запросов повторены test_automation_ui.py и
  test_routing.py — 19 passed за 9,91 с. Ruff check и format --check прошли.
- Chrome, 1380 px. Собраны пять узлов и четыре связи. В заявке 501 назначен
  сотрудник 72, повтор не меняет запись, контроль дал 4 из 4 за 11 запусков.
  На ширине 390 px соединены все узлы, отмена убрала четвёртую связь,
  возврат восстановил её. Проверена локальная симуляция, без записи в Bpium.

## 2026-12-14 — D-025, подбор подсказок
- [CI 436dffb](https://github.com/artyoom10/bpium-edu/actions/runs/50670339495)
  прошёл на Windows и Linux, включая проверку с PostgreSQL.
- В Chrome вопрос про двух начальников через FastAPI дал «Условие шлюза»
  (0,859) и «Каталоги и связи» (0,837). Сходство используется для ранжирования.
  Ячейки ноутбука с локальной копией весов дали те же результаты и 6 совпадений
  на первом месте из 6 авторских примеров. Запуск в Colab описан ниже.
  Проверена идентичность материалов, отказ при недоступности весов, авторизация API.
  `uv run pytest -q tests/test_guidance.py` — 3 passed. Ruff check и format прошли.
- Полный локальный прогон `uv run pytest -q --tb=short` с E5 и PostgreSQL —
  186 passed за 137,19 с. После форматирования ноутбука повторно проверены
  все вычислительные ячейки с локальными весами и три теста test_guidance.py.

## 2026-12-14 — Комплект для защиты D-025
- [CI e84ebb3](https://github.com/artyoom10/bpium-edu/actions/runs/50670883961)
  завершён успешно. Streamlit health и FastAPI /docs вернули 200, статус API и
  хранилища available. Доступность поиска E5 проверена отдельным запросом из Chrome.
- В Google Colab выполнены пять ячеек Python из Bpium_Edu_Procurement.ipynb,
  CPUExecutionProvider, размер матрицы (6, 384). Вопрос о двух начальниках дал
  0,857 для шлюза и 0,844 для каталогов. На ПК значения несколько отличаются.
  В обеих средах первая тема совпала с ожидаемой в шести случаях из шести.
  Для вопроса про JSON второе место различается. Причина расхождения
  не установлена. Выборка известна разработчику. Проверено наличие результатов
  в копии на Google Диске. Права доступа не изменялись.
- Проверены 15 страниц отчёта после обновления полей Word и девять слайдов
  после открытия в PowerPoint. В каждой секции заметок есть текст и источники.
  Проверены целостность ZIP и состав шести файлов без личной ссылки на Диск.
