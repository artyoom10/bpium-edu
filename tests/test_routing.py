from uuid import uuid4

import pytest

from bpium_edu.domain.routing import CASES, Plan, grade, run, structure
from tests.test_database import signup

GOOD = Plan(
    links={"start": "read", "read": "gate", "yes": "assign", "no": "review"},
    department="values['4'][0].recordId",
    manager="dept.values['7'][0].id",
    rule="one",
    target="recordId",
    shape="array",
)


def test_swapped_outputs_same_result_and_replay():
    inverse = GOOD.model_copy(
        update={"rule": "except_one", "links": GOOD.links | {"yes": "review", "no": "assign"}}
    )
    for plan in [GOOD, inverse]:
        assert grade(plan).score == 4
        for case in CASES:
            result = run(plan, case)
            assert result.correct
            assert result.before != result.after and result.before.status == "Новая"
            assert result.after.employee == ([{"id": case.expected}] if case.expected else [])
            again = run(plan, case, result.after)
            assert again.correct and not again.changed
            assert again.after == result.after


@pytest.mark.parametrize(
    "changes",
    [
        {"rule": "any"},
        {"rule": "except_one"},
        {"shape": "id"},
        {"target": "dept.id"},
        {"department": "values[4]"},
        {"department": "user.id"},
        {"manager": "dept.id"},
        {"manager": "dept.values[7][0]"},
        {"manager": "user.id"},
        {"department": "31"},
        {"links": {}},
        {"links": GOOD.links | {"yes": "review"}},
        {"links": GOOD.links | {"read": "read"}},
        {"links": GOOD.links | {"start": "gate"}},
    ],
)
def test_bad_plan_cannot_pass(changes):
    plan = GOOD.model_copy(update=changes)
    assert grade(plan).score < 4
    if "links" in changes:
        assert structure(plan)
        assert not run(plan, CASES[0]).changed


@pytest.mark.integration
def test_control_endpoint(db_client):
    _, h, _ = signup(db_client)
    url = "/api/v1/automation/control"
    data = {"request_id": str(uuid4()), "plan": GOOD.model_dump()}
    assert db_client.post(url, json=data).status_code == 401
    assert db_client.post(url, headers=h, json=data | {"score": 4}).status_code == 422
    assert db_client.post(url, headers=h, json=data).json()["score"] == 4
    data["plan"]["links"] = dict(reversed(list(GOOD.links.items())))
    assert db_client.post(url, headers=h, json=data).json()["score"] == 4
    data["plan"]["manager"] = "user.id"
    assert db_client.post(url, headers=h, json=data).status_code == 409
    assert db_client.get("/api/v1/automation/attempts", headers=h).json()["control"] == {
        "passed": True,
        "tries": 1,
    }
