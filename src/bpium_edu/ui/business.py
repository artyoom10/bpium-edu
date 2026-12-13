"""Public version of the business course. Account-based grading lives in FastAPI."""

from pathlib import Path

import streamlit as st

from bpium_edu.domain.business import BusinessCase, BusinessCourse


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
    st.title("Бизнес-процессы в Bpium")
    st.caption("6 кейсов · 18 решений · Считать вручную не нужно")
    cases = {topic.title: topic for topic in course.topics}
    title = st.selectbox("Выберите задачу компании", list(cases))
    case = cases[title]
    records = st.session_state.setdefault("decision_results", {})
    solved = sum(sum(scores) for scores, _ in records.values())
    total = 3 * len(cases)
    st.progress(solved / total, text=f"Верно {solved} из {total} · результаты только в этой сессии")
    introduction(case)
    with st.form("case_" + case.code):
        answers = []
        st.subheader("1 · Примите решение")
        value = decision(case, case.code + "_plan")
        for i, question in enumerate(case.practice.questions):
            st.divider()
            st.subheader(["2 · Настройте учёт", "3 · Проверьте процесс"][i])
            answers.append(
                st.radio(
                    question.prompt,
                    range(len(question.options)),
                    index=None,
                    format_func=question.options.__getitem__,
                    key=f"{case.code}_{i}",
                )
            )
        check = st.form_submit_button("Проверить решение", type="primary")
    if check:
        if None in answers or value is None:
            st.warning("Выберите ответ на каждый из трёх вопросов.")
            return
        records[case.code] = (case.check(*answers, value), value)
        st.rerun()
    if case.code in records:
        result, submitted = records[case.code]
        st.subheader(f"Последнее решение · {sum(result)} из 3")
        plans = case.practice.plans()
        (st.success if result[2] else st.warning)("1. " + plans[submitted].feedback)
        if not result[2]:
            st.write(plans[case.questions[2].correct_value].label)
        for i, (q, ok) in enumerate(zip(case.questions[:2], result[:2], strict=True), start=2):
            feedback = st.success if ok else st.warning
            feedback(f"{i}. " + ("Верно" if ok else "Стоит пересмотреть"))
            if not ok:
                st.write(case.practice.questions[i - 2].options[q.correct_index])
            st.write(q.explanation)
        st.caption("Чтобы изменить результат, отправьте исправленное решение.")
        if local:
            st.button("Объяснить решение своими словами", on_click=open_review, args=(title,))
    if records:
        with st.expander("Результаты по кейсам"):
            for topic in course.topics:
                scores = records.get(topic.code)
                score = f"{sum(scores[0])} из 3" if scores else "ещё не решено"
                st.write(f"{topic.title} — {score}")
