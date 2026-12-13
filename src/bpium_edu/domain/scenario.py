"""Bounded procurement exercise. This graph cannot execute commands or change Bpium."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

NodeId = Literal["start", "total", "gate", "a", "b", "end"]
Kind = Literal["start", "assign", "gateway", "edit", "end"]
Operator = Literal[">=", ">", "<=", "<"]
Status = Literal["director", "buyer"]
KINDS: dict[NodeId, Kind] = {
    "start": "start",
    "total": "assign",
    "gate": "gateway",
    "a": "edit",
    "b": "edit",
    "end": "end",
}
LIMIT = 100_000


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Node(Record):
    id: NodeId
    kind: Kind
    value_type: Literal["number", "text"] | None = None
    formula: Literal["delivered", "goods", "freight"] | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if KINDS[self.id] != self.kind:
            raise ValueError("Unexpected node kind")
        if self.kind != "assign" and (self.formula or self.value_type):
            raise ValueError("Only assignment nodes accept a formula")
        if self.kind != "edit" and self.status:
            raise ValueError("Only edit nodes accept a status")
        return self


class Edge(Record):
    id: str = Field(pattern=r"^[a-z0-9-]{1,24}$")
    source: NodeId
    target: NodeId
    operator: Operator | None = None
    limit: int | None = Field(default=None, ge=0, le=10**9)

    @model_validator(mode="after")
    def check_condition(self) -> Self:
        if self.source != "gate" and (self.operator or self.limit is not None):
            raise ValueError("Only gateway outputs accept conditions")
        return self

    @property
    def split(self) -> int | None:
        # Integer rubles: > 99999 and >= 100000 have the same switching point.
        if self.limit is None or self.operator is None:
            return None
        return self.limit + int(self.operator in (">", "<="))

    def matches(self, amount: int) -> bool:
        if self.split is None:
            return False
        return (amount >= self.split) == (self.operator in (">", ">="))


class Graph(Record):
    schema_version: Literal["1.0"] = "1.0"
    nodes: list[Node] = Field(max_length=6)
    edges: list[Edge] = Field(max_length=6)

    @model_validator(mode="after")
    def check_ids(self) -> Self:
        ids = {n.id for n in self.nodes}
        if len(ids) != len(self.nodes) or len({e.id for e in self.edges}) != len(self.edges):
            raise ValueError("Duplicate graph identifier")
        if any(e.source not in ids or e.target not in ids for e in self.edges):
            raise ValueError("Unknown endpoint")
        return self

    def outgoing(self, node: NodeId) -> list[Edge]:
        return [edge for edge in self.edges if edge.source == node]

    def node(self, name: NodeId) -> Node:
        return next(n for n in self.nodes if n.id == name)


def exercise(mode: str) -> Graph:
    data = [
        Node(id="start", kind="start"),
        Node(id="total", kind="assign", value_type="number", formula="delivered"),
        Node(id="gate", kind="gateway"),
        Node(id="a", kind="edit", status="director"),
        Node(id="b", kind="edit", status="buyer"),
        Node(id="end", kind="end"),
    ]
    edges = [
        Edge(id="first", source="start", target="total"),
        Edge(id="next", source="total", target="gate"),
        Edge(id="high", source="gate", target="a", operator=">=", limit=LIMIT),
        Edge(id="low", source="gate", target="b", operator="<", limit=LIMIT),
        Edge(id="finish-a", source="a", target="end"),
        Edge(id="finish-b", source="b", target="end"),
    ]
    match mode:
        case "fill":
            data[1].formula = None
            data[1].value_type = None
        case "configure":
            data[3].status = data[4].status = None
        case "order":
            edges[0].target = "gate"
            edges[1].target = "total"
        case "connect":
            edges = [e for e in edges if e.source != "gate"]
        case "repair":
            edges[2].operator = ">"
        case "build":
            data = [data[0], data[-1]]
            edges = []
        case _:
            raise ValueError("Unknown exercise")
    return Graph(nodes=data, edges=edges)


def topology(graph: Graph) -> tuple[bool, bool, bool, bool]:
    """Every valid path must be start → assign → gate → either edit → end."""
    nodes = {n.id: n for n in graph.nodes}
    complete = nodes.keys() == KINDS.keys()
    prefix = all(
        [e.target for e in graph.outgoing(source)] == [target]
        for source, target in [("start", "total"), ("total", "gate")]
    )
    branches = graph.outgoing("gate")
    fork = len(branches) == 2 and {e.target for e in branches} == {"a", "b"}
    exits = not graph.outgoing("end") and all(
        [e.target for e in graph.outgoing(name)] == ["end"] for name in ("a", "b")
    )
    return complete, prefix, fork, exits


def evaluate(graph: Graph) -> dict[str, bool]:
    complete, prefix, fork, exits = topology(graph)
    nodes = {n.id: n for n in graph.nodes}
    total = nodes.get("total")
    calculation = bool(total and total.formula == "delivered" and total.value_type == "number")
    branches = graph.outgoing("gate")
    conditions = (
        len(branches) == 2
        and all(e.split == LIMIT for e in branches)
        and sum(e.matches(LIMIT) for e in branches) == 1
    )
    statuses = {n.status for n in graph.nodes if n.kind == "edit"} == {"director", "buyer"}
    routing = (
        fork
        and conditions
        and all(
            nodes[e.target].status == ("director" if e.matches(LIMIT) else "buyer")
            for e in branches
        )
    )
    return {
        "Добавлены все шесть блоков": complete,
        "После старта рассчитывается сумма, затем выполняется ветвление": prefix,
        "Сумма числовая и включает доставку": calculation,
        "Из шлюза выходят две линии к разным действиям": fork,
        "Условия делят суммы без пропусков и пересечений на границе 100 000 ₽": conditions,
        "Заданы оба статуса заявки": statuses,
        "От 100 000 ₽ заявка идёт директору, ниже — закупщику": routing,
        "Обе ветви ведут к завершению без обратных связей": exits,
    }


def simulate(graph: Graph, goods: int, freight: int) -> Status | None:
    """Trace one input. Invalid topology or ambiguous routing returns no status."""
    if not all(topology(graph)):
        return None
    variable = graph.node("total")
    if variable.value_type != "number" or variable.formula is None:
        return None
    amount = {"goods": goods, "freight": freight, "delivered": goods + freight}[variable.formula]
    paths = [e for e in graph.outgoing("gate") if e.matches(amount)]
    return graph.node(paths[0].target).status if len(paths) == 1 else None
