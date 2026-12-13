"""Show formative rubric results without trusting a client-supplied course grade."""

import json
from pathlib import Path

import streamlit as st
from pydantic import TypeAdapter, ValidationError

from bpium_edu.domain.business import BusinessCase, BusinessCourse
from bpium_edu.domain.reasoning import Evidence, Rubric, Solution, assess, evaluate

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


def _find_quotes(rubric: Rubric, answer: Solution):
    from bpium_edu.core.config import UISettings
    from bpium_edu.schemas.search import Alignment
    from bpium_edu.ui.client import APIClient, BackendUnavailable

    st.subheader("Где в решении объяснён каждый шаг?")
    st.caption(
        "Разделите ответ на 2–24 предложения. E5 подберёт к каждому критерию "
        "близкую фразу из вашего текста. Даже ошибочная фраза может оказаться близкой."
    )
    key = "matches_" + rubric.code
    digest = rubric.digest(answer.text)
    if st.button("Найти фразы на этом ПК", key="match_" + rubric.code):
        st.session_state.pop(key, None)
        try:
            settings = UISettings()
            if settings.backend_url.host not in ("127.0.0.1", "localhost", "::1"):
                st.warning("Поиск фраз доступен только на локальном сервере.")
                return
            with st.spinner("E5 сопоставляет текст с критериями…"):
                result = APIClient(settings).request(
                    "POST",
                    "reasoning/passages",
                    Alignment,
                    payload={"code": rubric.code, "text": answer.text},
                )
        except (ValidationError, BackendUnavailable) as exc:
            if isinstance(exc, BackendUnavailable) and exc.status_code == 422:
                st.warning("Нужно от двух до 24 предложений. Разделите их точкой или переносом.")
            else:
                st.warning("Локальная модель недоступна или занята. Используйте самопроверку.")
            return
        st.session_state[key] = (digest, result.quotes)
    saved = st.session_state.get(key)
    if saved and saved[0] == digest:
        for i, (criterion, quote) in enumerate(zip(rubric.criteria, saved[1], strict=True), 1):
            with st.container(border=True):
                st.write(f"**{i}.** {criterion}")
                st.caption("Ближайшее предложение")
                st.text(quote)
        st.caption("Сравните смысл и числа. Если шаг пропущен, добавьте его и повторите поиск.")


def _personal(case: BusinessCase, rubric: Rubric, local: bool):
    st.info(
        "Используйте только вымышленный пример. Не вводите личные данные или сведения компании."
    )
    amount = st.number_input(
        "Ваш расчёт",
        value=None,
        step=1,
        min_value=-(10**9),
        max_value=10**9,
        key="amount_" + case.code,
    )
    text = st.text_area("Как вы получили результат?", max_chars=1000, key="text_" + case.code)
    if amount is None or len(text.strip()) < 10:
        st.caption("Укажите целое число и напишите объяснение длиной от 10 до 1000 символов.")
        return
    answer = Solution(amount=amount, text=text)
    _calculation(answer.amount == case.questions[2].correct_value)
    with st.expander("Разобрать расчёт и проверить себя без GPU"):
        st.write(case.questions[2].explanation)
        st.caption("Отметьте пункты, которые вы объяснили в ответе.")
        for i, criterion in enumerate(rubric.criteria):
            st.checkbox(criterion, key=f"check_{rubric.digest(answer.text)}_{i}")
    if local:
        _find_quotes(rubric, answer)
    st.subheader("Анализ объяснения в Colab")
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
    case = cases[st.selectbox("Бизнес-кейс", list(cases))]
    rubric = next((item for item in rubrics if item.code == case.code), None)
    if rubric is None:
        st.info("Для этого кейса пока нет критериев разбора.")
        return
    mode = st.radio("Что проверить", ["Примеры из Colab", "Своё решение"], horizontal=True)
    try:
        captures = TypeAdapter(list[Evidence]).validate_json(
            (content / "reasoning-pilot.json").read_bytes()
        )
        pilot = evaluate(rubrics, captures)
    except (OSError, ValueError):
        pilot = None
        st.warning("Архив результатов недоступен или устарел. Можно проверить своё решение.")
    if pilot:
        st.info(
            f"В эксперименте Qwen оставила на ручную сверку {pilot.deferred} из "
            f"{pilot.total} пунктов. Вывод модели часто зависит от порядка вариантов ответа."
        )
    with st.expander("Условия задачи", expanded=mode == "Своё решение"):
        st.write(case.body)
        st.link_button("Справка Bpium", str(case.source_url))
    st.write(case.questions[2].prompt)
    if mode == "Своё решение":
        _personal(case, rubric, local)
        return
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
