from cinelearn.lib import *


class TestGrid(CineScene):
    """A DP table with row and column headers that fills cell by cell, next to labelled rows and a panel."""
    def construct(self):
        self.setup_scene(title="A DP table")
        g = self.place(GridView(values=[[0, 0, 0, 0], ["", "", "", ""], ["", "", "", ""]],
                                row_labels=["none", "item1", "item2"], col_labels=["0", "1", "2", "3"],
                                label="best value"))
        w = self.place(ArrayRow(values=[1, 2], label="weight"))
        v = self.place(VarPanel(names=["i", "cap"]))
        with self.step("Row zero is all zeros: no items, no value."):
            self.show(g, w, v)
        with self.step("Item one fits at capacity one, so the cell gets its value 4."):
            self.beat(g.set_state(r=1, c=1, state="active"), v.set(name="i", value=1), v.set(name="cap", value=1))
            self.beat(g.set_value(r=1, c=1, value=4))
        with self.step("The whole row of item two is being filled."):
            self.beat(g.set_row_state(r=2, state="compare"))
            self.beat(g.set_col_state(c=0, state="done"))
        self.end_scene()
