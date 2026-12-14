"""Training fixtures and a restricted data path reader. No JS or Python execution."""

import json
import re
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

type Skill = Literal["catalog", "department", "manager", "write", "editing"]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill: Skill
    value: str = Field(max_length=180)


class Submission(Answer):
    request_id: UUID


class Verdict(BaseModel):
    passed: bool
    hint: str
    explanation: str


@dataclass(frozen=True)
class Lesson:
    title: str
    summary: str
    question: str
    expected: str
    hint: str
    explanation: str


LESSONS: dict[Skill, Lesson] = {
    "catalog": Lesson(
        "Каталоги и связи",
        "Определите, где хранить руководителя.",
        "Где хранить действующего руководителя, чтобы при его замене "
        "хватило обновить одну карточку?",
        "Один источник для всех новых заявок отдела",
        "Один секретарь оформляет заявки сразу за несколько отделов. "
        "У какой записи меняется руководитель?",
        "Храните руководителя в карточке подразделения. В заявке нужна связь с отделом. "
        "При назначении копируйте найденного сотрудника в поле «Согласующий».",
    ),
    "department": Lesson(
        "Данные события",
        "Передайте ID отдела в «Получить запись».",
        "После создания заявки прочитайте подразделение из поля 4. "
        "Какое выражение передать в «ID записи» каталога 11?",
        "Строка с ID подразделения",
        "Что лежит в поле 4 целиком? Раскройте первую связь и найдите ID самой записи.",
        "Поле 4 содержит массив связей. После проверки, что связь одна, "
        "выражение values['4'][0].recordId даёт ID отдела. "
        "Верхний recordId относится к заявке, а user.id — к автору.",
    ),
    "manager": Lesson(
        "Связанная запись",
        "Найдите сотрудника в карточке отдела.",
        "«Получить запись» сохранил отдел в dept. В поле 7 указан один "
        "действующий руководитель. Как получить его ID?",
        "Строка с ID сотрудника",
        "Как отличить ID отдела от ID сотрудника, выбранного в поле 7?",
        "dept.id указывает на подразделение. Сотрудники находятся в массиве "
        "dept.values['7']. После проверки его состава нужен dept.values['7'][0].id.",
    ),
    "write": Lesson(
        "Запись результата",
        "Заполните поле «Согласующий».",
        "Сотрудник 72 согласует заявку № 501. Какое значение записать в поле "
        "типа «Сотрудник» через «Изменить запись» в формате JSON?",
        "Один сотрудник в формате поля Bpium",
        "Даже при одном сотруднике важна форма значения. Как выглядело поле 7 "
        "в результате чтения отдела?",
        "Поле «Сотрудник» принимает массив объектов с id. Для учебной заявки "
        'подходит [{"id":"72"}]. В рабочей схеме ID берут из карточки отдела.',
    ),
    "editing": Lesson(
        "Редактирование и allValues",
        "Найдите отдел при изменении комментария.",
        "В открытой карточке изменили только комментарий. Как получить ID "
        "ранее выбранного отдела, пока запись ещё не сохранена?",
        "Строка с ID отдела из текущей карточки",
        "Сравните ключи в values и allValues. В каком объекте остались неизменённые поля?",
        "При $record.updating в values находятся изменённые поля. "
        "После проверки связи берём allValues['4'][0].recordId. "
        "Изменение формы может быть отменено, поэтому согласование здесь не запускаем.",
    ),
}


def context(
    skill: Skill,
    department: str = "31",
    manager: str = "72",
    request: str = "501",
    author: str = "84",
    title: str = "Склад",
) -> dict:
    link = {"catalogId": "11", "recordId": department, "recordTitle": title}
    if skill == "editing":
        return {
            "event": {"type": "$record.updating"},
            "values": {"9": "Нужен к пятнице"},
            "allValues": {"4": [link], "9": "Нужен к пятнице"},
        }
    event = {
        "event": {"type": "$record.after.create"},
        "catalogId": "15",
        "recordId": request,
        "user": {"id": author},
        "values": {"2": "Сканер штрихкодов", "4": [link]},
    }
    if skill in {"manager", "write"}:
        event["dept"] = {
            "id": department,
            "title": title,
            "values": {"7": [{"id": manager, "isRemoved": False}]},
        }
    return event


# A path can only descend through existing JSON keys and bounded list indexes.
ROOT = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*")
STEP = re.compile(
    r"""\.([a-zA-Z][a-zA-Z0-9_]*)|\[(?:'(\w+)'|"(\w+)"|(0|[1-9][0-9]{0,7}))\]""", re.ASCII
)


@dataclass(frozen=True)
class Preview:
    value: object = None
    error: str = ""

    @property
    def kind(self) -> str:
        return {
            str: "Строка",
            list: "Массив",
            dict: "Объект",
            bool: "Логическое значение",
            int: "Число",
            float: "Число",
        }.get(type(self.value), "Нет значения")


def inspect_path(source: dict, path: str) -> Preview:
    path = path.strip()
    root = ROOT.match(path)
    if not root or len(path) > 180:
        return Preview(error="Начните путь с имени переменной из входных данных.")
    if root[0] not in source:
        return Preview(error="На этом шаге такой переменной нет.")
    value = source[root[0]]
    pos = root.end()
    while pos < len(path):
        step = STEP.match(path, pos)
        if not step:
            return Preview(error="Допустимы только имена свойств и индексы в скобках.")
        key = next(x for x in step.groups() if x is not None)
        if isinstance(value, dict):
            if key not in value:
                return Preview(error=f"В объекте нет поля «{key}».")
            value = value[key]
        elif isinstance(value, list):
            if (
                not key.isdecimal()
                or len(key) > 8
                or str(int(key)) != key
                or int(key) >= len(value)
            ):
                return Preview(error="В массиве нет такого элемента. Индексы начинаются с нуля.")
            value = value[int(key)]
        else:
            return Preview(error="Путь уже привёл к простому значению. У него нет дочерних полей.")
        pos = step.end()
    return Preview(value)


def branches(source: object, path: str = "") -> dict[str, str]:
    if isinstance(source, list):
        return {f"[{i}]": f"{path}[{i}]" for i in range(len(source))}
    if isinstance(source, dict):
        return {
            key: (f"{path}['{key}']" if key.isdigit() else f"{path}.{key}" if path else key)
            for key in source
        }
    return {}


def check(answer: Answer) -> Verdict:
    skill = answer.skill
    lesson = LESSONS[skill]
    if skill == "catalog":
        passed = answer.value == "department"
    elif skill == "write":
        try:
            passed = json.loads(answer.value) == [{"id": "72"}]
        except ValueError:
            passed = False
    else:
        passed = True
        for dept, boss, request, author, title in [
            ("31", "72", "501", "84", "Склад"),
            ("32", "93", "613", "84", "Продажи"),
            ("31", "97", "712", "21", "Склад"),
        ]:
            preview = inspect_path(context(skill, dept, boss, request, author, title), answer.value)
            if preview.value != (boss if skill == "manager" else dept):
                passed = False
                break
    return Verdict(passed=passed, hint=lesson.hint, explanation=lesson.explanation)
