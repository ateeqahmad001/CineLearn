"""Offline tests (no rendering): registry vs components, executor, validator messages.

    python -m cinelearn.tests.test_spec        (plain script; pytest is not installed)
"""
import copy
import json
import os
import shutil
import tempfile

from cinelearn import executor, registry
from cinelearn.spec import SceneSpec, SpecError, TopicSpec, expand_scene

SPEC = os.path.join(os.path.dirname(__file__), "..", "specs", "binary_search")
# Temp files stay inside the project, never in the system /tmp.
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TMP_BASE = os.path.join(REPO, "tmp_tests")
os.makedirs(TMP_BASE, exist_ok=True)
TMP = tempfile.mkdtemp(prefix="cinelearn_test_", dir=TMP_BASE)


def load(name):
    with open(os.path.join(SPEC, name), encoding="utf-8") as f:
        return json.load(f)


TOPIC = TopicSpec(**load("topic.json"))
TRACE = executor.execute(TOPIC.reference_impl, [r.model_dump() for r in TOPIC.runs], TMP)


def test_registry_matches_components():
    import cinelearn.lib as lib
    from cinelearn.lib import theme
    classes = {name: getattr(lib, name) for name in registry.REGISTRY}
    for name, spec in registry.REGISTRY.items():
        for op in spec["ops"]:
            assert getattr(getattr(classes[name], op), "is_op", False), f"{name}.{op} missing"
    assert sorted(theme.STATES) == registry.STATES


def test_trace_values():
    found = TRACE["found"]
    assert [e["kind"] for e in found] == ["start", "probe", "go_right", "probe", "found"]
    assert found[-1]["comparisons"] == 2 and found[-1]["index"] == 5
    assert TRACE["not_found"][-1] == {"seq": 7, "kind": "not_found", "low": 2, "high": 1, "target": 4, "comparisons": 3}
    assert TRACE["worst"][-1]["comparisons"] == 4


def test_all_scenes_valid():
    for s in TOPIC.scenes:
        expand_scene(SceneSpec(**load(f"scene{s.n}.json")), TOPIC, TRACE)


EXEC_CASES = [
    ("import os\ndef run(inp, trace):\n    pass", "import of 'os' not allowed"),
    ("def run(inp, trace):\n    open('x')", "'open' not allowed"),
    ("def go(inp, trace):\n    pass", "run(inp, trace)"),
    ("def run(inp, trace):\n    while True:\n        pass", "timed out"),
    ("def run(inp, trace):\n    pass", "no events emitted"),
]


def test_executor_rejects():
    for src, msg in EXEC_CASES:
        try:
            executor.execute(src, [{"name": "a", "input": {}}], TMP)
        except executor.ExecError as e:
            assert msg in "\n".join(e.args[0]), (msg, e.args[0])
        else:
            raise AssertionError(f"no error for: {msg}")


def _probe_ops(r):
    return r["steps"][1]["cases"]["probe"]["ops"]


def _same_beat(r):
    _probe_ops(r).append({"on": "arr", "do": "set_value", "args": {"i": "[[mid]]", "value": 0}, "with_prev": True})


SPEC_CASES = [
    (3, lambda r: _probe_ops(r)[0].update(do="move_pointer"), "has no op 'move_pointer'"),
    (3, lambda r: r["steps"][1]["cases"]["probe"].update(narration="mid is [[middle]]"), "[[middle]] is not a field"),
    (3, lambda r: _probe_ops(r)[2]["args"].update(state="orange"), "must be state"),
    (3, lambda r: _probe_ops(r)[0]["args"].update(name="pivot"), "not declared in pointers"),
    (3, lambda r: r["steps"][0].update(show=["arr"]), "not shown yet"),
    (3, lambda r: r["components"][0].update(slot="left"), "not in layout"),
    (3, lambda r: r["steps"][0].update(narration="mid is $\\frac{a}{b}$"), "write math in words"),
    (3, _same_beat, "same element"),
    (1, lambda r: r["components"][0]["args"].update(values="$run.missing.input.array"), "bad reference"),
    (1, lambda r: r["steps"][2]["ops"][1]["args"].update(i=8), "outside 0..7"),
]


def test_validator_messages():
    for scene_no, mutate, msg in SPEC_CASES:
        raw = copy.deepcopy(load(f"scene{scene_no}.json"))
        mutate(raw)
        try:
            expand_scene(SceneSpec(**raw), TOPIC, TRACE)
        except SpecError as e:
            assert any(msg in err for err in e.errors), (msg, e.errors)
        else:
            raise AssertionError(f"no error for: {msg}")


def test_normaliser():
    from cinelearn.spec import normalize_narration as nz
    assert nz("Mid is (0 + 4) // 2 = 2.") == "Mid is (0 plus 4) divided by 2 equals 2."
    assert nz("Since 5 > 4, high becomes mid - 1.") == "Since 5 is greater than 4, high becomes mid minus 1."
    assert nz("Stop when low <= high is false, i.e. low > high.") == \
        "Stop when low is at most high is false, i.e. low is greater than high."
    assert nz("a left-most value") == "a left-most value"          # hyphen inside a word stays


def _walk_case(r, kind="probe"):
    return r["steps"][1]["cases"][kind]


NARRATION_CASES = [
    # a placeholder that is not a field name survives resolution
    (lambda r: _walk_case(r).update(narration="After [[log2(n)]] steps we stop."), "must be exactly one event field name"),
    # literal digit in a walk case
    (lambda r: _walk_case(r).update(narration="Mid is 3 and the value is [[value]]."), "literal number(s) ['3']"),
    # fewer than 3 steps (intro + walk limited to 1 event)
    (lambda r: r["steps"][1]["walk"].update(limit=1), "at least 3"),
    # the same sentence for every probe event
    (lambda r: _walk_case(r).update(narration="We look at the middle value."), "is spoken 2 times"),
]


def test_narration_checks():
    for mutate, msg in NARRATION_CASES:
        raw = copy.deepcopy(load("scene3.json"))
        mutate(raw)
        try:
            expand_scene(SceneSpec(**raw), TOPIC, TRACE)
        except SpecError as e:
            assert any(msg in err for err in e.errors), (msg, e.errors)
        else:
            raise AssertionError(f"no error for: {msg}")
    # symbols are fixed silently, not reported
    raw = copy.deepcopy(load("scene3.json"))
    _walk_case(raw).update(narration="Mid = [[mid]], since ([[low]] + [[high]]) // two = [[mid]].")
    _, steps = expand_scene(SceneSpec(**raw), TOPIC, TRACE)
    probe = [s for s in steps if "narration_before_normalising" in s][0]
    assert probe["narration"] == "Mid equals 3, since (0 plus 7) divided by two equals 3.", probe


def test_signature_check():
    """llm_code static check: op/constructor arguments vs registry; components only via self.place."""
    from cinelearn.llm_code import static_check
    head = ("from cinelearn.lib import *\n\nclass Scene1(CineScene):\n    def construct(self):\n"
            "        self.setup_scene(title='t', layout_name='main_side', pointer_order=['mid'])\n"
            "        arr = self.place(ArrayRow(values=[1, 3, 5], pointers=['mid']), 'main')\n")
    ok = head + "        with self.step('a'):\n            self.beat(arr.set_value(i=2, value=5))\n        self.end_scene()\n"
    assert static_check(ok, "Scene1") == []
    bad_arg = ok.replace("value=5", "val=5")
    assert any("ArrayRow.set_value takes (i, value); got unknown argument(s) ['val']" in p
               for p in static_check(bad_arg, "Scene1"))
    unplaced = ok.replace("self.beat(arr.set_value(i=2, value=5))", "self.beat(Formula(latex='x').transform_to(latex='y'))")
    assert any("Formula(...) must be created with name = self.place" in p for p in static_check(unplaced, "Scene1"))
    wrong_op = ok.replace("set_value(i=2, value=5)", "move_pointer(name='mid', i=1)")
    assert any("ArrayRow has no op 'move_pointer'" in p for p in static_check(wrong_op, "Scene1"))
    # layout and panel names
    panel = ok.replace("        with self.step", "        vars = self.place(VarPanel(names=['low']), 'side')\n        with self.step") \
              .replace("self.beat(arr.set_value(i=2, value=5))", "self.beat(vars.set(name='mid', value=1))")
    assert any("VarPanel 'vars' has no variable 'mid' (its names: ['low'])" in p for p in static_check(panel, "Scene1"))
    assert static_check(panel.replace("name='mid'", "name='low'"), "Scene1") == []
    bad_slot = panel.replace("'side')", "'left')")
    assert any("slot 'left' is not in this layout" in p for p in static_check(bad_slot, "Scene1"))
    twice = panel.replace("'side')", "'main')")
    assert any("slot 'main' already holds 'arr'" in p for p in static_check(twice, "Scene1"))
    empty = ok.replace("self.beat(arr.set_value(i=2, value=5))", "pass").replace(
        "        with self.step", "        f = self.place(Formula(latex=''), 'side')\n        with self.step")
    assert any("Formula latex is empty" in p for p in static_check(empty, "Scene1"))
    from cinelearn.lib import Formula
    try:
        Formula("")
    except ValueError as e:
        assert r"\text{steps}" in str(e), str(e)
    else:
        raise AssertionError("empty Formula accepted")
    bad_layout = ok.replace("layout_name='main_side'", "layout_name='three_col'")
    assert any("unknown layout 'three_col'" in p for p in static_check(bad_layout, "Scene1"))


def test_ops_check():
    """llm_code.ops_check: op numbers must match the trace step the sentence is about."""
    from cinelearn.llm_code import ops_check
    def step(text, *ops):
        return {"narration": text, "ops": [{"obj": o[0], "op": o[1], "args": o[2]} for o in ops]}
    ok = [step("Low is 0 and high is 7, so mid is 3. The value there is 7.",
               ("ArrayRow#1", "point", {"name": "mid", "i": 3}), ("VarPanel#1", "set", {"name": "mid", "value": 3}))]
    assert ops_check(ok, TRACE["found"])[0] == []
    value_in_mid = [step("The value at mid is 7, which is less than 11.",
                         ("ArrayRow#1", "set_state", {"i": 3, "state": "compare"}),
                         ("VarPanel#1", "set", {"name": "mid", "value": 7}))]
    probs = ops_check(value_in_mid, TRACE["found"])[0]
    assert len(probs) == 1 and "panel mid set to 7, but mid = 3" in probs[0], probs
    # tie between 'probe' and 'go_right' (same numbers): the event the op agrees with wins, no false alarm
    walk = [step("Low is 0 and high is 2, so mid is 1, holding 3.", ("ArrayRow#1", "point", {"name": "mid", "i": 1})),
            step("3 is less than 4, so low moves to 2.", ("ArrayRow#1", "point", {"name": "low", "i": 2}),
                 ("VarPanel#1", "set", {"name": "low", "value": 2}))]
    nf = TRACE["not_found"]
    probs, align = ops_check(walk, nf[nf.index(next(e for e in nf if e["kind"] == "probe" and e["mid"] == 1)):])
    assert probs == [] and align[1].endswith("go_right"), (probs, align)


def test_same_beat_ranges():
    """set_range_state on disjoint ranges may share a beat; overlapping ranges may not."""
    def scene_with(second_lo):
        raw = copy.deepcopy(load("scene1.json"))
        raw["steps"][3]["ops"] = [
            {"on": "arr", "do": "set_range_state", "args": {"lo": 0, "hi": 1, "state": "discarded"}},
            {"on": "arr", "do": "set_range_state", "args": {"lo": second_lo, "hi": 4, "state": "frontier"},
             "with_prev": True}]
        return SceneSpec(**raw)
    expand_scene(scene_with(3), TOPIC, TRACE)          # cells 0-1 and 3-4: fine
    try:
        expand_scene(scene_with(1), TOPIC, TRACE)      # cell 1 in both: clash
    except SpecError as e:
        assert any("same element" in err for err in e.errors), e.errors
    else:
        raise AssertionError("overlapping ranges accepted")


def test_api_card_covers_registry():
    from cinelearn import api_card
    ops = {(c, o) for c, spec in registry.REGISTRY.items() for o in spec["ops"]}
    assert set(api_card.OP_DOCS) == ops, set(api_card.OP_DOCS) ^ ops
    assert set(api_card.COMPONENT_DOCS) == set(registry.REGISTRY)
    assert set(api_card.STATE_DOCS) == set(registry.STATES)
    text = api_card.card()
    assert all(f"- {o}(" in text for _, o in ops)


def test_example_spec_valid():
    """The prompt example must itself pass every check, or it teaches the model wrong things."""
    ex = os.path.join(os.path.dirname(__file__), "..", "prompts", "example")
    topic = TopicSpec(**json.load(open(os.path.join(ex, "topic.json"), encoding="utf-8")))
    trace = executor.execute(topic.reference_impl, [r.model_dump() for r in topic.runs], TMP)
    assert [e["kind"] for e in trace["main"]] == ["start", "new_best", "keep", "keep", "keep", "done"]
    scene = SceneSpec(**json.load(open(os.path.join(ex, "scene2.json"), encoding="utf-8")))
    comps, steps = expand_scene(scene, topic, trace)
    assert len(steps) == 7


def test_prompts_fill():
    from cinelearn import api_card, llm_plan
    here = os.path.join(os.path.dirname(__file__), "..", "prompts")
    a = llm_plan.fill(llm_plan.read(os.path.join(here, "prompt_topic.txt")), TOPIC="T", DESCRIPTION="D",
                      COMPONENTS="C", EXAMPLE_TOPIC="E")
    b = llm_plan.fill(llm_plan.read(os.path.join(here, "prompt_scene.txt")), TOPIC_SPEC="{}", EVENTS="{}", N="1",
                      SCENE_ENTRY="{}", API_CARD=api_card.card(), EXAMPLE_SCENE="{}")
    assert "<<" not in a + b
    # the Binary Search answers must not leak into the prompts
    for text in (a, b, api_card.card()):
        assert "Binary" not in text and "low + high" not in text.replace("\\text{", "")


def test_executor_copies_fields():
    """A list changed after emit must keep the value it had when it was emitted."""
    src = "def run(inp, trace):\n    a = list(inp['a'])\n    trace.emit('before', a=a)\n    a.sort()\n    trace.emit('after', a=a)"
    t = executor.execute(src, [{"name": "r", "input": {"a": [3, 1, 2]}}], TMP)["r"]
    assert t[0]["a"] == [3, 1, 2] and t[1]["a"] == [1, 2, 3], t


def test_reserved_event_fields():
    try:
        executor.execute("def run(inp, trace):\n    trace.emit('x', seq=1)", [{"name": "a", "input": {}}], TMP)
    except executor.ExecError as e:
        assert "'seq' is reserved" in "\n".join(e.args[0])
    else:
        raise AssertionError("seq field accepted")


# Two unrelated trees: a split tree of lists and a labelled binary tree. Test data only;
# the component itself knows nothing about either.
SPLIT_TREE = {
    "nodes": {"r": [5, 2, 4, 7, 1, 3], "a": [5, 2, 4], "b": [7, 1, 3], "a1": [5], "a2": [2, 4],
              "b1": [7], "b2": [1, 3]},
    "parent": {"a": "r", "b": "r", "a1": "a", "a2": "a", "b1": "b", "b2": "b"},
}
LABEL_TREE = {"nodes": {"8": 8, "3": 3, "10": 10, "1": 1, "6": 6, "14": 14},
              "parent": {"3": "8", "10": "8", "1": "3", "6": "3", "14": "10"}}


def test_tree_registry_checks():
    from cinelearn.registry import check_init, check_op, touches
    assert check_init("TreeView", SPLIT_TREE) == [] and check_init("TreeView", LABEL_TREE) == []
    cases = [
        ({"nodes": {"a": 1, "b": 2}, "parent": {}}, "no entry in parent"),
        ({"nodes": {"a": 1, "b": 2}, "parent": {"b": "z"}}, "not in nodes"),
        ({"nodes": {"a": 1, "b": 2, "c": 3}, "parent": {"b": "c", "c": "b"}}, "not connected to a root"),
        ({"nodes": {"a": [1, 2, 3, 4, 5, 6, 7, 8, 9]}, "parent": {}}, "allowed 1..8"),
        ({"nodes": {"a": "toolong"}, "parent": {}}, "longer than 4"),
        ({"nodes": {str(k): k for k in range(7)}, "parent": {str(k): str(k - 1) for k in range(1, 7)}}, "7 levels"),
    ]
    for args, msg in cases:
        errs = check_init("TreeView", args)
        assert any(msg in e for e in errs), (msg, errs)
    op_cases = [
        (SPLIT_TREE, "set_state", {"node": "x", "state": "done"}, "not in nodes"),
        (SPLIT_TREE, "set_cell_state", {"node": "a", "i": 3, "state": "compare"}, "outside 0..2"),
        (LABEL_TREE, "set_cell_state", {"node": 3, "i": 0, "state": "compare"}, "is a label"),
        (SPLIT_TREE, "set_value", {"node": "a2", "value": [2, 4, 9]}, "has 2 cells"),
        (SPLIT_TREE, "set_value", {"node": "a2", "value": 2}, "give a list"),
        (SPLIT_TREE, "reveal_level", {"depth": 5}, "not in the tree"),
    ]
    for init, op, args, msg in op_cases:
        errs = check_op("TreeView", init, op, args)
        assert any(msg in e for e in errs), (msg, errs)
    assert check_op("TreeView", LABEL_TREE, "reveal", {"node": 6}) == []          # int id works
    # two cells of one node may change in one beat; a cell and its whole node may not
    t1 = touches("TreeView", SPLIT_TREE, "set_cell_state", {"node": "a", "i": 0, "state": "compare"})
    t2 = touches("TreeView", SPLIT_TREE, "set_cell_state", {"node": "a", "i": 1, "state": "compare"})
    t3 = touches("TreeView", SPLIT_TREE, "set_state", {"node": "a", "state": "done"})
    assert not t1 & t2 and t1 & t3
    lvl = touches("TreeView", SPLIT_TREE, "reveal_level", {"depth": 1})
    assert ("node", "a") in lvl and ("node", "b") in lvl and ("node", "a1") not in lvl


def test_tree_layout():
    """Parents centred over their children, no overlap within a level, hidden nodes invisible."""
    from cinelearn.lib import TreeView
    for data in (SPLIT_TREE, LABEL_TREE):
        t = TreeView(**data, hidden=True)
        for k, kids in t.children.items():
            if kids:
                mid = (t.nodes[kids[0]].get_x() + t.nodes[kids[-1]].get_x()) / 2
                assert abs(t.nodes[k].get_x() - mid) < 1e-6, (k, kids)
                assert all(t.nodes[c].get_y() < t.nodes[k].get_y() for c in kids)
        by_level = {}
        for k, d in t.level.items():
            by_level.setdefault(d, []).append(t.nodes[k])
        for row in by_level.values():
            row.sort(key=lambda m: m.get_x())
            for a, b in zip(row, row[1:]):
                assert a.get_right()[0] + 0.3 < b.get_left()[0], "nodes overlap in a level"
        assert t.nodes[t.roots[0]][0][0].get_fill_opacity() == 1
        assert all(t.nodes[k][0][0].get_fill_opacity() == 0 for k in t.nodes if k not in t.roots)


# Binary tree where several nodes have one child: side decides where it goes.
SIDE_TREE = {"nodes": {"8": 8, "3": 3, "10": 10, "6": 6, "14": 14, "13": 13},
             "parent": {"3": "8", "10": "8", "6": "3", "14": "10", "13": "14"},
             "side": {"3": "left", "10": "right", "6": "right", "14": "right", "13": "left"}}


def test_tree_side():
    from cinelearn.registry import check_init
    from cinelearn.lib import TreeView
    assert check_init("TreeView", SIDE_TREE) == []
    bad = [
        ({"side": {"8": "left"}}, "is the root"),
        ({"side": {"3": "up"}}, 'must be "left" or "right"'),
        ({"side": {"3": "left"}}, "have no side, but a sibling has one"),
        ({"side": {"3": "left", "10": "left"}}, "2 left children"),
        ({"side": {"99": "left"}}, "not a node"),
    ]
    for change, msg in bad:
        errs = check_init("TreeView", dict(SIDE_TREE, **change))
        assert any(msg in e for e in errs), (msg, errs)
    t = TreeView(**SIDE_TREE)
    x = {k: n.get_x() for k, n in t.nodes.items()}
    assert x["3"] < x["8"] < x["10"]
    assert x["6"] > x["3"] and x["14"] > x["10"] and x["13"] < x["14"], x
    # a left child listed after its right sibling is still drawn on the left
    swapped = dict(SIDE_TREE, nodes={k: SIDE_TREE["nodes"][k] for k in ["8", "10", "3", "6", "14", "13"]})
    t2 = TreeView(**swapped)
    assert t2.nodes["3"].get_x() < t2.nodes["10"].get_x()


def test_tree_static_check():
    from cinelearn.llm_code import static_check
    code = ("from cinelearn.lib import *\n\nclass Scene1(CineScene):\n    def construct(self):\n"
            "        self.setup_scene(title='t', layout_name='single')\n"
            f"        t = self.place(TreeView(nodes={LABEL_TREE['nodes']!r}, parent={LABEL_TREE['parent']!r}, hidden=True), 'main')\n"
            "        with self.step('a'):\n            self.show(t)\n            self.beat(t.reveal(node='3'))\n"
            "        self.end_scene()\n")
    assert static_check(code, "Scene1") == [], static_check(code, "Scene1")
    bad = code.replace("t.reveal(node='3')", "t.reveal(id='3')")
    assert any("unknown argument(s) ['id']" in p for p in static_check(bad, "Scene1"))


# Graph test data only; GraphView knows no algorithm.
# Three components: a 4-cycle, a triangle, one edge.
COMP_GRAPH = {"nodes": ["A", "B", "C", "D", "E", "F", "G", "H", "I"],
              "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "D"], ["E", "F"], ["F", "G"], ["E", "G"],
                        ["H", "I"]]}
# Stress case: directed, weighted, 10 nodes, 15 edges.
DAG = {"nodes": ["S", "A", "B", "C", "D", "E", "F", "G", "H", "T"],
       "edges": [["S", "A", 4], ["S", "B", 2], ["S", "C", 7], ["A", "D", 5], ["B", "D", 8], ["B", "E", 3],
                 ["C", "E", 1], ["C", "F", 6], ["D", "G", 2], ["E", "G", 4], ["E", "H", 9], ["F", "H", 3],
                 ["G", "T", 6], ["H", "T", 1], ["A", "B", 2]],
       "directed": True, "layout": "layered", "root": "S"}


def test_graph_registry_checks():
    from cinelearn.registry import check_init, check_op, touches
    assert check_init("GraphView", COMP_GRAPH) == [] and check_init("GraphView", DAG) == []
    cases = [
        ({"nodes": ["A", "A"], "edges": []}, "duplicate node ids"),
        ({"nodes": ["A", "LONG"], "edges": []}, "longer than 3"),
        ({"nodes": ["A", "B"], "edges": [["A", "Z"]]}, "not in nodes"),
        ({"nodes": ["A", "B"], "edges": [["A", "A"]]}, "to itself"),
        ({"nodes": ["A", "B"], "edges": [["A", "B"], ["B", "A"]]}, "appears twice"),
        ({"nodes": ["A", "B"], "edges": [["A"]]}, "must be [u, v]"),
        ({"nodes": ["A", "B"], "edges": [], "layout": "spring"}, "unknown"),
        ({"nodes": ["A", "B"], "edges": [], "root": "Q"}, "root 'Q' not in nodes"),
        ({"nodes": [str(i) for i in range(11)], "edges": []}, "allowed 1..10"),
    ]
    for args, msg in cases:
        errs = check_init("GraphView", args)
        assert any(msg in e for e in errs), (msg, errs)
    # a directed graph may have both directions
    assert check_init("GraphView", {"nodes": ["A", "B"], "edges": [["A", "B"], ["B", "A"]], "directed": True}) == []
    op_cases = [
        (COMP_GRAPH, "set_node_state", {"node": "Z", "state": "visited"}, "not in nodes"),
        (COMP_GRAPH, "set_edge_state", {"u": "A", "v": "D", "state": "visited"}, "no edge A-D"),
        (DAG, "set_edge_state", {"u": "A", "v": "S", "state": "visited"}, "in that direction"),
        (COMP_GRAPH, "node_label", {"node": "A", "text": "d=10"}, None),
        (COMP_GRAPH, "node_label", {"node": "A", "text": "dist=1"}, "longer than 4"),
    ]
    for init, op, args, msg in op_cases:
        errs = check_op("GraphView", init, op, args)
        assert (errs == []) if msg is None else any(msg in e for e in errs), (msg, errs)
    assert check_op("GraphView", COMP_GRAPH, "set_edge_state", {"u": "B", "v": "A", "state": "done"}) == []
    # one edge, either order, is the same element; a node and its tag are different elements
    t1 = touches("GraphView", COMP_GRAPH, "set_edge_state", {"u": "A", "v": "B", "state": "done"})
    t2 = touches("GraphView", COMP_GRAPH, "set_edge_state", {"u": "B", "v": "A", "state": "done"})
    t3 = touches("GraphView", COMP_GRAPH, "set_node_state", {"node": "A", "state": "done"})
    t4 = touches("GraphView", COMP_GRAPH, "node_label", {"node": "A", "text": "c1"})
    assert t1 & t2 and not t3 & t4 and not t1 & t3


def test_graph_layout():
    """Deterministic; components side by side without overlap; nodes far enough apart;
    no edge through another node, for every layout kind."""
    import math
    from cinelearn import graph_layout as gl
    comps = gl.components(COMP_GRAPH["nodes"], COMP_GRAPH["edges"])
    assert comps == [["A", "B", "C", "D"], ["E", "F", "G"], ["H", "I"]], comps
    for kind in gl.LAYOUTS:
        for g in (COMP_GRAPH, DAG):
            pos = gl.layout(g["nodes"], g["edges"], kind, g.get("root"))
            assert pos == gl.layout(g["nodes"], g["edges"], kind, g.get("root")), "not deterministic"
            pts = list(pos.values())
            dmin = min(math.dist(a, b) for i, a in enumerate(pts) for b in pts[i + 1:])
            assert dmin >= (gl.LEVEL_STEP if kind == "layered" else gl.SPACING) - 1e-6, (kind, dmin)
            if g is COMP_GRAPH:
                boxes = [(min(pos[n][0] for n in c), max(pos[n][0] for n in c)) for c in comps]
                assert all(a[1] + 1.0 < b[0] for a, b in zip(boxes, boxes[1:])), (kind, boxes)
            if kind in ("auto", "layered"):
                bad = gl.edge_node_conflicts(pos, g["edges"], 0.5)
                assert bad == [], (kind, bad)
    # the 4-cycle A-B-D-C must not be drawn as a crossed bow-tie
    auto = gl.layout(COMP_GRAPH["nodes"], COMP_GRAPH["edges"], "auto")
    assert gl.crossings(auto, COMP_GRAPH["edges"]) == 0
    assert gl.crossings({"a": (0, 0), "b": (1, 1), "c": (0, 1), "d": (1, 0)}, [["a", "b"], ["c", "d"]]) == 1
    lay = gl.layout(DAG["nodes"], DAG["edges"], "layered", "S")
    assert lay["S"][1] > lay["A"][1] > lay["D"][1] > lay["T"][1]       # levels by distance from root


def test_graph_component():
    from cinelearn.lib import GraphView
    g = GraphView(**COMP_GRAPH, hidden=True)
    assert all(m.get_fill_opacity() == 0 for m in (g.nodes["A"][0], g.nodes["I"][0]))
    assert ("A", "B") in g.edges and g._key("B", "A") == ("A", "B")
    d = GraphView(**DAG)
    assert ("A", "S") not in d.edges and ("S", "A") in d.edges and len(d.weights) == 15
    # a tag never points along one of its node's edges
    import math
    for n, (dx, dy) in g.tag_dir.items():
        for e in COMP_GRAPH["edges"]:
            if n in e:
                m = e[1] if e[0] == n else e[0]
                a = math.atan2(g.pos[m][1] - g.pos[n][1], g.pos[m][0] - g.pos[n][0])
                diff = abs((math.atan2(dy, dx) - a + math.pi) % (2 * math.pi) - math.pi)
                assert diff > 0.5, (n, m, diff)


def test_seq_registry_checks():
    from cinelearn.registry import check_init, check_op, sim_apply, sim_start, touches
    assert check_init("SequenceView", {"kind": "queue"}) == []
    assert check_init("SequenceView", {"kind": "stack", "items": [1, 2], "capacity": 8, "label": "stack"}) == []
    assert check_init("SequenceView", {"kind": "queue", "capacity": 10}) == []
    cases = [
        ({"kind": "deque"}, "unknown"),
        ({"kind": "queue", "capacity": 11}, "outside 1..10"),
        ({"kind": "stack", "capacity": 9}, "not readable"),
        ({"kind": "queue", "capacity": 0}, "outside 1..10"),
        ({"kind": "queue", "items": [1, 2, 3], "capacity": 2}, "set capacity to 3"),
        ({"kind": "queue", "items": ["12345"]}, "longer than 4"),
        ({"kind": "queue", "items": [[1]]}, "short values"),
        ({"kind": "stack", "label": "a very long label"}, "longer than 12"),
    ]
    for args, msg in cases:
        errs = check_init("SequenceView", args)
        assert any(msg in e for e in errs), (msg, errs)

    def run(init, ops):
        """Apply ops like the validator does; return the first error list (or []) and the sim."""
        sim = sim_start("SequenceView", init)
        for op, args in ops:
            errs = check_op("SequenceView", init, op, args, sim)
            if errs:
                return errs, sim
            sim_apply("SequenceView", init, sim, op, args)
        return [], sim
    # FIFO vs LIFO: the same ops leave different contents
    ops = [("push", {"value": "a"}), ("push", {"value": "b"}), ("push", {"value": "c"}), ("pop", {})]
    assert run({"kind": "queue"}, ops)[1]["items"] == ["b", "c"]
    assert run({"kind": "stack"}, ops)[1]["items"] == ["a", "b"]
    errs, _ = run({"kind": "stack", "capacity": 2}, ops)
    assert any("would hold 3 items, but capacity is 2" in e for e in errs), errs
    errs, _ = run({"kind": "queue", "items": ["x"]}, [("pop", {}), ("pop", {})])
    assert any("queue is empty (pushes so far: 0, pops: 1)" in e for e in errs), errs
    errs, _ = run({"kind": "stack", "items": [1, 2]}, [("set_state", {"i": 2, "state": "done"})])
    assert any("i=2 but the stack holds 2 items (0 = the top; 0..1)" in e for e in errs), errs
    errs, _ = run({"kind": "queue"}, [("set_value", {"i": 0, "value": 1})])
    assert any("it is empty" in e for e in errs), errs
    errs, _ = run({"kind": "queue"}, [("push", {"value": "12345"})])
    assert any("longer than 4" in e for e in errs), errs
    # push / pop shift every position; set_state on different items can share a beat
    init = {"kind": "stack", "items": [1, 2, 3]}
    tp = touches("SequenceView", init, "push", {"value": 4})
    t0 = touches("SequenceView", init, "set_state", {"i": 0, "state": "active"})
    t1 = touches("SequenceView", init, "set_state", {"i": 1, "state": "active"})
    assert tp & t0 and tp & t1 and not t0 & t1
    assert sim_start("ArrayRow", {"values": [1]}) is None


def _seq_scene(ops_per_step, capacity=3):
    return {"n": 1, "title": "Sequence test", "layout": "split",
            "components": [{"id": "s", "type": "SequenceView", "slot": "left",
                            "args": {"kind": "stack", "capacity": capacity}}],
            "steps": [{"narration": f"Step number {w}.", "show": ["s"] if k == 0 else [],
                       "ops": [{"on": "s", "do": d, "args": a} for d, a in ops]}
                      for k, (w, ops) in enumerate(zip(["one", "two", "three", "four"], ops_per_step))]}


def test_seq_validator():
    """The op simulation runs inside expand_scene: errors name the step and the op."""
    good = [[("push", {"value": 1}), ("push", {"value": 2})], [("set_state", {"i": 1, "state": "visited"})],
            [("pop", {}), ("set_state", {"i": 0, "state": "done"})]]
    expand_scene(SceneSpec(**_seq_scene(good)), TOPIC, TRACE)
    bad = [
        ([[("push", {"value": 1})], [("pop", {})], [("pop", {})]], "step 3 op s.pop: pop: the stack is empty"),
        ([[("push", {"value": 1})], [("push", {"value": 2})], [("set_state", {"i": 2, "state": "done"})]],
         "holds 2 items"),
        ([[("push", {"value": v}) for v in range(4)], [], []], "capacity is 3"),
    ]
    for steps, msg in bad:
        try:
            expand_scene(SceneSpec(**_seq_scene(steps)), TOPIC, TRACE)
        except SpecError as e:
            assert any(msg in err for err in e.errors), (msg, e.errors)
        else:
            raise AssertionError(f"no error for: {msg}")
    # push and set_state in one beat touch the same element
    raw = _seq_scene(good)
    raw["steps"][2]["ops"][1]["with_prev"] = True
    try:
        expand_scene(SceneSpec(**raw), TOPIC, TRACE)
    except SpecError as e:
        assert any("same element" in err for err in e.errors), e.errors
    else:
        raise AssertionError("no same-beat error")


def test_seq_component():
    from cinelearn.layout import Box
    from cinelearn.lib import SequenceView
    q = SequenceView("queue", [3, 1, 4], capacity=5, label="queue")
    w, h = q.width, q.height
    assert q.tag_shown == {"front": True, "back": True}
    assert abs(q.cells[0].get_x() - q.slots[0].get_x()) < 1e-6 and len(q.slots) == 5
    st = SequenceView("stack", capacity=4)
    assert st.tag_shown == {"top": False} and not st.cells
    assert st.slots[1].get_y() > st.slots[0].get_y()               # stack grows upward
    # fit, then the size stays the same while items come and go
    q.fit(Box(0, 0, 5, 3), "t")
    w, h = q.width, q.height
    for o in (q.push(9), q.pop(), q.pop(), q.set_state(0, "active"), q.set_value(1, 7)):
        o.build()
    assert q.values == [4, 7] and q.states == ["active", "default"]     # (animations are not played here)
    assert abs(q.width - w) < 1e-6 and abs(q.height - h) < 1e-6
    st.fit(Box(0, 0, 3, 5), "t")
    for v in "abc":
        st.push(v).build()
    st.pop().build()
    st.set_state(0, "found").build()                               # 0 = top
    assert st.values == ["a", "b"] and st.states == ["default", "found"]
    for bad in (lambda: st.set_state(2, "done").build(), lambda: SequenceView("queue").fit(Box(0, 0, 5, 3)).pop().build()):
        try:
            bad()
        except IndexError:
            pass
        else:
            raise AssertionError("no IndexError")


# Hash table test data only; HashTableView never hashes.
CHAIN_TABLE = {"m": 7, "max_chain": 4}
OPEN_TABLE = {"m": 7, "mode": "open", "entries": [[10, 3]]}
MAP_TABLE = {"m": 5, "show_values": True, "entries": [["cat", 2, 1]]}


def test_hash_registry_checks():
    from cinelearn.registry import check_init, check_op, sim_apply, sim_start, touches
    for t in (CHAIN_TABLE, OPEN_TABLE, MAP_TABLE):
        assert check_init("HashTableView", t) == [], (t, check_init("HashTableView", t))
    cases = [
        ({"m": 12}, "allowed 1..11"),
        ({"m": 5, "mode": "cuckoo"}, "unknown"),
        ({"m": 5, "max_chain": 5}, "outside 1..4"),
        ({"m": 5, "entries": [[1, 5]]}, "outside 0..4"),
        ({"m": 5, "entries": [[1, 0], [1, 2]]}, "appears twice"),
        ({"m": 5, "entries": [[1, 0, 9]]}, "must be [key, bucket]"),
        ({"m": 5, "show_values": True, "entries": [[1, 0]]}, "must be [key, bucket, value]"),
        ({"m": 5, "mode": "open", "entries": [[1, 0], [6, 0]]}, "one per bucket"),
        ({"m": 5, "max_chain": 1, "entries": [[1, 0], [6, 0]]}, "raise max_chain"),
        ({"m": 5, "entries": [["apple", 0]]}, "at most 4 characters"),
    ]
    for args, msg in cases:
        errs = check_init("HashTableView", args)
        assert any(msg in e for e in errs), (msg, errs)

    def run(init, ops):
        sim = sim_start("HashTableView", init)
        for op, args in ops:
            errs = check_op("HashTableView", init, op, args, sim)
            if errs:
                return errs, sim
            sim_apply("HashTableView", init, sim, op, args)
        return [], sim
    ins = lambda k, b: ("insert", {"key": k, "bucket": b})
    errs, sim = run(CHAIN_TABLE, [ins(8, 1), ins(15, 1), ins(22, 1), ins(29, 1)])
    assert errs == [] and sim["chains"][1] == ["8", "15", "22", "29"]
    errs, _ = run(CHAIN_TABLE, [ins(8, 1), ins(15, 1), ins(22, 1), ins(29, 1), ins(36, 1)])
    assert any("max_chain is 4; set max_chain to 5 (at most 4)" in e for e in errs), errs
    assert any("already in the table (bucket 1)" in e for e in run(CHAIN_TABLE, [ins(8, 1), ins(8, 2)])[0])
    assert any("outside 0..6" in e for e in run(CHAIN_TABLE, [ins(8, 7)])[0])
    errs, _ = run(OPEN_TABLE, [ins(17, 3)])
    assert any("bucket 3 is occupied by 10 (open mode)" in e for e in errs), errs
    # a delete in open mode leaves a tombstone; a later insert may reuse the bucket
    errs, sim = run(OPEN_TABLE, [("delete", {"key": 10}), ins(17, 3)])
    assert errs == [] and sim["chains"][3] == ["17"] and 3 not in sim["tomb"]
    errs, _ = run(OPEN_TABLE, [("set_entry_state", {"key": 9, "state": "found"})])
    assert any("key 9 is not in the table (keys now: ['10'])" in e for e in errs), errs
    assert any("use put" in e for e in run(MAP_TABLE, [ins("dog", 0)])[0])
    assert any("use insert" in e for e in run(CHAIN_TABLE, [("put", {"key": 1, "value": 2, "bucket": 0})])[0])
    assert any("no values" in e for e in run(OPEN_TABLE, [("set_value", {"key": 10, "value": 2})])[0])
    assert run(MAP_TABLE, [("set_value", {"key": "cat", "value": 2})])[0] == []
    # touches: a chain delete moves the later entries; bucket colour and insert may share a beat
    _, sim = run(CHAIN_TABLE, [ins(8, 1), ins(15, 1), ins(22, 1)])
    td = touches("HashTableView", CHAIN_TABLE, "delete", {"key": 15}, sim)
    te = touches("HashTableView", CHAIN_TABLE, "set_entry_state", {"key": 22, "state": "found"}, sim)
    t8 = touches("HashTableView", CHAIN_TABLE, "set_entry_state", {"key": 8, "state": "found"}, sim)
    tb = touches("HashTableView", CHAIN_TABLE, "set_bucket_state", {"bucket": 1, "state": "active"}, sim)
    ti = touches("HashTableView", CHAIN_TABLE, "insert", {"key": 1, "bucket": 1}, sim)
    assert td & te and not td & t8 and not tb & ti and ti & td


def test_hash_component():
    from cinelearn.layout import Box
    from cinelearn.lib import HashTableView
    h = HashTableView(7, max_chain=4, entries=[[8, 1], [15, 1]])
    # the direction with the larger scale wins: a side slot gets a column, a wide flat slot a row
    side = HashTableView(7, max_chain=3).fit(Box(0, 0, 4.7, 4.9), "side")
    assert side.orient == "column", side.orient
    h.fit(Box(0, 0, 8.4, 4.9), "main")
    w, hh = h.width, h.height
    for o in (h.insert(22, 1), h.insert(3, 3), h.delete(15), h.set_bucket_state(1, "active"),
              h.set_entry_state(22, "found")):
        o.build()
    assert h.chains[1] == ["8", "22"] and h.chains[3] == ["3"] and h.estate["22"] == "found"
    assert abs(h.width - w) < 1e-6 and abs(h.height - hh) < 1e-6      # size never changes
    wide = HashTableView(11, max_chain=2).fit(Box(0, 0, 13.2, 4.9), "wide")
    assert wide.orient == "row", wide.orient
    o = HashTableView(7, mode="open", entries=[[10, 3]]).fit(Box(0, 0, 6.6, 4.9), "split")
    o.delete(10).build()
    assert 3 in o.tomb and 3 in o.tomb_cells
    o.insert(17, 3).build()
    assert 3 not in o.tomb and o.chains[3] == ["17"]
    # no two entries overlap, in either direction, for keys and for key|value pairs
    for values in (False, True):
        full = [[f"k{b}{j}", b] + ([1] if values else []) for b in range(5) for j in range(2)]
        for orient in ("column", "row"):
            t = HashTableView(5, max_chain=2, show_values=values, entries=full)
            t._build(orient)
            cells = [t.cells[k][0][0] for k in t.cells]
            for i, a in enumerate(cells):
                for c in cells[i + 1:]:
                    apart_x = a.get_right()[0] <= c.get_left()[0] + 1e-6 or c.get_right()[0] <= a.get_left()[0] + 1e-6
                    apart_y = a.get_top()[1] <= c.get_bottom()[1] + 1e-6 or c.get_top()[1] <= a.get_bottom()[1] + 1e-6
                    assert apart_x or apart_y, (values, orient)
    mp = HashTableView(5, show_values=True, entries=[["cat", 2, 1]]).fit(Box(0, 0, 6.6, 4.9), "split")
    mp.set_value("cat", 2).build()
    assert mp.value["cat"] == 2
    bad = [(lambda: o.insert(5, 3).build(), Exception), (lambda: o.delete(99).build(), KeyError),
           (lambda: mp.insert("dog", 0).build(), TypeError)]
    for f, err in bad:
        try:
            f()
        except err:
            pass
        else:
            raise AssertionError("no error")


def test_beat_conflicts():
    """Runtime same-beat check: two ops animating one mobject (or a group holding it) in one beat."""
    from manim.animation.animation import prepare_animation
    from cinelearn.layout import Box
    from cinelearn.lib import ArrayRow, SequenceView, VarPanel
    from cinelearn.lib.scene_base import beat_conflicts

    def conflicts(*ops):
        return beat_conflicts([(o, [prepare_animation(a) for a in o.build()]) for o in ops])
    a = ArrayRow([5, 3, 8, 1], pointers=["i"]).fit(Box(0, 0, 8, 3), "t")
    v = VarPanel(["x", "y"]).fit(Box(0, 0, 4, 3), "t")
    assert conflicts(a.set_state(1, "compare"), a.set_state(2, "compare")) == []
    assert conflicts(a.point("i", 1), a.set_state(1, "active"), v.set("x", 3), v.set("y", 4)) == []
    msgs = conflicts(a.set_state(2, "active"), a.swap(2, 3))       # swap moves cell 2 as a whole
    assert len(msgs) == 1 and "ArrayRow.set_state(i=2" in msgs[0] and "ArrayRow.swap(" in msgs[0], msgs
    assert len(conflicts(v.set("x", 1), v.set("x", 2))) == 1
    q = SequenceView("queue", items=[1, 2]).fit(Box(0, 0, 6, 3), "t")
    assert conflicts(q.set_state(0, "active"), q.set_state(1, "done")) == []


def test_bullets_short_wide_slot():
    """Bullets in a short wide slot use smaller text with longer lines instead of failing."""
    from cinelearn.layout import Box
    from cinelearn.lib import Bullets
    from cinelearn.lib.component import LayoutError
    items = ["Each step halves the search range.", "The number of steps needed is log base 2 of n.",
             "For 5 elements, it takes at most 3 steps.", "This is why binary search is O(log n)."]
    b = Bullets(items[:3]).fit(Box(0, 0, 4.6, 2.2), "t")       # 3 items: fits with both the Windows and the Linux fonts
    assert b.width <= 4.6 + 1e-6 and b.height <= 2.2 + 1e-6, (b.width, b.height)
    s = Bullets(["short"]).fit(Box(0, 0, 4, 3), "t").s             # small content grows a little (max_up)
    assert 1.0 <= s <= Bullets.max_up + 1e-6, s
    try:
        Bullets(items + ["one more item that is long enough to need a line"]).fit(Box(0, 0, 3, 1.2), "t")
        assert False, "should not fit"
    except LayoutError as e:
        assert "does not fit" in str(e)


def test_init_check_and_usage():
    """Constructor args are checked against the registry (clear message, not a crash deep inside);
    every API-card example builds."""
    from cinelearn import api_card
    from cinelearn import lib
    assert set(api_card.USAGE) == set(registry.REGISTRY)
    for ctype, call in api_card.USAGE.items():
        eval(call, vars(lib))                       # must not raise
    for bad, want in [(lambda: lib.GraphView(nodes=[{"id": "A"}], edges=[]), "nodes must be short ids"),
                      (lambda: lib.ArrayRow(values=[1, 123456]), "longer than 4 characters"),
                      (lambda: lib.SequenceView("queue", items=[1, 2, 3], capacity=2), "set capacity to 3"),
                      (lambda: lib.VarPanel(names="i"), "names must be str_list")]:
        try:
            bad()
            assert False, want
        except ValueError as e:
            assert want in str(e), str(e)


def test_op_args_checked():
    """Op calls on fixed-size components are checked against the registry when written."""
    from cinelearn.layout import Box
    from cinelearn import lib
    a = lib.ArrayRow(values=[1, 3], pointers=["left"]).fit(Box(0, 0, 6, 3), "t")
    v = lib.VarPanel(names=["i"]).fit(Box(0, 0, 4, 3), "t")
    g = lib.GraphView(nodes=["A", "B"], edges=[["A", "B"]]).fit(Box(0, 0, 6, 4), "t")
    for bad, want in [(lambda: a.point("left", 2), "i=2 outside 0..1"),
                      (lambda: a.point("right", 0), "pointer 'right' not declared"),
                      (lambda: a.set_state(0, "red"), "state must be state"),
                      (lambda: v.set("j", 1), "'j' not in names"),
                      (lambda: g.set_edge_state("A", "C", "done"), "node 'C' not in nodes")]:
        try:
            bad()
            assert False, want
        except ValueError as e:
            assert want in str(e), str(e)
    a.point("left", 1).build(); v.set("i", 4).build(); g.set_node_state("B", "done").build()


def test_numbers_counts_and_decimals():
    from cinelearn.llm_code import flat_numbers, numbers_check
    allowed = set()
    flat_numbers({"keys": [10, 20, 30, 40, 50], "m": 4, "load_factor": 1.25}, allowed)
    assert numbers_check(["5 keys in 4 buckets give a load factor of 1.25."], allowed) == []
    assert len(numbers_check(["The load factor is 1.5, and bucket 7 is full."], allowed)) == 2
    assert numbers_check(["It ends in bucket 4."], allowed) == []          # a full stop is not a decimal


def test_syntax_and_fit_messages():
    from cinelearn.layout import Box
    from cinelearn.lib import GraphView
    from cinelearn.lib.component import LayoutError
    from cinelearn.llm_code import static_check
    code = ("from cinelearn.lib import *\nclass Scene1(CineScene):\n    def construct(self):\n"
            "        with self.step(\"a (b) c\"):\n"
            "            self.beat(q.set_state(i=0, state=\"active\"), v.set(name=\"x\", value=\"['A']\")\n"
            "        with self.step(\"d\"):\n            pass\n")
    msg = static_check(code, "Scene1")
    # Python names line 5 itself or the next line, by version; either way line 5 is quoted
    assert any("line 5" in m and "self.beat(q.set_state" in m for m in msg), msg
    try:
        GraphView(nodes=list("ABCDEFGH"), edges=[[a, b] for a, b in zip("ABCDEFG", "BCDEFGH")]).fit(Box(0, 0, 2, 1), "x")
        assert False
    except LayoutError as e:
        assert "Slots big enough:" in str(e) or "No slot is that big" in str(e), str(e)


def test_crash_message():
    from cinelearn.llm_code import crash_message
    path = os.path.join(TMP, "Scene3.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write("a = 1\nb = 2\ngraph = self.place(GraphView(nodes=[{'id': 'A'}]), 'main')\n")
    stderr = ("│ /x/Scene3.py:3 in construct │\n│ ❱ 136 │ adj[e[0]].append(e[1]) │\n╰────╯\n"
              "ValueError: GraphView(...): nodes must be short ids\n(text or numbers)\n")
    msg = crash_message(stderr, path)
    assert msg == ["line 3 of your code: graph = self.place(GraphView(nodes=[{'id': 'A'}]), 'main')",
                   "ValueError: GraphView(...): nodes must be short ids (text or numbers)"], msg


def test_latex_check():
    """The LaTeX check. Runs LaTeX, so only when CINELEARN_LATEX_TESTS=1 (use the TeX install that
    renders the videos; MiKTeX may install missing packages on its own and hide a problem)."""
    if os.environ.get("CINELEARN_LATEX_TESTS") != "1":
        print("  (skipped: set CINELEARN_LATEX_TESTS=1 to run)")
        return
    from cinelearn.lib.latex import check_formulas
    good = [r"\text{mid} = \left\lfloor \frac{\text{low} + \text{high}}{2} \right\rfloor", r"O(\log n)"]
    assert check_formulas(good, TMP) == [], check_formulas(good, TMP)
    errs = check_formulas([r"\frac{1}{", r"\undefinedmacro x"], TMP)
    assert len(errs) == 2 and all("LaTeX error" in e for e in errs), errs


def test_copy_value_op():
    """ArrayRow.copy_value: dst[j] = src[i] inside one row or into another row; checked like other ops."""
    from cinelearn.layout import Box
    from cinelearn import lib
    a = lib.ArrayRow(values=[7, 2, 9, 4]).fit(Box(0, 0, 8, 2), "t")
    b = lib.ArrayRow(values=["", "", ""]).fit(Box(0, -3, 8, 2), "t")
    a.set_state(1, "active").build()
    a.copy_value(1, 2).build()
    assert a.values == [7, 2, 2, 4] and a.states[2] == "default", (a.values, a.states)
    a.copy_value(3, 0, to=b).build()
    assert b.values == [4, "", ""] and a.values == [7, 2, 2, 4], (a.values, b.values)
    b.set_value(0, "").build()
    assert b.values == ["", "", ""]
    from cinelearn.llm_code import static_check  # `to` is optional in the static signature check
    code = "\n".join([
        "from cinelearn.lib import *", "", "",
        "class Scene1(CineScene):",
        "    def construct(self):",
        "        self.setup_scene(title='t', layout_name='single')",
        "        arr = self.place(ArrayRow(values=[1, 2, 3]), 'main')",
        "        with self.step('a shift'):",
        "            self.beat(arr.copy_value(i=0, j=1))",
        "        self.end_scene()", ""])
    assert static_check(code, "Scene1") == [], static_check(code, "Scene1")
    try:                                        # copying from an empty cell: called on the wrong row
        b.copy_value(1, 0, to=a).build()
        assert False, "empty source cell"
    except ValueError as e:
        assert "the row the value comes FROM" in str(e), str(e)
    c = lib.ArrayRow(values=[1, 2])             # never placed
    for bad, want in [(lambda: a.copy_value(0, 3, to=b), "j=3 outside 0..2 of the target row (it has 3 cells)"),
                      (lambda: a.copy_value(4, 0), "i=4 outside 0..3"),
                      (lambda: a.copy_value(1, 1), "i and j are the same cell"),
                      (lambda: a.copy_value(0, 1, to="tmp"), "to must be another ArrayRow"),
                      (lambda: a.copy_value(0, 1, to=c), "never placed")]:
        try:
            bad()
            assert False, want
        except ValueError as e:
            assert want in str(e), str(e)


def test_copy_value_same_beat():
    """Two copies into one cell in one beat are a conflict; a parallel shift is not."""
    from manim.animation.animation import prepare_animation
    from cinelearn.layout import Box
    from cinelearn.lib import ArrayRow
    from cinelearn.lib.scene_base import beat_conflicts

    def conflicts(*ops):
        return beat_conflicts([(o, [prepare_animation(x) for x in o.build()]) for o in ops])
    a = ArrayRow([5, 3, 8, 1]).fit(Box(0, 0, 8, 3), "t")
    assert conflicts(a.copy_value(2, 3), a.copy_value(1, 2)) == []
    assert len(conflicts(a.copy_value(0, 3), a.copy_value(1, 3))) == 1
    assert len(conflicts(a.copy_value(0, 1), a.set_value(1, 6))) == 1


def test_shown_check():
    """A row that stands for a changing trace list must not stay frozen while the scene covers changes."""
    from cinelearn.llm_code import shown_check
    lists = [[3, 1, 2], [3, 1, 2], [3, 3, 2], [1, 3, 2], [1, 3, 2], [1, 3, 3], [1, 2, 3], [1, 2, 3]]
    kinds = ["start", "look", "move", "move", "look", "move", "move", "done"]
    # each event has its own single numbers (t, u), as indices and keys do in real traces
    ev = [{"kind": k, "t": 100 + j, "u": 200 + j, "items": v} for j, (k, v) in enumerate(zip(kinds, lists))]

    def steps(pairs):
        """pairs: (event index or None, shown values) per step."""
        return [{"narration": (f"at {100 + j} and {200 + j}" if j is not None else "a sentence without numbers"),
                 "ops": [], "shown": {"ArrayRow#1": s, "ArrayRow#2": ["", ""]}} for j, s in pairs]
    at = [0, 2, 3, 5, 6, 7]
    assert shown_check(steps([(j, lists[j]) for j in at]), ev) == []
    assert shown_check(steps([(j, lists[max(j - 1, 0)]) for j in at]), ev) == []     # one change late: fine
    p = shown_check(steps([(j, [3, 1, 2]) for j in at]), ev)                          # only colours changed
    assert len(p) == 1 and "ArrayRow#1 shows [3, 1, 2] in every step" in p[0] and "copy_value" in p[0], p
    assert "the items changes from [3, 1, 2] to [1, 2, 3]" in p[0], p
    # the scene covers only steps where the list does not change: nothing to move
    assert shown_check(steps([(0, lists[0]), (1, lists[1])]), ev) == []
    # matched to one trace event only (an overview scene that names one number): not judged
    assert shown_check(steps([(5, lists[0]), (None, lists[0])]), ev) == []
    # no step matched (no numbers): not judged
    assert shown_check(steps([(None, lists[0]), (None, lists[0])]), ev) == []
    # another example input (a list this run never has) is not judged
    assert shown_check(steps([(0, [9, 8, 7]), (3, [9, 8, 7]), (6, [9, 8, 7])]), ev) == []
    # a field that holds lists of other lengths in between (the current part of the array): only
    # lists of the row's length count, so a frozen 3-cell row while only 2-cell parts change is fine
    parts = [{"kind": "start", "t": 100, "u": 200, "items": [3, 1, 2]},
             {"kind": "part", "t": 101, "u": 201, "items": [3, 1]},
             {"kind": "part", "t": 102, "u": 202, "items": [1, 3]}]
    assert shown_check(steps([(0, [3, 1, 2]), (1, [3, 1, 2]), (2, [3, 1, 2])]), parts) == []


def test_copy_scene_preflight():
    """The copy_value test scene preflights clean; the report records shown values and `to` as a label."""
    from cinelearn import llm_code
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_array_copy.py")
    work = os.path.join(TMP, "copy_scene")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestArrayCopy", work)
    assert rep is not None, err
    assert rep["violations"] == [], rep["violations"]
    st = rep["steps"]
    assert st[1]["shown"]["ArrayRow#2"][0] == 10, st[1]["shown"]
    assert st[2]["shown"]["ArrayRow#1"] == [30, 10, 40, 40, 20], st[2]["shown"]
    assert any(o["args"].get("to") == "ArrayRow#2" for o in st[1]["ops"]), st[1]["ops"]


def test_layout_fix_message():
    """Slot problems end with one line that gives the whole fix: a layout and a slot per component."""
    import ast
    from cinelearn.llm_code import layout_check
    code = ("class S:\n    def construct(self):\n"
            "        self.setup_scene(title='t', layout_name='split')\n"
            "        a = self.place(ArrayRow(values=[2, 5]), 'left')\n"
            "        b = self.place(ArrayRow(values=[1, 9]), 'right')\n"
            "        c = self.place(ArrayRow(values=['', '']), 'main')\n")
    p = layout_check(ast.parse(code))
    assert p[-1].startswith('Fix: setup_scene(..., layout_name="main_side2")'), p
    assert 'a in "side_top", b in "side_bottom", c in "main"' in p[-1], p
    four = code + "        d = self.place(VarPanel(names=['i']), 'right')\n"
    assert "a layout holds at most 3" in layout_check(ast.parse(four))[-1]
    assert not any(x.startswith("Fix:") for x in layout_check(ast.parse(code.replace("'split'", "'main_side2'")
                                                                     .replace("'left'", "'side_top'")
                                                                     .replace("'right'", "'side_bottom'"))))


def test_fit_scales_small_content_up():
    """fit() enlarges small content (at most MAX_UP, leaving a margin) and still shrinks big content."""
    from cinelearn.layout import Box
    from cinelearn.lib import ArrayRow
    from cinelearn.lib.component import FILL, MAX_UP
    from cinelearn.lib.components.text import TitleText
    small = ArrayRow([1, 2]).fit(Box(0, 0, 13, 4.9), "t")
    assert abs(small.s - MAX_UP) < 1e-6, small.s
    mid = ArrayRow([1, 2, 3, 4, 5, 6, 7, 8]).fit(Box(0, 0, 9, 4.9), "t")
    assert 1.0 <= mid.s < MAX_UP and mid.width <= 9 * FILL + 1e-6, (mid.s, mid.width)
    big = ArrayRow(list(range(16))).fit(Box(0, 0, 13, 4.9), "t")
    assert big.s < 1.0 and big.width <= 13 + 1e-6, (big.s, big.width)
    assert TitleText("A short title").fit(Box(0, 0, 13, 1), "title").s <= 1.0


def test_auto_show():
    """A component used before self.show(...) is faded in whole at its first use (edges, empty cells)."""
    from cinelearn import llm_code
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_auto_show.py")
    work = os.path.join(TMP, "auto_show")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestAutoShow", work)
    assert rep is not None, err
    assert rep["violations"] == [], rep["violations"]
    st = rep["steps"]
    assert st[0]["on_screen"] == ["GraphView#1"], st[0]["on_screen"]
    assert st[1]["on_screen"] == ["ArrayRow#1", "GraphView#1", "SequenceView#1"], st[1]["on_screen"]
    assert st[2]["on_screen"] == ["ArrayRow#1", "GraphView#1", "SequenceView#1"], st[2]["on_screen"]


def test_numbers_rounded():
    """A decimal said in the narration may be a trace value rounded or cut ("1.33" for 4/3); round() is allowed."""
    from cinelearn.llm_code import flat_numbers, numbers_check, static_check
    from cinelearn import registry
    allowed = set()
    flat_numbers({"m": 3, "n": 4, "alpha": 4 / 3}, allowed)
    for ok in ["the load factor is about 1.33", "about 1.333", "about 1.3", "4 keys in 3 buckets"]:
        assert numbers_check([ok], allowed) == [], ok
    for bad in ["about 1.34", "there are 5 keys", "it is 2.5"]:
        assert numbers_check([bad], allowed), bad
    code = "\n".join([
        "from cinelearn.lib import *", "", "",
        "class Scene1(CineScene):",
        "    def construct(self):",
        "        self.setup_scene(title='t', layout_name='single')",
        "        v = self.place(VarPanel(names=['alpha']), 'main')",
        "        with self.step('the load factor'):",
        "            self.beat(v.set(name='alpha', value=round(4 / 3, 2)))",
        "        self.end_scene()", ""])
    assert static_check(code, "Scene1") == [], static_check(code, "Scene1")
    errs = registry.check_op("VarPanel", {"names": ["alpha"]}, "set", {"name": "alpha", "value": 4 / 3})
    assert errs and "round(x, 2)" in errs[0], errs


def test_tall_side_layout_and_deep_trees():
    """A row + a panel + a tall stack fit together (main2_side); a 6-level chain tree is allowed; an
    argument that belongs to a sibling op is named in the error."""
    from cinelearn import layout, registry
    from cinelearn.lib import SequenceView, TreeView
    from cinelearn.llm_code import static_check
    sl = layout.PRESETS["main2_side"]
    assert sl["side"].h > 2 * sl["main_top"].h and sl["main_top"].w > sl["side"].w, sl
    SequenceView(kind="stack", capacity=8).fit(sl["side"], "side")
    chain = {f"n{k}": k for k in range(1, 7)}
    par = {f"n{k}": f"n{k - 1}" for k in range(2, 7)}
    assert registry.check_init("TreeView", {"nodes": chain, "parent": par}) == []
    TreeView(nodes=chain, parent=par).fit(layout.PRESETS["single"]["main"], "main")
    seven = {**chain, "n7": 7}
    assert registry.check_init("TreeView", {"nodes": seven, "parent": {**par, "n7": "n6"}})
    code = "\n".join([
        "from cinelearn.lib import *", "", "",
        "class Scene1(CineScene):",
        "    def construct(self):",
        "        self.setup_scene(title='t', layout_name='single')",
        "        v = self.place(VarPanel(names=['top']), 'main')",
        "        with self.step('push'):",
        "            self.beat(v.set(name='top', value=1, state='active'))",
        "        self.end_scene()", ""])
    probs = static_check(code, "Scene1")
    assert len(probs) == 1 and "VarPanel.set_state(name, state)" in probs[0], probs


def test_auto_layout():
    """Automatic layout: every arrangement keeps its boxes inside the body without overlap; a scene
    without layout name or slots fits a row, a tall stack and a panel; a late place() is a clear error;
    the API card and the example used by llm_video have no layouts or slots."""
    from cinelearn import api_card, layout, llm_code
    body = layout.BODY_BOX
    for n in range(1, 6):
        sizes = [(2.0 + i, 1.0 + (i % 3)) for i in range(n)]
        cands = list(layout.arrangements(sizes))
        assert cands, n
        for desc, boxes in cands:
            assert len(boxes) == n, desc
            for b in boxes:
                assert b.left >= body.left - 1e-6 and b.right <= body.right + 1e-6, desc
                assert b.bottom >= body.bottom - 1e-6 and b.top <= body.top + 1e-6, desc
            for i in range(n):
                for j in range(i + 1, n):
                    p, q = boxes[i], boxes[j]
                    overlap = (min(p.right, q.right) - max(p.left, q.left) > 1e-6
                               and min(p.top, q.top) - max(p.bottom, q.bottom) > 1e-6)
                    assert not overlap, (desc, i, j)
    assert len(list(layout.arrangements([(1.0, 1.0)] * 12))) < 200
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_auto_layout.py")
    work = os.path.join(TMP, "auto_layout")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestAutoLayout", work)
    assert rep is not None, err
    assert rep["violations"] == [], rep["violations"]
    assert rep["layout"].startswith("auto: "), rep["layout"]
    rep, err = llm_code.preflight(path, "TestLatePlace", work)
    assert rep is None and "before the first self.step" in str(err), err
    rep, err = llm_code.preflight(path, "TestEarlyOp", work)
    assert rep is None and "is called before the first self.step" in str(err), err
    assert "never placed" not in str(err) and "VarPanel(names, values)" in str(err), err
    card = api_card.card(auto=True)
    assert "slot" not in card and "main_side" not in card, card[:300]
    ex = llm_code.example_code(os.path.join(TMP, "auto_ex"), auto=True)
    assert "layout_name" not in ex and "self.place(" in ex, ex


def test_bool_values_and_string_length():
    """True/False is a value to show (a flag like balanced); the length of an input string is a number
    the narration may say, like the length of a list."""
    from cinelearn import registry
    from cinelearn.lib import VarPanel
    from cinelearn.llm_code import flat_numbers, numbers_check
    assert registry.type_ok("scalar", True) and registry.type_ok("value", [True, 2])
    assert not registry.type_ok("int", True)
    v = VarPanel(names=["balanced"])
    v.fit(__import__("cinelearn.layout", fromlist=["x"]).PRESETS["single"]["main"], "main")
    v.set(name="balanced", value=True).build()
    allowed = set()
    flat_numbers({"s": "([{}])", "ok": True}, allowed)
    assert numbers_check(["the string has 6 brackets"], allowed) == []


def test_list_in_one_value_hint():
    """A whole list put into one panel value is refused with a message that names ArrayRow / SequenceView."""
    from cinelearn import layout
    from cinelearn.lib import VarPanel
    v = VarPanel(names=["visited"])
    v.fit(layout.PRESETS["single"]["main"], "main")
    for val in (["A"], "A, B, C, D"):
        try:
            v.set(name="visited", value=val)
            assert False, val
        except ValueError as e:
            assert "ArrayRow" in str(e) and "SequenceView" in str(e), e
    try:
        v.set(name="visited", value="abcdefghij")
        assert False
    except ValueError as e:
        assert "ArrayRow" not in str(e), e


def test_infinity_in_trace():
    """A trace with float('inf') (Dijkstra distances) must not crash the numbers check."""
    from cinelearn.llm_code import flat_numbers
    allowed = set()
    flat_numbers({"dist": [0, 4, float("inf"), float("nan")], "src": 0}, allowed)
    assert 4 in allowed and 0 in allowed, allowed
    import math
    assert all(math.isfinite(v) for v in allowed), allowed


def test_pointer_room_and_empty_value():
    """A pointer label wider than a cell stays inside the row at the last cell; an empty panel value
    stays in its row (it used to fly to the screen centre)."""
    from cinelearn import layout
    from cinelearn.lib import ArrayRow, VarPanel
    r = ArrayRow(values=[1, 2, 3], pointers=["current"])
    r.fit(layout.PRESETS["single"]["main"], "main")
    w = r.ptrs["current"].width
    assert r.cells[-1].get_x() + w / 2 <= r.get_right()[0] + 1e-6, (w, r.get_right())
    v = VarPanel(names=["min_val"])
    v.fit(layout.PRESETS["main_side2"]["side_bottom"], "side_bottom")
    top, bottom = v.get_top()[1], v.get_bottom()[1]
    for val in (5, "", 3):
        a = v.set(name="min_val", value=val).build()[0]
        a.begin(); a.interpolate(1); a.finish()
        assert bottom - 1e-6 <= v.vals["min_val"].get_y() <= top + 1e-6, (val, v.vals["min_val"].get_center())


def test_bare_ops_are_played():
    """arr.set_state(...) written without self.beat(...) used to be dropped silently."""
    from cinelearn import llm_code
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_auto_layout.py")
    work = os.path.join(TMP, "bare_ops")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestBareOps", work)
    assert rep is not None, err
    assert rep["violations"] == [], rep["violations"]
    ops = [o["op"] for o in rep["steps"][0]["ops"]]
    assert ops == ["set_state", "point", "set"], ops
    assert any("without self.beat" in w for w in rep["warnings"]), rep["warnings"]


def test_speakable():
    """The voice says math the way a teacher does (the engine read '*' as 'asterisk', dropped '-')."""
    from cinelearn.narration import speakable
    cases = {
        "left is 2*0+1": "left is 2 times 0+1",
        "the parent is at (i-1)/2.": "the parent is at i minus 1, all divided by 2.",
        "time is O(log n).": "time is big O of log n.",
        "worst case O(n^2)": "worst case big O of n squared",
        "dist = inf": "dist = infinity",
        "Min-Heap with a k-th element": "Min-Heap with a k-th element",
        "indices 2-4 and/or [3, 1, 2]": "indices 2-4 and/or [3, 1, 2]",
    }
    for src, want in cases.items():
        assert speakable(src) == want, (src, speakable(src))

def test_robustness_fixes():
    """Plan failures that have nothing to do with content."""
    from cinelearn import llm_code
    # a forgotten import of an allowed module, and a set / tuple in an event (Prim's plan failed on both)
    src = ("def run(inp, trace):\n    h = [3, 1]\n    heapq.heapify(h)\n"
           "    trace.emit('start', seen={4, 2}, pair=(1, 2), top=h[0])\n")
    tr = executor.execute(src, [{"name": "a", "input": {}}], TMP)
    assert tr["a"][0]["seen"] == [2, 4] and tr["a"][0]["pair"] == [1, 2] and tr["a"][0]["top"] == 1, tr
    try:
        executor.execute("def run(inp, trace):\n    trace.emit('start', d={'a': 1})\n",
                         [{"name": "a", "input": {}}], TMP)
        assert False, "a dict field must be rejected"
    except executor.ExecError as e:
        assert "it is a dict" in str(e), e
    # the binary form of a trace number is allowed, other 0/1 numbers are not
    allowed = set()
    llm_code.flat_numbers({"n": 13, "count": 0}, allowed)
    assert llm_code.numbers_check(["13 is 1101 in binary."], allowed) == []
    assert len(llm_code.numbers_check(["13 is 1111 in binary."], allowed)) == 1
    # bullet length message gives the count
    errs = registry.check_init("Bullets", {"items": ["one two three four five six seven eight nine ten eleven twelve thirteen"]})
    assert any("13 words" in e for e in errs), errs
    # a scene without end_scene() still writes its report
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_auto_layout.py")
    work = os.path.join(TMP, "no_end")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestNoEndScene", work)
    assert rep is not None, err
    assert len(rep["steps"]) == 1, rep["steps"]


def test_forest_and_set_parent():
    """A forest (several roots) and set_parent, as union-find needs."""
    from cinelearn import llm_code
    assert registry.check_init("TreeView", {"nodes": {0: 0, 1: 1}, "parent": {0: None, 1: None}}) == []
    errs = registry.check_init("TreeView", {"nodes": {0: 0, 1: 1, 2: 2}, "parent": {1: 0}})
    assert any("no entry in parent" in e for e in errs), errs          # a forgotten parent is not a forest
    errs = registry.check_op("TreeView", {"nodes": {0: 0, 1: 1}, "parent": {0: None, 1: None}},
                             "set_parent", {"node": 0, "parent": 7})
    assert any("not in nodes" in e for e in errs), errs
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_forest.py")
    work = os.path.join(TMP, "forest")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestForest", work)
    assert rep is not None, err
    assert rep["violations"] == [], rep["violations"]
    rep, err = llm_code.preflight(path, "TestForestCycle", work)
    assert rep is None and any("cycle" in e for e in err), err


def test_grid_view_and_row_label():
    """GridView (a DP table) and ArrayRow labels; grid_check catches a table that lags the trace."""
    from cinelearn import llm_code
    assert registry.check_init("GridView", {"values": [[0, 0], [0]]}) != []
    assert registry.check_op("GridView", {"values": [[0, 0], [0, 0]]}, "set_value",
                             {"r": 2, "c": 0, "value": 1}) != []
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_grid.py")
    work = os.path.join(TMP, "grid")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestGrid", work)
    assert rep is not None, err
    assert rep["violations"] == [], rep["violations"]
    assert rep["steps"][1]["grids"]["GridView#1"][1][1] == 4, rep["steps"][1]["grids"]
    ev = [{"seq": 0, "kind": "start", "i": 0, "w": 0, "dp": [[0, 0, 0], [0, 0, 0]]},
          {"seq": 1, "kind": "fill", "i": 1, "w": 1, "val": 3, "dp": [[0, 0, 0], [0, 3, 0]]},
          {"seq": 2, "kind": "fill", "i": 1, "w": 2, "val": 4, "dp": [[0, 0, 0], [0, 3, 4]]}]

    def st(n, g):
        return {"narration": n, "ops": [], "shown": {}, "grids": {"GridView#1": g}}
    good = [st("We start with i 0 and w 0.", [[0, 0, 0], [0, 0, 0]]),
            st("At i 1 and w 1 the value is 3.", [[0, 0, 0], [0, 3, 0]]),
            st("At i 1 and w 2 the value is 4.", [[0, 0, 0], [0, 3, 4]])]
    assert llm_code.grid_check(good, ev) == []
    lag = good[:2] + [st("At i 1 and w 2 the value is 4.", [[0, 0, 0], [0, 0, 4]])]
    assert len(llm_code.grid_check(lag, ev)) == 1


def test_facts_check():
    """A comparison or a calculation said with two numbers must be true (wrong content no check caught)."""
    from cinelearn import llm_code
    bad = ["The value at index 4 is 9, which is less than 4.",
           "Mid is (0 plus 4) divided by 2, which is 3.",
           "The index is (0 plus 1) mod 5 equals 2.",
           "The new sum is 5, still less than the maximum of 3.",
           "Now 6 is not less than 8, so we stop.",
           "4 divided by 3 is approximately 1.5.",
           "The sum 2 plus 3 plus 4 is 8."]
    good = ["The value at index 4 is 9, which is greater than 4.",
            "Mid is (0 plus 5) divided by 2, which is 2.",
            "The index is (1 plus 3) mod 5 equals 4.",
            "Index 3 is less than 2 positions away.",
            "Set low equals mid plus 1 equals 5.",
            "This completes the log 8 equals 3 split levels.",
            "Is 9 less than 4? No.",
            "If 9 were less than 4 we would go left.",
            "Since 9 is less than 4 is false, adjust high to 3.",
            "The sum is 2 more than 3.",
            "4 divided by 3 is approximately 1.33.",
            "prefix[2] equals 1.",
            "low (2) is greater than high (1)."]
    for s in bad:
        assert llm_code.facts_check([s]), f"missed: {s}"
    for s in good:
        assert llm_code.facts_check([s]) == [], f"false alarm: {llm_code.facts_check([s])}"


def test_changing_list_in_events():
    """A list written by index must be in most events (Knapsack never emitted its dp table)."""
    import ast
    one_cell = ("def run(inp, trace):\n    dp = [0] * 4\n    trace.emit('start', n=4)\n"
                "    for i in range(1, 4):\n        dp[i] = dp[i - 1] + i\n        trace.emit('fill', i=i, value=dp[i])\n"
                "    trace.emit('done', result=dp[3])\n")
    probs = executor.changing_list_problems(ast.parse(one_cell))
    assert len(probs) == 1 and "dp" in probs[0], probs
    whole = one_cell.replace("value=dp[i])", "value=dp[i], dp=dp[:])").replace("result=dp[3])", "result=dp[3], dp=dp)")
    assert executor.changing_list_problems(ast.parse(whole)) == []
    shown_copy = whole.replace("dp=dp[:])", "dp=view)").replace(
        "        trace.emit('fill'", "        view = [str(x) for x in dp]\n        trace.emit('fill'")
    assert executor.changing_list_problems(ast.parse(shown_copy)) == []
    # a dict shown through a mirror list filled alongside (Fibonacci)
    mirror = ("def run(inp, trace):\n    memo = {}\n    shown = [''] * 4\n    trace.emit('start', shown=shown[:])\n"
              "    for k in range(4):\n        memo[k] = k * k\n        shown[k] = k * k\n"
              "        trace.emit('set', k=k, shown=shown[:])\n    trace.emit('done', shown=shown[:])\n")
    assert executor.changing_list_problems(ast.parse(mirror)) == []
    # a dict emitted per key under its own name (Dijkstra's dist=[[n, dist[n]] for n in nodes])
    per_key = ("def run(inp, trace):\n    dist = {'a': 9, 'b': 9}\n    trace.emit('start', dist=[dist[n] for n in 'ab'])\n"
               "    for n in 'ab':\n        dist[n] = 1\n        trace.emit('set', dist=[dist[m] for m in 'ab'])\n")
    assert executor.changing_list_problems(ast.parse(per_key)) == []
    # but one cell under the list's name is still not the list
    cell = one_cell.replace("value=dp[i])", "dp=dp[i])")
    assert len(executor.changing_list_problems(ast.parse(cell))) == 1


def test_inputs_check():
    """Input data the narration talks about is on screen (Knapsack items, coins, queries were not)."""
    from cinelearn import llm_code
    main = {"items": [[1, 15], [3, 20]], "capacity": 4, "ops": [["find", "4"], ["union", "1"]]}
    other = {"items": [[2, 9]], "capacity": 1, "ops": [["find", "2"]]}
    runs = [("main", main), ("small", other)]

    def st(narration, values):
        return {"narration": narration, "values": values}
    said = "Item one weighs 1 and is worth 15, item two weighs 3 and is worth 20."
    # talked about, only the dp row (0..4 are index-like values) on screen: the items are missing
    probs = llm_code.inputs_check([st(said, {"ArrayRow#1": ["0", "1", "15"]})], runs)
    assert len(probs) == 1 and "items" in probs[0] and "20" in probs[0], probs
    # shown as a table: passes
    assert llm_code.inputs_check([st(said, {"GridView#1": ["1", "3", "15", "20"]})], runs) == []
    # a scene that talks about the other run and shows its input passes
    assert llm_code.inputs_check([st("The item weighs 2 and is worth 9.", {"VarPanel#1": ["items", "[2, 9]"]})],
                                 runs) == []
    # a field the narration does not talk about is not required; operation names are not data
    assert llm_code.inputs_check([st("We find the root of 4, then union 1.", {"TreeView#1": ["1", "4"]})],
                                 runs) == []
    # a string: one cell per character, or the whole word
    sr = [("main", {"pattern": "abab"})]
    assert llm_code.inputs_check([st("The pattern abab.", {"ArrayRow#1": ["a", "b", "a", "b"]})], sr) == []
    assert llm_code.inputs_check([st("The pattern abab.", {"VarPanel#1": ["pattern", "abab"]})], sr) == []
    assert len(llm_code.inputs_check([st("The pattern abab.", {"ArrayRow#1": ["a", "b"]})], sr)) == 1


def test_on_screen_values():
    """Components report the values they show, without index labels or table headers."""
    import cinelearn.lib as lib
    assert lib.ArrayRow(values=[1, "", 3], label="coins").on_screen_values() == ["1", "3", "coins"]
    g = lib.GridView(values=[[0, 5], ["", 7]], row_labels=["a", "b"], col_labels=["0", "1"], label="dp")
    assert g.on_screen_values() == ["0", "5", "7", "dp"]
    assert lib.VarPanel(names=["i", "j"], values={"i": 2}).on_screen_values() == ["i", "j", "2"]


def test_input_size_problems():
    """Distinct long words in a run's list are drawn and would not fit; operation lists are left alone."""
    from cinelearn.executor import input_size_problems
    trie = [{"name": "main", "input": {"insert": ["app", "apple", "apricot"], "search": ["ap"]}}]
    errs = input_size_problems(trie, 4)
    assert len(errs) == 1 and "apricot" in errs[0] and "insert" in errs[0], errs
    keys = [{"name": "main", "input": {"keys": ["Apple", "Kiwi"]}}]
    assert len(input_size_problems(keys, 4)) == 1
    ops = [{"name": "main", "input": {"ops": ["union", "union", "find"], "pairs": [["0", "1"]]}},
           {"name": "q", "input": {"ops": ["enqueue 10", "dequeue"], "text": "abracadabra"}},
           {"name": "g", "input": {"edges": [["A", "B", 4], ["B", "C", 1]], "words": ["cat", "car"]}}]
    assert input_size_problems(ops, 4) == [], input_size_problems(ops, 4)
    named = [{"name": "main", "input": {"ops": ["enqueue", "dequeue"], "mixed": ["union", 0, 1]}}]
    code = "def run(ops, mixed):\n    for op in ops:\n        if op == 'enqueue' or op == 'dequeue':\n            pass\n"
    assert input_size_problems(named, 4, code) == [], input_size_problems(named, 4, code)
    assert len(input_size_problems(named, 4)) == 1       # without the code, the op list looks like data


def test_numbers_derived():
    """A correct calculation from trace numbers grounds its result; a wrong one does not."""
    from cinelearn.llm_code import numbers_check
    allowed = {6.0, 3.0}
    assert numbers_check(["In our example, 6 multiplied by 3 equals 18 operations."], allowed) == []
    assert numbers_check(["So 6 times 3 is 18, and 18 plus 3 is 21."], allowed) == []
    assert len(numbers_check(["In our example, 6 multiplied by 3 equals 20 operations."], allowed)) == 1
    assert len(numbers_check(["The algorithm performs 20 operations."], allowed)) == 1
    assert len(numbers_check(["7 times 3 is 21."], allowed)) == 2       # 7 is not in the trace
    # a number written in a string of the run counts (BST node ids "5", "push 7"); others still do not
    from cinelearn.llm_code import flat_numbers
    nums = set()
    flat_numbers({"root": "5", "ops": ["push 7", "pop"], "bits": "1100"}, nums)
    assert numbers_check(["We delete node 5 and push 7; the bits are 1100."], nums) == []
    assert len(numbers_check(["We delete node 9."], nums)) == 1


def test_components_fit_at_their_limits():
    """A component at its stated limits fits the screen at a readable size (a GridView of 8 rows,
    an Edit Distance table of 7 x 8)."""
    from cinelearn import layout, lib
    L = registry.LIMITS
    rows, cols = L["grid_rows"], L["grid_cols"]
    lib.GridView(values=[["1000"] * cols for _ in range(rows)], row_labels=["ab"] * rows,
                 col_labels=[str(i) for i in range(cols)], label="dp").fit(layout.BODY_BOX, "body")
    lib.ArrayRow(values=["1000"] * L["array_len"], pointers=["lo", "hi", "mid", "i"],
                 label="arr").fit(layout.BODY_BOX, "body")
    lib.SequenceView("stack", items=["1000"] * L["stack_capacity"], capacity=L["stack_capacity"],
                     label="stack").fit(layout.BODY_BOX, "body")


def test_graph_opposite_edges():
    """B->C and C->B are drawn apart, each weight readable."""
    import numpy as np
    from cinelearn import lib
    g = lib.GraphView(nodes=["A", "B", "C"], edges=[["A", "B", 1], ["B", "C", 2], ["C", "B", -1]], directed=True)
    bc, cb = g.edges[("B", "C")], g.edges[("C", "B")]
    assert np.linalg.norm(bc.get_center() - cb.get_center()) > 0.15
    assert np.linalg.norm(g.weights[("B", "C")].get_center() - g.weights[("C", "B")].get_center()) > 0.4
    one = lib.GraphView(nodes=["A", "B"], edges=[["A", "B", 1]], directed=True)       # a single edge stays centred
    mid = (one.nodes["A"].get_center() + one.nodes["B"].get_center()) / 2
    assert np.linalg.norm(one.edges[("A", "B")].get_center() - mid) < 0.1


def test_seq_check():
    """A stack on screen in an order the trace never has is flagged; a heap drawn sorted is not."""
    from cinelearn.llm_code import seq_check
    ev = [{"kind": "start", "in_stack": ["A", "B", "C"], "out_stack": []},
          {"kind": "move", "in_stack": ["A", "B"], "out_stack": ["C"]},
          {"kind": "move", "in_stack": ["A"], "out_stack": ["C", "B"]},
          {"kind": "move", "in_stack": [], "out_stack": ["C", "B", "A"]},
          {"kind": "pop", "in_stack": [], "out_stack": ["C", "B"]}]

    def steps(states, label="out-stack"):
        return [{"n": k + 1, "seqs": {"SequenceView#2": {"kind": "stack", "items": s, "label": label}}}
                for k, s in enumerate(states)]
    wrong = seq_check(steps([["A"], ["A", "B"], ["A", "B", "C"]]), ev)
    assert len(wrong) == 1 and "['C', 'B', 'A']" in wrong[0] and "step 3" in wrong[0], wrong
    assert seq_check(steps([["C"], ["C", "B"], ["C", "B", "A"], ["C", "B"]]), ev) == []
    assert seq_check(steps([["A", "B", "C"]], label=""), ev) == []      # no name, no state of the trace: unbound
    heap = [{"kind": "push", "pq": [1, 5, 3]}, {"kind": "push", "pq": [1, 2, 3, 5]}, {"kind": "pop", "pq": [2, 5, 3]}]
    assert seq_check([{"n": 1, "seqs": {"S#1": {"kind": "queue", "items": ["1", "3", "5"], "label": "pq"}}}], heap) == []


def test_split_beats():
    """A beat whose ops clash is split into consecutive beats in written order (the preflight gives
    its line and the clashing pairs); calls that cannot be split safely are left alone."""
    from cinelearn import llm_code
    code = "\n".join([
        "class S(CineScene):",
        "    def construct(self):",
        "        with self.step('x'):",
        "            self.beat(q.push('B'), q.push('C'), g.mark(node='B'))",
        "            for i in range(3):",
        "                self.beat(v.set(name='i', value=i),",
        "                          v.set_state(name='i', state='found'), a.point(name='i', i=i))",
        "            if x: self.beat(a.point(name='i', i=0), a.point(name='i', i=1))",
        "            self.beat(*ops)", ""])
    conf = [{"line": 4, "n_ops": 3, "pairs": [[0, 1]]}, {"line": 6, "n_ops": 3, "pairs": [[0, 1]]},
            {"line": 8, "n_ops": 2, "pairs": [[0, 1]]}, {"line": 9, "n_ops": 2, "pairs": [[0, 1]]}]
    new, n = llm_code.split_beats(code, conf)
    assert n == 2, (n, new)
    lines = new.split("\n")
    assert lines[3:5] == ["            self.beat(q.push('B'))",
                          "            self.beat(q.push('C'), g.mark(node='B'))"], lines
    assert lines[6:8] == ["                self.beat(v.set(name='i', value=i))",
                          "                self.beat(v.set_state(name='i', state='found'), a.point(name='i', i=i))"], lines
    assert "if x: self.beat(a.point(name='i', i=0), a.point(name='i', i=1))" in new     # one-line if: left
    assert "self.beat(*ops)" in new
    assert llm_code.split_beats(code, []) == (None, 0)
    # end to end: the preflight reports the clash with its line, the split scene passes
    path = os.path.join(REPO, "cinelearn", "tests", "scenes", "test_auto_layout.py")
    work = os.path.join(TMP, "split_beats")
    os.makedirs(work, exist_ok=True)
    rep, err = llm_code.preflight(path, "TestClashBeat", work)
    assert rep is not None, err
    assert any("change the same element" in v for v in rep["violations"]), rep["violations"]
    src = open(path, encoding="utf-8").read()
    new, n = llm_code.split_beats(src, rep["beat_conflicts"])
    assert n == 1, rep["beat_conflicts"]
    path2 = os.path.join(work, "split_scene.py")
    with open(path2, "w", encoding="utf-8") as fh:
        fh.write(new)
    rep2, err2 = llm_code.preflight(path2, "TestClashBeat", work)
    assert rep2 is not None and rep2["violations"] == [], (err2, rep2 and rep2["violations"])


def test_result_check():
    """The reference code's last event is compared with a hand computation; only a difference the
    judge calls code_wrong is an error; forms that mean the same are not differences."""
    from cinelearn import result_check as rc
    assert rc.same({"A": 0, "B": 1}, [0, 1]) and rc.same("1", ["1"]) and rc.same(2.0, "2")
    assert rc.same(float("inf"), "inf") and rc.same("True", True)
    assert not rc.same([1, 3, 4], [3, 1, 4]) and not rc.same(False, True)

    class Fake:
        """Answers like the model: the hand computation, then the judge."""
        def __init__(self, verdict):
            self.verdict, self.prompts = verdict, []

        def chat(self, messages, schema=None, name="spec"):
            p = messages[0]["content"]
            self.prompts.append(p)
            if "hand computation of the result gave" in p:
                return {"content": json.dumps({"verdict": self.verdict, "why": "the array is not sorted"})}
            if "[5, 1, 4]" in p:
                return {"content": json.dumps({"expected": {"array": [1, 4, 5]}})}
            return {"content": json.dumps({"expected": {"dist": {"A": 0, "B": 2}}})}

    runs = [{"name": "main", "input": {"array": [5, 1, 4]}}, {"name": "graph", "input": {"g": 1}}]
    trace = {"main": [{"seq": 0, "kind": "start"}, {"seq": 1, "kind": "done", "array": [1, 5, 4], "steps": 3}],
             "graph": [{"seq": 0, "kind": "done", "dist": [0, 2]}]}
    f = Fake("code_wrong")
    errs, notes = rc.result_problems(f, "Sorting", "", runs, trace)
    assert len(errs) == 1 and "run 'main' ends with array=[1, 5, 4]" in errs[0] and "array=[1, 4, 5]" in errs[0], errs
    assert sum("hand computation of the result gave" in p for p in f.prompts) == 1     # dict vs list: no judge
    assert all("def run" not in p for p in f.prompts)                                  # the code is never shown
    errs, notes = rc.result_problems(Fake("agree"), "Sorting", "", runs, trace)
    assert errs == [] and notes[0]["verdict"] == "agree", (errs, notes)


if __name__ == "__main__":
    tests =[v for k, v in dict(globals()).items() if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    shutil.rmtree(TMP, ignore_errors=True)       # only the folder this run created
    raise SystemExit(1 if failed else 0)
