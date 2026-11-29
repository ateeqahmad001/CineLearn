from cinelearn.lib import *


class TestAutoLayout(CineScene):
    """No layout name and no slots: a row, a tall stack and a panel are arranged by the library."""
    def construct(self):
        self.setup_scene(title="Automatic layout", pointer_order=["i"])
        s = self.place(ArrayRow(values=["(", "[", "{", "}", "]", ")"], pointers=["i"]))
        st = self.place(SequenceView(kind="stack", capacity=8, label="stack"))
        v = self.place(VarPanel(names=["i", "top"]))
        with self.step("We scan the string from the left."):
            self.beat(s.point(name="i", i=0), v.set(name="i", value=0))
        with self.step("An opening bracket is pushed."):
            self.beat(st.push(value="("), v.set(name="top", value="("))
        self.end_scene()


class TestLatePlace(CineScene):
    """Automatic layout: a component placed after the first step is an error that says what to do."""
    def construct(self):
        self.setup_scene(title="Late place")
        a = self.place(ArrayRow(values=[1, 2, 3]))
        with self.step("First step."):
            self.show(a)
        b = self.place(VarPanel(names=["x"]))
        self.end_scene()


class TestBareOps(CineScene):
    """Op calls without self.beat(...) are played (one beat each, in written order), not dropped."""
    def construct(self):
        self.setup_scene(title="Bare ops", pointer_order=["i"])
        a = self.place(ArrayRow(values=[3, 1, 2], pointers=["i"]))
        v = self.place(VarPanel(names=["x"]))
        with self.step("First the cell turns green, then the pointer moves, then x is set."):
            self.show(a, v)
            a.set_state(i=0, state="found")
            self.beat(a.point(name="i", i=1))
            v.set(name="x", value=5)
        self.end_scene()


class TestNoEndScene(CineScene):
    """construct() without self.end_scene(): the library ends the scene and still writes the report."""
    def construct(self):
        self.setup_scene(title="No end_scene")
        a = self.place(ArrayRow(values=[1, 2, 3]))
        with self.step("A row of three numbers."):
            self.show(a)


class TestEarlyOp(CineScene):
    """Automatic layout: a change before the first step (the box comes only then) is an error that
    says so, not that the component was never placed."""
    def construct(self):
        self.setup_scene(title="Early op")
        v = self.place(VarPanel(names=["visited"]))
        v.set(name="visited", value="A")
        with self.step("First step."):
            self.show(v)
        self.end_scene()


class TestClashBeat(CineScene):
    """Two pushes on one stack in one beat clash (manim would play only the last); the preflight
    reports the beat's line and the clashing pair so llm_code.split_beats can split it."""
    def construct(self):
        self.setup_scene(title="Clash")
        st = self.place(SequenceView(kind="stack", capacity=4, label="stack"))
        v = self.place(VarPanel(names=["top"]))
        with self.step("Two values are pushed."):
            self.beat(st.push(value="A"), st.push(value="B"), v.set(name="top", value="B"))
        self.end_scene()
