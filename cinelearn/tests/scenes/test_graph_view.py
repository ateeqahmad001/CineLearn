"""Exercises every GraphView op on two unrelated graphs. Render (server):
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_graph_view.py TestGraphComponents
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_graph_view.py TestGraphWeighted
Test data only; the component itself has no algorithm logic.
"""
from cinelearn.lib import *

COMP_NODES = ["A", "B", "C", "D", "E", "F", "G", "H", "I"]
COMP_EDGES = [["A", "B"], ["A", "C"], ["B", "D"], ["C", "D"], ["E", "F"], ["F", "G"], ["E", "G"], ["H", "I"]]


class TestGraphComponents(CineScene):
    """Connected components: each component found by a breadth-first walk, tagged c1/c2/c3."""
    def construct(self):
        self.setup_scene(title="GraphView test: components", layout_name="main_side")
        g = self.place(GraphView(COMP_NODES, COMP_EDGES), "main")
        v = self.place(VarPanel(["start", "count"]), "side")
        with self.step("A graph with nine nodes in three separate groups."):
            self.show(g, v)
            self.beat(v.set("count", 0))
        with self.step("Start at A. Its neighbours B and C join the first group."):
            self.beat(g.set_node_state("A", "active"), g.node_label("A", "c1"), v.set("start", "A"))
            self.beat(g.set_edge_state("A", "B", "visited"), g.set_edge_state("C", "A", "visited"))
            self.beat(g.set_node_state("B", "frontier"), g.set_node_state("C", "frontier"),
                      g.node_label("B", "c1"), g.node_label("C", "c1"))
        with self.step("D is reached next, so the first group is complete."):
            self.beat(g.set_edge_state("B", "D", "visited"), g.node_label("D", "c1"))
            self.beat(*[g.set_node_state(n, "visited") for n in "ABCD"], v.set("count", 1))
        with self.step("A new start at E finds the second group, then H the third."):
            self.beat(*[g.node_label(n, "c2") for n in "EFG"], *[g.set_node_state(n, "done") for n in "EFG"],
                      v.set("start", "E"), v.set("count", 2))
            self.beat(g.set_edge_state("E", "F", "done"), g.set_edge_state("E", "G", "done"))
            self.beat(*[g.node_label(n, "c3") for n in "HI"], *[g.set_node_state(n, "found") for n in "HI"],
                      g.set_edge_state("H", "I", "found"), v.set("start", "H"), v.set("count", 3))
        with self.step("A tag can be cleared, and an edge can be dimmed."):
            self.beat(g.node_label("A", ""), g.set_edge_state("C", "D", "discarded"))
        self.end_scene()


DAG_NODES = ["S", "A", "B", "C", "D", "E", "F", "G", "H", "T"]
DAG_EDGES = [["S", "A", 4], ["S", "B", 2], ["S", "C", 7], ["A", "D", 5], ["B", "D", 8], ["B", "E", 3],
             ["C", "E", 1], ["C", "F", 6], ["D", "G", 2], ["E", "G", 4], ["E", "H", 9], ["F", "H", 3],
             ["G", "T", 6], ["H", "T", 1], ["A", "B", 2]]


class TestGraphWeighted(CineScene):
    """Stress case: directed, weighted, layered, 10 nodes, 15 edges, built step by step."""
    def construct(self):
        self.setup_scene(title="GraphView test: weighted, directed", layout_name="single")
        g = self.place(GraphView(DAG_NODES, DAG_EDGES, directed=True, layout="layered", root="S", hidden=True), "main")
        with self.step("The graph starts empty; S appears, then its outgoing edges."):
            self.show(g)
            self.beat(g.reveal_node("S"), g.node_label("S", "0"))
            self.beat(g.reveal_edge("S", "A"), g.reveal_edge("S", "B"))
            self.beat(g.reveal_edge("S", "C"))
        with self.step("Every other node and edge appears at once."):
            self.beat(g.reveal_all())
        with self.step("Edges get states and nodes get tags with numbers."):
            self.beat(g.set_edge_state("S", "B", "active"), g.node_label("B", "2"), g.set_node_state("B", "frontier"))
            self.beat(g.set_edge_state("B", "E", "active"), g.node_label("E", "5"), g.set_node_state("E", "frontier"))
            self.beat(g.set_edge_state("E", "G", "compare"), g.set_edge_state("D", "G", "compare"))
        with self.step("A path is marked, other edges are dimmed, and the end node is found."):
            self.beat(g.set_edge_state("E", "H", "found"), g.set_edge_state("H", "T", "found"),
                      g.set_edge_state("C", "F", "discarded"))
            self.beat(g.set_node_state("T", "found"), g.node_label("T", "15"))
        self.end_scene()
