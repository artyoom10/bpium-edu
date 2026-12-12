"""Interactive public practice without account data or network requests."""

from pathlib import Path

import streamlit as st

from bpium_edu.domain.guest import GuestCourse, Lesson, StudySession
from bpium_edu.schemas.generation import GeneratedQuestion

SESSION = "guest_session"


def _choose(question: GeneratedQuestion, key: str) -> int | None:
    return st.radio(
        question.prompt,
        range(len(question.options)),
        index=None,
        format_func=question.options.__getitem__,
        key=key,
    )


def _feedback(question: GeneratedQuestion, success: bool) -> None:
    answer = question.options[question.correct_index]
    if success:
        st.success(f"Верно. {answer}")
    else:
        st.warning(f"Правильный ответ — {answer}")
    st.write(question.explanation)


def _lesson(lesson: Lesson) -> None:
    st.write(lesson.body)
    st.link_button("Документация Bpium", str(lesson.source_url))
    if lesson.additional_source:
        st.link_button("Подробнее о записях", str(lesson.additional_source))


def _diagnosis(session: StudySession) -> None:
    st.subheader("С чего вам начать?")
    st.write(
        "Ответьте на три вопроса о работе учебного центра. "
        "Сначала разберём темы, в которых вы ошиблись."
    )
    with st.form("guest_diagnosis"):
        answers = []
        for i, lesson in enumerate(session.course.topics):
            if i:
                st.divider()
            st.caption(f"0{i + 1}  /  {lesson.title}")
            answers.append(_choose(lesson.questions[0], f"diagnosis_{i}"))
        if st.form_submit_button("Подобрать практику", type="primary"):
            if None in answers:
                st.warning("Выберите ответ на каждый вопрос.")
                return
            session.diagnose(answers)
            st.rerun()


def _practice(session: StudySession, lesson: Lesson) -> None:
    n = len(session.results)
    total = len(session.plan)
    st.progress(n / total, text=f"Практика · тема {n + 1} из {total}")
    st.subheader(lesson.title)
    if not session.initial[lesson.code]:
        st.info("В диагностике была ошибка по этой теме. Разберём её на другом примере.")
    else:
        st.info("В диагностике вы ответили верно. Закрепите тему на другом примере.")
    with st.expander("Разбор вопроса из диагностики"):
        st.write(lesson.questions[0].prompt)
        _feedback(lesson.questions[0], session.initial[lesson.code])
    _lesson(lesson)
    with st.form(f"guest_practice_{n}"):
        choice = _choose(lesson.questions[1], f"practice_{n}")
        if st.form_submit_button("Проверить ответ", type="primary"):
            if choice is None:
                st.warning("Сначала выберите вариант ответа.")
                return
            session.practice(choice)
            st.rerun()


def guest(path: Path) -> None:
    if SESSION not in st.session_state:
        st.session_state[SESSION] = StudySession(GuestCourse.model_validate_json(path.read_bytes()))
    session = st.session_state[SESSION]
    st.title("Основы Bpium")
    st.caption(
        "Гостевая практика  ·  3 темы  ·  6 вопросов  ·  Без регистрации. "
        "Результаты хранятся только в этой сессии и исчезнут при обновлении страницы."
    )
    if session.initial_score is None:
        _diagnosis(session)
        return
    total = len(session.plan)
    left, right = st.columns(2)
    left.metric("Диагностика", f"{session.initial_score} из {total}")
    right.metric("Верно на практике", f"{session.practice_score} из {total}")
    if session.results and not session.finished:
        last = session.plan[len(session.results) - 1]
        with st.container(border=True):
            st.caption("Предыдущий ответ · " + last.title)
            _feedback(last.questions[1], session.results[last.code])
    if lesson := session.current:
        _practice(session, lesson)
    else:
        st.subheader("Итоги практики")
        if session.revisit:
            st.warning("Стоит повторить — " + ", ".join(t.title for t in session.revisit))
        else:
            st.success("Все задания практики решены верно.")
        for topic in session.plan:
            with st.expander(topic.title, expanded=not session.results[topic.code]):
                for i, result in enumerate((session.initial, session.results)):
                    st.write(topic.questions[i].prompt)
                    _feedback(topic.questions[i], result[topic.code])
                _lesson(topic)
    if st.button("Пройти заново"):
        del st.session_state[SESSION]
        st.rerun()
