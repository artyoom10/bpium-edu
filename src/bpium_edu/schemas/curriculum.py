from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    slug: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    published: bool = False


class Course(CourseCreate):
    id: UUID


class TopicCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    course_id: UUID
    title: str = Field(min_length=1, max_length=200)
    position: int = Field(ge=0, le=10000)
    body: str = Field(default="", max_length=5000)
    source_url: HttpUrl | None = None
    verified_at: date | None = None
    published: bool = False

    @model_validator(mode="after")
    def published_has_source(self):
        if self.published and (not self.source_url or not self.verified_at or not self.body):
            raise ValueError("Published material requires text, source and verification date")
        return self


class Topic(TopicCreate):
    id: UUID


class Task(BaseModel):
    id: UUID
    topic_id: UUID
    competency_id: UUID
    task_type: Literal["multiple_choice", "numeric"]
    prompt: str
    options: list[str]
    source_url: HttpUrl
    verified_at: date


class Recommendation(BaseModel):
    task: Task
    topic: Topic
    level: int = Field(ge=1, le=3)
    reason: str


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer_index: int | None = Field(default=None, ge=0, le=7, strict=True)
    answer_value: int | None = Field(default=None, ge=-(10**9), le=10**9, strict=True)
    request_id: UUID

    @model_validator(mode="after")
    def one_answer(self):
        if (self.answer_index is None) == (self.answer_value is None):
            raise ValueError("Provide either an answer index or an integer result")
        return self


class Attempt(BaseModel):
    id: UUID
    task_id: UUID
    score: int
    prompt: str
    selected_option: str
    correct_option: str
    feedback: str
    source_url: HttpUrl
    created_at: datetime


class Progress(BaseModel):
    competency_id: UUID
    title: str
    mastery: float
    attempts: int
