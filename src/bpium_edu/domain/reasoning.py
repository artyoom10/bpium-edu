"""Formative feedback on an explanation. Never modifies persisted learner grades."""

import hashlib
import json
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from bpium_edu.domain.business import BusinessCase

MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
PROMPT = "bpium-reasoning-v1"
Text = Annotated[str, Field(min_length=10, max_length=1000)]
Support = Annotated[StrictInt, Field(ge=0, le=1000)]
Pair = tuple[Support, Support]
Verdict = Literal["met", "missing", "review"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)


class Solution(Record):
    text: Text
    amount: StrictInt = Field(ge=-(10**9), le=10**9)


class Example(Solution):
    expected: str = Field(pattern=r"^[01]{3}$")


class Rubric(Record):
    code: str
    criteria: tuple[Text, Text, Text]
    examples: tuple[Example, Example, Example]

    def digest(self, text: str) -> str:
        # Tie a response to this exact public rubric and explanation, without the amount.
        encoded = json.dumps([PROMPT, self.code, self.criteria, text.strip()], ensure_ascii=False)
        return hashlib.sha256(encoded.encode()).hexdigest()


class Evidence(Record):
    revision: Literal[REVISION]
    version: Literal[PROMPT]
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    support: tuple[Pair, Pair, Pair]


def verdict(pair: Pair) -> Verdict:
    # Each entry already refers to "criterion met", with swapped answer labels.
    if min(pair) >= 600:
        return "met"
    if max(pair) <= 400:
        return "missing"
    return "review"


@dataclass(frozen=True)
class Assessment:
    amount_correct: bool
    criteria: tuple[Verdict, ...]

    @property
    def minimum(self) -> int:
        return int(self.amount_correct) + self.criteria.count("met")

    @property
    def maximum(self) -> int:
        return self.minimum + self.criteria.count("review")


def assess(case: BusinessCase, rubric: Rubric, answer: Solution, evidence: Evidence) -> Assessment:
    if case.code != rubric.code or evidence.digest != rubric.digest(answer.text):
        raise ValueError("Answer or criteria changed")
    return Assessment(
        amount_correct=answer.amount == case.questions[2].correct_value,
        criteria=tuple(verdict(pair) for pair in evidence.support),
    )


@dataclass(frozen=True)
class Pilot:
    packets: dict[str, Evidence]
    matches: int
    errors: int
    deferred: int
    yes_a: int
    yes_b: int

    @property
    def total(self) -> int:
        return self.matches + self.errors + self.deferred


def evaluate(rubrics: list[Rubric], captures: list[Evidence]) -> Pilot:
    references = {r.digest(e.text): e.expected for r in rubrics for e in r.examples}
    packets = {item.digest: item for item in captures}
    if (
        not references
        or len(references) != sum(len(r.examples) for r in rubrics)
        or len(packets) != len(captures)
        or packets.keys() != references.keys()
    ):
        raise ValueError("Incomplete, stale or duplicate pilot data")
    matches = errors = deferred = yes_a = yes_b = 0
    for digest, expected in references.items():
        for pair, label in zip(packets[digest].support, expected, strict=True):
            yes_a += pair[0] > 500
            yes_b += pair[1] > 500
            result = verdict(pair)
            if result == "review":
                deferred += 1
            elif (result == "met") == (label == "1"):
                matches += 1
            else:
                errors += 1
    return Pilot(packets, matches, errors, deferred, yes_a, yes_b)
