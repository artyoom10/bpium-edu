"""Validated public case files and session-only check of the three case responses."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StrictInt

from bpium_edu.domain.guest import grade
from bpium_edu.schemas.generation import GeneratedQuestion


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=2000)
    correct_value: StrictInt = Field(ge=-(10**9), le=10**9)
    explanation: str = Field(min_length=1, max_length=2000)


class BusinessCase(BaseModel):
    title: str
    code: str
    body: str
    source_url: HttpUrl
    questions: tuple[GeneratedQuestion, GeneratedQuestion, Calculation]

    def check(self, first: int, second: int, value: int) -> tuple[bool, bool, bool]:
        if type(value) is not int:
            raise ValueError("An integer result is required")
        a, b, calculation = self.questions
        return grade(a, first), grade(b, second), calculation.correct_value == value


class BusinessCourse(BaseModel):
    version: date
    topics: list[BusinessCase] = Field(min_length=1)
