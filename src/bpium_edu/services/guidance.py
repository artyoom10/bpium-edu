"""Rank curated procurement hints without changing the learner's score."""

from pydantic import BaseModel, ConfigDict, Field

from bpium_edu.domain.automation import LESSONS
from bpium_edu.services import semantic

TOPICS = {k: (v.title, v.question + " " + v.explanation, v.hint) for k, v in LESSONS.items()}
TOPICS["gate"] = (
    "Условие шлюза",
    "Как проверить число действующих руководителей? Два начальника, ни одного, "
    "удалённый сотрудник, несколько согласующих. Какую ветку шлюза выбрать?",
    "Если в отделе два действующих руководителя, достаточно ли проверить, что список не пуст?",
)


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=4, max_length=260)


class Suggestion(BaseModel):
    topic: str
    hint: str
    similarity: float


def suggest(item: Query) -> list[Suggestion]:
    entries = list(TOPICS.values())
    weights = semantic.score([item.question], [title + ". " + body for title, body, _ in entries])[
        0
    ]
    return [
        Suggestion(topic=entries[i][0], hint=entries[i][2], similarity=weights[i])
        for i in sorted(range(len(entries)), key=weights.__getitem__, reverse=True)[:2]
    ]
