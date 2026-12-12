"""Public version of the business course. Account-based grading lives in FastAPI."""

from pathlib import Path

import streamlit as st

from bpium_edu.domain.business import BusinessCourse


def business(path: Path) -> None:
    course = BusinessCourse.model_validate_json(path.read_bytes())
    st.title("Бизнес-процессы в Bpium")
    st.caption("Продвинутый уровень · 6 кейсов · 18 заданий · Гостевой режим")
    cases = {topic.title: topic for topic in course.topics}
    title = st.selectbox("Выберите задачу компании", list(cases))
    case = cases[title]
    records = st.session_state.setdefault("business_results", {})
    solved = sum(sum(scores) for scores in records.values())
    total = 3 * len(cases)
    st.progress(solved / total, text=f"Верно {solved} из {total} · результаты только в этой сессии")
    with st.container(border=True):
        st.subheader("Условия")
        st.write(case.body)
        st.link_button("Справка Bpium", str(case.source_url))
    st.caption("Учебный пример. Для расчёта используйте только правила из условия.")
    first, second, calc = case.questions
    with st.form("case_" + case.code):
        answers = []
        for i, question in enumerate((first, second)):
            st.subheader(f"Задание {i + 1}")
            answers.append(
                st.radio(
                    question.prompt,
                    range(len(question.options)),
                    index=None,
                    format_func=question.options.__getitem__,
                    key=f"{case.code}_{i}",
                )
            )
            st.divider()
        st.subheader("Задание 3 · Расчёт")
        value = st.number_input(
            calc.prompt,
            min_value=-(10**9),
            max_value=10**9,
            step=1,
            value=None,
            placeholder="Целое число",
            key=case.code + "_value",
        )
        check = st.form_submit_button("Проверить решение", type="primary")
    if check:
        if None in answers or value is None:
            st.warning("Выберите два ответа и введите результат расчёта.")
            return
        records[case.code] = case.check(*answers, value)
        st.rerun()
    if case.code in records:
        result = records[case.code]
        st.subheader(f"Последнее решение · {sum(result)} из 3")
        for i, (q, ok) in enumerate(zip(case.questions, result, strict=True), start=1):
            feedback = st.success if ok else st.warning
            feedback(f"{i}. " + ("Верно" if ok else "Стоит пересмотреть"))
            if i < 3:
                st.write(q.options[q.correct_index])
            st.write(q.explanation)
        st.caption("Чтобы изменить результат, отправьте исправленное решение.")
        st.info("Чтобы проверить объяснение расчёта с помощью Qwen, откройте «Разбор решения».")
    if records:
        with st.expander("Результаты по кейсам"):
            for topic in course.topics:
                scores = records.get(topic.code)
                score = f"{sum(scores)} из 3" if scores else "ещё не решено"
                st.write(f"{topic.title} — {score}")
