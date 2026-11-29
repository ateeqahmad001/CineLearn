"""SequenceView: a queue or a stack of boxed values.

Generic: one component for both kinds; the kind only decides the direction (a row for a
queue, a column in an open-top bracket for a stack) and which end push/pop use
(queue: push at the back, pop at the front; stack: both at the top).

Space for `capacity` items is reserved from the start (faint empty slots), so pushing
never changes the component's size or its place in the slot.

Index rule for set_state / set_value: i counts from the pop end, so 0 is always the
item pop() removes next (queue front, stack top).
"""
from manim import (DOWN, LEFT, PI, RIGHT, UP, FadeIn, FadeOut, Line, Rectangle, RoundedRectangle,
                   Text, Transform, Triangle, VGroup)

from cinelearn import registry
from cinelearn.lib import theme
from cinelearn.lib.component import Component, LayoutError, op

CELL_W = 0.9              # queue: same cells as ArrayRow
CELL_GAP = 0.12
STACK_CELL_H = 0.66       # stack: flatter cells, so a full stack still fits a slot at readable size
STACK_GAP = 0.08
LANE_H = 0.52             # queue pointer lanes above the row
LANE_GAP = 0.08
BRACKET_PAD = 0.12        # stack: room between the cells and the bracket
ENTER = 0.45              # how far a pushed / popped cell slides


class SequenceView(Component):
    """Ops: push(value), pop(), set_state(i, state), set_value(i, value).
    i = 0 is the next item pop() removes (queue front, stack top)."""
    min_font = theme.SMALL_SIZE

    def on_screen_values(self):
        lab = self.__dict__.get("label")
        return [str(v) for v in self.values] + ([lab.text] if lab is not None else [])

    def __init__(self, kind, items=(), capacity=6, label=None):
        super().__init__()
        if kind not in registry.SEQ_KINDS:
            raise ValueError(f"SequenceView: kind must be one of {list(registry.SEQ_KINDS)}, got {kind!r}")
        items = list(items)
        if len(items) > capacity:
            raise LayoutError(f"SequenceView: {len(items)} items but capacity is {capacity}; raise capacity")
        self.kind = kind
        self.capacity = capacity
        self.values, self.states, self.cells = [], [], []

        # empty slots: slot 0 is the queue front / the stack bottom
        self.cell_h = CELL_W if kind == "queue" else STACK_CELL_H
        step = CELL_W + CELL_GAP if kind == "queue" else STACK_CELL_H + STACK_GAP
        direction = RIGHT if kind == "queue" else UP
        self.slots = VGroup(*[
            RoundedRectangle(corner_radius=0.08, width=CELL_W, height=self.cell_h, fill_opacity=0,
                             stroke_color=theme.DIM, stroke_width=2, stroke_opacity=0.6)
            .move_to(direction * step * k)
            for k in range(capacity)
        ])
        self.add(self.slots)

        parts = [self.slots]
        if kind == "queue":
            # two pointer lanes above the row: front (lane 0), back (lane 1)
            self.tags = {}
            for lane, name in enumerate(("front", "back")):
                tag = self._pointer(name, DOWN)
                y = self.slots.get_top()[1] + LANE_GAP + LANE_H * (lane + 0.5)
                tag.move_to([self.slots[0].get_x(), y, 0])
                self.tags[name] = tag
            # keep both lanes inside the reserved area even before the tags show
            lanes = Rectangle(width=CELL_W, height=LANE_GAP + 2 * LANE_H, stroke_opacity=0, fill_opacity=0)
            lanes.next_to(self.slots, UP, buff=0).align_to(self.slots, LEFT)
            # a pointer wider than a cell must stay inside the frame at the last slot too
            wide = max(t.width for t in self.tags.values())
            lanes.stretch_to_fit_width(self.slots.width + max(wide - CELL_W, 0))
            lanes.move_to([self.slots.get_x(), lanes.get_y(), 0])
            parts.append(lanes)
        else:
            lo, hi = self.slots.get_bottom()[1] - BRACKET_PAD, self.slots.get_top()[1] + BRACKET_PAD / 2
            xl, xr = self.slots.get_left()[0] - BRACKET_PAD, self.slots.get_right()[0] + BRACKET_PAD
            self.bracket = VGroup(Line([xl, hi, 0], [xl, lo, 0]), Line([xl, lo, 0], [xr, lo, 0]),
                                  Line([xr, lo, 0], [xr, hi, 0])).set_stroke(theme.MUTED, width=3)
            self.add(self.bracket)
            parts.append(self.bracket)
            tag = self._pointer("top", LEFT)
            tag.next_to(self.slots[0], RIGHT, buff=BRACKET_PAD + 0.12)
            self.tags = {"top": tag}
            lane = Rectangle(width=tag.width + BRACKET_PAD + 0.12, height=self.slots.height,
                             stroke_opacity=0, fill_opacity=0)
            lane.next_to(self.slots, RIGHT, buff=0)
            parts.append(lane)

        if label:
            self.label = Text(str(label), font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
            self.label.next_to(VGroup(*parts), DOWN, buff=0.18)
            self.add(self.label)
            parts.append(self.label)
        # invisible frame around everything that can appear, so the size never changes
        whole = VGroup(*parts)
        self.frame = Rectangle(width=whole.width, height=whole.height, stroke_opacity=0, fill_opacity=0)
        self.frame.move_to(whole)
        self.add(self.frame)

        for tag in self.tags.values():
            tag.set_opacity(0)
            self.add(tag)
        self.tag_shown = {name: False for name in self.tags}

        for v in items:
            self._new_cell(v, len(self.cells))
        if self.cells:
            for name, cell in self._tag_targets().items():
                self.tags[name].move_to(self._tag_pos(name, cell))
                self.tags[name].set_opacity(1)
                self.tag_shown[name] = True

    # ---- drawing -----------------------------------------------------------
    def _pointer(self, name, points):
        label = Text(name, font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
        tri = Triangle(fill_color=theme.MUTED, fill_opacity=1, stroke_width=0).scale_to_fit_width(0.2)
        if points is DOWN:
            return VGroup(label, tri.rotate(PI)).arrange(DOWN, buff=0.05)
        return VGroup(tri.rotate(PI / 2), label).arrange(RIGHT, buff=0.08)   # points left

    def _value_text(self, v, color):
        txt = Text(str(v), font=theme.FONT, font_size=theme.CELL_SIZE, color=color)
        if txt.width > CELL_W * 0.8:
            txt.scale_to_fit_width(CELL_W * 0.8)
        if txt.height > self.cell_h * 0.7:
            txt.scale_to_fit_height(self.cell_h * 0.7)
        return txt.scale(self.s)          # built at natural size, then scaled like the rest

    def _new_cell(self, v, slot_k):
        st = theme.STATES["default"]
        rect = RoundedRectangle(corner_radius=0.08, width=CELL_W, height=self.cell_h,
                                fill_color=st["fill"], fill_opacity=1, stroke_color=st["stroke"], stroke_width=3)
        rect.scale(self.s)
        cell = VGroup(rect, self._value_text(v, st["text"]).move_to(rect))
        cell.move_to(self.slots[slot_k])
        self.cells.append(cell)
        self.values.append(v)
        self.states.append("default")
        self.add(cell)
        return cell

    def _tag_targets(self):
        """{tag name: cell it points at} for the current contents."""
        if not self.cells:
            return {}
        if self.kind == "queue":
            return {"front": self.cells[0], "back": self.cells[-1]}
        return {"top": self.cells[-1]}

    def _tag_pos(self, name, cell_or_slot):
        tag = self.tags[name]
        if self.kind == "queue":
            return [cell_or_slot.get_x(), tag.get_y(), 0]
        return [tag.get_x(), cell_or_slot.get_y(), 0]

    def _tag_anims(self, slot_of):
        """Move / show / hide the tags; slot_of = {tag name: slot index} after the op."""
        anims = []
        for name, tag in self.tags.items():
            if name not in slot_of:
                if self.tag_shown[name]:
                    self.tag_shown[name] = False
                    anims.append(tag.animate.set_opacity(0))
                continue
            pos = self._tag_pos(name, self.slots[slot_of[name]])
            if not self.tag_shown[name]:
                self.tag_shown[name] = True
                tag.move_to(pos)
                anims.append(tag.animate.set_opacity(1))
            else:
                anims.append(tag.animate.move_to(pos))
        return anims

    def _slot_of_tags(self, n):
        if n == 0:
            return {}
        return {"front": 0, "back": n - 1} if self.kind == "queue" else {"top": n - 1}

    def _index(self, i, op_name):
        """Position from the pop end -> list index (list index 0 = queue front / stack bottom)."""
        n = len(self.cells)
        if not 0 <= i < n:
            end = "front" if self.kind == "queue" else "top"
            raise IndexError(f"SequenceView.{op_name}: i={i} but the {self.kind} holds {n} items "
                             f"(i counts from the {end}, 0..{n - 1})")
        return i if self.kind == "queue" else n - 1 - i

    # ---- ops ---------------------------------------------------------------
    @op()
    def push(self, value):
        n = len(self.cells)
        if n >= self.capacity:
            raise LayoutError(f"SequenceView.push({value!r}): the {self.kind} is full ({self.capacity} items); "
                              f"raise capacity")
        cell = self._new_cell(value, n)
        shift = LEFT if self.kind == "queue" else DOWN
        return [FadeIn(cell, shift=shift * ENTER * self.s)] + self._tag_anims(self._slot_of_tags(n + 1))

    @op("long")
    def pop(self):
        if not self.cells:
            raise IndexError(f"SequenceView.pop(): the {self.kind} is empty")
        k = 0 if self.kind == "queue" else len(self.cells) - 1
        cell = self.cells.pop(k)
        self.values.pop(k)
        self.states.pop(k)
        self.remove(cell)          # FadeOut keeps it on screen for the animation only
        out = LEFT if self.kind == "queue" else UP
        anims = [FadeOut(cell, shift=out * ENTER * self.s)]
        if self.kind == "queue":   # the rest move one slot forward
            anims += [c.animate.move_to(self.slots[j]) for j, c in enumerate(self.cells)]
        return anims + self._tag_anims(self._slot_of_tags(len(self.cells)))

    @op()
    def set_state(self, i: int, state: str):
        k = self._index(i, "set_state")
        st = theme.STATES[state]
        rect, txt = self.cells[k]
        self.states[k] = state
        return [rect.animate.set_fill(st["fill"], opacity=1).set_stroke(st["stroke"], width=3),
                txt.animate.set_color(st["text"])]

    @op()
    def set_value(self, i: int, value):
        k = self._index(i, "set_value")
        rect, txt = self.cells[k]
        new = self._value_text(value, theme.STATES[self.states[k]]["text"]).move_to(rect)
        self.values[k] = value
        return Transform(txt, new)
