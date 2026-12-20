import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bpium_edu.api.app import create_app
from bpium_edu.core.config import Settings
from bpium_edu.services import guidance, semantic

URL = "/api/v1/automation/hints"
QUESTION = "Что делать, если у отдела два начальника?"


def test_notebook_and_api_use_same_topics():
    path = Path(__file__).resolve().parents[1] / "notebooks/Bpium_Edu_Procurement.ipynb"
    nb = json.loads(path.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] == "code" and not cell["source"][0].startswith("%"):
            assert cell["outputs"] == []
            compile("".join(cell["source"]), cell["id"], "exec")
    tree = ast.parse("".join(nb["cells"][3]["source"]))
    topics = ast.literal_eval(tree.body[1].value)
    assert topics == [list(item) for item in guidance.TOPICS.values()]


def test_suggestions_do_not_grade(monkeypatch):
    with TestClient(create_app(Settings(_env_file=None, api_token="test", ml_mode="local"))) as c:
        data = {"question": QUESTION}
        assert c.post(URL, json=data).status_code == 401
        c.headers.update({"X-API-Key": "test"})
        assert c.post(URL, json=data | {"score": 4}).status_code == 422
        assert c.post(URL, json={"question": "     "}).status_code == 422
        monkeypatch.setattr(semantic, "installed", lambda: False)
        assert c.post(URL, json=data).status_code == 503
        monkeypatch.setattr(semantic, "score", lambda q, t: [[0, 0.1, 0.2, 0.3, 0.4, 0.5]])
        results = c.post(URL, json=data).json()
        assert [x["topic"] for x in results] == ["Условие шлюза", "Редактирование и allValues"]
        assert "score" not in results[0]


@pytest.mark.skipif(not semantic.installed(), reason="Local E5 not installed")
def test_department_question_on_local_weights():
    results = guidance.suggest(guidance.Query(question=QUESTION))
    assert "Условие шлюза" in {r.topic for r in results}
    assert results[0].similarity >= results[1].similarity
