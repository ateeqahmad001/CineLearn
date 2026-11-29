"""VarPanel: watched variables shown as 'name = value' rows in a framed panel."""
from manim import LEFT, RIGHT, Rectangle, RoundedRectangle, Text, Transform, VGroup

from cinelearn.lib import theme
from cinelearn.lib.component import Component, op

ROW_H = 0.62
VALUE_W = 1.7      # reserved width for values, so updates never change the layout
EMPTY = "–"


class VarPanel(Component):
    """Ops: set(name, value), set_state(name, state).
    Names already used as ArrayRow pointers get the pointer's colour."""
    min_font = theme.BODY_SIZE

    def __init__(self, names, values=None):
        super().__init__()
        values = values or {}
        self.names = list(names)
        self.vals, self.slots_ = {}, {}
        self.current = {n: str(values.get(n, "")) for n in self.names}
        self.colors = {n: theme.TEXT for n in self.names}
        name_texts = [
            Text(n, font=theme.FONT, font_size=theme.BODY_SIZE,
                 color=theme.pointer_color(n, assign=False) or theme.TEXT)
            for n in self.names
        ]
        name_w = max(t.width for t in name_texts)
        rows = VGroup()
        for k, (name, ntext) in enumerate(zip(self.names, name_texts)):
            y = -k * ROW_H
            ntext.move_to([-0.3 - ntext.width / 2, y, 0])   # right-aligned names
            eq = Text("=", font=theme.FONT, font_size=theme.BODY_SIZE, color=theme.MUTED).move_to([0, y, 0])
            slot = Rectangle(width=VALUE_W, height=ROW_H * 0.8, stroke_opacity=0, fill_opacity=0)
            slot.move_to([0.3 + VALUE_W / 2, y, 0])
            val = Text(str(values.get(name, EMPTY)), font=theme.FONT, font_size=theme.BODY_SIZE, color=theme.TEXT)
            val.move_to(slot.get_left(), aligned_edge=LEFT)
            self.vals[name], self.slots_[name] = val, slot
            rows.add(VGroup(ntext, eq, slot, val))
        frame = RoundedRectangle(corner_radius=0.15, width=name_w + VALUE_W + 1.4,
                                 height=len(self.names) * ROW_H + 0.5,
                                 stroke_color=theme.MUTED, stroke_width=1.5, fill_opacity=0)
        frame.move_to(rows)
        self.add(frame, rows)

    def on_screen_values(self):
        return self.names + [v for v in self.current.values() if v.strip() and v != EMPTY]

    @op()
    def set(self, name: str, value):
        old, slot = self.vals[name], self.slots_[name]
        self.current[name] = str(value)
        if str(value).strip() == "":
            value = EMPTY        # an empty Text has no position: the old value would fly to the screen centre
        new = Text(str(value), font=theme.FONT, font_size=self.font(theme.BODY_SIZE), color=self.colors[name])
        if new.width > slot.width:
            new.scale_to_fit_width(slot.width)
        new.move_to(slot.get_left(), aligned_edge=LEFT)
        return Transform(old, new)

    @op()
    def set_state(self, name: str, state: str):
        self.colors[name] = theme.text_color(state)
        return self.vals[name].animate.set_color(self.colors[name])
