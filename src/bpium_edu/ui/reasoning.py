"""Show formative rubric results without trusting a client-supplied course grade."""

import json
from pathlib import Path

import streamlit as st
from pydantic import TypeAdapter, ValidationError

from bpium_edu.domain.business import BusinessCase, BusinessCourse
from bpium_edu.domain.reasoning import Evidence, Rubric, Solution, assess, evaluate
from bpium_edu.ui.business import introduction

COLAB = (
    "https://colab.research.google.com/github/artyoom10/bpium-edu/blob/main/"
    "notebooks/Bpium_Edu_Reasoning.ipynb"
)
LABELS = {
    "met": "Модель нашла подтверждение",
    "missing": "Модель не нашла подтверждения",
    "review": "Нужна ручная сверка",
}


def _show(
    case: BusinessCase, rubric: Rubric, answer: Solution, evidence: Evidence, expected: str | None
):
    score = assess(case, rubric, answer, evidence)
    value = str(score.minimum)
    if score.minimum != score.maximum:
        value += f"–{score.maximum}"
    left, right = st.columns(2)
    left.metric("Предварительный результат", value + " из 4")
    right.metric("На ручную сверку", score.criteria.count("review"))
    st.caption(
        "Один балл за число и по одному за каждый пункт объяснения. "
        "Спорные пункты входят только в верхнюю границу. Модель может ошибаться."
    )
    if expected:
        _calculation(score.amount_correct)
        st.write(case.questions[2].explanation)
    st.subheader("Обоснование")
    for i, (criterion, decision) in enumerate(zip(rubric.criteria, score.criteria, strict=True)):
        with st.container(border=True):
            st.write(criterion)
            st.markdown(f"**{LABELS[decision]}**")
            if expected:
                reference = "выполнен" if expected[i] == "1" else "не выполнен"
                st.caption("По авторской разметке пункт " + reference)
                if decision != "review" and (decision == "met") != (expected[i] == "1"):
                    st.warning("Здесь вывод Qwen расходится с авторской разметкой.")
            else:
                st.caption("Сверьте этот пункт со своим текстом и условиями задачи.")
    with st.expander("Как получен результат"):
        st.write(
            "Каждый пункт проверен дважды. Во втором запросе значения A и B меняются "
            "местами. Показываем относительный вес ответа «да» из двух вариантов "
            "по шкале 0–1000. При двух значениях от 600 пункт засчитан, при двух до "
            "400 включительно пропущен. Прочие результаты требуют сверки."
        )
        st.table(
            [{"Пункт": i, "Да = A": a, "Да = B": b} for i, (a, b) in enumerate(evidence.support, 1)]
        )
        st.caption("Qwen2.5-1.5B-Instruct · " + evidence.version)


def _calculation(correct: bool):
    st.subheader("Сверка с ключом")
    if correct:
        st.success("Число совпало с ключом.")
    else:
        st.warning("Число расходится с ключом.")


def _review(rubric: Rubric, text: str, correct: bool | None):
    from bpium_edu.core.config import UISettings
    from bpium_edu.services.coach import Review
    from bpium_edu.ui.client import APIClient, BackendUnavailable

    key = "coach_" + rubric.code
    digest = (rubric.digest(text), correct is None)
    if st.button("Проверить рассуждение на этом ПК", key="match_" + rubric.code, type="primary"):
        st.session_state.pop(key, None)
        try:
            settings = UISettings()
            if settings.backend_url.host not in ("127.0.0.1", "localhost", "::1"):
                st.warning("Разбор доступен только на локальном сервере.")
                return
            with st.spinner("Сверяем аргументы и вычисления с условиями задачи…"):
                result = APIClient(settings).request(
                    "POST",
                    "reasoning/review",
                    Review,
                    payload={"code": rubric.code, "text": text, "logic": correct is None},
                )
        except (ValidationError, BackendUnavailable) as exc:
            if isinstance(exc, BackendUnavailable) and exc.status_code == 422:
                st.warning("Разделите ответ на 1–24 предложения.")
            else:
                st.warning("Сервер разбора недоступен. Используйте самопроверку ниже.")
            return
        st.session_state[key] = (digest, result)
    saved = st.session_state.get(key)
    if not saved or saved[0] != digest:
        return
    report = saved[1]
    st.subheader("Проверка хода решения")
    if report.method == "e5_rules":
        st.caption("E5 подбирает цитаты и уточняющие вопросы. Шаги проверяются по правилам кейса.")
    else:
        st.caption("E5 сейчас недоступна или отключена. Работает проверка по правилам кейса.")
    statuses = [step.status for step in report.steps]
    if report.mistakes or "error" in statuses or "conflict" in statuses:
        if correct:
            st.warning("Число совпало, но в обосновании есть расхождения. Перепроверьте шаги ниже.")
        else:
            st.warning("Начните с первого расхождения. Исправьте объяснение и проверьте снова.")
    elif "unclear" in statuses:
        st.info("Часть шагов не удалось проверить. Дополните объяснение и повторите разбор.")
    elif correct is None:
        st.success("Нашлись аргументы по всем трём пунктам.")
    elif correct:
        st.success("По всем трём критериям найдены подтверждения. Итог совпал.")
    else:
        st.warning("Три шага подтверждены. Проверьте итоговое вычисление и единицы измерения.")
    for mistake in report.mistakes:
        st.error(f"Ошибка в записи «{mistake.equation}». Получается {mistake.expected}.")
    for i, step in enumerate(report.steps, 1):
        with st.container(border=True):
            st.markdown(f"**{i}. {step.title}**")
            if step.status == "supported":
                st.success("Есть подтверждение")
            elif step.status == "error":
                st.error("Расхождение с условием")
            elif step.status == "conflict":
                st.warning("Есть разные утверждения. Уточните, какое вы используете.")
            else:
                st.info("Недостаточно данных для вывода")
            if step.quote:
                if step.status == "unclear":
                    st.caption("Возможная связь по смыслу. Проверьте, о том ли речь.")
                st.text(step.quote)
            if step.other_quote and step.quote != step.other_quote:
                st.text(step.other_quote)
            if step.question:
                st.write(step.question)
            if step.status == "unclear":
                with st.expander("Как обосновать этот шаг"):
                    st.write(step.explanation)
            else:
                st.write(step.explanation)
    st.caption(
        "Разбор распознаёт типовые формулировки и простые равенства без скобок. "
        "Он может пропустить ошибку. Измените объяснение и проверьте снова."
    )


def _personal(case: BusinessCase, rubric: Rubric, local: bool):
    st.info(
        "Используйте только вымышленный пример. Не вводите личные данные или сведения компании."
    )
    with st.expander("Дополнительно · проверить свой расчёт", expanded=not local):
        amount = st.number_input(
            case.questions[2].prompt,
            value=None,
            step=1,
            min_value=-(10**9),
            max_value=10**9,
            key="amount_" + case.code,
        )
    text = st.text_area(
        "Как поступите и почему?",
        max_chars=1000,
        key="text_" + case.code,
        placeholder="Объясните выбор своими словами. По одному аргументу на строку.",
    )
    if len(text.strip()) < 10:
        st.caption(
            "От 10 до 1000 символов. "
            + ("Считать не нужно." if local else "Укажите расчёт для Colab.")
        )
        return
    if amount is None:
        if local:
            _review(rubric, text, None)
        else:
            st.info("Для эксперимента в Colab добавьте расчёт выше.")
        return
    answer = Solution(amount=amount, text=text)
    correct = answer.amount == case.questions[2].correct_value
    _calculation(correct)
    if local:
        _review(rubric, answer.text, correct)
    with st.expander("Разобрать расчёт и проверить себя без GPU"):
        st.write(case.questions[2].explanation)
        st.caption("Отметьте пункты, которые вы объяснили в ответе.")
        for i, criterion in enumerate(rubric.criteria):
            st.checkbox(criterion, key=f"check_{rubric.digest(answer.text)}_{i}")
    with st.expander("Дополнительный эксперимент с Qwen в Colab", expanded=not local):
        _colab(case, rubric, answer)


def _colab(case: BusinessCase, rubric: Rubric, answer: Solution):
    st.write(
        "Скопируйте строку в запрос ноутбука и выполните ячейки на бесплатном GPU. "
        "В Colab передаются только код кейса и ваше объяснение. Передача ручная."
    )
    st.code(
        json.dumps({"code": case.code, "text": answer.text}, ensure_ascii=False),
        language="json",
        wrap_lines=True,
    )
    st.link_button("Открыть проверку в Colab", COLAB)
    raw = st.text_area("JSON результата из Colab", max_chars=1200, key="packet_" + case.code)
    if not raw:
        return
    try:
        evidence = Evidence.model_validate_json(raw)
    except ValidationError:
        st.warning("Скопируйте строку JSON для одного объяснения из последней ячейки.")
        return
    if evidence.digest != rubric.digest(answer.text):
        st.warning("Результат относится к другому тексту или кейсу. Повторите проверку.")
        return
    _show(case, rubric, answer, evidence, None)


def reasoning(content: Path, *, local: bool = False):
    st.title("Разбор решения")
    st.caption("Тренировка · Оценка модели не записывается в профиль")
    course = BusinessCourse.model_validate_json((content / "business.json").read_bytes())
    rubrics = TypeAdapter(list[Rubric]).validate_json((content / "reasoning.json").read_bytes())
    cases = {case.title: case for case in course.topics}
    case = cases[st.selectbox("Бизнес-кейс", list(cases), key="reasoning_case")]
    rubric = next((item for item in rubrics if item.code == case.code), None)
    if rubric is None:
        st.info("Для этого кейса пока нет критериев разбора.")
        return
    mode = st.radio(
        "Что проверить",
        ["Примеры из Colab", "Своё решение"],
        index=1 if local else 0,
        horizontal=True,
        key="reasoning_mode",
    )
    try:
        captures = TypeAdapter(list[Evidence]).validate_json(
            (content / "reasoning-pilot.json").read_bytes()
        )
        pilot = evaluate(rubrics, captures)
    except (OSError, ValueError):
        pilot = None
        st.warning("Архив результатов недоступен или устарел. Можно проверить своё решение.")
    if pilot and mode == "Примеры из Colab":
        st.info(
            f"В эксперименте Qwen оставила на ручную сверку {pilot.deferred} из "
            f"{pilot.total} пунктов. Вывод модели часто зависит от порядка вариантов ответа."
        )
    if mode == "Своё решение":
        introduction(case)
        st.subheader(case.practice.decision)
        _personal(case, rubric, local)
        return
    with st.expander("Условия задачи"):
        st.write(case.body)
        st.link_button("Справка Bpium", str(case.source_url))
    st.write(case.questions[2].prompt)
    if pilot is None:
        return
    st.caption("Сохранённые ответы модели на вымышленных примерах · Tesla T4")
    example = rubric.examples[
        st.radio(
            "Пример",
            [0, 1, 2],
            horizontal=True,
            format_func=["Полный", "Частичный", "С ошибкой"].__getitem__,
        )
    ]
    st.write(f"**Ответ — {example.amount}**")
    st.write(example.text)
    evidence = pilot.packets[rubric.digest(example.text)]
    _show(case, rubric, example, evidence, example.expected)
