from cinelearn.lib import *


class TestForest(CineScene):
    """A forest of single nodes (disjoint sets) that set_parent joins into trees, as in union-find."""
    def construct(self):
        self.setup_scene(title="Union of sets")
        t = self.place(TreeView(nodes={"0": 0, "1": 1, "2": 2, "3": 3, "4": 4},
                                parent={"0": None, "1": None, "2": None, "3": None, "4": None}, levels=3))
        p = self.place(ArrayRow(values=[0, 1, 2, 3, 4]))
        with self.step("Every element starts in its own set."):
            self.show(t, p)
        with self.step("Union of 0 and 1 hangs 0 under 1."):
            self.beat(t.set_parent(node=0, parent=1), p.set_value(i=0, value=1))
        with self.step("Union of 2 and 1 hangs 2 under 1."):
            self.beat(t.set_parent(node=2, parent=1), p.set_value(i=2, value=1))
        with self.step("Union of 1 and 3 hangs the tree of 1 under 3."):
            self.beat(t.set_parent(node=1, parent=3), p.set_value(i=1, value=3))
        with self.step("Path compression points 0 straight at the root 3."):
            self.beat(t.set_parent(node=0, parent=3), p.set_value(i=0, value=3))
        self.end_scene()


class TestForestCycle(CineScene):
    """set_parent into the node's own subtree is an error that says why."""
    def construct(self):
        self.setup_scene(title="Cycle")
        t = self.place(TreeView(nodes={"a": 1, "b": 2}, parent={"a": None, "b": "a"}))
        with self.step("A tree of two nodes."):
            self.show(t)
        with self.step("This would make a cycle."):
            self.beat(t.set_parent(node="a", parent="b"))
        self.end_scene()
