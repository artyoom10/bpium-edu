"""The local practice map and the department-approval workshop."""

import json
from pathlib import Path
from uuid import uuid4

import streamlit as st

from bpium_edu.domain.automation import (
    LESSONS,
    Answer,
    Skill,
    Submission,
    Verdict,
    branches,
    check,
    context,
    inspect_path,
)
from bpium_edu.ui.client import APIClient
from bpium_edu.ui.routing import editor
from bpium_edu.ui.theme import _art

COURSE = {s: (lesson.title, lesson.summary) for s, lesson in LESSONS.items()} | {
    "control": ("Сборка сценария", "Соедините блоки и проверьте, кому уйдёт заявка.")
}

CHOICES = {
    "catalog": {
        "applicant": "В профиле секретаря, который оформляет заявку",
        "department": "В поле «Руководитель» каталога «Подразделения»",
        "request": "В каждой заявке, вводить вручную",
    },
    "write": {s: s for s in ['"72"', '{"id":"72"}', '[{"id":"72"}]', '[{"recordId":"72"}]']},
}
BRIEF = (
    "Секретарь оформляет заявки за разные отделы. Направьте каждую заявку "
    "действующему руководителю её подразделения. Если получатель неоднозначен, "
    "передайте заявку на уточнение."
)
BASE = "https://docs.bpium.ru/docs/bpium-setup/processes/"
RECORDS = BASE + "components/deistviya-s-dannymi/"
SOURCES = {
    "department": BASE + "events/datachanged",
    "editing": BASE + "events/datachanged",
    "manager": RECORDS + "getrecord",
    "write": RECORDS + "editrecord",
}
ss = st.session_state


def _open(skill: str = "") -> None:
    ss.section = "Закупки" if skill else "Обзор"
    if skill:
        feedback = ss.get("lab_feedback_" + skill, [])
        if feedback and (feedback[-1][1].passed or len(feedback) >= 2):
            _retry(skill)
        ss.lab_skill = skill


def progress(client: APIClient | None, token: str | None) -> dict:
    if token and client:
        return client.request("GET", "automation/attempts", dict, token=token)
    return ss.get("lab_guest", {})


def skill_map(client: APIClient | None = None, token: str | None = None, *, profile=False) -> None:
    stats = progress(client, token)
    if not profile:
        st.html(_art(Path(__file__).with_name("banner.html").read_text(encoding="utf-8")))
    passed = {s for s in COURSE if stats.get(s, {}).get("passed")}
    total = len(COURSE)
    st.html(
        '<div class="edu-row"><strong>Карта навыков</strong>'
        f"<span>Выполнено {len(passed)} из {total}</span></div>"
    )
    st.progress(len(passed) / total)
    if not token:
        st.caption("Тренировка в этой сессии. Войдите перед началом, чтобы сохранить результаты.")
    current = next((s for s in COURSE if s not in passed), None)
    for i, (skill, (title, summary)) in enumerate(COURSE.items(), 1):
        tries = stats.get(skill, {}).get("tries", 0)
        state = "passed" if skill in passed else "active" if skill == current else "new"
        label = (
            "Готово" if state == "passed" else "Следующий шаг" if state == "active" else "Практика"
        )
        suffix = f" · Попыток {tries}" if tries else ""
        with st.container(key="skillrow_" + skill):
            text, button = st.columns([4, 1], vertical_alignment="center")
            text.html(
                f'<div class="lesson {state}"><b>{i:02}</b><div>'
                f"<small>{label}{suffix}</small><strong>{title}</strong>"
                f"<span>{summary}</span></div></div>"
            )
            button.button(
                "Повторить" if skill in passed else "Продолжить" if tries else "Начать",
                key="learn_" + skill,
                type="primary" if skill == current else "secondary",
                on_click=_open,
                args=(skill,),
                width="stretch",
            )
    if len(passed) == total:
        st.success("Все упражнения выполнены. Можно повторить любой шаг.")


def _assign(key: str, path: str) -> None:
    ss[key] = path


def _expression(skill: Skill, source: dict) -> str:
    key = "lab_expr_" + skill
    saved = "lab_draft_" + skill
    if key not in ss:
        ss[key] = ss.get(saved, "")
    path = st.text_input(
        "Путь к значению", key=key, max_chars=180, placeholder="Введите путь или выберите поле ниже"
    )
    ss[saved] = path
    result = inspect_path(source, path) if path else None
    if result and result.error:
        st.caption(result.error)
    elif result:
        st.caption("Получено · " + result.kind)
        st.code(json.dumps(result.value, ensure_ascii=False), language="json", wrap_lines=True)
    if skill == "department" or st.toggle("Помочь собрать путь", key="lab_help_" + skill):
        tree = branches(result.value, path.strip()) if result and not result.error else {}
        if tree or not path:
            st.caption("Выберите следующий элемент" if path else "Выберите переменную события")
        with st.container(horizontal=True):
            for name, destination in (tree if path else branches(source)).items():
                st.button(
                    name, key="lab_pick_" + destination, on_click=_assign, args=(key, destination)
                )
            if path:
                st.button("С начала", key="lab_clear", on_click=_assign, args=(key, ""))
    return path.strip()


def _retry(skill: Skill):
    ss.pop("lab_feedback_" + skill, None)
    ss.pop("lab_draft_" + skill, None)
    ss.pop("lab_expr_" + skill, None)
    ss.pop("lab_choice_" + skill, None)


def _submit(skill: Skill, value: str, client: APIClient | None, token: str | None) -> None:
    answer = Answer(skill=skill, value=value)
    if token and client:
        pending = ss.get("lab_pending")
        if not pending or pending.skill != skill or pending.value != value:
            pending = Submission(**answer.model_dump(), request_id=uuid4())
            ss.lab_pending = pending
        result = client.request(
            "POST",
            "automation/attempts",
            Verdict,
            payload=pending.model_dump(mode="json"),
            token=token,
        )
        del ss.lab_pending
    else:
        result = check(answer)
        stats = ss.setdefault("lab_guest", {}).setdefault(skill, {"tries": 0, "passed": False})
        stats["tries"] += 1
        stats["passed"] |= result.passed
    feedback = ss.setdefault("lab_feedback_" + skill, [])
    feedback.append((value, result))


def workshop(client: APIClient | None = None, token: str | None = None) -> None:
    skill = ss.get("lab_skill", "catalog")
    index = list(COURSE).index(skill)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button("Карта навыков", on_click=_open, icon=":material/arrow_back:")
        st.caption(f"Закупки  /  Практика {index + 1} из {len(COURSE)}")
    st.title(COURSE[skill][0])
    st.html(f'<div class="brief"><strong>Задача заказчика. </strong>{BRIEF}</div>')
    if skill == "control":
        editor(client, token)
        return
    lesson = LESSONS[skill]
    feedback = ss.get("lab_feedback_" + skill, [])
    finished = bool(feedback and (feedback[-1][1].passed or len(feedback) >= 2))
    source = context(skill)
    left, right = st.columns([1, 1.22], gap="medium")
    with left:
        if skill == "catalog":
            st.subheader("Как сейчас")
            st.write(
                "Секретарь находит отдел в справочнике, вручную выбирает "
                "сотрудника и меняет статус. После замены руководителя "
                "заявки иногда уходят прежнему согласующему."
            )
            st.markdown("**Заявка № 501**  \nСканер штрихкодов · Склад  \nАвтор · Секретарь офиса")
            st.table(
                [
                    {"Отдел": "Склад", "Руководитель": "Сотрудник 72"},
                    {"Отдел": "Продажи", "Руководитель": "Сотрудник 93"},
                ]
            )
        else:
            st.subheader("Входные данные")
            if skill in {"manager", "write"}:
                st.caption("Карточка подразделения · переменная dept")
                st.code(json.dumps({"dept": source["dept"]}, indent=2, ensure_ascii=False), "json")
                with st.expander("Исходное событие"):
                    st.json(context("department"))
            else:
                st.caption(
                    "Изменение поля в карточке"
                    if skill == "editing"
                    else "Заявка № 501 · после создания"
                )
                st.code(json.dumps(source, indent=2, ensure_ascii=False), "json", wrap_lines=True)
            st.markdown(f"[Справка Bpium по этому шагу]({SOURCES[skill]})")
    with right, st.container(key="question_lab"):
        st.subheader(lesson.question)
        if not finished:
            if feedback:
                st.warning(feedback[-1][1].hint)
            if skill in CHOICES:
                opts = CHOICES[skill]
                value = st.radio(
                    "Ваш вариант",
                    list(opts),
                    format_func=opts.get,
                    index=None,
                    key="lab_choice_" + skill,
                    label_visibility="collapsed",
                )
            else:
                st.caption("Ожидается · " + lesson.expected)
                value = _expression(skill, source)
            if st.button(
                "Проверить ещё раз" if feedback else "Проверить",
                type="primary",
                key="lab_check",
                disabled=not value,
            ):
                _submit(skill, value, client, token)
                st.rerun()
        else:
            value, result = feedback[-1]
            st.caption("Ваш ответ")
            st.code(CHOICES.get(skill, {}).get(value, value), language=None, wrap_lines=True)
            if result.passed:
                st.success("Верно со второй попытки" if len(feedback) > 1 else "Верно")
            else:
                st.error("Пока не получилось. Разберём этот шаг.")
            st.write(result.explanation)
            if skill == "write" and result.passed:
                st.info("Заявка № 501 · Согласующий — сотрудник 72 · На согласовании")
            with st.container(horizontal=True):
                if result.passed:
                    st.button(
                        "Следующий шаг",
                        key="lab_next",
                        type="primary",
                        on_click=_open,
                        args=(list(COURSE)[index + 1],),
                    )
                st.button("Решить заново", key="lab_retry", on_click=_retry, args=(skill,))
        st.caption(
            "Результат сохраняется в профиле." if token else "Учебная сессия без записи в профиль."
        )
