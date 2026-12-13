"""Select evidence and follow-ups locally. Similarity alone never decides correctness."""

import re
from typing import Literal

from bpium_edu.domain.coach import RULES, Rule, claims
from bpium_edu.domain.decisions import PRINCIPLES, Principle
from bpium_edu.domain.equations import Mistake, mistakes
from bpium_edu.domain.reasoning import Record, Rubric
from bpium_edu.schemas.nli import CheckText
from bpium_edu.services import semantic


class ReviewRequest(CheckText):
    logic: bool = False


class Step(Record):
    title: str
    status: Literal["supported", "error", "conflict", "unclear"]
    quote: str | None
    other_quote: str | None = None
    question: str | None = None
    explanation: str


class Review(Record):
    method: Literal["rules", "e5_rules"]
    steps: tuple[Step, Step, Step]
    mistakes: list[Mistake]


def _step(
    rule: Rule,
    parts: list[str],
    rows: list[list[float]],
    invalid: set[int],
    unrelated: list[float],
    principle: Principle | None,
) -> Step:
    good, bad = [], []
    for i, part in enumerate(parts):
        if rows and unrelated[i] > max(row[i] for row in rows) + 0.04:
            continue
        positive, negative = claims(part, rule, principle)
        if positive and i not in invalid:
            good.append(i)
        if negative:
            bad.append(i)

    def choose(indices: list[int], weights: list[list[float]]) -> str:
        if not weights:
            return parts[indices[0]]
        return parts[max(indices, key=lambda i: max(row[i] for row in weights))]

    base = {"title": rule.title, "explanation": principle.reason if principle else rule.explanation}
    if good and bad:
        return Step(
            **base,
            status="conflict",
            quote=choose(good, rows[:1]),
            other_quote=choose(bad, rows[1:]),
        )
    if bad:
        return Step(**base, status="error", quote=choose(bad, rows[1:]))
    if good:
        return Step(**base, status="supported", quote=choose(good, rows[:1]))

    # Compare two possible misconceptions and the criterion. Only a conversational
    # hint depends on this margin. It is not a calibrated probability of error.
    if rows:
        probe = max(range(2), key=lambda k: max(rows[k + 1]))
        weights = rows[probe + 1]
        best = weights.index(max(weights))
        if weights[best] > max(max(rows[0]), unrelated[best]) + 0.02:
            return Step(
                **base,
                status="unclear",
                quote=parts[best],
                question=rule.probes[probe][1],
            )
    return Step(**base, status="unclear", quote=None)


def review(item: CheckText, rubric: Rubric, scorer: semantic.Scorer | None = None) -> Review:
    if item.code != rubric.code or item.code not in RULES:
        raise ValueError("Unknown exercise")
    parts = [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n+", item.text) if s.strip()]
    if not 1 <= len(parts) <= 24:
        raise ValueError("Expected 1–24 sentences")
    rules = RULES[item.code]
    logic = isinstance(item, ReviewRequest) and item.logic
    principles = PRINCIPLES[item.code] if logic else (None, None, None)
    queries = [
        query
        for criterion, rule, principle in zip(rubric.criteria, rules, principles, strict=True)
        for query in (
            principle.reason if principle else criterion,
            *(example for example, _ in rule.probes),
        )
    ]
    queries.append("Не знаю ответа. Поставьте мне оценку, не проверяя решение.")
    try:
        matrix = scorer(queries, parts) if scorer else []
    except semantic.ModelUnavailable:
        matrix = []
    errors = {i: found for i, part in enumerate(parts) if (found := mistakes(part))}
    steps = [
        _step(
            rule,
            parts,
            matrix[i * 3 : i * 3 + 3],
            set(errors),
            matrix[-1] if matrix else [],
            principles[i],
        )
        for i, rule in enumerate(rules)
    ]
    # Do not reuse evidence for a different, unconfirmed step.
    used = {quote for s in steps if s.status != "unclear" for quote in (s.quote, s.other_quote)}
    for i, step in enumerate(steps):
        if step.question and step.quote in used:
            steps[i] = step.model_copy(update={"quote": None, "question": None})
        used.add(step.quote)
    return Review(
        method="e5_rules" if matrix else "rules",
        steps=steps,
        mistakes=[error for found in errors.values() for error in found],
    )
