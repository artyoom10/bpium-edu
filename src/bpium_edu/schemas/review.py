from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from bpium_edu.schemas.generation import GeneratedQuestion

Status = Literal["DRAFT", "REVIEWED", "APPROVED", "REJECTED"]


class ReviewTarget(BaseModel):
    competency_id: UUID
    code: str
    course: str
    topic: str
    competency: str
    source_url: HttpUrl
    verified_at: date
    material_hash: str


class NewDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    competency_id: UUID
    material_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    raw: str = Field(min_length=1, max_length=12000)
    model: str = Field(min_length=1, max_length=150)
    revision: str = Field(min_length=1, max_length=150)
    prompt_version: str = Field(min_length=1, max_length=80)
    difficulty: int = Field(strict=True, ge=1, le=5)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected: Literal["DRAFT", "REVIEWED"]
    status: Literal["REVIEWED", "APPROVED", "REJECTED"]
    note: str = Field(min_length=1, max_length=500)
    question: GeneratedQuestion | None = None

    @model_validator(mode="after")
    def enforce_review(self):
        if self.status == "REVIEWED":
            if self.expected != "DRAFT" or self.question is None:
                raise ValueError("A reviewed draft requires a checked question")
        elif self.question is not None or (
            self.status == "APPROVED" and self.expected != "REVIEWED"
        ):
            raise ValueError("Only an unchanged reviewed question can be approved")
        return self


class Review(BaseModel):
    id: UUID
    competency_id: UUID
    source_url: HttpUrl
    verified_at: date
    question: GeneratedQuestion
    original: GeneratedQuestion
    model: str
    revision: str
    prompt_version: str
    difficulty: int
    status: Status
    created_at: datetime
    reviewed_at: datetime | None
    decided_at: datetime | None
    review_note: str | None
    decision_note: str | None
    task_id: UUID | None
