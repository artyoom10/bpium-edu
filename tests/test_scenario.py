import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.scenario import Graph, evaluate, exercise, simulate
from bpium_edu.ui.scenario import MODES, SOURCES, diagram

ROOT = Path(__file__).resolve().parents[1]


def solved():
    graph = exercise("repair")
    graph.outgoing("gate")[0].operator = ">="
    return graph


def test_repair_boundary_and_equivalent_solution():
    graph = exercise("repair")
    assert 0 < sum(evaluate(graph).values()) < 8
    assert simulate(graph, 95000, 5000) is None
    high, low = graph.outgoing("gate")
    high.operator = ">="
    assert all(evaluate(graph).values())
    assert [simulate(graph, x, 5000) for x in (94999, 95000, 95001)] == [
        "buyer",
        "director",
        "director",
    ]
    low.operator = "<="
    assert simulate(graph, 95000, 5000) is None
    high.operator = ">"
    high.limit = low.limit = 99999
    high.target, low.target = low.target, high.target
    assert not all(evaluate(graph).values())
    graph.node("a").status = "buyer"
    graph.node("b").status = "director"
    graph.edges.reverse()
    assert all(evaluate(graph).values())
    assert simulate(graph, 95000, 5000) == "director"


def test_invalid_graph_contract_and_schema():
    assert Graph.model_json_schema() == json.loads(
        (ROOT / "content/purchase.schema.json").read_text(encoding="utf-8")
    )
    data = solved().model_dump()
    for key, index, change in [
        ("nodes", 0, {"kind": "assign"}),
        ("nodes", 4, {"id": "a"}),
        ("nodes", 3, {"value_type": "number"}),
        ("edges", 0, {"id": "next"}),
        ("edges", 2, {"target": "absent"}),
        ("edges", 2, {"limit": True}),
        ("edges", 2, {"limit": "100000"}),
        ("edges", 1, {"operator": "<"}),
    ]:
        invalid = solved().model_dump()
        invalid[key][index].update(change)
        with pytest.raises(ValidationError):
            Graph.model_validate(invalid)
    data["nodes"].pop()
    with pytest.raises(ValidationError):
        Graph.model_validate(data)


def test_every_mode_starts_unsolved_and_renders():
    for mode in MODES:
        draft = exercise(mode)
        assert draft == Graph.model_validate_json(draft.model_dump_json())
        assert not all(evaluate(draft).values())
        assert all(n.kind in SOURCES for n in draft.nodes)
        assert diagram(draft, "start").count(" -> ") == len(draft.edges)
    graph = solved()
    graph.node("total").value_type = "text"
    assert simulate(graph, 95000, 5000) is None
    assert not all(evaluate(graph).values())
    graph = solved()
    graph.edges[-1].target = "gate"
    assert simulate(graph, 95000, 5000) is None
    assert not all(evaluate(graph).values())


def open_editor(filename):
    app = AppTest.from_file(ROOT / filename, default_timeout=20).run()
    app.sidebar.radio[0].set_value("Конструктор").run()
    assert not app.exception
    return app


@pytest.mark.ui
@pytest.mark.parametrize("filename", ["public_app.py", "streamlit_app.py"])
def test_fix_and_reset_in_both_editors(filename):
    app = open_editor(filename)
    app.button(key="flow_repair_check").click().run()
    assert not app.exception and not app.success
    assert "gate -> a" in app.get("graphviz_chart")[0].proto.spec
    app.selectbox(key="flow_repair_gate_high_op").set_value(">=").run()
    assert not app.get("progress")
    app.button(key="flow_repair_check").click().run()
    assert not app.exception and app.success
    app.button(key="flow_repair_reset").click().run()
    assert not app.exception and not app.success
    assert app.selectbox(key="flow_repair_gate_high_op").value == ">"


@pytest.mark.ui
def test_build_purchase_route_from_empty_canvas():
    app = open_editor("public_app.py")
    app.selectbox(key="flow_mode").set_value("build").run()
    for name in ("total", "gate", "a", "b"):
        app.button(key="flow_build_add_" + name).click().run()

    def set_field(field, value):
        app.selectbox(key="flow_build_" + field).set_value(value).run()
        assert not app.exception

    set_field("start_first", "total")
    set_field("active", "total")
    set_field("total_type", "number")
    set_field("total_formula", "delivered")
    set_field("total_next", "gate")
    set_field("active", "gate")
    for slot, target, op in (("high", "a", ">="), ("low", "b", "<")):
        set_field("gate_" + slot, target)
        set_field("gate_" + slot + "_op", op)
        app.number_input(key="flow_build_gate_" + slot + "_limit").set_value(100000).run()
    for name, status in (("a", "director"), ("b", "buyer")):
        set_field("active", name)
        set_field(name + "_status", status)
        set_field(name + "_finish-" + name, "end")
    app.button(key="flow_build_check").click().run()
    assert not app.exception and app.success
    assert all(evaluate(app.session_state["flow_build_graph"]).values())


@pytest.mark.ui
@pytest.mark.parametrize("mode", ["fill", "configure", "order", "connect"])
def test_complete_guided_exercises(mode):
    app = open_editor("public_app.py")
    app.selectbox(key="flow_mode").set_value(mode).run()
    prefix = f"flow_{mode}_"

    def select(field, value):
        app.selectbox(key=prefix + field).set_value(value).run()

    if mode == "fill":
        select("total_type", "number")
        select("total_formula", "delivered")
    elif mode == "configure":
        select("a_status", "director")
        select("active", "b")
        select("b_status", "buyer")
    elif mode == "order":
        select("start_first", "total")
        select("active", "total")
        select("total_next", "gate")
    else:
        for slot, target, op in (("high", "b", "<="), ("low", "a", ">")):
            select("gate_" + slot, target)
            select("gate_" + slot + "_op", op)
            app.number_input(key=prefix + "gate_" + slot + "_limit").set_value(99999).run()
    app.button(key=prefix + "check").click().run()
    assert not app.exception and app.success
