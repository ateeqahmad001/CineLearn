"""ArrayRow: a row of cells with indices and named pointers."""
from manim import DOWN, LEFT, PI, RIGHT, UP, FadeOut, Rectangle, RoundedRectangle, Text, Transform, Triangle, VGroup

from cinelearn.lib import theme
from cinelearn.lib.component import Component, op

CELL_W = 0.9
CELL_GAP = 0.12
LANE_H = 0.52
LANE_GAP = 0.08


class ArrayRow(Component):
    """Cells with values; optional index row below; one lane per pointer above.

    Ops: set_state(i, state), set_range_state(lo, hi, state), focus(lo, hi),
    set_value(i, value), swap(i, j), copy_value(i, j, to), point(name, i), remove_pointer(name).
    """
    min_font = theme.SMALL_SIZE

    def on_screen_values(self):
        return [str(v) for v in self.values if str(v) != ""] + self._caption_text()

    def __init__(self, values, show_indices=True, pointers=(), label=None):
        super().__init__()
        self.values = list(values)
        self.n = len(self.values)
        self.states = ["default"] * self.n

        cells = []
        for v in self.values:
            st = theme.STATES["default"]
            rect = RoundedRectangle(corner_radius=0.08, width=CELL_W, height=CELL_W,
                                    fill_color=st["fill"], fill_opacity=1,
                                    stroke_color=st["stroke"], stroke_width=3)
            txt = self._value_text(v, theme.CELL_SIZE, st["text"])
            txt.move_to(rect)
            cells.append(VGroup(rect, txt))
        self.cells = VGroup(*cells).arrange(RIGHT, buff=CELL_GAP)
        self.add(self.cells)

        if show_indices:
            self.indices = VGroup(*[
                Text(str(i), font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
                .next_to(cell, DOWN, buff=0.12)
                for i, cell in enumerate(self.cells)
            ])
            self.add(self.indices)

        # label: the row's name left of the cells ("arr", "prefix"), so several rows can be told apart
        if label:
            self.caption = Text(label, font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
            self.caption.next_to(self.cells, LEFT, buff=0.25)
            self.add(self.caption)

        # Pointers: lane k sits k lanes above the cells; hidden until first point().
        self.ptrs, self.ptr_visible = {}, {}
        for k, name in enumerate(pointers):
            color = theme.pointer_color(name)
            label = Text(name, font=theme.FONT, font_size=theme.SMALL_SIZE, color=color)
            tri = Triangle(fill_color=color, fill_opacity=1, stroke_width=0).rotate(PI).scale_to_fit_width(0.2)
            ptr = VGroup(label, tri).arrange(DOWN, buff=0.05)
            lane_y = self.cells.get_top()[1] + LANE_GAP + LANE_H * (k + 0.5)
            ptr.move_to([self.cells[0].get_x(), lane_y, 0])
            ptr.set_opacity(0)
            self.ptrs[name] = ptr
            self.ptr_visible[name] = False
            self.add(ptr)
        # A pointer label wider than a cell sticks out past the row when it points at the last cell:
        # reserve that room now (invisible), so the row never grows past its slot later.
        if self.ptrs:
            pad = max(0.0, (max(p.width for p in self.ptrs.values()) - CELL_W) / 2)
            if pad > 0:
                self.add(Rectangle(width=self.cells.width + 2 * pad, height=0.01, stroke_width=0,
                                   fill_opacity=0).move_to(self.cells))

    def _value_text(self, v, size, color):
        # A blank cell ("") holds an invisible placeholder so it keeps a size and a position.
        blank = str(v) == ""
        txt = Text("0" if blank else str(v), font=theme.FONT, font_size=size, color=color)
        max_w = CELL_W * 0.8 * self.s
        if txt.width > max_w:
            txt.scale_to_fit_width(max_w)
        if blank:
            txt.set_opacity(0)
        return txt

    def _state_anims(self, idxs, state):
        st = theme.STATES[state]
        anims = []
        for i in idxs:
            rect, txt = self.cells[i]
            anims.append(rect.animate.set_fill(st["fill"], opacity=1).set_stroke(st["stroke"], width=3))
            anims.append(txt.animate.set_color(st["text"]))
            self.states[i] = state
        return anims

    @op()
    def set_state(self, i: int, state: str):
        return self._state_anims([i], state)

    @op()
    def set_range_state(self, lo: int, hi: int, state: str):
        return self._state_anims(range(max(lo, 0), min(hi, self.n - 1) + 1), state)

    @op()
    def focus(self, lo: int, hi: int):
        """Dim every cell outside [lo, hi]; un-dim cells inside it. lo > hi dims everything."""
        dim = [i for i in range(self.n) if not lo <= i <= hi and self.states[i] != "discarded"]
        undim = [i for i in range(self.n) if lo <= i <= hi and self.states[i] == "discarded"]
        return self._state_anims(dim, "discarded") + self._state_anims(undim, "default")

    @op()
    def set_value(self, i: int, value):
        rect, txt = self.cells[i]
        new = self._value_text(value, self.font(theme.CELL_SIZE), theme.STATES[self.states[i]]["text"])
        new.move_to(rect)
        self.values[i] = value
        return Transform(txt, new)

    @op("long")
    def swap(self, i: int, j: int):
        ci, cj = self.cells[i], self.cells[j]
        pi, pj = ci.get_center(), cj.get_center()
        anims = [ci.animate(path_arc=-PI / 2).move_to(pj), cj.animate(path_arc=-PI / 2).move_to(pi)]
        self.cells.submobjects[i], self.cells.submobjects[j] = cj, ci
        self.values[i], self.values[j] = self.values[j], self.values[i]
        self.states[i], self.states[j] = self.states[j], self.states[i]
        return anims

    @op("long")
    def copy_value(self, i: int, j: int, to=None):
        """dst[j] = self[i]: the value of cell i flies into cell j of row `to` (this row if None).
        Cell i keeps its value; the old value of cell j fades out; cell j keeps its colour state."""
        dst = self if to is None else to
        value = self.values[i]
        if str(value) == "":
            raise ValueError(
                f"ArrayRow.copy_value(i, j, to): cell {i} of the row you called it on is empty, so nothing "
                f"would move. Call copy_value on the row the value comes FROM: "
                f"source_row.copy_value(i=<index in source_row>, j=<index in the target>, to=target_row)")
        rect_j, old = dst.cells[j]
        new = dst._value_text(value, dst.font(theme.CELL_SIZE), theme.STATES[dst.states[j]]["text"])
        new.move_to(rect_j)
        end = new.get_center()
        new.move_to(self.cells[i][1].get_center())
        new.set_z_index(10)
        dst.cells[j].submobjects[1] = new
        dst.values[j] = value
        arc = -PI / 2 if dst is self else -PI / 4
        return [new.animate(path_arc=arc).move_to(end), FadeOut(old)]

    @op()
    def point(self, name: str, i: int):
        """Show pointer `name` above cell i, or move it there if already shown."""
        ptr = self.ptrs[name]
        x = self.cells[i].get_x()
        if not self.ptr_visible[name]:
            self.ptr_visible[name] = True
            ptr.move_to([x, ptr.get_y() + 0.15, 0])
            return ptr.animate.set_opacity(1).shift(DOWN * 0.15)
        return ptr.animate.move_to([x, ptr.get_y(), 0])

    @op()
    def remove_pointer(self, name: str):
        if not self.ptr_visible[name]:
            return None
        self.ptr_visible[name] = False
        return self.ptrs[name].animate.set_opacity(0)
