from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest

from scripts.seed_content import content_id, seed
from tests.test_database import signup

pytestmark = pytest.mark.integration


@pytest.fixture
def learning(database, db_client):
    seed(database.owner)
    _, headers, user = signup(db_client)
    return db_client, headers, user


def test_learning_cycle_persists_scores_and_isolates_users(learning):
    client, headers, user = learning
    course_id = content_id("bpium-foundation")
    topics = client.get(f"/api/v1/courses/{course_id}/topics", headers=headers).json()
    assert len(topics) == 3
    assert all(topic["body"] and topic["source_url"] for topic in topics)
    tasks = client.get(f"/api/v1/topics/{topics[0]['id']}/tasks", headers=headers).json()
    assert len(tasks) == 2
    assert all("correct_index" not in task and "explanation" not in task for task in tasks)
    first = {"answer_index": 0, "request_id": str(uuid4())}
    response = client.post(f"/api/v1/tasks/{tasks[0]['id']}/attempts", json=first, headers=headers)
    assert response.status_code == 200
    assert response.json()["score"] == 1
    assert response.json()["feedback"]
    second = {"answer_index": 0, "request_id": str(uuid4())}
    assert (
        client.post(
            f"/api/v1/tasks/{tasks[1]['id']}/attempts", json=second, headers=headers
        ).json()["score"]
        == 0
    )
    progress = client.get("/api/v1/progress", headers=headers).json()
    skill = next(row for row in progress if row["competency_id"] == tasks[0]["competency_id"])
    assert skill["mastery"] == 0.5 and skill["attempts"] == 2
    history = client.get("/api/v1/attempts", headers=headers).json()
    assert len(history) == 2 and history[0]["selected_option"]
    _, other_headers, _ = signup(client)
    assert client.get("/api/v1/attempts", headers=other_headers).json() == []
    assert all(
        row["attempts"] == 0 for row in client.get("/api/v1/progress", headers=other_headers).json()
    )


def test_duplicate_concurrent_submissions_are_idempotent(learning):
    client, headers, _ = learning
    task = content_id("catalogs-question-0")
    payload = {"answer_index": 0, "request_id": str(uuid4())}

    def submit():
        return client.post(f"/api/v1/tasks/{task}/attempts", json=payload, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda _: submit(), range(2)))
    assert [r.status_code for r in responses] == [200, 200]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert len(client.get("/api/v1/attempts", headers=headers).json()) == 1
    payload["answer_index"] = 1
    assert submit().status_code == 422


def test_latest_answer_replaces_score_and_concurrent_tasks_keep_progress(learning):
    client, headers, _ = learning
    tasks = [content_id(f"catalogs-question-{index}") for index in range(2)]

    def submit(pair):
        task, answer = pair
        return client.post(
            f"/api/v1/tasks/{task}/attempts",
            json={"answer_index": answer, "request_id": str(uuid4())},
            headers=headers,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(submit, zip(tasks, [0, 1], strict=True)))
    assert all(
        response.status_code == 200 and response.json()["score"] == 1 for response in responses
    )
    skill_id = str(content_id("catalogs-skill"))

    def progress():
        return next(
            row
            for row in client.get("/api/v1/progress", headers=headers).json()
            if row["competency_id"] == skill_id
        )

    assert progress()["mastery"] == 1 and progress()["attempts"] == 2
    assert submit((tasks[0], 1)).json()["score"] == 0
    assert progress()["mastery"] == 0.5 and progress()["attempts"] == 3


def test_invalid_and_unpublished_tasks_do_not_create_attempts(database, learning):
    client, headers, _ = learning
    task = content_id("catalogs-question-0")
    for answer in (-1, 7, True, "0"):
        response = client.post(
            f"/api/v1/tasks/{task}/attempts",
            json={"answer_index": answer, "request_id": str(uuid4())},
            headers=headers,
        )
        assert response.status_code == 422
    assert (
        client.post(
            f"/api/v1/tasks/{uuid4()}/attempts",
            json={"answer_index": 0, "request_id": str(uuid4())},
            headers=headers,
        ).status_code
        == 404
    )
    database.owner.execute("update tasks set verification_status='DRAFT' where id=%s", (task,))
    try:
        assert (
            client.post(
                f"/api/v1/tasks/{task}/attempts",
                json={"answer_index": 0, "request_id": str(uuid4())},
                headers=headers,
            ).status_code
            == 404
        )
    finally:
        database.owner.execute(
            "update tasks set verification_status='APPROVED' where id=%s", (task,)
        )
    assert client.get("/api/v1/attempts", headers=headers).json() == []
    with (
        psycopg.connect(database.settings.database_url.get_secret_value()) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("select * from private.answer_keys")


def test_admin_curriculum_create_update_archive(database, learning):
    client, headers, user = learning
    database.owner.execute("update private.accounts set role='admin' where id=%s", (user["id"],))
    payload = {"slug": "admin-" + uuid4().hex, "title": "Новый курс", "published": True}
    course = client.post("/api/v1/admin/courses", json=payload, headers=headers).json()
    payload["title"] = "Изменённый курс"
    response = client.put(f"/api/v1/admin/courses/{course['id']}", json=payload, headers=headers)
    assert response.status_code == 200 and response.json()["title"] == payload["title"]
    topic = {"course_id": course["id"], "title": "Тема", "position": 0, "published": True}
    assert client.post("/api/v1/admin/topics", json=topic, headers=headers).status_code == 422
    topic.update(
        body="Тестовый материал", source_url="https://docs.bpium.ru/docs", verified_at="2026-12-09"
    )
    response = client.post("/api/v1/admin/topics", json=topic, headers=headers)
    assert response.status_code == 201
    topic_id = response.json()["id"]
    topic["title"] = "Уточнённая тема"
    assert (
        client.put(f"/api/v1/admin/topics/{topic_id}", json=topic, headers=headers).status_code
        == 200
    )
    _, learner_headers, _ = signup(client)
    assert (
        len(client.get(f"/api/v1/courses/{course['id']}/topics", headers=learner_headers).json())
        == 1
    )
    assert (
        client.delete(f"/api/v1/admin/topics/{topic_id}", headers=learner_headers).status_code
        == 403
    )
    assert client.delete(f"/api/v1/admin/topics/{topic_id}", headers=headers).status_code == 204
    assert (
        client.get(f"/api/v1/courses/{course['id']}/topics", headers=learner_headers).json() == []
    )
    assert (
        client.delete(f"/api/v1/admin/courses/{course['id']}", headers=headers).status_code == 204
    )
