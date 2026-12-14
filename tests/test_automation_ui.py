from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.test_database import signup

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"
pytestmark = pytest.mark.ui


def test_practice_retry_path_and_editing(monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", "http://127.0.0.1:1")
    app = AppTest.from_file(APP, default_timeout=15).run()
    app.button(key="learn_catalog").click().run()
    app.main.radio[0].set_value("department").run()
    app.button(key="lab_check").click().run()
    assert app.success
    app.button(key="lab_next").click().run()
    for path in ["values", "values['4']"]:
        app.button(key="lab_pick_" + path).click().run()
    app.button(key="lab_check").click().run()
    assert app.warning and not app.success
    for path in ["values['4'][0]", "values['4'][0].recordId"]:
        app.button(key="lab_pick_" + path).click().run()
    app.button(key="lab_check").click().run()
    assert "второй" in app.success[0].value
    app.button(key="lab_next").click().run()
    for _ in range(2):
        app.text_input[0].set_value("dept.id").run()
        app.button(key="lab_check").click().run()
    assert app.error
    app.button(key="lab_retry").click().run()
    app.text_input[0].set_value("dept.values[7][0].id").run()
    app.button(key="lab_check").click().run()
    app.button(key="lab_next").click().run()
    app.main.radio[0].set_value('[{"id":"72"}]').run()
    app.button(key="lab_check").click().run()
    assert "сотрудник 72" in app.info[0].value
    app.button(key="lab_next").click().run()
    app.text_input[0].set_value("allValues[4][0].recordId").run()
    app.button(key="lab_check").click().run()
    assert app.success and not app.exception
    app.sidebar.radio[0].set_value("Обзор").run()
    assert app.button(key="learn_editing").label == "Повторить"
    app.button(key="learn_editing").click().run()
    assert app.text_input[0].value == "" and not app.success


@pytest.mark.integration
def test_progress_survives_new_browser_session(live_db_api, db_client, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, _ = signup(db_client)

    def fresh():
        app = AppTest.from_file(APP, default_timeout=15)
        app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
        return app.run()

    app = fresh()
    app.button(key="learn_department").click().run()
    app.text_input[0].set_value("values[4][0].recordId").run()
    app.button(key="lab_check").click().run()
    assert app.success
    assert fresh().button(key="learn_department").label == "Повторить"
