"""Short formative exercise on the public foundation dataset, isolated per session."""

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field, HttpUrl

from bpium_edu.schemas.generation import GeneratedQuestion


class Lesson(BaseModel):
    code: str
    title: str
    body: str
    source_url: HttpUrl
    additional_source: HttpUrl | None = None
    questions: tuple[GeneratedQuestion, GeneratedQuestion]


class GuestCourse(BaseModel):
    version: date
    topics: list[Lesson] = Field(min_length=1)


def grade(question: GeneratedQuestion, answer: int) -> bool:
    if type(answer) is not int or not 0 <= answer < len(question.options):
        raise ValueError("Answer outside options")
    return question.correct_index == answer


@dataclass
class StudySession:
    course: GuestCourse
    initial: dict[str, bool] = field(default_factory=dict, init=False)
    results: dict[str, bool] = field(default_factory=dict, init=False)

    def diagnose(self, answers: list[int]) -> None:
        if self.initial:
            raise ValueError("Already diagnosed")
        self.initial = {
            lesson.code: grade(lesson.questions[0], answer)
            for lesson, answer in zip(self.course.topics, answers, strict=True)
        }

    @property
    def initial_score(self) -> int | None:
        return sum(self.initial.values()) if self.initial else None

    @property
    def practice_score(self) -> int:
        return sum(self.results.values())

    @property
    def plan(self) -> list[Lesson]:
        # A stable sort preserves course order inside each group.
        if not self.initial:
            return []
        return sorted(self.course.topics, key=lambda lesson: self.initial[lesson.code])

    @property
    def current(self) -> Lesson | None:
        return next((t for t in self.plan if t.code not in self.results), None)

    @property
    def finished(self) -> bool:
        return len(self.results) == len(self.course.topics)

    @property
    def revisit(self) -> list[Lesson]:
        return [t for t in self.plan if self.results.get(t.code) is False]

    def practice(self, answer: int) -> None:
        lesson = self.current
        if lesson is None:
            raise ValueError("No current exercise")
        self.results[lesson.code] = grade(lesson.questions[1], answer)
