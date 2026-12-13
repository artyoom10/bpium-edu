from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.recommendation import Candidate, recommend
from scripts.seed_content import content_id, seed
from tests.test_database import signup

NOW = datetime(2026, 12, 13, tzinfo=UTC)
COURSE = str(content_id("bpium-business"))
URL = f"/api/v1/courses/{COURSE}/recommendation"


def fresh(skill=None, level=1):
    return Candidate(uuid4(), skill or uuid4(), level == 3, level - 1, 0, None, None)


def test_same_syllabus_different_history():
    a, b = fresh(), fresh()
    c = fresh(b.competency_id, 3)
    assert recommend([], NOW) is None
    assert recommend([a, b, c], NOW).item == a
    wrong = replace(c, attempts=1, score=0, last_at=NOW)
    assert recommend([a, b, wrong], NOW).item == b
    solved = replace(b, attempts=1, score=1, last_at=NOW)
    assert recommend([a, solved, wrong], NOW).item == wrong
    assert recommend([a, solved, c], NOW).item == c
    assert recommend([solved], NOW) is None


@pytest.mark.parametrize(("attempts", "days"), [(1, 7), (2, 2)])
def test_due_boundary_and_priority(attempts, days):
    item = replace(fresh(), attempts=attempts, score=1, last_at=NOW - timedelta(days=days))
    other = fresh()
    assert recommend([other, item], NOW - timedelta(seconds=1)).item == other
    assert recommend([other, item], NOW).item == item
    wrong = replace(other, attempts=1, score=0, last_at=NOW)
    assert recommend([item, wrong], NOW).item == wrong


@pytest.mark.integration
def test_recommendation_uses_only_current_users_latest_answers(database, db_client):
    seed(database.owner)
    _, headers, _ = signup(db_client)
    _, second, _ = signup(db_client)
    assert db_client.get(URL).status_code == 401
    assert (
        db_client.get(f"/api/v1/courses/{uuid4()}/recommendation", headers=headers).json() is None
    )

    def choice(user=headers):
        response = db_client.get(URL, headers=user)
        assert response.status_code == 200
        assert "correct_value" not in response.text and "correct_index" not in response.text
        return response.json()

    start = choice()
    assert start["topic"]["id"] == str(content_id("biz-purchase"))
    for index, key, answer, expected in [
        (2, "answer_value", 90000, 1),
        (0, "answer_index", 3, 2),
        (1, "answer_index", 1, 3),
        (2, "answer_value", 94500, 1),
    ]:
        task = content_id(f"biz-delivery-question-{index}")
        result = db_client.post(
            f"/api/v1/tasks/{task}/attempts",
            headers=headers,
            json={key: answer, "request_id": str(uuid4())},
        )
        assert result.status_code == 200
        step = choice()
        assert step["level"] == expected
        if answer != 94500:
            assert step["topic"]["id"] == str(content_id("biz-delivery"))
            assert "ошибка" in step["reason"] or "неверный" in step["reason"]
        else:
            assert step == start
    assert choice(second) == start


@pytest.mark.integration
@pytest.mark.ui
def test_recommendation_ui(live_db_api, database, db_client, monkeypatch):
    seed(database.owner)
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, _ = signup(db_client)
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py", default_timeout=20
    )
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Курсы").run()
    app.selectbox[0].set_value(COURSE).run()
    app.toggle[0].set_value(True).run()
    assert not app.exception and "Уровень 1" in app.info[0].value
    task = str(content_id("biz-purchase-question-0"))
    app.radio(key="answer_" + task).set_value(1)
    app.button(key="submit_" + task).click().run()
    assert app.success
    app.button(key="next_task").click().run()
    assert not app.exception and "Уровень 2" in app.info[0].value
    assert "верный ответ" in app.info[0].value
    app.toggle[0].set_value(False).run()
    assert not app.exception and len(app.selectbox) == 2
