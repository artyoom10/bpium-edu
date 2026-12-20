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
    app.button(key="lab_next").click().run()
    assert app.text_input(key="lab_config_manager").value == "dept.values[7][0].id"
    app.button(key="lab_grade").click().run()
    assert "Попробуйте ещё раз" in app.warning[-1].value
    app.button(key="lab_grade").click().run()
    assert "выхода" in app.warning[-1].value
    app.sidebar.radio[0].set_value("Обзор").run()
    assert app.button(key="learn_control").label == "Продолжить"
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


@pytest.mark.integration
def test_control_preview_and_personal_progress(live_db_api, db_client, monkeypatch):
    from tests.test_routing import GOOD

    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, _ = signup(db_client)
    app = AppTest.from_file(APP, default_timeout=15)
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.session_state["lab_graph"] = {
        "positions": {name: [0, 0] for name in ["start", *GOOD.links.values()]},
        "links": GOOD.links,
    }
    app.run().button(key="learn_control").click().run()
    for k in ("department", "manager", "target"):
        app.text_input(key="lab_config_" + k).set_value(getattr(GOOD, k))
    for k in ("rule", "shape"):
        app.selectbox(key="lab_config_" + k).set_value(getattr(GOOD, k))
    app.button(key="lab_run").click().run()
    for _ in range(3):
        app.button(key="lab_forward").click().run()
    assert "сотрудник 72" in app.success[0].value
    app.button(key="lab_repeat").click().run()
    assert "Повторная запись" in app.success[0].value
    app.button(key="lab_grade").click().run()
    assert len(app.success) == 2
    app.text_input(key="lab_config_target").set_value("dept.id").run()
    assert not app.success and not app.exception
    app.sidebar.radio[0].set_value("Обзор").run()
    assert app.button(key="learn_control").label == "Повторить"
