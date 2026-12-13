"""Transparent practice rules. No prompts, keys or other learners' data needed."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID


@dataclass(frozen=True)
class Candidate:
    task_id: UUID
    competency_id: UUID
    numeric: bool
    position: int
    attempts: int
    score: int | None
    last_at: datetime | None

    @property
    def level(self) -> int:
        # Approximate practice stage for the current courses, not an expert rating.
        if self.numeric:
            return 3
        return 1 if self.position == 0 else 2

    @property
    def due(self) -> datetime | None:
        if self.score != 1 or self.last_at is None:
            return None
        return self.last_at + timedelta(days=2 if self.attempts > 1 else 7)


@dataclass(frozen=True)
class Choice:
    item: Candidate
    reason: str


def recommend(items: list[Candidate], now: datetime | None = None) -> Choice | None:
    """Input is in stable syllabus order. Ties keep that ordering."""
    now = now or datetime.now(UTC)
    new = [q for q in items if q.score is None]
    mistakes = [q for q in items if q.score == 0]
    if mistakes:
        missed = min(mistakes, key=lambda q: q.last_at or now)
        easier = [
            q for q in new if q.competency_id == missed.competency_id and q.level < missed.level
        ]
        if easier:
            return Choice(
                min(easier, key=lambda q: q.level),
                f"В задании уровня {missed.level} была ошибка. "
                "Сначала разберите более простой вопрос по тому же навыку.",
            )
        return Choice(
            missed,
            f"Последний ответ неверный. Попыток по заданию — {missed.attempts}. "
            "Повторите материал и попробуйте ещё раз.",
        )

    due = [q for q in items if q.due is not None and q.due <= now]
    if due:
        repeat = min(due, key=lambda q: q.due or now)
        interval = 2 if repeat.attempts > 1 else 7
        return Choice(
            repeat,
            f"Пора повторить задание. Интервал в днях — {interval}. "
            f"Попыток по заданию — {repeat.attempts}. Закрепите навык.",
        )

    if not new:
        return None
    started = {q.competency_id for q in items if q.score == 1}
    remaining = [q for q in new if q.competency_id in started]
    if remaining:
        skill = remaining[0].competency_id
        return Choice(
            min((q for q in remaining if q.competency_id == skill), key=lambda q: q.level),
            "По этому навыку уже есть верный ответ. Продолжите работу над той же темой.",
        )
    return Choice(
        min(new, key=lambda q: q.level),
        "Начните новую тему с самого доступного из оставшихся уровней.",
    )
