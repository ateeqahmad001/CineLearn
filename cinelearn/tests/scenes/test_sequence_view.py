"""Exercises every SequenceView op, as a queue and as a stack. Render (server):
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_sequence_view.py TestQueueLevelOrder
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_sequence_view.py TestStackBrackets
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_sequence_view.py TestSequenceStress
Test data only; the component itself has no algorithm logic.
"""
from cinelearn.lib import *

TREE_NODES = {"A": "8", "B": "4", "C": "12", "D": "2", "E": "6", "F": "10", "G": "14"}
TREE_PARENT = {"A": None, "B": "A", "C": "A", "D": "B", "E": "B", "F": "C", "G": "C"}
TREE_SIDE = {"B": "left", "C": "right", "D": "left", "E": "right", "F": "left", "G": "right"}


class TestQueueLevelOrder(CineScene):
    """A queue next to a tree: level-order (breadth-first) visit of a 7-node binary tree."""
    def construct(self):
        self.setup_scene(title="SequenceView test: queue", layout_name="main_side")
        t = self.place(TreeView(TREE_NODES, TREE_PARENT, side=TREE_SIDE), "main")
        q = self.place(SequenceView("queue", capacity=4, label="queue"), "side")
        with self.step("A binary tree and an empty queue. The root goes into the queue first."):
            self.show(t, q)
            self.beat(q.push("8"), t.set_state("A", "frontier"))
        with self.step("Take 8 from the front, then add its children 4 and 12 at the back."):
            self.beat(q.pop(), t.set_state("A", "active"))
            self.beat(q.push("4"), t.set_state("B", "frontier"))
            self.beat(q.push("12"), t.set_state("C", "frontier"))
            self.beat(t.set_state("A", "visited"))
        with self.step("Take 4, and add 2 and 6. The front item is marked."):
            self.beat(q.pop(), t.set_state("B", "visited"))
            self.beat(q.push("2"), t.set_state("D", "frontier"))
            self.beat(q.push("6"), t.set_state("E", "frontier"))
            self.beat(q.set_state(0, "compare"))
        with self.step("Take 12, and add 10 and 14. Now the queue is full."):
            self.beat(q.pop(), t.set_state("C", "visited"))
            self.beat(q.push("10"), t.set_state("F", "frontier"))
            self.beat(q.push("14"), t.set_state("G", "frontier"))
            self.beat(q.set_state(0, "active"), q.set_state(3, "frontier"))
        with self.step("The leaves leave the queue one by one, in level order."):
            for node in "DEFG":
                self.beat(q.pop(), t.set_state(node, "done"))
        self.end_scene()


BRACKETS = ["(", "[", "{", "}", "]", "(", ")", "]"]
OPEN_FOR = {")": "(", "]": "[", "}": "{"}


class TestStackBrackets(CineScene):
    """A stack next to an array: checking that brackets match; ends with a mismatch."""
    def construct(self):
        self.setup_scene(title="SequenceView test: stack", layout_name="main_side")
        a = self.place(ArrayRow(BRACKETS, pointers=["i"]), "main")
        s = self.place(SequenceView("stack", capacity=5, label="stack"), "side")
        with self.step("Brackets match if every closing bracket meets its own opening bracket on top."):
            self.show(a, s)
        with self.step("Opening brackets are pushed onto the stack."):
            for i in range(3):
                self.beat(a.point("i", i), s.push(BRACKETS[i]), a.set_state(i, "active"))
        with self.step("A closing bracket compares with the top, and the pair is removed."):
            for i in (3, 4):
                self.beat(a.point("i", i), s.set_state(0, "compare"), a.set_state(i, "compare"))
                self.beat(s.pop(), a.set_state(i, "done"), a.set_state(BRACKETS.index(OPEN_FOR[BRACKETS[i]]), "done"))
        with self.step("The next pair matches too, and leaves the round bracket at the bottom."):
            self.beat(a.point("i", 5), s.push("("), a.set_state(5, "active"))
            self.beat(a.point("i", 6), s.set_state(0, "compare"), a.set_state(6, "compare"))
            self.beat(s.pop(), a.set_state(5, "done"), a.set_state(6, "done"))
        with self.step("The last square bracket meets a round one on top, so the brackets do not match."):
            self.beat(a.point("i", 7), s.set_state(0, "error"), a.set_state(7, "error"))
        self.end_scene()


class TestSequenceStress(CineScene):
    """Stress case: a queue at its limit (10) and a stack at its limit (8), plus set_value."""
    def construct(self):
        self.setup_scene(title="SequenceView test: full", layout_name="main_side")
        q = self.place(SequenceView("queue", items=[1, 2, 3], capacity=10, label="queue"), "main")
        s = self.place(SequenceView("stack", items=["a"], capacity=8, label="stack"), "side")
        with self.step("A queue and a stack that start with some items."):
            self.show(q, s)
        with self.step("Both fill up to their capacity."):
            self.beat(q.push(4), s.push("b"))
            for v, w in zip(range(5, 11), "cdefgh"):
                self.beat(q.push(v), s.push(w))
        with self.step("Values can change in place, and items can be coloured."):
            self.beat(q.set_value(0, 100), s.set_value(0, "top"))
            self.beat(q.set_state(0, "found"), q.set_state(9, "visited"), s.set_state(7, "discarded"))
        with self.step("Pop removes from the front of the queue and the top of the stack."):
            for _ in range(3):
                self.beat(q.pop(), s.pop())
        self.end_scene()
