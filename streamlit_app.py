import streamlit as st
from pydantic import ValidationError

from bpium_edu.core.config import UISettings
from bpium_edu.ui.client import APIClient, BackendUnavailable

st.set_page_config(page_title="Bpium Edu", page_icon="📘", layout="wide")
with st.sidebar:
    st.title("Bpium Edu")
    st.caption("Учебная платформа по Bpium")
    page = st.radio("Раздел", ["Обзор", "Состояние системы"])
    st.divider()
    st.caption("Индивидуальный проект · КГЭУ")

if page == "Обзор":
    st.title("Осваивайте Bpium на практике")
    st.write("Курсы, практические задания и тренажёр сценариев — цель разрабатываемой платформы.")
    st.info(
        "Сейчас доступна проверка связи с API. Учебный контур, вход и сохранение прогресса "
        "ещё разрабатываются."
    )
    st.subheader("Путь обучения")
    for column, title, description in zip(
        st.columns(3),
        ["01 · Изучить", "02 · Попрактиковаться", "03 · Закрепить"],
        [
            "Материалы с проверенными источниками Bpium.",
            "Задания и моделирование фрагментов сценариев.",
            "Обратная связь и рекомендации по навыкам.",
        ],
        strict=True,
    ):
        with column.container(border=True):
            st.subheader(title)
            st.write(description)
else:
    st.title("Состояние системы")
    st.caption("Проверка выполняет настоящий HTTP-запрос к отдельному FastAPI.")
    st.button("Проверить снова")
    try:
        # Streamlit top-level secrets are available as environment variables.
        settings = UISettings()
        result = APIClient(settings).status()
    except ValidationError:
        st.error("Ошибка конфигурации подключения. Проверьте настройки сервера.")
    except BackendUnavailable as exc:
        st.warning(str(exc))
    else:
        st.success("FastAPI доступен")
        if result.storage == "not_configured":
            st.info("Хранилище не подключено. Вход и сохранение прогресса пока недоступны.")
        else:
            st.info("Настройки хранилища заданы. Учебный цикл ещё не прошёл приёмку.")
        st.info("ML не подключён. Ответы модели не генерируются.")
        st.caption(f"Выбранный режим ML: {result.ml_mode}")
