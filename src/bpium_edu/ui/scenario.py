"""Offline purchasing editor with optional submission to a learner profile."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import uuid4

import streamlit as st

from bpium_edu.domain.scenario import KINDS, Edge, Graph, Node, evaluate, exercise, simulate
from bpium_edu.schemas.scenario import ScenarioAttempt

if TYPE_CHECKING:
    from bpium_edu.ui.client import APIClient

ATTEMPTS = "scenarios/purchase/attempts"

MODES = {
    "repair": ("Исправить ошибку", "Найдите сумму, для которой нарушена маршрутизация.", "gate"),
    "fill": ("Заполнить пропуски", "Задайте тип и формулу переменной «Сумма».", "total"),
    "configure": ("Настроить действия", "Назначьте статус заявки в каждом действии.", "a"),
    "order": ("Восстановить порядок", "Исправьте переходы из начала и расчёта.", "start"),
    "connect": ("Соединить ветви", "Настройте обе исходящие линии шлюза.", "gate"),
    "build": ("Собрать с нуля", "Добавьте четыре блока и настройте все переходы.", "start"),
}
TITLES = {
    "start": "Начало процесса",
    "total": "Назначение переменных",
    "gate": "Шлюз ИЛИ",
    "a": "Изменить запись · А",
    "b": "Изменить запись · Б",
    "end": "Конец процесса",
}
BASE = "https://docs.bpium.ru/docs/bpium-setup/processes/components/"
SOURCES = {
    "start": "sistemnye/nachalo-processa",
    "end": "sistemnye/konec-processa",
    "assign": "deistviya/setvariables",
    "edit": "deistviya-s-dannymi/editrecord",
    "gateway": "sistemnye/shlyuz-ili-uslovnoe-vetvlenie",
}
STATUSES = {None: "Не задан", "director": "На согласование директору", "buyer": "Закупщику"}
FORMULAS = {
    None: "Не задана",
    "goods": "Товары",
    "freight": "Доставка",
    "delivered": "Товары + доставка",
}
TYPES = {None: "Не задан", "text": "Текст", "number": "Число"}


def diagram(graph: Graph, active: str) -> str:
    lines = [
        "digraph approval {",
        'graph [bgcolor="transparent" ranksep=0.36 nodesep=0.25]',
        'node [fontname="Arial" fontsize=12 fontcolor="#0f3045" style="rounded,filled" '
        'shape=box color="#7c9fb4" fillcolor="#ecf6fb" margin="0.14,0.10"]',
        'edge [fontname="Arial" fontsize=11 color="#618395" fontcolor="#4482a6" arrowsize=0.7]',
    ]
    for n in graph.nodes:
        label = TITLES[n.id]
        if n.kind == "assign":
            label += f"\\n{FORMULAS[n.formula]} · {TYPES[n.value_type]}"
        if n.kind == "edit":
            label += "\\n" + STATUSES[n.status]
        shape = {"start": "oval", "end": "oval", "gateway": "diamond"}.get(n.kind, "box")
        highlight = 'fillcolor="#ffecb3" color="#bc7700" penwidth=2' if n.id == active else ""
        lines.append(f'{n.id} [label="{label}" shape={shape} {highlight}]')
    for edge in graph.edges:
        label = ""
        if edge.source == "gate":
            value = "?" if edge.limit is None else str(edge.limit)
            label = f"Сумма {edge.operator or '?'} {value}"
        lines.append(f'{edge.source} -> {edge.target} [label="{label}"]')
    return "\n".join([*lines, "}"])


def _pick(title, labels, value, key):
    choices = list(labels)
    return st.selectbox(title, choices, choices.index(value), format_func=labels.get, key=key)


def _properties(graph: Graph, node: Node, key: str) -> None:
    if node.kind == "assign":
        node.value_type = _pick("Тип суммы", TYPES, node.value_type, key + "_type")
        node.formula = _pick("Формула", FORMULAS, node.formula, key + "_formula")
    if node.kind == "edit":
        node.status = _pick("Статус заявки", STATUSES, node.status, key + "_status")
    if node.kind == "end":
        st.caption("После завершения переходов нет.")
        return
    targets = {None: "Нет связи", **{n.id: TITLES[n.id] for n in graph.nodes}}
    old = {e.id: e for e in graph.outgoing(node.id)}
    slots = {
        "start": ["first"],
        "total": ["next"],
        "gate": ["high", "low"],
        "a": ["finish-a"],
        "b": ["finish-b"],
    }
    updated = []
    for i, slot in enumerate(slots[node.id], 1):
        edge = old.get(slot)
        prefix = key + "_" + slot
        title = f"Линия {i}" if node.id == "gate" else "Следующий блок"
        target = _pick(title, targets, edge.target if edge else None, prefix)
        if target is None:
            continue
        new = Edge(id=slot, source=node.id, target=target)
        if node.id == "gate":
            left, right = st.columns([2, 3])
            ops = {None: "—", ">=": "≥", ">": ">", "<": "<", "<=": "≤"}
            with left:
                new.operator = _pick("Сумма", ops, edge.operator if edge else None, prefix + "_op")
            with right:
                new.limit = st.number_input(
                    "Порог, ₽",
                    0,
                    10**9,
                    value=edge.limit if edge else None,
                    step=1,
                    key=prefix + "_limit",
                )
        updated.append(new)
    graph.edges = [e for e in graph.edges if e.source != node.id] + updated
    graph.edges.sort(key=lambda e: e.id)


def _report(graph: Graph):
    checks = evaluate(graph)
    passed = sum(checks.values())
    st.progress(passed / len(checks), text=f"Выполнено критериев — {passed} из {len(checks)}")
    if all(checks.values()):
        st.success("Обе ветви настроены верно, включая порог согласования.")
    for label, ok in checks.items():
        st.write(("✓ " if ok else "✗ ") + label)
    st.subheader("Контрольные заявки")
    st.table(
        [
            {
                "Товары, ₽": goods,
                "Доставка, ₽": 5000,
                "Итого, ₽": goods + 5000,
                "По схеме": STATUSES.get(simulate(graph, goods, 5000)) or "—",
                "Нужно": STATUSES[expected],
            }
            for goods, expected in [(94999, "buyer"), (95000, "director"), (95001, "director")]
        ]
    )
    st.caption("«Не задан» означает, что однозначный статус по схеме получить нельзя.")


def scenario(client: APIClient | None = None, token: str | None = None) -> None:
    st.title("Согласование закупки")
    st.caption("Конструктор · Учебная схема без доступа к рабочему Bpium")
    st.write(
        "В заявке указаны стоимость товаров и доставка в целых рублях. "
        "Сложите их и измените статус заявки. От 100 000 ₽ включительно её согласует "
        "директор, остальные заявки получает закупщик. После смены статуса завершите процесс."
    )
    mode = st.selectbox(
        "Упражнение", list(MODES), format_func=lambda k: MODES[k][0], key="flow_mode"
    )
    _, instruction, default = MODES[mode]
    st.info(instruction)
    key = f"flow_{mode}_"
    if key + "graph" not in st.session_state:
        st.session_state[key + "graph"] = exercise(mode)
    graph = st.session_state[key + "graph"]
    if mode == "build":
        present = {n.id for n in graph.nodes}
        if missing := [name for name in KINDS if name not in present]:
            cols = st.columns(len(missing))
            for col, name in zip(cols, missing, strict=True):
                if col.button("+ " + TITLES[name], key=key + "add_" + name):
                    graph.nodes.append(Node(id=name, kind=KINDS[name]))
                    st.rerun()
    canvas, panel = st.columns([3, 2])
    with panel:
        choices = {n.id: TITLES[n.id] for n in graph.nodes}
        active = _pick("Свойства блока", choices, default, key + "active")
        node = graph.node(active)
        _properties(graph, node, key + active)
        st.link_button("Справка Bpium", BASE + SOURCES[node.kind])
    with canvas, st.container(horizontal_alignment="center"):
        st.graphviz_chart(diagram(graph, active), width=460)
        st.caption("Выбранный блок выделен жёлтым. Измените его в панели свойств.")
    review, hint, reset = st.columns(3)
    if reset.button("Сбросить", key=key + "reset"):
        for name in list(st.session_state):
            if name.startswith(key):
                del st.session_state[name]
        st.rerun()
    if hint.button("Подсказка", key=key + "hint"):
        st.info(
            "Проверьте товары на 95 000 ₽ и доставку на 5 000 ₽. "
            "Ровно одна линия должна привести к директору."
        )
    snapshot = graph.model_dump_json()
    if review.button("Проверить", type="primary", key=key + "check"):
        if st.session_state.get(key + "checked") != snapshot:
            st.session_state[key + "request"] = str(uuid4())
        st.session_state[key + "checked"] = snapshot
    if st.session_state.get(key + "checked") == snapshot:
        _report(graph)
        if client and token and st.button("Отправить в мой профиль", key=key + "save"):
            result = client.request(
                "POST",
                ATTEMPTS,
                ScenarioAttempt,
                token=token,
                payload={
                    "mode": mode,
                    "graph": graph.model_dump(),
                    "request_id": st.session_state.setdefault(key + "request", str(uuid4())),
                },
            )
            st.success(
                f"Схема сохранена. Оценка сервера — {result.score} из 8. "
                "История доступна в разделе «Мой прогресс»."
            )
        st.download_button(
            "Скачать схему", graph.model_dump_json(indent=2), "purchase.json", "application/json"
        )
    st.caption(
        "Черновики хранятся в текущей сессии. Формат JSON учебный. "
        "Свойства платформы сверх справки — UNVERIFIED. Сверено 13.12.2026."
    )


def scenario_history(client: APIClient, token: str) -> None:
    st.subheader("Согласование закупки")
    page = st.number_input("Страница схем", min_value=1, max_value=1001, value=1)
    rows = client.request(
        "GET", f"{ATTEMPTS}?offset={(page - 1) * 10}", list[ScenarioAttempt], token=token
    )
    if not rows:
        st.caption("На этой странице пока нет отправленных схем.")
    for row in rows:
        with st.expander(f"{row.score}/8 · {MODES[row.mode][0]} · {row.created_at.isoformat()}"):
            st.graphviz_chart(diagram(row.graph, ""), width=460)
            for label, ok in row.checks.items():
                st.write(("✓ " if ok else "✗ ") + label)
            st.download_button(
                "Скачать схему",
                row.graph.model_dump_json(indent=2),
                "purchase.json",
                "application/json",
                key=f"flow_get_{row.id}",
            )
