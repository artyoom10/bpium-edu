"""One question at a time. The caller supplies the guest or server verdict."""

from dataclasses import dataclass, field
from uuid import UUID, uuid4


@dataclass(frozen=True)
class Result:
    answer: int
    correct: bool
    assisted: bool


@dataclass
class Quiz:
    results: list[Result] = field(default_factory=list)
    first_miss: int | None = None
    showing_feedback: bool = False
    request_id: UUID = field(default_factory=uuid4)

    @property
    def step(self) -> int:
        return len(self.results) - int(self.showing_feedback)

    @property
    def finished(self) -> bool:
        return self.step == 3

    @property
    def score(self) -> int:
        return sum(r.correct for r in self.results)

    def record(self, answer: int, correct: bool) -> None:
        if self.finished or self.showing_feedback or type(answer) is not int:
            raise ValueError("Not accepting an answer")
        self.request_id = uuid4()
        if not correct and self.first_miss is None:
            self.first_miss = answer
            return
        self.results.append(Result(answer, correct, self.first_miss is not None))
        self.showing_feedback = True

    def advance(self) -> None:
        if not self.showing_feedback:
            raise ValueError("Complete the current question first")
        self.first_miss = None
        self.showing_feedback = False
