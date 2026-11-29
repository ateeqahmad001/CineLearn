"""Exercises every op of the vertical-slice components. Render:
    CINELEARN_PREFLIGHT=1 manim -ql cinelearn/tests/scenes/test_slice_components.py TestArrayVar
"""
from cinelearn.lib import *


class TestArrayVar(CineScene):
    def construct(self):
        self.setup_scene(title="ArrayRow and VarPanel test", layout_name="main_side")
        arr = self.place(ArrayRow([1, 3, 5, 7, 9, 11, 13, 15], pointers=["low", "high", "mid"]), "main")
        var = self.place(VarPanel(["low", "high", "mid", "target"]), "side")
        with self.step("Show both components and the low and high pointers."):
            self.show(arr, var)
            self.beat(arr.point("low", 0), var.set("low", 0))
            self.beat(arr.point("high", 7), var.set("high", 7))
        with self.step("Mid moves to three and the cell is compared."):
            self.beat(arr.point("mid", 3), var.set("mid", 3))
            self.beat(arr.set_state(3, "compare"))
        with self.step("Focus on the right half, low and mid on the same cell."):
            self.beat(arr.focus(4, 7), arr.point("low", 4), var.set("low", 4))
            self.beat(arr.point("mid", 4))
        with self.step("Found state, value change, a swap, and a removed pointer."):
            self.beat(arr.set_state(5, "found"), var.set_state("mid", "found"))
            self.beat(arr.set_value(6, 99))
            self.beat(arr.swap(6, 7))
            self.beat(arr.remove_pointer("mid"))
        with self.step("Everything dims when low passes high."):
            self.beat(arr.focus(5, 4), arr.set_range_state(0, 1, "visited"))
        self.end_scene()


class TestText(CineScene):
    def construct(self):
        self.setup_scene(title="Bullets and Formula test", layout_name="split")
        bul = self.place(Bullets([
            "Start with low = 0 and high = n - 1",
            "mid is the middle index, rounded down",
            "a[mid] = target: found",
            "a[mid] < target: low = mid + 1, mid was checked",
            "a[mid] > target: high = mid - 1",
        ]), "left")
        f = self.place(Formula(r"\text{mid} = \left\lfloor \frac{\text{low} + \text{high}}{2} \right\rfloor"), "right")
        with self.step("Reveal bullets one by one."):
            self.show(bul, f)
            self.beat(bul.reveal(0))
            self.beat(bul.reveal(1))
            self.beat(bul.set_state(1, "active"))
        with self.step("Reveal the rest and transform the formula."):
            self.beat(bul.reveal_all(), bul.set_state(1, "default"))
            self.beat(f.transform_to(r"\text{low} > \text{high} \;\Rightarrow\; \text{not found}"))
        with self.step("Colour the formula green."):
            self.beat(f.set_state("found"))
        self.end_scene()
