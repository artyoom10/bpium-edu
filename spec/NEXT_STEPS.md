# NEXT_STEPS.md

1. Проверить Git/status/remote и результат последнего GitHub Actions run.
   T02 e435b70: SUCCESS, run 48384725019; T03 локально 43 passed.
2. T04: расширить реестр источников, реализовать retrieval с provenance и оценку поиска.
   Начальные материалы: content/foundation.json и docs/research/content-provenance.md.
3. T05: отдельный ML Gateway, реальный baseline, schema validation и модерация;
   шесть готовых вопросов не являются результатом модели или evaluation dataset.
4. T06–T09: Colab fine-tuning, оценивание, адаптивность, конструктор.
5. T11–T12: защищённая публичная демонстрация, шаблоны LMS, отчёт и презентация.
   До внешнего доступа проверить восстановление БД и ограничения авторизации.

Локальные данные уже созданы. `uv run python -m scripts.start_app`.
Не перезаписывать .env/pgdata. Supabase больше не требуется.
