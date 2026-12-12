"""Show the archived experiment independently of the ephemeral Colab runtime."""

import json
from pathlib import Path

import streamlit as st

from bpium_edu.schemas.generation import parse_draft


def experiment(path: Path) -> None:
    report = json.loads(path.read_text(encoding="utf-8"))
    st.title("Как QLoRA повлияла на ответы Qwen")
    st.caption("Запись эксперимента · 12 декабря 2026 · Google Colab · Tesla T4")
    st.write(
        "Модель составила вопросы по теме «Связи между каталогами». "
        "Сравните её ответы на одинаковые запросы до и после двух эпох обучения."
    )
    training = report["training"]
    left, middle, right = st.columns(3)
    left.metric("Тестовых запросов", report["test_count"])
    middle.metric("Пик памяти GPU", f"{training['peak_MiB']} МиБ")
    right.metric("Ошибка на валидации", f"{training['before']:.3f} → {training['after']:.3f}")
    st.info("Ошибка на валидации немного снизилась. Улучшение качества вопросов не доказано.")
    case = st.radio("Цель вопроса", ["Смысл ссылки", "Множественный выбор"], horizontal=True)
    index = 0 if case == "Смысл ссылки" else 1
    for column, stage, label in zip(
        st.columns(2), ["baseline", "adapted"], ["До обучения", "После QLoRA"], strict=True
    ):
        sample = report["samples"][stage][index]
        task = parse_draft(sample["raw"])
        with column.container(border=True):
            st.subheader(label)
            st.caption(f"Черновик модели · {sample['seconds']:.2f} с")
            st.write(task.prompt)
            for i, option in enumerate(task.options):
                st.write(f"{i + 1}. {option}")
            st.markdown(f"**Выбор модели — вариант {task.correct_index + 1}**")
            st.write(task.explanation)
            with st.expander("Исходный вывод"):
                st.code(sample["raw"], language="text")
    if index == 0:
        st.warning(
            "После обучения модель выбрала вариант 3, но объяснила вариант 2. "
            "Поле хранит ссылку на запись. Множественный выбор — отдельная настройка."
        )
    else:
        st.warning(
            "В обеих версиях нет точного ответа среди вариантов. "
            "Чтобы связать несколько записей, нужно включить множественный выбор."
        )
    st.link_button("Сверить с документацией Bpium", report["samples"]["baseline"][index]["source"])
    with st.expander("Методика и ограничения"):
        st.write(
            "Из шести вопросов два использовались для обучения, два для валидации и два "
            "для постановки тестовых задач. Темы не пересекаются. Все четыре ответа "
            "содержат разметку Markdown. Строгий JSON прошли 0 из 4, после снятия "
            "обёртки структуру прошли 4 из 4. Содержательные ошибки остались. "
            "Эти черновики не участвуют в оценке студентов."
        )
        st.caption(report["model"] + " · " + report["revision"])
        st.link_button(
            "Открыть исходный ноутбук в Colab",
            "https://colab.research.google.com/github/artyoom10/bpium-edu/blob/main/"
            "notebooks/Bpium_Edu_QLoRA.ipynb",
        )
