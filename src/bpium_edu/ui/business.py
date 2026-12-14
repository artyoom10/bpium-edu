"""Public version of the business course. Account-based grading lives in FastAPI."""

from collections.abc import Callable
from html import escape
from pathlib import Path

import streamlit as st

from bpium_edu.domain.business import BusinessCase, BusinessCourse
from bpium_edu.domain.quiz import Quiz

Submit = Callable[[int, int, Quiz], bool]


def introduction(case: BusinessCase) -> None:
    with st.container(border=True):
        st.markdown("**Ситуация**")
        st.write(case.practice.story)
        st.markdown("**Что важно**")
        st.write(case.practice.rule)
    with st.expander("Исходные данные для самостоятельного расчёта"):
        st.write(case.body)
        st.link_button("Справка Bpium", str(case.source_url))


def decision(case: BusinessCase, key: str) -> int | None:
    plans = case.practice.plans()
    return st.radio(
        case.practice.decision,
        list(plans),
        index=None,
        format_func=lambda value: plans[value].label,
        key=key,
    )


def open_review(title: str) -> None:
    st.session_state["section"] = "Разбор решения"
    st.session_state["reasoning_case"] = title
    st.session_state["reasoning_mode"] = "Своё решение"


def business(path: Path, *, local: bool = False) -> None:
    course = BusinessCourse.model_validate_json(path.read_bytes())
    st.title("Бизнес-кейсы")
    cases = {topic.title: topic for topic in course.topics}
    title = st.selectbox("Выберите ситуацию", list(cases), key="selected_case")
    play(cases[title], local=local)
    st.caption(
        "Тренировка в этой сессии. Для записи в профиль откройте «Курсы»."
        if local
        else "Результат останется в этой сессии."
    )


def play(case: BusinessCase, *, local: bool, submit: Submit | None = None) -> None:
    code = case.code
    key = ("saved_quiz_" if submit else "quiz_") + code
    quiz = st.session_state.setdefault(key, Quiz())
    if quiz.finished:
        with st.container(key="question_" + code):
            st.subheader(f"Кейс пройден · {quiz.score} из 3")
            for i, result in enumerate(quiz.results):
                question = (
                    case.practice.decision if not i else case.practice.questions[i - 1].prompt
                )
                status = "После подсказки" if result.assisted else "С первой попытки"
                mark = st.success if result.correct else st.warning
                mark(f"{i + 1}. {question} · " + (status if result.correct else "Повторите шаг"))
            if local:
                st.button(
                    "Объяснить решение своими словами",
                    on_click=open_review,
                    args=(case.title,),
                    type="primary",
                )
            if st.button("Пройти ещё раз", key="again_" + code):
                st.session_state[key] = Quiz()
                st.rerun()
        return
    step = quiz.step
    p = case.practice
    st.html(
        f'<div class="brief"><strong>Ситуация. </strong>{escape(p.story)} {escape(p.rule)}</div>'
    )
    manual = False
    if submit and not step and not quiz.showing_feedback:
        manual = st.toggle("Рассчитать самостоятельно", key="manual_" + code)
    if manual:
        st.write(case.body)
    options = case.options(step)
    with st.container(key="question_" + code):
        marks = ["right" if r.correct else "wrong" for r in quiz.results]
        if not quiz.showing_feedback:
            marks.append("current")
        track = "".join(f'<i class="{css}"></i>' for css in (marks + [""] * 3)[:3])
        stage = ["Примите решение", "Настройте учёт", "Проверьте процесс"][step]
        st.html(
            f'<div class="edu-row"><strong>{stage}</strong><span>Вопрос {step + 1} из 3</span>'
            f'</div><div class="track">{track}</div>'
        )
        prompt = p.decision if step == 0 else p.questions[step - 1].prompt
        if quiz.showing_feedback:
            result = quiz.results[-1]
            st.write(prompt)
            chosen = options.get(result.answer, str(result.answer))
            st.write("Ваш ответ — " + chosen)
            if result.correct:
                st.success(
                    "Верно со второй попытки" if result.assisted else "Верно с первой попытки"
                )
            else:
                st.error("Пока неверно. Разберём решение.")
                st.write("Верный вариант — " + options[case.answer_key(step)])
            if step:
                st.write(case.questions[step - 1].explanation)
            else:
                plan = p.plans().get(result.answer)
                st.write(plan.feedback if plan else case.questions[2].explanation)
            st.button(
                "К результатам" if step == 2 else "Следующий вопрос",
                on_click=quiz.advance,
                key="next_" + code,
                type="primary",
                icon=":material/arrow_forward:",
                icon_position="right",
            )
        else:
            retry = quiz.first_miss is not None
            if retry:
                st.warning("Подсказка · " + p.hints[step])
                st.caption("Есть ещё одна попытка. Выберите ответ заново.")
            st.markdown("**" + (case.questions[2].prompt if manual else prompt) + "**")
            widget = f"choice_{code}_{step}_{int(retry)}"
            if manual:
                answer = st.number_input(
                    "Результат",
                    value=None,
                    step=1,
                    min_value=-(10**9),
                    max_value=10**9,
                    key=widget + "_value",
                )
            else:
                answer = st.radio(
                    prompt,
                    list(options),
                    index=None,
                    key=widget,
                    format_func=options.__getitem__,
                    label_visibility="collapsed",
                )
            if st.button(
                "Проверить ещё раз" if retry else "Проверить ответ",
                type="primary",
                key="send_" + code,
            ):
                if answer is None:
                    st.warning("Сначала дайте ответ.")
                else:
                    correct = (
                        submit(step, answer, quiz) if submit else answer == case.answer_key(step)
                    )
                    quiz.record(answer, correct)
                    st.rerun()
    if submit:
        st.caption("Каждая отправка сохраняется в профиле. У плана сохраняется готовое число.")
    with st.expander("Подробнее об условиях и Bpium"):
        st.write(case.body)
        st.link_button("Справка Bpium", str(case.source_url))
