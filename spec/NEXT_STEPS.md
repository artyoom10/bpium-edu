# NEXT_STEPS.md

1. Проверить Git/status/remote и результат последнего GitHub Actions run.
   T04 4b6a1fc прошёл CI 48946527963. Проверить запуск notebooks/Bpium_Edu_QLoRA.ipynb.
2. T04: сравнить E5 с лексическим поиском, расширить набор независимых запросов.
   Начальные материалы: content/foundation.json и docs/research/content-provenance.md.
3. T05: отдельный ML Gateway, реальный baseline, schema validation и модерация;
   шесть готовых вопросов не являются результатом модели или evaluation dataset.
4. T06–T09: Colab fine-tuning, оценивание, адаптивность, конструктор.
5. T11–T12: защищённая публичная демонстрация, шаблоны LMS, отчёт и презентация.
   До внешнего доступа проверить восстановление БД и ограничения авторизации.

Локальные данные уже созданы. `uv run python -m scripts.start_app`.
Не перезаписывать .env/pgdata. Supabase больше не требуется.
