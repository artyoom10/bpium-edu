# Выбор модели и план эксперимента

Обновление 2026-12-12. [Пилот Qwen на Tesla T4](colab-pilot.md) выполнен.
Ниже сохранён исходный анализ до запуска. Сравнение с другой архитектурой не проводилось.

Дата проверки model cards и лицензий: 2026-12-07. Это сравнение документации,
не benchmark; ни одна модель в этой сессии ещё не запускалась.

| Кандидат | Лицензия в карточке | Пригодность | Ограничения |
|---|---|---|---|
| [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | Apache-2.0 | Компактный instruct baseline, multilingual, структурированный вывод; Transformers/PEFT | Русский и JSON надо оценить на нашем наборе; небольшая модель может ошибаться в семантике |
| [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) | qwen-research | Более крупный instruct кандидат | Нельзя автоматически приписать Apache-2.0 всему семейству; отдельные условия, не основной выбор |
| [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B) | Apache-2.0 | Кандидат сравнения при доступном GPU, multilingual, thinking/non-thinking | Больше RAM/VRAM; для JSON нужна настройка chat template с отключённым thinking и валидация |
| [Gemma-3-4b-it](https://huggingface.co/google/gemma-3-4b-it) | gemma | Multilingual instruct; альтернатива для эксперимента | Gated доступ и отдельные условия; мультимодальность не нужна первому этапу |

Выбран первый baseline Qwen2.5-1.5B-Instruct. Это решение по воспроизводимости,
ресурсам и лицензии, а не доказанное превосходство качества. Для CPU рассматривается
[официальный GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF), Q4_K_M,
отдельный процесс; revision и SHA файла закрепить перед запуском. Веса не в Git.

## LoRA/QLoRA в Colab

[PEFT quantization](https://huggingface.co/docs/peft/developer_guides/quantization)
поддерживает подготовку k-bit модели и LoRA поверх 4-bit NF4. Предварительный план:
1.5B модель, sequence length 512–1024, batch=1, gradient accumulation,
gradient checkpointing, LoRA rank 8/16. При T4 использовать fp16; bf16 только после
проверки GPU. Точные torch/transformers/peft/trl/bitsandbytes версии зафиксировать
в отдельном ML окружении после совместимого пробного запуска.

Расчёт одних весов: примерно 3 GB в fp16 или 0.75 GB в 4-bit для 1.5B параметров.
Это НЕ полный расход памяти: activations, optimizer, KV cache, quantization metadata
и runtime требуют дополнительную память. Успешный запуск на выданном GPU не доказан.
Сначала smoke train 1–2 batches, затем полный эксперимент. Сохранять adapter,
tokenizer, base revision, seed, конфигурацию, версии и фактическую peak VRAM.

Разделить train/validation/test по семействам заданий; исключить дубликаты и рабочие
данные. В обучение только APPROVED примеры. Сохранить baseline на неизменном test set,
затем повторить с адаптером. Метрики: доля валидного JSON, корректность источников,
соответствие rubric, экспертная оценка и latency. Отрицательный результат допустим.
Unit-тесты provider не считаются evaluation модели. Нет оснований обещать улучшение.

Colab запускается пользователем в интерактивном notebook; GPU не гарантирован.
Не превращать бесплатный runtime в постоянный web API:
[Colab FAQ](https://research.google.com/colaboratory/faq.html).
