from datetime import date
from uuid import uuid4

import streamlit as st

from bpium_edu.domain.business import BusinessCourse
from bpium_edu.domain.quiz import Quiz
from bpium_edu.domain.users import User
from bpium_edu.schemas.auth import Session
from bpium_edu.schemas.curriculum import Attempt, Course, Progress, Recommendation, Task, Topic
from bpium_edu.schemas.search import SearchResults
from bpium_edu.ui.business import decision, introduction, open_review, play
from bpium_edu.ui.client import APIClient, BackendUnavailable


def account(client: APIClient) -> None:
    st.title("Вход в Bpium Edu")
    st.caption("Учебный логин: 3–40 латинских букв, цифр или _. Пароль: 10–128 символов.")
    mode = st.radio("Действие", ["Войти", "Создать аккаунт"], horizontal=True)
    with st.form("credentials", clear_on_submit=True):
        username = st.text_input("Логин", max_chars=40)
        password = st.text_input("Пароль", type="password", max_chars=128)
        submitted = st.form_submit_button(mode)
    if submitted:
        payload = {"username": username.strip().lower(), "password": password}
        if mode == "Создать аккаунт":
            client.request("POST", "auth/register", payload=payload)
            st.success("Аккаунт создан. Теперь войдите с этим логином и паролем.")
        else:
            session = client.request("POST", "auth/login", Session, payload=payload)
            clear_session()
            st.session_state["session_token"] = session.access_token
            st.success("Вход выполнен. На вкладке «Обзор» откройте карту навыков.")


def catalog(client: APIClient, token: str) -> None:
    st.title("Курсы")
    page = st.number_input("Страница курсов", min_value=1, max_value=201, value=1)
    courses = client.request("GET", f"courses?offset={(page - 1) * 50}", list[Course], token=token)
    if not courses:
        st.info("На этой странице пока нет опубликованных курсов.")
        return
    course_map = {str(item.id): item for item in courses}
    course_id = st.selectbox(
        "Курс",
        course_map,
        format_func=lambda key: f"{course_map[key].title} · {course_map[key].slug}",
    )
    course = course_map[course_id]
    if course.slug == "bpium-business":
        st.write("Выберите решение. Все числовые результаты уже рассчитаны.")
    else:
        st.write(course.description)
    if st.toggle("Подобрать задание по моим попыткам"):
        suggestion = client.request(
            "GET", f"courses/{course.id}/recommendation", Recommendation | None, token=token
        )
        if suggestion is None:
            st.info("Сейчас нет заданий для рекомендации. Можно выбрать тему вручную.")
            return
        st.info(f"Уровень {suggestion.level} из 3. {suggestion.reason}")
        st.caption("Уровень определяется по типу задания и истории ответов.")
        _practice(client, token, suggestion.topic, [suggestion.task])
        st.button("Обновить рекомендацию", key="next_task")
        return
    topics = client.request("GET", f"courses/{course.id}/topics", list[Topic], token=token)
    if not topics:
        st.info("Темы ещё не опубликованы.")
        return
    topic_map = {str(item.id): item for item in topics}
    topic_id = st.selectbox(
        "Тема", topic_map, format_func=lambda key: f"{topic_map[key].title} · {key[:8]}"
    )
    topic = topic_map[topic_id]
    tasks = client.request("GET", f"topics/{topic.id}/tasks", list[Task], token=token)
    _practice(client, token, topic, tasks)


def _practice(client: APIClient, token: str, topic: Topic, tasks: list[Task]) -> None:
    st.subheader(topic.title)
    case = BusinessCourse.bundled().match(topic.title, topic.body)
    if (
        case
        and len(tasks) == 3
        and all(
            task.prompt == question.prompt
            and task.options == list(getattr(question, "options", []))
            and task.task_type == ("numeric" if i == 2 else "multiple_choice")
            for i, (task, question) in enumerate(zip(tasks, case.questions, strict=True))
        )
    ):

        def submit(step: int, answer: int, quiz: Quiz) -> bool:
            task = tasks[(step + 2) % 3]
            field = "answer_value" if task.task_type == "numeric" else "answer_index"
            result = client.request(
                "POST",
                f"tasks/{task.id}/attempts",
                Attempt,
                token=token,
                payload={"request_id": str(quiz.request_id), field: answer},
            )
            return bool(result.score)

        play(case, local=True, submit=submit)
        return
    if case:
        introduction(case)
    else:
        st.markdown(topic.body)
    if topic.source_url:
        st.link_button("Официальный источник", str(topic.source_url))
        st.caption(f"Сверено с источником: {topic.verified_at}")
    st.subheader("Практика")
    if not tasks:
        st.info("Проверенных заданий для этой темы пока нет.")
    for task in tasks:
        with st.container(border=True):
            short = None
            plan = case and task.task_type == "numeric" and task.prompt == case.questions[2].prompt
            if case and task.task_type == "multiple_choice":
                for i, q in enumerate(case.questions[:2]):
                    if q.prompt == task.prompt and list(q.options) == task.options:
                        short = case.practice.questions[i]
            use_plan = plan and not st.toggle("Рассчитать самостоятельно", key=f"manual_{task.id}")
            if not use_plan:
                st.write(short.prompt if short else task.prompt)
            if use_plan:
                field = "answer_value"
                answer = decision(case, "plan_" + str(task.id))
                st.caption("В историю попадёт готовый числовой результат выбранного решения.")
            elif task.task_type == "numeric":
                field = "answer_value"
                answer = st.number_input(
                    "Введите результат целым числом",
                    value=None,
                    step=1,
                    min_value=-(10**9),
                    max_value=10**9,
                    key=f"answer_{task.id}",
                )
            else:
                field = "answer_index"
                answer = st.radio(
                    "Выберите ответ",
                    list(range(len(task.options))),
                    index=None,
                    format_func=(short.options if short else task.options).__getitem__,
                    key=f"answer_{task.id}",
                )
            if st.button("Проверить ответ", key=f"submit_{task.id}"):
                if answer is None:
                    st.warning("Сначала дайте ответ.")
                else:
                    key = f"pending_{task.id}"
                    pending = st.session_state.get(key)
                    if pending is None or pending.get(field) != answer:
                        pending = {"request_id": str(uuid4()), field: answer}
                        st.session_state[key] = pending
                    result = client.request(
                        "POST",
                        f"tasks/{task.id}/attempts",
                        Attempt,
                        token=token,
                        payload=pending,
                    )
                    st.session_state[f"feedback_{task.id}"] = result
            result = st.session_state.get(f"feedback_{task.id}")
            if result:
                (st.success if result.score else st.warning)(f"Результат: {result.score} из 1")
                if use_plan and result.selected_option in {str(v) for v in case.practice.plans()}:
                    plans = case.practice.plans()
                    selected = plans[int(result.selected_option)]
                    st.write(f"Ваше решение — {selected.label}")
                    st.write(selected.feedback)
                    if not result.score and result.correct_option in {str(v) for v in plans}:
                        st.write(
                            "Рекомендуемое решение — " + plans[int(result.correct_option)].label
                        )
                    st.button(
                        "Объяснить решение своими словами",
                        key=f"explain_{task.id}",
                        on_click=open_review,
                        args=(case.title,),
                    )
                else:
                    st.write(result.feedback)
                st.caption(f"Верный ответ: {result.correct_option}. Попытка сохранена.")
                if st.button("Новая попытка", key=f"retry_{task.id}"):
                    st.session_state.pop(f"pending_{task.id}", None)
                    st.session_state.pop(f"feedback_{task.id}", None)
                    st.rerun()


def history(client: APIClient, token: str) -> None:
    st.title("Мой прогресс")
    progress = client.request("GET", "progress", list[Progress], token=token)
    st.caption("По каждому вопросу учитывается последний результат. Неотвеченные вопросы дают 0.")
    for skill in progress:
        st.progress(
            skill.mastery, text=f"{skill.title} · {skill.mastery:.0%} · попыток: {skill.attempts}"
        )
    st.subheader("История попыток")
    page = st.number_input("Страница истории", min_value=1, max_value=201, value=1)
    attempts = client.request(
        "GET", f"attempts?offset={(page - 1) * 50}", list[Attempt], token=token
    )
    if not attempts:
        st.info("Попыток пока нет. Откройте курс и выполните задание.")
    for attempt in attempts:
        with st.expander(f"{attempt.score}/1 · {attempt.prompt}"):
            st.write(f"Ваш ответ: {attempt.selected_option}")
            st.write(attempt.feedback)
            st.caption(f"Сохранено: {attempt.created_at.isoformat()}")
            st.link_button("Источник", str(attempt.source_url), key=f"source_{attempt.id}")


def admin(client: APIClient, token: str, user: User) -> None:
    st.title("Учебная программа")
    if user.role != "admin":
        st.warning("Раздел доступен администратору.")
        return
    if notice := st.session_state.pop("admin_notice", None):
        st.success(notice)
    page = st.number_input("Страница курсов", min_value=1, max_value=201, value=1)
    courses = client.request("GET", f"courses?offset={(page - 1) * 50}", list[Course], token=token)
    course_map = {str(item.id): item for item in courses}
    selected_id = st.selectbox(
        "Редактировать курс",
        [None, *course_map],
        format_func=lambda key: (
            f"{course_map[key].title} · {course_map[key].slug}" if key else "Новый курс"
        ),
        key="admin_course",
    )
    selected = course_map.get(selected_id)
    with st.form("course_editor"):
        title = st.text_input("Название курса", value=selected.title if selected else "")
        slug = st.text_input("Код курса", value=selected.slug if selected else "")
        description = st.text_area("Описание", value=selected.description if selected else "")
        published = st.checkbox("Курс опубликован", value=selected.published if selected else False)
        save = st.form_submit_button("Сохранить курс")
    if save:
        client.request(
            "PUT" if selected else "POST",
            f"admin/courses/{selected.id}" if selected else "admin/courses",
            Course,
            token=token,
            payload={
                "title": title,
                "slug": slug,
                "description": description,
                "published": published,
            },
        )
        st.session_state["admin_notice"] = "Курс сохранён."
        st.rerun()
    if not selected:
        return
    if st.button("Снять курс с публикации"):
        client.request("DELETE", f"admin/courses/{selected.id}", token=token)
        st.session_state["admin_notice"] = "Курс скрыт от обучающихся. История обучения сохранена."
        st.rerun()
    topics = client.request("GET", f"courses/{selected.id}/topics", list[Topic], token=token)
    topic_map = {str(item.id): item for item in topics}
    topic_id = st.selectbox(
        "Редактировать тему",
        [None, *topic_map],
        format_func=lambda key: f"{topic_map[key].title} · {key[:8]}" if key else "Новая тема",
        key=f"admin_topic_{selected.id}",
    )
    topic = topic_map.get(topic_id)
    with st.form("topic_editor"):
        title = st.text_input("Название темы", value=topic.title if topic else "")
        position = st.number_input(
            "Порядок", min_value=0, value=topic.position if topic else len(topics)
        )
        body = st.text_area(
            "Материал", value=topic.body if topic else "", max_chars=5000, height=200
        )
        source = st.text_input("Источник HTTPS", value=str(topic.source_url or "") if topic else "")
        checked = st.date_input(
            "Дата сверки", value=topic.verified_at if topic and topic.verified_at else date.today()
        )
        published = st.checkbox("Тема опубликована", value=topic.published if topic else False)
        save = st.form_submit_button("Сохранить тему")
    if save:
        client.request(
            "PUT" if topic else "POST",
            f"admin/topics/{topic.id}" if topic else "admin/topics",
            Topic,
            token=token,
            payload={
                "course_id": str(selected.id),
                "title": title,
                "position": position,
                "body": body,
                "source_url": source or None,
                "verified_at": checked.isoformat(),
                "published": published,
            },
        )
        st.session_state["admin_notice"] = "Тема сохранена."
        st.rerun()
    if topic and st.button("Снять тему с публикации"):
        client.request("DELETE", f"admin/topics/{topic.id}", token=token)
        st.session_state["admin_notice"] = "Тема скрыта от обучающихся."
        st.rerun()


def clear_session() -> None:
    for key in list(st.session_state):
        if key in {"session_token", "review_notice", "admin_notice"} or key.startswith(
            (
                "feedback_",
                "pending_",
                "answer_",
                "reviews_",
                "flow_",
                "lab_",
                "matches_",
                "coach_",
                "plan_",
                "saved_quiz_",
                "choice_",
            )
        ):
            del st.session_state[key]


def search_materials(client: APIClient, token: str) -> None:
    from urllib.parse import urlencode

    st.title("Поиск по материалам")
    st.caption("Поиск по опубликованным материалам с указанием источника.")
    with st.form("material_search"):
        query = st.text_input(
            "Что найти?", max_chars=300, placeholder="Например: обязательное поле"
        )
        semantic = st.checkbox("Если нет совпадений по словам, искать по смыслу с E5")
        submitted = st.form_submit_button("Найти")
    if not submitted:
        return
    if len(query.strip()) < 2:
        st.warning("Введите хотя бы два символа.")
        return
    params = {"q": query.strip()}
    results = client.request(
        "GET", "materials/search?" + urlencode(params), SearchResults, token=token
    )
    if semantic and not results.fragments:
        params.update(by_meaning="true", limit="3")
        with st.spinner("E5 ищет близкие по смыслу материалы…"):
            results = client.request(
                "GET", "materials/search?" + urlencode(params), SearchResults, token=token
            )
    if results.method == "lexical_fallback":
        st.warning("E5 недоступна или занята. Выполнен поиск по словам.")
    elif results.method == "e5_int8":
        st.caption("E5 · Ближайшие фрагменты могут не отвечать на вопрос. Сверьте источник.")
    if not results.fragments:
        st.info("Подходящих фрагментов нет. Попробуйте другие ключевые слова.")
    for fragment in results.fragments:
        with st.container(border=True):
            st.subheader(fragment.title)
            st.write(fragment.content)
            st.link_button("Источник Bpium", str(fragment.source_url), key=f"result_{fragment.id}")
            st.caption(f"Сверено: {fragment.verified_at}. Учебный пересказ источника.")


def logout(client: APIClient, token: str) -> None:
    try:
        client.request("POST", "auth/logout", token=token)
    except BackendUnavailable:
        st.warning(
            "Сервер не подтвердил выход. Локальная сессия очищена; "
            "серверная истечёт через 30 минут."
        )
    finally:
        clear_session()
