import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from bpium_edu.domain.business import BusinessCourse
from bpium_edu.domain.reasoning import PROMPT, REVISION, Evidence, Rubric, Solution, assess, verdict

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
