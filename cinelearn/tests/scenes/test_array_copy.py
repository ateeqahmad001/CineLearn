"""Exercises ArrayRow.copy_value and empty cells. Render:
    CINELEARN_PREFLIGHT=1 manim -ql cinelearn/tests/scenes/test_array_copy.py TestArrayCopy
"""
from cinelearn.lib import *


class TestArrayCopy(CineScene):
    def construct(self):
        self.setup_scene(title="ArrayRow copy_value test", layout_name="stack")
        arr = self.place(ArrayRow([30, 10, 40, 20, 50], pointers=["i", "j"]), "top")
        out = self.place(ArrayRow(["", "", "", "", ""]), "bottom")
        with self.step("Show a row of values and an empty row below it."):
            self.show(arr, out)
            self.beat(arr.point("i", 1), arr.set_state(1, "active"))
        with self.step("Copy the value at index one into the empty row, at index zero."):
            self.beat(arr.copy_value(1, 0, to=out))
            self.beat(out.set_state(0, "done"))
        with self.step("Shift index two and index three one place to the right, both at once."):
            self.beat(arr.copy_value(3, 4), arr.copy_value(2, 3))
        with self.step("Copy back from the lower row into index two, then clear the lower cell."):
            self.beat(out.copy_value(0, 2, to=arr))
            self.beat(out.set_value(0, ""))
        with self.step("A swap still works after the copies."):
            self.beat(arr.swap(0, 1))
        self.end_scene()
