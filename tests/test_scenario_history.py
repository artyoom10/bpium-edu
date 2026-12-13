from pathlib import Path
from uuid import UUID, uuid4

import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.scenario import exercise
from bpium_edu.repositories.postgres import PostgresRepository
from tests.test_database import signup

URL = "/api/v1/scenarios/purchase/attempts"
pytestmark = pytest.mark.integration


def test_private_server_evaluation(db_client, database):
    _, headers, _ = signup(db_client)
    _, second, user = signup(db_client)
    graph = exercise("repair")
    request = {"mode": "repair", "graph": graph.model_dump(), "request_id": str(uuid4())}
    assert db_client.get(URL).status_code == 401
    assert db_client.post(URL, json=request).status_code == 401
    for extra in [{"score": 8}, {"mode": "fake"}, {"graph": {"nodes": []}}]:
        assert db_client.post(URL, headers=headers, json=request | extra).status_code == 422
    saved = db_client.post(URL, headers=headers, json=request)
    assert saved.status_code == 200
    assert saved.json()["score"] == 6 and len(saved.json()["checks"]) == 8
    assert db_client.post(URL, headers=headers, json=request).json() == saved.json()
    graph.outgoing("gate")[0].operator = ">="
    request["graph"] = graph.model_dump()
    assert db_client.post(URL, headers=headers, json=request).status_code == 409
    request["request_id"] = str(uuid4())
    assert db_client.post(URL, headers=headers, json=request).json()["score"] == 8
    history = db_client.get(URL, headers=headers).json()
    assert [r["score"] for r in history] == [8, 6]
    assert history[1] == saved.json()
    assert db_client.get(URL, headers=second).json() == []
    with PostgresRepository(database.settings).connection(UUID(user["id"])) as conn:
        assert conn.execute("select id from scenario_attempts").fetchall() == []


@pytest.mark.ui
def test_saved_diagram_in_history(live_db_api, db_client, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, _ = signup(db_client)
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py", default_timeout=20
    )
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Конструктор").run()
    app.button(key="flow_repair_check").click().run()
    app.button(key="flow_repair_save").click().run()
    assert not app.exception and any("6 из 8" in s.value for s in app.success)
    app.sidebar.radio[0].set_value("Мой прогресс").run()
    assert not app.exception
    assert any("6/8" in e.label for e in app.expander)
    assert "gate -> a" in app.get("graphviz_chart")[0].proto.spec
