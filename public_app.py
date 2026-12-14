"""Community Cloud preview. Only reads versioned public course and experiment files."""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from bpium_edu.ui.business import business  # noqa: E402
from bpium_edu.ui.experiment import experiment  # noqa: E402
from bpium_edu.ui.guest import guest  # noqa: E402
from bpium_edu.ui.reasoning import reasoning  # noqa: E402
from bpium_edu.ui.scenario import scenario  # noqa: E402
from bpium_edu.ui.theme import theme  # noqa: E402

st.set_page_config(page_title="Bpium Edu · Практикум", page_icon="📘", layout="centered")
theme(public=True)
with st.sidebar:
    st.caption("Учебный проект · КГЭУ")
    page = st.radio(
        "Раздел", ["Бизнес-кейсы", "Конструктор", "Разбор решения", "Практикум", "Эксперимент Qwen"]
    )
    st.divider()
    st.write("Начните с бизнес-задачи или проверьте базовые знания в практикуме.")
    st.link_button("Код и тесты на GitHub", "https://github.com/artyoom10/bpium-edu")

if page == "Бизнес-кейсы":
    business(ROOT / "content" / "business.json")
elif page == "Конструктор":
    scenario()
elif page == "Разбор решения":
    reasoning(ROOT / "content")
elif page == "Практикум":
    guest(ROOT / "content" / "foundation.json")
else:
    experiment(ROOT / "content" / "colab-pilot.json")
