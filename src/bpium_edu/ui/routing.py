"""Visual editor, step-through preview and independent checks for procurement."""

from pathlib import Path
from uuid import uuid4

import streamlit as st
from pydantic import ValidationError

from bpium_edu.core.config import UISettings
from bpium_edu.domain.routing import CASES, LABELS, Control, Plan, Report, Trace, grade, run
from bpium_edu.services.guidance import Suggestion
from bpium_edu.ui.client import APIClient, BackendUnavailable

ss = st.session_state
BOARD = st.components.v2.component(
    "bpium_route",
    html="""
    <div class="board"><div class="palette"></div><div class="notice" role="status"></div>
    <div class="canvas"><svg aria-hidden="true"><defs>
    <marker id="tip" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">
    <path d="M0 0 L6 3 L0 6Z" fill="#356de1"/></marker></defs></svg></div></div>""",
    css=Path(__file__).with_name("route.css").read_text(encoding="utf-8"),
    js=Path(__file__).with_name("route.js").read_text(encoding="utf-8"),
)
RULES = {
    "": "Выберите условие",
    "any": "Есть хотя бы один",
    "one": "Ровно один",
    "except_one": "Ни одного или больше одного",
}
SHAPES = {
    "": "Выберите формат",
    "id": "Строка ID",
    "array": "Массив объектов с id",
    "object": "Один объект с id",
}
INITIAL = {"positions": {"start": [0, 40]}, "links": {}, "mobile": False}


def _sync() -> None:
    raw = ss.lab_board.graph
    if not isinstance(raw, dict):
        return
    points, edges = raw.get("positions"), raw.get("links")
    if not isinstance(points, dict) or not isinstance(edges, dict):
        return
    positions = {
        k: v
        for k, v in points.items()
        if k in LABELS
        and isinstance(v, list)
        and len(v) == 2
        and all(type(n) in (float, int) and 0 <= n <= 100 for n in v)
    }
    if "start" not in positions:
        return
    ports = {"start": "start", "read": "read", "yes": "gate", "no": "gate"}
    links = {
        k: v
        for k, v in edges.items()
        if ports.get(k) in positions and isinstance(v, str) and v in positions and v != "start"
    }
    old = ss.get("lab_graph", INITIAL)
    history = ss.setdefault("lab_history", {"previous": [], "next": []})
    prev, later = history["previous"], history["next"]
    if raw.get("action") == "undo" and prev:
        later.append(old)
        ss.lab_graph = prev.pop()
    elif raw.get("action") == "redo" and later:
        prev.append(old)
        ss.lab_graph = later.pop()
    else:
        prev.append(old)
        del prev[:-30]
        later.clear()
        ss.lab_graph = {"positions": positions, "links": links, "mobile": raw.get("mobile") is True}


def _settings(links: dict) -> Plan:
    def field(name: str, label: str, options: dict | None = None):
        key = "lab_config_" + name
        if key not in ss:
            ss[key] = ss.get("lab_saved_" + name, ss.get("lab_draft_" + name, ""))
        if options:
            value = st.selectbox(label, list(options), format_func=options.get, key=key)
        else:
            value = st.text_input(label, key=key, max_chars=180, placeholder="Путь к значению")
        ss["lab_saved_" + name] = value
        return value.strip()

    left, right = st.columns(2)
    with left:
        department = field("department", "ID отдела из события")
        manager = field("manager", "ID руководителя из dept")
        target = field("target", "ID заявки для изменения")
    with right:
        rule = field("rule", "Ветка «Да» · действующие руководители", RULES)
        shape = field("shape", "Формат записи в поле «Согласующий»", SHAPES)
        st.caption(
            "Блок чтения сам проверяет связь и исключает удалённых сотрудников. "
            "Если отдел не найден или связь неоднозначна, список пуст."
        )
    return Plan(
        links=links, department=department, manager=manager, rule=rule, shape=shape, target=target
    )


def _step(delta: int) -> None:
    ss.lab_step += delta


def _preview(plan: Plan, index: int) -> str:
    case = CASES[index]
    if ss.get("lab_example") != (plan, index):
        ss.lab_example = (plan, index)
        ss.lab_step = 0
        ss.pop("lab_trace", None)
    trace: Trace | None = ss.get("lab_trace")
    with st.container(horizontal=True):
        if st.button("Запустить по шагам", key="lab_run", icon=":material/play_arrow:"):
            trace = ss.lab_trace = run(plan, case)
            ss.lab_step = 0
        if trace:
            st.button(
                "Назад", key="lab_back", on_click=_step, args=(-1,), disabled=ss.lab_step == 0
            )
            st.button(
                "Далее",
                key="lab_forward",
                on_click=_step,
                args=(1,),
                disabled=ss.lab_step == len(trace.steps) - 1,
            )
            if (
                ss.lab_step == len(trace.steps) - 1
                and trace.correct
                and st.button("Повторить событие", key="lab_repeat")
            ):
                trace = ss.lab_trace = run(plan, case, trace.after)
                ss.lab_step = len(trace.steps) - 1
    if not trace:
        return ""
    pos = ss.lab_step
    node, message = trace.steps[pos]
    done = pos == len(trace.steps) - 1
    st.markdown(f"**{pos + 1} / {len(trace.steps)} · {LABELS[node]}**")
    display = st.success if done and trace.correct else st.warning if done else st.info
    display(message)
    rows = []
    for title, record in [
        ("До запуска", trace.before),
        ("Сейчас", trace.after if done else trace.before),
    ]:
        rows.append(
            {
                "Заявка № " + record.number: title,
                "Статус": record.status,
                "Согласующий": ", ".join(p["id"] for p in record.employee) or "—",
                "Причина": record.reason or "—",
            }
        )
    st.table(rows)
    return node


def _check(plan: Plan, client: APIClient | None, token: str | None) -> Report:
    if token and client:
        pending = ss.get("lab_control_pending")
        if not pending or pending.plan != plan:
            pending = ss.lab_control_pending = Control(plan=plan, request_id=uuid4())
        report = client.request(
            "POST",
            "automation/control",
            Report,
            payload=pending.model_dump(mode="json"),
            token=token,
        )
        del ss.lab_control_pending
    else:
        report = grade(plan)
        stats = ss.setdefault("lab_guest", {}).setdefault("control", {"tries": 0, "passed": False})
        stats["tries"] += 1
        stats["passed"] |= report.score == len(report.checks)
    return report


def _help(client: APIClient | None) -> None:
    with st.expander("Подобрать подсказку по смыслу · E5"):
        st.caption(
            "Поиск по шести темам закупок. Близость текстов не показывает "
            "правильность решения. На посторонний вопрос результаты могут не подойти."
        )
        q = st.text_input(
            "Вопрос по сценарию",
            key="lab_question",
            max_chars=260,
            placeholder="Что делать, если у отдела два начальника?",
        ).strip()
        if st.button("Найти подсказку", key="lab_ask", disabled=len(q) < 4):
            ss.pop("lab_hints", None)
            try:
                api = client or APIClient(UISettings())
                with st.spinner("Сравниваем вопрос с темами на этом ПК…"):
                    results = api.request(
                        "POST", "automation/hints", list[Suggestion], payload={"question": q}
                    )
                ss.lab_hints = (q, results)
            except (BackendUnavailable, ValidationError):
                st.warning(
                    "Поиск E5 недоступен. Проверьте API и локальную модель. "
                    "Сборка и пробный запуск остаются доступны."
                )
        if (saved := ss.get("lab_hints")) and saved[0] == q:
            for result in saved[1]:
                st.markdown(f"**{result.topic}** · сходство {result.similarity:.3f}")
                st.write(result.hint)


def editor(client: APIClient | None, token: str | None) -> None:
    graph = ss.get("lab_graph", INITIAL)
    board = st.empty()
    _help(client)
    with st.container(border=True):
        st.subheader("Настройки блоков")
        index = st.selectbox(
            "Пробная заявка",
            range(len(CASES)),
            format_func=lambda i: CASES[i].title,
            key="lab_case",
        )
        with st.expander("Посмотреть событие и справочник отделов"):
            data = CASES[index].data()
            dept = data.pop("dept")
            a, b = st.columns(2)
            a.caption("Событие создания · поле 4 связывает заявку с отделом")
            a.json(data)
            b.caption("Карточка в каталоге 11 · в поле 7 указаны руководители")
            b.json({"dept": dept})
        plan = _settings(graph["links"])
        highlight = _preview(plan, index)
    with board.container():
        BOARD(
            key="lab_board",
            data={
                "labels": LABELS,
                "graph": graph,
                "highlight": highlight,
                "history": ss.get("lab_history", {"previous": [], "next": []}),
            },
            default={"graph": INITIAL},
            on_graph_change=_sync,
        )
    st.subheader("Контрольный запуск")
    st.caption(
        "Проверим на других записях, включая повтор события. "
        + ("Результат сохранится в профиле." if token else "Результат виден в этой сессии.")
    )
    if ss.get("lab_graded") != plan:
        ss.pop("lab_report", None)
    if st.button("Проверить схему", type="primary", key="lab_grade"):
        ss.lab_report = _check(plan, client, token)
        ss.lab_graded = plan
        ss.lab_tries = ss.get("lab_tries", 0) + 1
    if report := ss.get("lab_report"):
        st.markdown(
            f"**Выполнено {report.score} из {len(report.checks)}** · "
            f"Контрольных запусков — {report.trials}"
        )
        for label, ok in report.checks.items():
            st.write(("✅ " if ok else "◻️ ") + label)
        if all(report.checks.values()):
            st.success("Заявки направлены верно. Повтор события не изменил запись.")
        elif ss.lab_tries == 1:
            st.warning(report.hint + " Попробуйте ещё раз.")
        else:
            st.warning(report.detail or report.hint)
