"""Local assets for the learning workspace, no font or image downloads."""

import re
from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from bpium_edu.domain.business import BusinessCourse

ICONS = {
    "purchase": "M2 4h3l3 12h11l3-9H6 M11 20a1 1 0 1 1-2 0a1 1 0 1 1 2 0 M1"
    "9 20a1 1 0 1 1-2 0a1 1 0 1 1 2 0 M14 4v7m-3-3 3 3 3-3",
    "stock": "M2 21V8l10-5 10 5v13H2 M6 21V10h12v11 M6 14h12 M6 17.5h12",
    "cash": "M5 3h10l4 4v14H5Z M14 3v5h5 M9 17v-3m3 3v-6m3 6v-4",
    "delivery": "M2 17V5h13v12H9m-5 0H2m13-9h4l3 5v4h-2m-5 0h1 M9 17a2.5 2."
    "5 0 1 1-5 0a2.5 2.5 0 1 1 5 0 M21 17a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0",
    "margin": "M3 19V4m0 15h18 M6 14l5-5 3 3 7-8m-6 0h6v6",
    "returns": "M4 8l8-5 8 5-8 5-8-5v7m8-2v8l8-5V8 M8 5l8 5 M2 19h6m-3-3-3 3 3 3",
}
CARDS = {
    "purchase": ("Закупки", "Что засчитать поставщику после замены брака?", "#215cdf", "#e7efff"),
    "stock": ("Склад", "Можно ли обещать товар, пока он в пути?", "#087b75", "#dcf6ef"),
    "cash": ("Финансы", "Как отличить новый платёж от дубля в выписке?", "#7040c9", "#f0eaff"),
    "delivery": (
        "Логистика",
        "Хватит ли места в машине, если есть лимит по весу?",
        "#c25710",
        "#fff0df",
    ),
    "margin": ("Продажи", "Как возврат товара влияет на прибыль по заказу?", "#126993", "#e0f3ff"),
    "returns": ("Возвраты", "Когда поставщик должен компенсировать брак?", "#ae3b70", "#ffe9f3"),
}
NAV = [
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "M3 7h18v13H3z M9 7V4h6v3 M3 12h18 M12 11v3",
    "M9 3h6v5H9z M3 16h6v5H3z M15 16h6v5h-6z M6 16v-4h12v4 M12 8v4",
    "M3 4h18v13H9l-5 4v-4H3z M8 10l3 3 5-6",
    "M4 3h16v18H4z M8 8h8 M8 12h6 M8 16h4",
    "M2 5q5-2 10 1 5-3 10-1v14q-5-2-10 1-5-3-10-1z M12 6v14",
    "M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15l6 6",
    ICONS["margin"],
    "M12 2l2 7 7 2-7 2-2 7-2-7-7-2 7-2z M20 3v4m-2-2h4",
    "M16 8a4 4 0 1 1-8 0a4 4 0 1 1 8 0 M4 21q0-6 8-6t8 6",
    "M4 7h4m4 0h8M4 17h9m4 0h3 M12 7a2 2 0 1 1-4 0a2 2 0 1 1 4 0 M17 17a2 2"
    " 0 1 1-4 0a2 2 0 1 1 4 0",
    "M4 4h16v16H4z M8 12l3 3 6-7",
    "M2 13h5l3-9 4 16 3-7h5",
]


def icon(path, size=24):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        f'stroke-linejoin="round" stroke-linecap="round"><path d="{path}"/></svg>'
    )


def _art(markup: str, color: str = "black") -> str:
    # st.html filters inline SVG. Use standalone image elements with local data.
    def image(match):
        svg = match[0].replace("currentColor", color)
        if "xmlns=" not in svg:
            svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
        return f'<img alt="" src="data:image/svg+xml,{quote(svg)}">'

    return re.sub(r"<svg .*?</svg>", image, markup, flags=re.DOTALL)


def theme(public=False):
    css = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")
    indices = [1, 2, 3, 5, 8] if public else range(len(NAV))
    for i, index in enumerate(indices, 1):
        data = quote(icon(NAV[index]))
        css += (
            f'[data-testid="stSidebar"] [role=radiogroup] > div:nth-child({i}) label'
            f'{{--nav-icon:url("data:image/svg+xml,{data}");}}'
        )
    st.html(f"<style>{css}</style>")
    with st.sidebar:
        st.html(
            _art(
                '<div class="brand"><svg width="37" height="37" viewBox="0 0 36 36">'
                '<rect width="36" height="36" rx="11" fill="#255ad8"/>'
                '<path fill="white" d="M8 11l10-5 10 5-10 5z"/>'
                '<path d="M8 17l10 5 10-5M8 23l10 5 10-5" fill="none" stroke="#fff" '
                'stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"/>'
                "</svg><div>Bpium <span>Edu</span></div></div>"
            )
        )


def _start(title: str) -> None:
    st.session_state["section"] = "Бизнес-кейсы"
    st.session_state["selected_case"] = title


def overview():
    topics = BusinessCourse.bundled().topics
    active = {t.code: st.session_state.get("quiz_" + t.code) for t in topics}
    completed = sum(1 for q in active.values() if q and q.finished)
    st.html(_art(Path(__file__).with_name("banner.html").read_text(encoding="utf-8")))
    st.html(
        '<div class="edu-row"><strong>Выберите бизнес-ситуацию</strong>'
        f"<span>В этой сессии пройдено {completed} из {len(topics)}</span></div>"
    )
    for offset in range(0, len(topics), 3):
        for column, case in zip(st.columns(3), topics[offset : offset + 3], strict=True):
            slug = case.code.removeprefix("biz-")
            title, story, ink, bg = CARDS[slug]
            quiz = active[case.code]
            status, verb = "3 вопроса", "Начать"
            if quiz and quiz.finished:
                status, verb = f"Верно {quiz.score} из 3", "Результат"
            elif quiz and (quiz.results or quiz.first_miss is not None):
                status, verb = f"Вопрос {quiz.step + 1} из 3", "Продолжить"
            done = "done" if quiz and quiz.finished else ""
            with column.container(key="tile_" + slug):
                st.html(
                    f'<div class="tile-head"><div class="edu-icon" style="color:{ink};'
                    f'background:{bg}">{_art(icon(ICONS[slug], 26), ink)}</div>'
                    f'<span class="edu-state {done}">{status}</span></div>'
                    f'<div class="edu-title">{escape(title)}</div>'
                    f'<div class="edu-desc">{escape(story)}</div>'
                )
                st.button(
                    verb,
                    key="start_" + case.code,
                    width="stretch",
                    icon=":material/arrow_forward:",
                    icon_position="right",
                    on_click=_start,
                    args=(case.title,),
                )
    st.caption("Чтобы сохранять попытки в профиле, войдите и выберите раздел «Курсы».")
