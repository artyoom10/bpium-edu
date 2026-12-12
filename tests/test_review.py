import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from streamlit.testing.v1 import AppTest

from tests.test_database import signup

pytestmark = pytest.mark.integration
API = "/api/v1/admin/reviews"
ROOT = Path(__file__).resolve().parents[1]
PILOT = json.loads((ROOT / "content/colab-pilot.json").read_text(encoding="utf-8"))


@pytest.fixture
def review_case(database, db_client):
    _, admin, user = signup(db_client)
    database.owner.execute("update private.accounts set role='admin' where id=%s", (user["id"],))
    _, learner, student = signup(db_client)
    case_id = uuid4().hex
    course = db_client.post(
        "/api/v1/admin/courses",
        headers=admin,
        json={"slug": "review-" + case_id, "title": "Review", "published": True},
    ).json()
    topic_data = dict(
        course_id=course["id"],
        title="Связи",
        body="Поле хранит ссылку на запись.",
        position=0,
        published=True,
        verified_at="2026-12-09",
        source_url=PILOT["samples"]["adapted"][0]["source"],
    )
    topic = db_client.post("/api/v1/admin/topics", headers=admin, json=topic_data).json()
    skill = database.owner.execute(
        "insert into competencies(topic_id,code,title) values (%s,%s,%s) returning id",
        (topic["id"], "review-" + case_id, case_id),
    ).fetchone()[0]
    try:
        targets = db_client.get(API + "/targets", headers=admin).json()
        target = next(item for item in targets if item["competency_id"] == str(skill))
        body = dict(
            competency_id=str(skill),
            material_hash=target["material_hash"],
            raw=PILOT["samples"]["adapted"][0]["raw"],
            model=PILOT["model"],
            revision=PILOT["revision"],
            prompt_version="bpium-mcq-v1",
            difficulty=1,
        )
        yield admin, learner, student, topic, body
    finally:
        database.owner.execute("update courses set published=false where id=%s", (course["id"],))


def reviewed(item):
    return {
        "expected": "DRAFT",
        "status": "REVIEWED",
        "note": "Ключ исправлен по источнику",
        "question": {**item["question"], "correct_index": 1},
    }


APPROVE = {"expected": "REVIEWED", "status": "APPROVED", "note": "Сверено по материалу"}


def test_moderation_and_grading_are_atomic(review_case, db_client, database):
    admin, learner, _, topic, body = review_case
    _, reviewer, actor = signup(db_client)
    database.owner.execute("update private.accounts set role='admin' where id=%s", (actor["id"],))
    url = f"/api/v1/topics/{topic['id']}/tasks"
    draft = db_client.post(API, headers=admin, json=body)
    assert draft.status_code == 201
    item = draft.json()
    assert item["status"] == "DRAFT" and item["original"]["correct_index"] == 2
    decision = API + "/" + item["id"] + "/decision"
    assert db_client.post(decision, headers=admin, json=APPROVE).status_code == 409
    assert (
        db_client.post(decision, headers=admin, json={**APPROVE, "expected": "DRAFT"}).status_code
        == 422
    )
    assert db_client.post(decision, headers=learner, json=reviewed(item)).status_code == 403
    result = db_client.post(decision, headers=admin, json=reviewed(item)).json()
    assert result["status"] == "REVIEWED" and result["original"] != result["question"]
    assert db_client.get(url, headers=learner).json() == []
    assert (
        db_client.post(
            decision, headers=admin, json={**APPROVE, "question": item["original"]}
        ).status_code
        == 422
    )

    def approve(headers):
        return db_client.post(decision, headers=headers, json=APPROVE)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(approve, [admin, reviewer]))
    assert sorted(r.status_code for r in results) == [200, 409]
    published = next(r.json() for r in results if r.status_code == 200)
    tasks = db_client.get(url, headers=learner).json()
    assert len(tasks) == 1 and tasks[0]["id"] == published["task_id"]
    assert "correct_index" not in tasks[0] and "explanation" not in tasks[0]
    answer = db_client.post(
        f"/api/v1/tasks/{tasks[0]['id']}/attempts",
        headers=learner,
        json={"answer_index": 1, "request_id": str(uuid4())},
    )
    assert answer.json()["score"] == 1

    def mastery():
        return next(
            x["mastery"]
            for x in db_client.get("/api/v1/progress", headers=learner).json()
            if x["competency_id"] == body["competency_id"]
        )

    assert mastery() == 1
    duplicate = db_client.post(API, headers=admin, json=body).json()
    other_url = API + "/" + duplicate["id"] + "/decision"
    assert db_client.post(other_url, headers=admin, json=reviewed(duplicate)).status_code == 200
    assert db_client.post(other_url, headers=admin, json=APPROVE).status_code == 409
    assert mastery() == 1
    other = db_client.post(API, headers=admin, json=body).json()
    other_url = API + "/" + other["id"] + "/decision"
    change = reviewed(other)
    change["question"]["prompt"] = "Что именно хранится в поле связи?"
    assert db_client.post(other_url, headers=admin, json=change).status_code == 200
    assert db_client.post(other_url, headers=admin, json=APPROVE).status_code == 200
    assert mastery() == 0.5


def test_rejection_and_material_changes_block_publication(review_case, database, db_client):
    admin, learner, _, topic, body = review_case
    item = db_client.post(API, headers=admin, json=body).json()
    decision = API + "/" + item["id"] + "/decision"
    assert db_client.post(decision, headers=admin, json=reviewed(item)).status_code == 200
    database.owner.execute("update topics set body='Новая версия' where id=%s", (topic["id"],))
    assert db_client.post(decision, headers=admin, json=APPROVE).status_code == 409
    assert db_client.post(API, headers=admin, json=body).status_code == 409
    rejection = {**APPROVE, "status": "REJECTED", "note": "Материал изменился"}
    assert db_client.post(decision, headers=admin, json=rejection).json()["status"] == "REJECTED"
    assert db_client.post(decision, headers=admin, json=APPROVE).status_code == 409
    assert db_client.get(f"/api/v1/topics/{topic['id']}/tasks", headers=learner).json() == []


def test_no_learner_or_unvalidated_draft_access(review_case, database, db_client):
    admin, learner, student, _, body = review_case
    assert db_client.get(API).status_code == 401
    assert db_client.get(API, headers=learner).status_code == 403
    assert db_client.post(API, headers=learner, json=body).status_code == 403
    for extra in ({"raw": "{}"}, {"status": "APPROVED"}, {"difficulty": True}):
        assert db_client.post(API, headers=admin, json={**body, **extra}).status_code == 422
    item = db_client.post(API, headers=admin, json=body).json()
    with psycopg.connect(database.settings.database_url.get_secret_value()) as conn:
        conn.execute("select set_config('app.user_id',%s,true)", (student["id"],))
        assert not conn.execute("select * from private.question_reviews").fetchall()
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute("update private.question_reviews set status='APPROVED'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute(
                "select private.decide_question(%s,'DRAFT','REJECTED','x',null)", (item["id"],)
            )


@pytest.mark.ui
def test_ui_review_real_qwen_output(live_db_api, review_case, monkeypatch, db_client):
    admin, learner, _, topic, body = review_case
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20)
    app.session_state["session_token"] = admin["Authorization"].removeprefix("Bearer ")

    def click(label):
        next(b for b in app.button if b.label == label).click().run()
        assert not app.exception

    def key():
        return next(n for n in app.number_input if n.label == "Номер верного варианта")

    app.run()
    app.sidebar.radio[0].set_value("Проверка заданий").run()
    app.selectbox[0].set_value(body["competency_id"]).run()
    app.selectbox[1].set_value("adapted · relations-0").run()
    assert app.text_area[0].value == body["raw"]
    click("Добавить в черновики")
    assert "Черновик сохранён" in app.success[0].value
    app.radio[0].set_value("Черновики").run()
    assert key().value == 3
    key().set_value(2)
    app.text_input[-1].set_value("Исправлен ключ")
    click("Завершить проверку")
    assert any("подтвердите сверку" in w.value for w in app.warning)
    app.checkbox[0].check()
    click("Завершить проверку")
    assert "Проверка сохранена" in app.success[0].value
    app.radio[0].set_value("Проверены").run()
    assert key().disabled and key().value == 2
    app.text_input[-1].set_value("Проверены варианты и ключ")
    app.checkbox[0].check()
    click("Опубликовать задание")
    assert "опубликовано" in app.success[0].value
    tasks = db_client.get(f"/api/v1/topics/{topic['id']}/tasks", headers=learner).json()
    assert len(tasks) == 1
