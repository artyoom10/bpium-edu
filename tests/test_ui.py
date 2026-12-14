from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


@pytest.mark.ui
def test_archived_experiment_can_be_demonstrated_offline(monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", "http://127.0.0.1:1")
    app = AppTest.from_file(APP_PATH, default_timeout=10).run()
    app.sidebar.radio[0].set_value("Эксперимент Qwen").run()
    assert not app.exception
    assert "вариант 3" in app.warning[0].value
    assert len(app.code) == 2 and app.code[0].value != app.code[1].value
    app.radio[0].set_value("Множественный выбор").run()
    assert not app.exception
    assert "нет точного ответа" in app.warning[0].value
    assert all("множество выбора" in block.value for block in app.code)


@pytest.mark.ui
def test_overview_explains_current_scope():
    app = AppTest.from_file(APP_PATH, default_timeout=10).run()
    assert not app.exception
    assert len([b for b in app.button if b.key.startswith("start_biz-")]) == 6
    assert any("Карта навыков" in x.proto.body for x in app.get("html"))
    assert any("Кто согласует заявку?" in x.proto.body for x in app.get("html"))
    assert app.button(key="learn_department").label == "Начать"
    assert "Конструктор" in app.sidebar.radio[0].options


@pytest.mark.ui
@pytest.mark.integration
def test_status_page_real_api(live_api, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    app = AppTest.from_file(APP_PATH, default_timeout=10).run()
    app.sidebar.radio[0].set_value("Состояние системы").run()
    assert not app.exception
    assert app.success[0].value == "FastAPI доступен"
    assert "не подключено" in app.info[0].value
    app.button[0].click().run()
    assert not app.exception


@pytest.mark.ui
def test_unavailable_backend_does_not_crash(monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("BPIUM_REQUEST_TIMEOUT_SECONDS", "0.1")
    app = AppTest.from_file(APP_PATH, default_timeout=10).run()
    app.sidebar.radio[0].set_value("Состояние системы").run()
    assert not app.exception
    assert app.warning
    assert not app.success
