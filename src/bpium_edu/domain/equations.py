"""Check bounded literal equalities. Never evaluate Python or guess missing operations."""

import re
from fractions import Fraction

from bpium_edu.domain.reasoning import Record


class Mistake(Record):
    equation: str
    expected: str


_TRANSLATE = str.maketrans("−–×х÷:,", "--**//.")
_NUMBER = r"\d{1,10}(?:\.\d{1,5})?"
_EXPRESSION = re.compile(rf"{_NUMBER}(?:[-+*/]{_NUMBER}){{1,15}}")
_CANDIDATE = re.compile(
    r"[\d \t\u00a0\u202f.,+*/×х:÷=−–%()^-]*=[\d \t\u00a0\u202f.,+*/×х:÷=−–%()^-]*"
)


def _calculate(expression: str) -> Fraction:
    # Accumulate products before sums. The grammar accepts unsigned decimal operands.
    tokens = re.split(r"([-+*/])", expression)
    subtotal, term = Fraction(), Fraction(tokens[0])
    for operator, value in zip(tokens[1::2], tokens[2::2], strict=True):
        operand = Fraction(value)
        if operator == "*":
            term *= operand
        elif operator == "/":
            term /= operand
        else:
            subtotal += term
            term = operand if operator == "+" else -operand
    return subtotal + term


def mistakes(text: str) -> list[Mistake]:
    result = []
    for match in _CANDIDATE.finditer(text):
        original = match[0].strip(" \t.,:х")
        equation = original.translate(_TRANSLATE)
        equation = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", equation)
        if re.search(r"\d\s+\d", equation):
            continue
        left, _, right = "".join(equation.split()).partition("=")
        if not _EXPRESSION.fullmatch(left) or not re.fullmatch("-?" + _NUMBER, right):
            continue
        try:
            actual = _calculate(left)
            if actual == Fraction(right):
                continue
            expected = str(actual)
            if actual.denominator != 1 and 100000 % actual.denominator == 0 and abs(actual) < 10**9:
                expected = f"{float(actual):.5f}".rstrip("0").replace(".", ",")
        except ZeroDivisionError:
            expected = "деление на ноль"
        result.append(Mistake(equation=original, expected=expected))
    return result
