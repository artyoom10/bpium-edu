import math
from pathlib import Path
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.business import BusinessCourse
from scripts.seed_content import content_id, seed
from tests.test_database import signup

ROOT = Path(__file__).resolve().parents[1]
COURSE = BusinessCourse.model_validate_json((ROOT / "content/business.json").read_bytes())
EXPECTED = {
    "biz-purchase": (1, 3, (480 - (210 - 12) - 190 - 8) * 1250),
    "biz-stock": (0, 2, 360 + 120 - 95 - 18 - (140 - 75 + 40) - 30),
    "biz-cash": (2, 0, 110000 + 70000 + 95000 - 15000),
    "biz-delivery": (3, 1, 4 * 18000 + (math.ceil(92 / min(24, 8400 // 420)) - 4) * 22500),
    "biz-margin": (1, 2, (160 - 10) * (3000 * 90 // 100 - 1800) - 18000 - 3000),
    "biz-returns": (0, 3, (24 + 16 - (800 + 200) * 2 // 100) * 900),
}


def test_keys_and_calculations():
    assert len(COURSE.topics) == len(EXPECTED) == len({t.code for t in COURSE.topics})
    assert len({q.prompt for t in COURSE.topics for q in t.questions}) == 18
    for case in COURSE.topics:
        assert case.source_url.host == "docs.bpium.ru"
        a, b, result = EXPECTED[case.code]
        assert case.check(a, b, result) == (True, True, True)
        assert not any(case.check((a + 1) % 4, (b + 1) % 4, result + 1))


@pytest.mark.ui
def test_guest_case_regrade_and_switch():
    app = AppTest.from_file(ROOT / "public_app.py", default_timeout=20).run()
    assert not app.exception
    assert "Закупки" in app.selectbox[0].value
    app.button[0].click().run()
    assert app.warning
    app.radio(key="biz-purchase_0").set_value(1)
    app.radio(key="biz-purchase_1").set_value(3)
    assert not app.number_input
    app.radio(key="biz-purchase_plan").set_value(115000)
    app.button[0].click().run()
    assert not app.exception
    assert "2 из 3" in app.subheader[-1].value
    app.radio(key="biz-purchase_plan").set_value(105000)
    app.button[0].click().run()
    assert "3 из 3" in app.subheader[-1].value
    app.selectbox[0].set_value(COURSE.topics[2].title).run()
    assert app.radio(key="biz-cash_plan").value is None
    assert "3 из 18" in app.get("progress")[0].proto.text


@pytest.mark.integration
def test_numeric_attempts_use_private_keys_and_history(database, db_client):
    seed(database.owner)
    _, headers, _ = signup(db_client)
    for code, (_, _, result) in EXPECTED.items():
        url = f"/api/v1/topics/{content_id(code)}/tasks"
        tasks = db_client.get(url, headers=headers).json()
        assert len(tasks) == 3 and tasks[2]["task_type"] == "numeric"
        assert not tasks[2]["options"] and "correct_value" not in tasks[2]
        endpoint = f"/api/v1/tasks/{tasks[2]['id']}/attempts"

        def send(endpoint=endpoint, **params):
            return db_client.post(endpoint, headers=headers, json=params)

        if code == "biz-purchase":
            for data in [
                {},
                {"answer_value": True},
                {"answer_index": 1},
                {"answer_value": 1.5},
                {"answer_value": result, "answer_index": 0},
            ]:
                assert send(**data, request_id=str(uuid4())).status_code == 422
            other = f"/api/v1/tasks/{tasks[0]['id']}/attempts"
            assert (
                db_client.post(
                    other, headers=headers, json={"answer_value": 1, "request_id": str(uuid4())}
                ).status_code
                == 422
            )
            wrong = send(answer_value=0, request_id=str(uuid4())).json()
            assert wrong["score"] == 0 and wrong["selected_option"] == "0"
        key = str(uuid4())
        answer = send(answer_value=result, request_id=key).json()
        assert answer["score"] == 1 and answer["correct_option"] == str(result)
        assert send(answer_value=result, request_id=key).json() == answer
        assert send(answer_value=result + 1, request_id=key).status_code == 422
    assert len(db_client.get("/api/v1/attempts", headers=headers).json()) == 7
    progress = db_client.get("/api/v1/progress", headers=headers).json()
    item = next(p for p in progress if p["competency_id"] == str(content_id("biz-purchase-skill")))
    assert item["mastery"] == pytest.approx(1 / 3) and item["attempts"] == 2


@pytest.mark.ui
@pytest.mark.integration
def test_business_course_ui(live_db_api, db_client, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, _ = signup(db_client)
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20)
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Курсы").run()
    app.selectbox[0].set_value(str(content_id("bpium-business"))).run()
    app.selectbox[1].set_value(str(content_id("biz-delivery"))).run()
    task = str(content_id("biz-delivery-question-2"))
    assert "пятым рейсом" in app.radio(key="plan_" + task).options[-1]
    app.radio(key="plan_" + task).set_value(94500)
    app.button(key="submit_" + task).click().run()
    assert not app.exception
    assert any("Результат: 1 из 1" in status.value for status in app.success)
    app.toggle(key="manual_" + task).set_value(True).run()
    app.number_input(key="answer_" + task).set_value(94500)
    app.button(key="submit_" + task).click().run()
    assert any("Результат: 1 из 1" in status.value for status in app.success)
    app.sidebar.radio[0].set_value("Мой прогресс").run()
    assert "минимальная стоимость" in app.expander[0].label
