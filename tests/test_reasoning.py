import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.business import BusinessCourse
from bpium_edu.domain.reasoning import (
    PROMPT,
    REVISION,
    Evidence,
    Rubric,
    Solution,
    assess,
    evaluate,
    verdict,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = BusinessCourse.model_validate_json((ROOT / "content/business.json").read_bytes()).topics
RUBRICS = TypeAdapter(list[Rubric]).validate_json((ROOT / "content/reasoning.json").read_bytes())


def test_all_cases_have_aligned_rubrics():
    assert len(RUBRICS) == len(CASES) == 6
    for case, rubric in zip(CASES, RUBRICS, strict=True):
        assert case.code == rubric.code
        assert rubric.examples[0].amount == case.questions[2].correct_value
        assert rubric.examples[0].expected == "111"
        assert rubric.examples[2].expected == "000"
        assert len({rubric.digest(e.text) for e in rubric.examples}) == 3


def test_score_keeps_arithmetic_separate_and_defers_inconsistent_pairs():
    rubric = RUBRICS[3]
    answer = rubric.examples[0]
    data = dict(
        revision=REVISION,
        version=PROMPT,
        digest=rubric.digest(answer.text),
        support=[[600, 999], [400, 0], [900, 100]],
    )
    result = Evidence.model_validate(data)
    score = assess(CASES[3], rubric, answer, result)
    assert score.criteria == ("met", "missing", "review")
    assert (score.minimum, score.maximum) == (2, 3)
    wrong = Solution(text=answer.text, amount=1)
    assert assess(CASES[3], rubric, wrong, result).minimum == 1
    assert verdict((599, 599)) == verdict((401, 401)) == "review"
    with pytest.raises(ValueError):
        assess(CASES[3], rubric, rubric.examples[1], result)
    with pytest.raises(ValueError):
        assess(CASES[0], rubric, answer, result)
    for extra in [
        {"score": 4},
        {"version": "other"},
        {"revision": "bad"},
        {"support": [[1001, 99]] * 3},
        {"support": [[True, 99]] * 3},
        {"support": []},
    ]:
        with pytest.raises(ValidationError):
            Evidence.model_validate({**data, **extra})


def test_notebook_only_sends_solution_text_and_criterion_to_qwen():
    nb = json.loads((ROOT / "notebooks/Bpium_Edu_Reasoning.ipynb").read_text(encoding="utf-8"))
    namespace = {}
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            assert not cell["outputs"]
            code = compile("".join(cell["source"]), cell["id"], "exec")
            if cell["id"] == "contract":
                exec(code, namespace)
    assert namespace["VERSION"] == REVISION
    assert namespace["VERSION_PROMPT"] == PROMPT
    for rubric in RUBRICS:
        data = namespace["cases"][rubric.code]
        assert set(data) == {"criteria", "answers"}
        assert data["answers"] == [a.text for a in rubric.examples]
        assert data["criteria"] == list(rubric.criteria)
        for a in rubric.examples:
            assert namespace["digest"](rubric.code, a.text) == rubric.digest(a.text)
            prompts = namespace["prompts"](rubric.code, a.text)
            assert len(prompts) == 6
            assert all(a.text in p[-1]["content"] for p in prompts)
            assert prompts[0][0] != prompts[1][0]


def test_real_pilot_counts_and_rejects_stale_results():
    packets = TypeAdapter(list[Evidence]).validate_json(
        (ROOT / "content/reasoning-pilot.json").read_bytes()
    )
    result = evaluate(RUBRICS, packets[::-1])
    assert (result.total, result.matches, result.errors, result.deferred) == (54, 2, 0, 52)
    assert (result.yes_a, result.yes_b) == (45, 0)
    for bad in (packets[:-1], [*packets, packets[0]], [packets[1], *packets[1:]]):
        with pytest.raises(ValueError):
            evaluate(RUBRICS, bad)


@pytest.mark.ui
@pytest.mark.parametrize("filename", ["public_app.py", "streamlit_app.py"])
def test_import_real_delivery_packet(filename):
    app = AppTest.from_file(ROOT / filename, default_timeout=20).run()
    app.sidebar.radio[0].set_value("Разбор решения").run()
    app.main.radio[0].set_value("Примеры из Colab").run()
    assert not app.exception and "52 из 54" in app.info[0].value
    app.selectbox[0].set_value(CASES[3].title).run()
    app.main.radio[1].set_value(2).run()
    assert app.metric[0].value == "0–2 из 4"
    app.main.radio[0].set_value("Своё решение").run()
    text = (
        "Вместимость по массе составляет 8400 / 420 = 20 палет, при этом мест 24. "
        "На 92 палеты нужно 5 рейсов. Я считал все рейсы по базовой ставке и получил 90 тысяч."
    )
    app.number_input[0].set_value(90000)
    app.text_area[0].set_value(text).run()
    assert json.loads(app.code[0].value) == {"code": "biz-delivery", "text": text}
    assert len(app.checkbox) == 3 and not app.metric
    # Single-answer Colab run on T4, separate from the 18-answer pilot.
    packet = {
        "revision": REVISION,
        "version": PROMPT,
        "digest": "5eb55cc3cd067670ad047adc9abc8134ca082f4c79570cadf5c6d3c123545ff3",
        "support": [[798, 182], [835, 245], [798, 223]],
    }
    app.text_area[1].set_value(json.dumps({**packet, "score": 4})).run()
    assert not app.metric and "Скопируйте" in app.warning[-1].value
    app.text_area[1].set_value(json.dumps(packet)).run()
    assert app.metric[0].value == "0–3 из 4"
    app.number_input[0].set_value(94500).run()
    assert app.metric[0].value == "1–4 из 4"
    app.text_area[0].set_value(text + " Исправление.").run()
    assert not app.exception and not app.metric
    assert "другому тексту" in app.warning[-1].value
