"""Exercises every TreeView op on two unrelated trees. Render (server):
    CINELEARN_PREFLIGHT=1 CINELEARN_REPORT=<path> manim -ql cinelearn/tests/scenes/test_tree_view.py TestTreeLists
    CINELEARN_PREFLIGHT=1 CINELEARN_REPORT=<path> manim -ql cinelearn/tests/scenes/test_tree_view.py TestTreeLabels
Test data only; the component itself has no topic logic.
"""
from cinelearn.lib import *

# Stress case at the limits: 15 nodes, 4 levels, 8 values in the root.
LISTS = {
    "r": [6, 3, 8, 1, 5, 2, 7, 4],
    "a": [6, 3, 8, 1], "b": [5, 2, 7, 4],
    "aa": [6, 3], "ab": [8, 1], "ba": [5, 2], "bb": [7, 4],
    "a1": [6], "a2": [3], "a3": [8], "a4": [1], "b1": [5], "b2": [2], "b3": [7], "b4": [4],
}
LIST_PARENT = {"a": "r", "b": "r", "aa": "a", "ab": "a", "ba": "b", "bb": "b",
               "a1": "aa", "a2": "aa", "a3": "ab", "a4": "ab", "b1": "ba", "b2": "ba", "b3": "bb", "b4": "bb"}


class TestTreeLists(CineScene):
    def construct(self):
        self.setup_scene(title="TreeView test: list nodes", layout_name="single")
        t = self.place(TreeView(LISTS, LIST_PARENT, hidden=True), "main")
        with self.step("Only the root is visible at the start."):
            self.show(t)
        with self.step("Reveal level one, then level two node by node."):
            self.beat(t.reveal_level(1))
            self.beat(t.reveal("aa"), t.reveal("ab"))
            self.beat(t.reveal("ba"), t.reveal("bb"))
        with self.step("Reveal the last level and mark it as done."):
            self.beat(t.reveal_level(3))
            self.beat(*[t.set_state(k, "done") for k in ("a1", "a2", "a3", "a4")])
        with self.step("Compare two cells, then rewrite a node's values."):
            self.beat(t.set_cell_state("aa", 0, "compare"), t.set_cell_state("aa", 1, "compare"))
            self.beat(t.set_value("aa", [3, 6]))
            self.beat(t.set_state("aa", "found"))
        with self.step("Dim one subtree and colour the root."):
            self.beat(*[t.set_state(k, "discarded") for k in ("b", "ba", "bb", "b1", "b2", "b3", "b4")])
            self.beat(t.set_state("r", "active"))
        self.end_scene()


LABELS = {"8": 8, "3": 3, "10": 10, "1": 1, "6": 6, "14": 14, "4": 4, "7": 7, "13": 13}
LABEL_PARENT = {"3": "8", "10": "8", "1": "3", "6": "3", "14": "10", "4": "6", "7": "6", "13": "14"}
LABEL_SIDE = {"3": "left", "10": "right", "1": "left", "6": "right", "14": "right",
              "4": "left", "7": "right", "13": "left"}


class TestTreeLabels(CineScene):
    def construct(self):
        self.setup_scene(title="TreeView test: label nodes", layout_name="main_side")
        t = self.place(TreeView(LABELS, LABEL_PARENT, hidden=True, side=LABEL_SIDE), "main")
        v = self.place(VarPanel(["node", "depth"]), "side")
        with self.step("The root appears with a side panel."):
            self.show(t, v)
            self.beat(v.set("node", 8), v.set("depth", 0))
        with self.step("Nodes appear one at a time, each with its edge."):
            for k in ("3", "10", "1", "6", "14"):
                self.beat(t.reveal(k))
        with self.step("A path is highlighted and the last nodes appear."):
            self.beat(t.set_state("8", "visited"), t.set_state("3", "visited"))
            self.beat(t.set_state("6", "active"), v.set("node", 6), v.set("depth", 2))
            self.beat(t.reveal_level(3))
        with self.step("A label changes and a node is marked as an error."):
            self.beat(t.set_value("13", 12))
            self.beat(t.set_state("4", "error"), t.set_state("7", "found"))
        self.end_scene()
