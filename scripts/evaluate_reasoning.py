"""Reproduce the rubric comparison from the saved Colab outputs without a GPU."""

from pathlib import Path

from pydantic import TypeAdapter

from bpium_edu.domain.reasoning import Evidence, Rubric, evaluate

CONTENT = Path(__file__).resolve().parents[1] / "content"

if __name__ == "__main__":
    rubrics = TypeAdapter(list[Rubric]).validate_json((CONTENT / "reasoning.json").read_bytes())
    captures = TypeAdapter(list[Evidence]).validate_json(
        (CONTENT / "reasoning-pilot.json").read_bytes()
    )
    result = evaluate(rubrics, captures)
    print(f"Explanations: {len(result.packets)}, criteria: {result.total}")
    print(f"Yes above 500: label A {result.yes_a}, label B {result.yes_b}")
    print(f"Agreed: {result.matches}, disagreed: {result.errors}, deferred: {result.deferred}")
    print(f"Coverage: {1 - result.deferred / result.total:.1%}")
