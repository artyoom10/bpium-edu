import json
from pathlib import Path
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from scripts.seed_content import content_id, seed
from tests.test_database import signup

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[1]


def test_retrieval_pilot_with_provenance(database, db_client):
    seed(database.owner)
    _, headers, _ = signup(db_client)
    cases = json.loads((ROOT / "content/retrieval-eval.json").read_text(encoding="utf-8"))["cases"]
    for case in cases:
        response = db_client.get(
            "/api/v1/materials/search", params={"q": case["query"], "limit": 3}, headers=headers
        )
        assert response.status_code == 200
        assert response.json()["method"] == "postgres_fts_ru"
        fragments = response.json()["fragments"]
        if case["topic"] is None:
            assert fragments == [], case
        else:
            assert str(content_id(case["topic"])) in {f["topic_id"] for f in fragments}, case
            for fragment in fragments:
                assert 0 < len(fragment["content"]) <= 700
                assert len(fragment["content_sha256"]) == 64
                assert fragment["source_url"].startswith("https://docs.bpium.ru/")
                assert fragment["verified_at"] and fragment["rank"] > 0


def test_search_updates_index_and_hides_unpublished_materials(database, db_client):
    _, headers, user = signup(db_client)
    database.owner.execute("update private.accounts set role='admin' where id=%s", (user["id"],))
    course = db_client.post(
        "/api/v1/admin/courses",
        headers=headers,
        json={"slug": "search-" + uuid4().hex, "title": "Search check", "published": True},
    ).json()
    marker = "searchmarker" + uuid4().hex
    payload = {
        "course_id": course["id"],
        "title": "Материал поиска",
        "position": 0,
        "body": marker,
        "source_url": "https://docs.bpium.ru/docs",
        "verified_at": "2026-12-09",
        "published": False,
    }
    topic = db_client.post("/api/v1/admin/topics", headers=headers, json=payload).json()
    _, learner_headers, _ = signup(db_client)

    def search(query):
        return db_client.get(
            "/api/v1/materials/search", params={"q": query}, headers=learner_headers
        ).json()["fragments"]

    assert search(marker) == []
    payload["published"] = True
    assert (
        db_client.put(
            f"/api/v1/admin/topics/{topic['id']}", headers=headers, json=payload
        ).status_code
        == 200
    )
    first = search(marker)
    assert len(first) == 1
    assert search(marker.upper()) == first
    assert search("-" + marker) == []
    second_marker = "changedmarker" + uuid4().hex
    payload["body"] = second_marker
    assert (
        db_client.put(
            f"/api/v1/admin/topics/{topic['id']}", headers=headers, json=payload
        ).status_code
        == 200
    )
    assert search(marker) == []
    updated = search(second_marker)
    assert updated[0]["content_sha256"] != first[0]["content_sha256"]
    assert (
        db_client.delete(f"/api/v1/admin/courses/{course['id']}", headers=headers).status_code
        == 204
    )
    assert search(second_marker) == []


def test_search_validation_and_bounded_chunks(database, db_client):
    assert db_client.get("/api/v1/materials/search", params={"q": "поле"}).status_code == 401
    _, headers, _ = signup(db_client)
    for params in ({"q": "x"}, {"q": "x" * 301}, {"q": "поле", "limit": 11}):
        assert (
            db_client.get("/api/v1/materials/search", params=params, headers=headers).status_code
            == 422
        )
    for query in ("   ", "!!!", "' ; DROP TABLE topics; --"):
        assert (
            db_client.get(
                "/api/v1/materials/search", params={"q": query}, headers=headers
            ).status_code
            == 200
        )
    rows = database.owner.execute(
        "select content from private.split_material(%s)", ("a" * 1501 + "\n\nвторой абзац",)
    ).fetchall()
    assert all(0 < len(row[0]) <= 700 for row in rows)
    assert "".join(row[0] for row in rows) == "a" * 1501 + "второй абзац"


@pytest.mark.ui
def test_ui_search_real_api(live_db_api, db_client, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, _ = signup(db_client)
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20)
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Поиск").run()
    app.text_input[0].set_value("обязательное поле")
    app.button[0].click().run()
    assert not app.exception
    assert any(item.value == "Поля и обязательность" for item in app.subheader)
    app.text_input[0].set_value("фотосинтез хлоропласта")
    app.button[0].click().run()
    assert not app.exception
    assert any("Подходящих фрагментов нет" in item.value for item in app.info)
