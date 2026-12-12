"""Community Cloud preview. Only reads versioned public course and experiment files."""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from bpium_edu.ui.experiment import experiment  # noqa: E402
from bpium_edu.ui.guest import guest  # noqa: E402

st.set_page_config(page_title="Bpium Edu · Практикум", page_icon="📘", layout="centered")
with st.sidebar:
    st.title("Bpium Edu")
    st.caption("Учебный проект · КГЭУ")
    page = st.radio("Раздел", ["Практикум", "Эксперимент Qwen"])
    st.divider()
    st.write("В гостевой версии доступны вводный курс и разбор результатов модели.")
    st.link_button("Код и тесты на GitHub", "https://github.com/artyoom10/bpium-edu")

if page == "Практикум":
    guest(ROOT / "content" / "foundation.json")
else:
    experiment(ROOT / "content" / "colab-pilot.json")
