"""Exercise the file exchange without claiming GPU inference."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.services.colab import PUBLIC_MATERIALS, ColabResult
from scripts.seed_content import content_id
from tests.test_database import signup

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = json.loads((ROOT / "content/colab-fields-v2.json").read_text(encoding="utf-8"))
NOTEBOOK = json.loads((ROOT / "notebooks/Bpium_Edu_Generate.ipynb").read_text(encoding="utf-8"))
CELLS = {
    c["id"]: compile("".join(c["source"]), c["id"], "exec")
    for c in NOTEBOOK["cells"]
    if c["cell_type"] == "code"
}


def exchange(job):
    namespace = {"MODEL": CAPTURE["model"], "VERSION": CAPTURE["revision"]}
    with patch("builtins.input", return_value=job):
        exec(CELLS["job"], namespace)
    namespace.update(generated_job=job, raw=CAPTURE["raw"])
    exec(CELLS["pack"], namespace)
    return namespace


def test_colab_job_uses_only_public_text_and_rejects_stale_output():
    course = json.loads((ROOT / "content/foundation.json").read_text(encoding="utf-8"))
    assert all(not c.get("outputs") for c in NOTEBOOK["cells"])
    for topic in course["topics"]:
        code = topic["code"]
        job = f"{code}:5:{PUBLIC_MATERIALS[code]}"
        scope = exchange(job)
        public = scope["topics"][code]
        assert public == dict(title=topic["title"], body=topic["body"], source=topic["source_url"])
        prompt = str(scope["messages"])
        assert topic["body"] in scope["messages"][1]["content"]
        assert "Поиск ошибки" in prompt and job not in prompt
        assert all(q["prompt"] not in prompt for q in topic["questions"])
        for bad in [job + "x", job.replace(":5:", ":6:"), ""]:
            with pytest.raises(ValueError):
                scope["build_messages"](bad)
        scope["job"] = job.replace(":5:", ":2:")
        with pytest.raises(ValueError):
            exec(CELLS["pack"], scope)


@pytest.mark.integration
@pytest.mark.ui
def test_colab_return_enters_review_only(live_db_api, database, db_client, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, admin, user = signup(db_client)
    database.owner.execute("update private.accounts set role='admin' where id=%s", (user["id"],))
    _, learner, _ = signup(db_client)
    base = "/api/v1/admin/reviews"
    targets = db_client.get(base + "/targets", headers=admin).json()
    assert {t["code"]: t["material_hash"] for t in targets if t["code"] in PUBLIC_MATERIALS} == (
        PUBLIC_MATERIALS
    )
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20)
    app.session_state["session_token"] = admin["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Проверка заданий").run()
    app.radio[0].set_value("Генерация в Colab").run()
    assert not app.exception
    app.selectbox[0].set_value("fields").run()
    app.select_slider[0].set_value(3).run()
    job = app.code[0].value
    assert job == CAPTURE["job"]
    scope = exchange(job)
    packed = scope["pack_result"](job, scope["raw"])
    body = ColabResult.model_validate_json(packed).model_dump()
    assert body == CAPTURE
    url = base + "/colab"
    assert db_client.post(url, headers=learner, json=body).status_code == 403
    for extra, status in [
        ({"raw": "{}"}, 422),
        ({"revision": "other"}, 422),
        ({"status": "APPROVED"}, 422),
        ({"job": job.replace("fields", "relations")}, 409),
    ]:
        assert db_client.post(url, headers=admin, json={**body, **extra}).status_code == status

    def send(text):
        app.text_area[0].set_value(text)
        next(b for b in app.button if b.label == "Добавить результат в черновики").click().run()
        assert not app.exception

    send(packed.replace(":3:", ":1:"))
    assert "не совпадает" in app.warning[0].value
    tasks_url = f"/api/v1/topics/{content_id('fields')}/tasks"
    before = db_client.get(tasks_url, headers=learner).json()
    assert len(before) == 2
    send(packed)
    assert "Черновик сохранён" in app.success[0].value
    draft = db_client.get(base, headers=admin).json()[0]
    assert draft["status"] == "DRAFT" and draft["task_id"] is None
    assert draft["prompt_version"] == body["prompt_version"]
    assert draft["difficulty"] == 3
    assert draft["competency_id"] == next(
        t["competency_id"] for t in targets if t["code"] == "fields"
    )
    assert db_client.get(tasks_url, headers=learner).json() == before
    app.radio[0].set_value("Черновики").run()
    assert app.selectbox[0].value == draft["id"]
    app.text_input[-1].set_value("В условии нет требования указать дату")
    next(b for b in app.button if b.label == "Отклонить").click().run()
    assert "отклонено" in app.success[0].value
    rejected = db_client.get(base + "?status=REJECTED", headers=admin).json()[0]
    assert rejected["id"] == draft["id"] and rejected["task_id"] is None
    assert db_client.get(tasks_url, headers=learner).json() == before
