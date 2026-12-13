import subprocess
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from bpium_edu.api.app import create_app
from bpium_edu.core.config import Settings
from bpium_edu.repositories.postgres import PostgresRepository
from bpium_edu.services import semantic
from bpium_edu.services.e5 import ROOT
from scripts.evaluate_e5 import compare
from scripts.seed_content import content_id, seed
from tests.test_database import signup

requires_weights = pytest.mark.skipif(not semantic.installed(), reason="Local E5 not installed")
TEXT = (
    "По массе поместятся 20 палет вместо 24. На 92 палеты нужно пять рейсов. "
    "Надбавка 25% относится только к пятому рейсу."
)


def test_quote_selection_is_extractive_and_limited():
    report = semantic.align(
        "Один. Два! Три?", ["a", "b", "c"], lambda q, t: [[0, 0, 1], [0, 1, 0], [1, 0, 0]]
    )
    assert report.quotes == ("Три?", "Два!", "Один.")
    for invalid in ("Одна фраза.", "Много. " * 25):
        with pytest.raises(ValueError):
            semantic.align(invalid, ["a", "b", "c"])


def test_busy_timeout_and_release(monkeypatch):
    monkeypatch.setattr(semantic, "installed", lambda: True)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("worker", 8)

    monkeypatch.setattr(subprocess, "run", timeout)
    with semantic._LOCK, pytest.raises(semantic.ModelUnavailable):
        semantic.score(["a"], ["b"])
    with pytest.raises(semantic.ModelUnavailable):
        semantic.score(["a"], ["b"])
    assert not semantic._LOCK.locked()


def test_quote_api_validation_and_disabled_mode():
    url = "/api/v1/reasoning/passages"
    with TestClient(create_app(Settings(_env_file=None, api_token="test", ml_mode="colab"))) as c:
        payload = {"text": TEXT, "code": "biz-delivery"}
        assert c.post(url, json=payload).status_code == 401
        c.headers.update({"X-API-Key": "test"})
        assert c.post(url, json=payload).status_code == 503
        assert c.post(url, json=payload | {"code": "biz-unknown"}).status_code == 422
        assert c.post(url, json=payload | {"score": 4}).status_code == 422


@pytest.mark.integration
def test_search_fallback_and_access(db_client, database, monkeypatch):
    seed(database.owner)
    _, headers, _ = signup(db_client)
    monkeypatch.setattr(semantic, "installed", lambda: False)
    url = "/api/v1/materials/search"
    params = {"q": "серийный номер", "by_meaning": "true"}
    assert db_client.get(url, params=params).status_code == 401
    result = db_client.get(url, params=params, headers=headers).json()
    assert result["method"] == "lexical_fallback"
    assert result["fragments"][0]["topic_id"] == str(content_id("catalogs"))


@requires_weights
@pytest.mark.integration
def test_search_real_vectors(database, db_client):
    seed(database.owner)
    _, headers, user = signup(db_client)
    results = compare(PostgresRepository(database.settings), UUID(user["id"]))
    assert results["pilot"]["lexical"] == 15
    assert results["control"]["semantic"] >= 6
    response = db_client.get(
        "/api/v1/materials/search",
        params={"q": "Грузоподъёмность машины и вес палет", "by_meaning": "true", "limit": 3},
        headers=headers,
    )
    data = response.json()
    assert data["method"] == "e5_int8"
    assert str(content_id("biz-delivery")) in {f["topic_id"] for f in data["fragments"]}


@requires_weights
@pytest.mark.integration
@pytest.mark.ui
def test_search_ui_only_calls_e5_on_miss(live_db_api, db_client, database, monkeypatch):
    seed(database.owner)
    _, headers, _ = signup(db_client)
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20)
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Поиск").run()
    app.checkbox[0].check()
    app.text_input[0].set_value("серийный номер")
    app.button[0].click().run()
    assert not app.exception and not any("E5 ·" in x.value for x in app.caption)
    app.text_input[0].set_value("Грузоподъёмность машины и вес палет")
    app.button[0].click().run()
    assert not app.exception and any("E5 ·" in x.value for x in app.caption)
    assert any("Логистика" in x.value for x in app.subheader)


@requires_weights
@pytest.mark.ui
@pytest.mark.integration
def test_quotes_with_real_model_and_http(live_api, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Разбор решения").run()
    app.selectbox[0].set_value(next(v for v in app.selectbox[0].options if "Логистика" in v)).run()
    app.main.radio[0].set_value("Своё решение").run()
    app.number_input[0].set_value(94500)
    app.text_area[0].set_value(TEXT).run()
    app.button(key="match_biz-delivery").click().run()
    assert not app.exception and len(app.text) == 3
    assert all(t.value in TEXT for t in app.text)
    assert "25%" in app.text[2].value
    app.text_area[0].set_value(TEXT + " Поправка.").run()
    assert not app.text
