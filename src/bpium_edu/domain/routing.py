"""Bounded procurement simulator. It never writes to the source records or runs user code."""

from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from bpium_edu.domain.automation import context, inspect_path

type Port = Literal["start", "read", "yes", "no"]
type Action = Literal["read", "gate", "assign", "review"]
LABELS = {
    "start": "Заявка создана",
    "read": "Получить отдел",
    "gate": "Шлюз",
    "assign": "На согласование",
    "review": "На уточнение",
}


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    links: dict[Port, Action]
    department: str = Field(max_length=180)
    manager: str = Field(max_length=180)
    rule: Literal["one", "any", "except_one", ""]
    target: str = Field(max_length=180)
    shape: Literal["array", "id", "object", ""]


class Control(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: Plan
    request_id: UUID


class Report(BaseModel):
    score: int
    checks: dict[str, bool]
    hint: str
    detail: str
    trials: int


@dataclass(frozen=True)
class Case:
    title: str
    expected: str | None
    department: str = "31"
    managers: tuple[str, ...] = ("72",)
    issue: str = ""
    name: str = "Склад"
    author: str = "84"
    number: str = "501"

    def data(self) -> dict:
        data = context("manager", self.department, "", self.number, self.author, self.name)
        data["dept"]["values"]["7"] = [
            {"id": i, "isRemoved": self.issue == "removed"} for i in self.managers
        ]
        if self.issue == "missing":
            del data["values"]["4"]
        elif self.issue == "empty":
            data["values"]["4"] = []
        elif self.issue == "invalid":
            data["values"]["4"][0]["recordId"] = "9999"
        elif self.issue == "multiple":
            data["values"]["4"].append({"catalogId": "11", "recordId": "42"})
        return data


CASES = (
    Case("Заявка склада", "72"),
    Case("Тот же автор, отдел продаж", "93", "32", ("93",), name="Продажи", number="502"),
    Case("У склада новый руководитель", "97", managers=("97",), number="503"),
    Case("Отдел не заполнен", None, issue="missing"),
    Case("Нет связей", None, issue="empty"),
    Case("Отдел не найден", None, issue="invalid"),
    Case("Два подразделения", None, issue="multiple"),
    Case("Нет руководителя", None, managers=()),
    Case("Сотрудник удалён", None, issue="removed"),
    Case("Два руководителя", None, managers=("72", "96")),
)


@dataclass(frozen=True)
class Record:
    number: str
    status: str
    employee: list[dict[str, str]]
    reason: str = ""


@dataclass(frozen=True)
class Trace:
    before: Record
    after: Record
    steps: list[tuple[str, str]]
    correct: bool

    @property
    def changed(self) -> bool:
        return self.after != self.before


def structure(plan: Plan) -> str:
    if set(plan.links) != {"start", "read", "yes", "no"}:
        return "У каждого выхода должна быть связь, в том числе у обеих веток шлюза."
    if plan.links["start"] != "read" or plan.links["read"] != "gate":
        return "Проверьте порядок. Сначала нужны данные отдела, затем можно проверять список."
    if {plan.links["yes"], plan.links["no"]} != {"assign", "review"}:
        return "Две ветки должны вести к разным действиям и завершаться без цикла."
    return ""


def _lookup(data: dict, path: str) -> tuple[str, str]:
    # The read node includes a predefined guard for absent or ambiguous references.
    refs = data["values"].get("4", [])
    if not refs:
        return "Отдел не указан", "Чтение пропущено"
    if len(refs) != 1:
        return "Указано несколько отделов", "Чтение пропущено"
    found = inspect_path({k: v for k, v in data.items() if k != "dept"}, path)
    if found.error or not isinstance(found.value, str):
        return "Ошибка пути", found.error or f"Получено значение типа «{found.kind}» вместо ID."
    if found.value != refs[0]["recordId"]:
        return "Ошибка пути", "Получен ID другой записи."
    if refs[0]["catalogId"] != "11" or data["dept"]["id"] != found.value:
        return "Отдел не найден", "Проверьте ссылку на подразделение."
    people = data["dept"]["values"]["7"]
    active = [p for p in people if not p["isRemoved"]]
    info = f"Отдел {found.value}. Действующих руководителей — {len(active)}."
    if not active:
        return ("Сотрудник удалён" if people else "Руководитель не назначен"), info
    if len(active) > 1:
        return "Несколько руководителей", info
    return "", info


def run(plan: Plan, case: Case, previous: Record | None = None) -> Trace:
    before = previous or Record(case.number, "Новая", [])
    steps = [("start", f"Создана заявка № {case.number}. Автор — сотрудник {case.author}.")]

    def stop(node: str, message: str) -> Trace:
        return Trace(before, before, [*steps, (node, message)], False)

    if problem := structure(plan):
        return stop("start", problem)
    data = case.data()
    reason, info = _lookup(data, plan.department)
    department = data.pop("dept")
    if reason == "Ошибка пути":
        return stop("read", info)
    steps.append(("read", info))
    if not plan.rule:
        return stop("gate", "Выберите условие шлюза.")
    active = department["values"]["7"] if reason in ("", "Несколько руководителей") else []
    yes = {"one": len(active) == 1, "any": len(active) > 0, "except_one": len(active) != 1}[
        plan.rule
    ]
    action = plan.links["yes" if yes else "no"]
    steps.append(("gate", f"Условие {'истинно' if yes else 'ложно'}. {LABELS[action]}."))
    if active:
        data["dept"] = department
    if inspect_path(data, plan.target).value != case.number:
        return stop(action, "Изменение остановлено. ID не указывает на исходную заявку.")
    if action == "assign":
        if not active:
            return stop(action, "Нет действующего сотрудника для назначения.")
        employee = inspect_path(data, plan.manager)
        if employee.error or not isinstance(employee.value, str):
            return stop(action, employee.error or "Нужен ID сотрудника внутри поля 7.")
        if plan.shape != "array":
            return stop(action, "Поле «Сотрудник» ожидает массив объектов с id.")
        after = Record(case.number, "На согласовании", [{"id": employee.value}])
        correct = employee.value == case.expected and not reason
        note = f"Согласующий — сотрудник {employee.value}."
        if not correct:
            note += " " + (reason or "Сотрудник не руководит отделом заявки.")
    else:
        after = Record(case.number, "Требует уточнения", [], reason)
        correct = bool(reason) and case.expected is None
        note = reason or "Причины для уточнения нет."
    if before == after:
        note += " Повторная запись не требуется."
    return Trace(before, after, [*steps, (action, note)], correct)


def grade(plan: Plan) -> Report:
    # Vary IDs and identities independently of the visible walkthrough.
    trials = []
    for i, base in enumerate(CASES):
        managers = tuple(str(800 + i * 10 + k) for k in range(len(base.managers)))
        trials.append(
            replace(
                base,
                department=str(431 + i),
                number=str(601 + i),
                managers=managers,
                author=str(166 + i),
                expected=managers[0] if base.expected else None,
            )
        )
    lookups = [_lookup(c.data(), plan.department)[0] != "Ошибка пути" for c in trials]
    sources = all(
        inspect_path(c.data(), plan.manager).value == c.expected for c in trials if c.expected
    )
    runs = [run(plan, c) for c in trials]
    replay = run(plan, trials[0], runs[0].after)
    checks = {
        "Связь заявки с отделом": all(lookups),
        "Источник сотрудника и тип поля": sources and plan.shape == "array",
        "Порядок блоков и ветвление": not structure(plan)
        and (
            (plan.rule == "one" and plan.links["yes"] == "assign")
            or (plan.rule == "except_one" and plan.links["no"] == "assign")
        ),
        "Результат и повторный запуск": all(r.correct for r in runs)
        and replay.correct
        and not replay.changed,
    }
    hint = "Какая запись должна измениться в конце процесса?"
    if structure(plan):
        hint = "Можно ли пройти от события до каждого из двух итогов, имея данные отдела?"
    elif not all(lookups):
        hint = "Как отличить ссылку на отдел от ID заявки и ID автора?"
    elif not checks["Источник сотрудника и тип поля"]:
        hint = "Как превратить ID руководителя в значение поля «Сотрудник»?"
    elif not checks["Порядок блоков и ветвление"]:
        hint = "Куда попадёт заявка, если действующих руководителей двое?"
    detail = next(
        (
            f"{c.title}. {r.steps[-1][1]}"
            for c, r in zip(trials, runs, strict=True)
            if not r.correct
        ),
        "",
    )
    return Report(
        score=sum(checks.values()), checks=checks, hint=hint, detail=detail, trials=len(runs) + 1
    )
