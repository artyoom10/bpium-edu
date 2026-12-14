"""Validated public case files and session-only check of the three case responses."""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StrictInt, model_validator

from bpium_edu.domain.guest import grade
from bpium_edu.schemas.generation import GeneratedQuestion


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=2000)
    correct_value: StrictInt = Field(ge=-(10**9), le=10**9)
    explanation: str = Field(min_length=1, max_length=2000)


class Decision(BaseModel):
    value: StrictInt
    label: str = Field(min_length=1, max_length=140)
    feedback: str = Field(min_length=1, max_length=240)


class BriefQuestion(BaseModel):
    prompt: str = Field(min_length=1, max_length=130)
    options: tuple[str, str, str, str]


class Practice(BaseModel):
    hints: tuple[str, str, str]
    story: str = Field(min_length=1, max_length=180)
    rule: str = Field(min_length=1, max_length=180)
    decision: str
    choices: tuple[Decision, Decision, Decision]
    questions: tuple[BriefQuestion, BriefQuestion]

    def plans(self) -> dict[int, Decision]:
        return {choice.value: choice for choice in self.choices}


class BusinessCase(BaseModel):
    title: str
    code: str
    body: str
    source_url: HttpUrl
    practice: Practice
    questions: tuple[GeneratedQuestion, GeneratedQuestion, Calculation]

    @model_validator(mode="after")
    def verify_choices(self):
        plans = self.practice.plans()
        if len(plans) != 3 or self.questions[2].correct_value not in plans:
            raise ValueError("Decision outcomes must be distinct and include the answer")
        for short, original in zip(self.practice.questions, self.questions[:2], strict=True):
            if len(set(short.options)) != len(original.options):
                raise ValueError("Options must map to the original question")
        return self

    def check(self, first: int, second: int, value: int) -> tuple[bool, bool, bool]:
        if type(value) is not int:
            raise ValueError("An integer result is required")
        a, b, calculation = self.questions
        return grade(a, first), grade(b, second), calculation.correct_value == value

    def options(self, step: int) -> dict[int, str]:
        if step == 0:
            return {p.value: p.label for p in self.practice.choices}
        return dict(enumerate(self.practice.questions[step - 1].options))

    def answer_key(self, step: int) -> int:
        if step == 0:
            return self.questions[2].correct_value
        return self.questions[step - 1].correct_index


class BusinessCourse(BaseModel):
    version: date
    topics: list[BusinessCase] = Field(min_length=1)

    @classmethod
    def bundled(cls):
        path = Path(__file__).resolve().parents[3] / "content" / "business.json"
        return cls.model_validate_json(path.read_bytes())

    def match(self, title: str, body: str) -> BusinessCase | None:
        return next((t for t in self.topics if t.title == title and t.body == body), None)
