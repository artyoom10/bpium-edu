from typing import Literal

from pydantic import Field, model_validator

from bpium_edu.domain.reasoning import Record, Support, Text


class CheckText(Record):
    code: str = Field(pattern=r"^biz-[a-z]{3,16}$")
    text: Text


class Prediction(Record):
    support: Support
    neutral: Support
    conflict: Support

    @model_validator(mode="after")
    def check_sum(self):
        if abs(self.support + self.neutral + self.conflict - 1000) > 1:
            raise ValueError("Invalid NLI output")
        return self

    @property
    def label(self) -> Literal["support", "neutral", "conflict", "review"]:
        if self.support >= 600:
            return "support"
        if self.neutral >= 600:
            return "neutral"
        if self.conflict >= 600:
            return "conflict"
        return "review"


class TextReport(Record):
    revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    predictions: tuple[Prediction, Prediction, Prediction]
