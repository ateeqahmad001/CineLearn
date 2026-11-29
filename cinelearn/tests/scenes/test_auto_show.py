from cinelearn.lib import *


class TestAutoShow(CineScene):
    """Components used without self.show(...): each must appear whole at its first use."""
    def construct(self):
        self.setup_scene(title="Show at first use", layout_name="main_side2")
        g = self.place(GraphView(nodes=["A", "B", "C"], edges=[["A", "B"], ["B", "C"]]), "main")
        q = self.place(SequenceView(kind="queue", capacity=4), "side_top")
        out = self.place(ArrayRow(values=["", "", ""]), "side_bottom")
        with self.step("Only the graph is used in this step."):
            self.beat(g.set_node_state(node="A", state="active"))
        with self.step("Now the queue and the output row are used."):
            self.beat(q.push("A"), out.set_value(i=0, value="A"))
        with self.step("The queue is hidden, then used again."):
            self.hide(q)
            self.beat(q.pop())
        self.end_scene()
