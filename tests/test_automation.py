from uuid import UUID, uuid4

import pytest

from bpium_edu.domain.automation import Answer, check, context, inspect_path
from bpium_edu.repositories.postgres import PostgresRepository
from tests.test_database import signup

URL = "/api/v1/automation/attempts"


@pytest.mark.parametrize(
    "path", ["values['4'][0].recordId", "values[\"4\"][0]['recordId']", "values[4][0].recordId"]
)
def test_dynamic_path(path):
    assert check(Answer(skill="department", value=path)).passed
    assert inspect_path(context("department"), path).value == "31"


@pytest.mark.parametrize(
    "path",
    [
        "",
        "values['4']",
        "values['4'][0]",
        "values['4'][1].recordId",
        "31",
        "values['4'][0].recordTitle",
        "user.id",
        "recordId",
        "allValues[4][0].recordId",
        "values[-1]",
        "values.__class__",
        "values[4].pop()",
        "user.id + 1",
        "values[4][0].recordId;",
    ],
)
def test_invalid_department(path):
    assert not check(Answer(skill="department", value=path)).passed


def test_training():
    for skill, right, wrong in [
        ("catalog", "department", "applicant"),
        ("manager", "dept.values['7'][0].id", "dept.id"),
        ("write", '[{"id":"72"}]', '"72"'),
        ("editing", "allValues[4][0].recordId", "values[4][0].recordId"),
    ]:
        assert check(Answer(skill=skill, value=right)).passed
        assert not check(Answer(skill=skill, value=wrong)).passed
    assert inspect_path(context("department"), "values[4]").kind == "Массив"
    assert not check(Answer(skill="write", value='[{"id":"72"},{"id":"93"}]')).passed


@pytest.mark.integration
def test_progress_is_private_and_replay_safe(db_client, database):
    _, h, _ = signup(db_client)
    _, other, user = signup(db_client)
    payload = dict(skill="department", value="values[4][0].recordId", request_id=str(uuid4()))
    assert db_client.post(URL, json=payload).status_code == 401
    assert db_client.post(URL, json=payload | {"passed": True}, headers=h).status_code == 422
    for _ in range(2):
        assert db_client.post(URL, json=payload, headers=h).json()["passed"]
    assert db_client.post(URL, json=payload | {"value": "user.id"}, headers=h).status_code == 409
    assert db_client.get(URL, headers=h).json() == {"department": {"passed": True, "tries": 1}}
    assert db_client.get(URL, headers=other).json() == {}
    with PostgresRepository(database.settings).connection(UUID(user["id"])) as conn:
        assert not conn.execute("select * from automation_attempts").fetchall()
