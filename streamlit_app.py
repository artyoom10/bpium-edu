from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from bpium_edu.core.config import UISettings
from bpium_edu.domain.users import User
from bpium_edu.ui.business import business
from bpium_edu.ui.client import APIClient, BackendUnavailable
from bpium_edu.ui.experiment import experiment
from bpium_edu.ui.guest import guest
from bpium_edu.ui.pages import (
    account,
    admin,
    catalog,
    clear_session,
    history,
    logout,
    search_materials,
)
from bpium_edu.ui.reasoning import reasoning
from bpium_edu.ui.review import review_page
from bpium_edu.ui.scenario import scenario, scenario_history

PILOT = Path(__file__).resolve().parent / "content" / "colab-pilot.json"

st.set_page_config(page_title="Bpium Edu", page_icon="📘", layout="wide")
with st.sidebar:
    st.title("Bpium Edu")
    st.caption("Учебная платформа по Bpium")
    page = st.radio(
        "Раздел",
        [
            "Обзор",
            "Бизнес-кейсы",
            "Конструктор",
            "Разбор решения",
            "Гостевая практика",
            "Курсы",
            "Поиск",
            "Мой прогресс",
            "Эксперимент Qwen",
            "Вход",
            "Администрирование",
            "Проверка заданий",
            "Состояние системы",
        ],
        key="section",
    )
    st.divider()
    st.caption("Индивидуальный проект · КГЭУ")

if page == "Обзор":
    st.title("Осваивайте Bpium на практике")
    st.write("Изучайте материалы, решайте задания и отслеживайте результаты обучения.")
    st.info(
        "В «Бизнес-кейсах» принимайте решения без ручных расчётов. "
        "Для сохранения прогресса создайте аккаунт в разделе «Вход» и откройте «Курсы». "
        "В «Конструкторе» настройте согласование заявки на закупку. "
        "В «Разборе решения» проверьте свои аргументы на этом ПК."
    )
    st.subheader("Путь обучения")
    for column, title, description in zip(
        st.columns(3),
        ["01 · Изучить", "02 · Попрактиковаться", "03 · Закрепить"],
        [
            "Материалы с проверенными источниками Bpium.",
            "Разберите закупки, склад, отчётность и логистику.",
            "Разберите ошибки и проверьте прогресс по каждой теме.",
        ],
        strict=True,
    ):
        with column.container(border=True):
            st.subheader(title)
            st.write(description)
elif page == "Бизнес-кейсы":
    st.info("Чтобы сохранить попытки в профиле, откройте «Курсы» → «Бизнес-процессы в Bpium».")
    business(PILOT.with_name("business.json"), local=True)
elif page == "Конструктор" and not st.session_state.get("session_token"):
    st.caption("Войдите в аккаунт, чтобы сохранять проверенные схемы в профиле.")
    scenario()
elif page == "Разбор решения":
    reasoning(PILOT.parent, local=True)
elif page == "Гостевая практика":
    guest(PILOT.with_name("foundation.json"))
elif page == "Эксперимент Qwen":
    experiment(PILOT)
elif page == "Состояние системы":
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
        elif result.storage == "available":
            st.success("PostgreSQL доступен. Данные сохраняются на сервере.")
        else:
            st.warning("Хранилище недоступно. Проверьте запуск локальной PostgreSQL.")
        st.info("Генерация онлайн не подключена. Запись запуска доступна в «Эксперимент Qwen».")
        if result.semantic_installed:
            st.info(
                "Файлы E5 найдены на ПК. Модель запускается по запросу в разделе «Поиск» "
                "или «Разбор решения»."
            )
        else:
            st.caption("E5 не установлена или отключена. Доступен поиск по словам.")
        st.caption(f"Выбранный режим ML: {result.ml_mode}")
else:
    try:
        client = APIClient(UISettings())
        token = st.session_state.get("session_token")
        if page == "Вход" and not token:
            account(client)
        elif not token:
            st.info("Войдите в аккаунт через раздел «Вход».")
        else:
            user = client.request("GET", "me", User, token=token)
            st.sidebar.caption(f"{user.username} · {user.role}")
            if st.sidebar.button("Выйти"):
                logout(client, token)
                st.rerun()
            if page == "Курсы":
                catalog(client, token)
            elif page == "Конструктор":
                scenario(client, token)
            elif page == "Мой прогресс":
                history(client, token)
                scenario_history(client, token)
            elif page == "Поиск":
                search_materials(client, token)
            elif page == "Администрирование":
                admin(client, token, user)
            elif page == "Проверка заданий":
                review_page(client, token, user, PILOT)
            else:
                st.success(f"Вы вошли как {user.username}. Откройте «Курсы».")
    except ValidationError:
        st.error("Ошибка конфигурации подключения. Проверьте настройки сервера.")
    except BackendUnavailable as exc:
        if exc.status_code == 401:
            clear_session()
        st.warning(str(exc))
