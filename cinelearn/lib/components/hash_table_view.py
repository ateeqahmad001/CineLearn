"""HashTableView: m buckets with chains (separate chaining) or one slot each (open addressing).

Generic: the component never hashes. The scene (or the model) works out the bucket and
passes it in, so any hash function or probe order works: mod m, string hashes, linear or
quadratic probing, double hashing.

Entries are addressed by key (keys are unique). With show_values=True each entry is a
key|value pair (a map); otherwise just a key (a set).

Direction is chosen at fit(): buckets in a column with chains growing right, or buckets in
a row with chains hanging down; the one that gives the larger scale in the slot wins.
Space for max_chain entries per bucket is reserved, so inserting never changes the size.

Open mode: delete() leaves a dimmed tombstone ("del") that a later insert/put replaces,
as linear probing needs.
"""
from manim import (DOWN, LEFT, ORIGIN, RIGHT, UL, UP, Arrow, FadeIn, FadeOut, Line, Rectangle,
                   RoundedRectangle, Text, Transform, VGroup)
import numpy as np

from cinelearn import registry
from cinelearn.lib import theme
from cinelearn.lib.component import Component, LayoutError, op

BUCKET_W, CELL_H = 0.9, 0.66
KEY_W = 0.9               # entry width, key only
PAIR_W = 1.7              # entry width, key | value
GAP = 0.14                # between neighbouring buckets
LINK = 0.42               # arrow length between chain cells
INSET = 0.1               # open mode: entry drawn inside the bucket, bucket ring visible
TOMB = "del"
ORIENTS = ("column", "row")


class HashTableView(Component):
    """Ops: insert(key, bucket), put(key, value, bucket), delete(key), set_bucket_state(bucket, state),
    set_entry_state(key, state), set_value(key, value)."""
    min_font = theme.SMALL_SIZE

    def on_screen_values(self):
        keys = list(self.where)
        vals = [str(self.value[k]) for k in keys if self.value.get(k) is not None] if self.show_values else []
        return keys + vals + self._caption_text()

    def __init__(self, m, mode="chain", entries=(), max_chain=3, show_values=False, label=None):
        super().__init__()
        if mode not in registry.HASH_MODES:
            raise ValueError(f"HashTableView: mode must be one of {list(registry.HASH_MODES)}, got {mode!r}")
        self.m, self.mode, self.show_values, self.label_text = m, mode, show_values, label
        self.per_bucket = 1 if mode == "open" else max_chain
        self.entry_w = PAIR_W if show_values else KEY_W
        self.bucket_w = self.entry_w + 2 * INSET if mode == "open" else BUCKET_W
        self.bucket_h = CELL_H + 2 * INSET if mode == "open" else CELL_H
        # data (kept across rebuilds): bucket -> keys in chain order; key -> value / state
        self.chains = {b: [] for b in range(m)}
        self.where, self.value, self.estate = {}, {}, {}
        self.tomb = set()
        self.bstate = ["default"] * m
        for e in entries:
            key, b = str(e[0]), int(e[1])
            if not 0 <= b < m:
                raise LayoutError(f"HashTableView: entry {e!r}: bucket {b} outside 0..{m - 1}")
            if key in self.where:
                raise LayoutError(f"HashTableView: key {key} appears twice in entries")
            if len(self.chains[b]) >= self.per_bucket:
                raise LayoutError(f"HashTableView: bucket {b} gets more than {self.per_bucket} entries")
            self.chains[b].append(key)
            self.where[key] = b
            self.value[key] = e[2] if len(e) > 2 else None
            self.estate[key] = "default"
        self._build("column")

    # ---- geometry (natural units, before fit) ----------------------------------
    def _bucket_pos(self, b):
        # a row must leave room for the widest thing below each bucket (key|value entries are wide)
        step = (self.bucket_h if self.orient == "column" else max(self.bucket_w, self.entry_w)) + GAP
        return np.array([0.0, -b * step, 0.0]) if self.orient == "column" else np.array([b * step, 0.0, 0.0])

    def _entry_pos(self, b, j):
        """Centre of entry j (0 = next to the bucket) of bucket b."""
        base = self._bucket_pos(b)
        if self.mode == "open":
            return base
        if self.orient == "column":
            return base + RIGHT * (self.bucket_w / 2 + LINK + j * (self.entry_w + LINK) + self.entry_w / 2)
        return base + DOWN * (self.bucket_h / 2 + LINK + j * (CELL_H + LINK) + CELL_H / 2)

    def _link_ends(self, b, j):
        """Arrow into entry j of bucket b (from the bucket or from entry j-1)."""
        c = self._entry_pos(b, j)
        if self.orient == "column":
            end = c + LEFT * self.entry_w / 2
            return end + LEFT * LINK, end
        end = c + UP * CELL_H / 2
        return end + UP * LINK, end

    def _to_now(self, p):
        """Natural coordinates -> current scene coordinates (uniform scale + shift from fit)."""
        return self.frame.get_corner(UL) + self.s * (np.asarray(p) - self.ul_nat)

    # ---- drawing ---------------------------------------------------------------
    def _build(self, orient):
        self.remove(*self.submobjects)
        self.orient = orient
        self.buckets, self.index, self.cells, self.tomb_cells = [], [], {}, {}
        for b in range(self.m):
            st = theme.STATES[self.bstate[b]]
            rect = RoundedRectangle(corner_radius=0.08, width=self.bucket_w, height=self.bucket_h,
                                    fill_color=st["fill"], fill_opacity=1 if self.mode == "chain" else 0.35,
                                    stroke_color=st["stroke"], stroke_width=3).move_to(self._bucket_pos(b))
            idx = Text(str(b), font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
            if orient == "column":
                idx.next_to(rect, LEFT, buff=0.15)
            else:
                idx.next_to(rect, UP, buff=0.12)
            self.buckets.append(rect)
            self.index.append(idx)
        parts = VGroup(*self.buckets, *self.index)
        # reserve the room of the longest chain in every bucket
        reserve = [Rectangle(width=self.entry_w, height=CELL_H).move_to(self._entry_pos(b, self.per_bucket - 1))
                   for b in (0, self.m - 1)]
        parts.add(*reserve)
        if self.label_text:
            self.caption = Text(str(self.label_text), font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
            self.caption.next_to(parts, DOWN, buff=0.2)
            parts.add(self.caption)
        self.frame = Rectangle(width=parts.width, height=parts.height, stroke_opacity=0, fill_opacity=0)
        self.frame.move_to(parts)
        self.ul_nat = self.frame.get_corner(UL)
        self.add(self.frame, *self.buckets, *self.index)
        if self.label_text:
            self.add(self.caption)
        for b, keys in self.chains.items():
            for j, key in enumerate(keys):
                self.cells[key] = self._entry(key, b, j)
                self.add(self.cells[key])
        for b in self.tomb:
            self.tomb_cells[b] = self._tombstone(b)
            self.add(self.tomb_cells[b])

    def _text(self, v, width, color):
        t = Text(str(v), font=theme.FONT, font_size=theme.CELL_SIZE, color=color)
        if t.width > width * 0.8:
            t.scale_to_fit_width(width * 0.8)
        if t.height > CELL_H * 0.7:
            t.scale_to_fit_height(CELL_H * 0.7)
        return t

    def _entry(self, key, b, j):
        """VGroup(cell, link arrow or None) at its place, built in natural units then mapped to now."""
        st = theme.STATES[self.estate[key]]
        c = self._entry_pos(b, j)
        rect = RoundedRectangle(corner_radius=0.08, width=self.entry_w, height=CELL_H, fill_color=st["fill"],
                                fill_opacity=1, stroke_color=st["stroke"], stroke_width=3).move_to(c)
        if self.show_values:
            half = self.entry_w / 2
            div = Line(c + UP * CELL_H / 2, c + DOWN * CELL_H / 2, stroke_color=st["stroke"], stroke_width=2)
            k = self._text(key, half, st["text"]).move_to(c + LEFT * half / 2)
            v = self._text(self.value[key], half, st["text"]).move_to(c + RIGHT * half / 2)
            cell = VGroup(rect, k, v, div)
        else:
            cell = VGroup(rect, self._text(key, self.entry_w, st["text"]).move_to(c))
        grp = VGroup(cell)
        if self.mode == "chain":
            a, z = self._link_ends(b, j)
            grp.add(Arrow(a, z, buff=0, stroke_width=2.5, color=theme.MUTED, tip_length=0.16,
                          max_tip_length_to_length_ratio=0.45))
        return self._map(grp)

    def _tombstone(self, b):
        st = theme.STATES["discarded"]
        c = self._entry_pos(b, 0)
        rect = RoundedRectangle(corner_radius=0.08, width=self.entry_w, height=CELL_H, fill_color=st["fill"],
                                fill_opacity=1, stroke_color=st["stroke"], stroke_width=3).move_to(c)
        return self._map(VGroup(rect, self._text(TOMB, self.entry_w, st["text"]).move_to(c)))

    def _map(self, mob):
        """Mobject built in natural units -> scaled and shifted like the fitted component."""
        mob.scale(self.s, about_point=ORIGIN)
        mob.shift(self.frame.get_corner(UL) - self.s * self.ul_nat)
        return mob

    def _natural_size(self, orient):
        keep = self.orient
        self._build(orient)
        size = (self.width, self.height)
        self._build(keep)
        return size

    def est_scale(self, box):
        if not hasattr(self, "_nat_sizes"):
            self._nat_sizes = [self._natural_size(o) for o in ORIENTS]
        return max(self._scale_for(w, h, box) for w, h in self._nat_sizes)

    def fit(self, box, slot="?"):
        """Pick the direction (column or row) that gives the larger scale, then the usual fit."""
        best = None
        for orient in ORIENTS:
            w, h = self._natural_size(orient)
            s = min(box.w / w, box.h / h)
            if best is None or s > best[0] + 1e-9:
                best = (s, orient)
        self._build(best[1])
        try:
            return super().fit(box, slot)
        except LayoutError as e:
            raise LayoutError(f"{e} (HashTableView tried buckets in a column and in a row; "
                              f"fewer buckets, a smaller max_chain or a wider slot helps)") from None

    # ---- helpers for ops -------------------------------------------------------
    def _check_bucket(self, b, name):
        if not 0 <= b < self.m:
            raise IndexError(f"HashTableView.{name}: bucket {b} outside 0..{self.m - 1}")

    def _check_key(self, key, name):
        if key not in self.where:
            raise KeyError(f"HashTableView.{name}: key {key} is not in the table (keys now: {list(self.where)})")

    def _add(self, key, value, b, name):
        self._check_bucket(b, name)
        if key in self.where:
            raise KeyError(f"HashTableView.{name}: key {key} is already in the table (bucket {self.where[key]})")
        if len(self.chains[b]) >= self.per_bucket:
            what = "is occupied" if self.mode == "open" else f"already holds {self.per_bucket} entries (max_chain)"
            raise LayoutError(f"HashTableView.{name}({key}): bucket {b} {what}")
        anims = []
        if b in self.tomb:
            self.tomb.discard(b)
            anims.append(FadeOut(self.tomb_cells.pop(b)))
        j = len(self.chains[b])
        self.chains[b].append(key)
        self.where[key], self.value[key], self.estate[key] = b, value, "default"
        grp = self._entry(key, b, j)
        self.cells[key] = grp
        self.add(grp)
        return anims + [FadeIn(grp)]

    def _entry_state_anims(self, key, state):
        st = theme.STATES[state]
        cell = self.cells[key][0]
        self.estate[key] = state
        anims = [cell[0].animate.set_fill(st["fill"], opacity=1).set_stroke(st["stroke"], width=3)]
        anims += [t.animate.set_color(st["text"]) for t in cell[1:3]]
        if self.show_values:
            anims.append(cell[3].animate.set_stroke(st["stroke"]))
        return anims

    # ---- ops -------------------------------------------------------------------
    @op()
    def insert(self, key, bucket: int):
        """Add a key (show_values=False). Chain: at the end of the chain; open: into the bucket."""
        if self.show_values:
            raise TypeError("HashTableView.insert: this table shows values; use put(key, value, bucket)")
        return self._add(str(key), None, bucket, "insert")

    @op()
    def put(self, key, value, bucket: int):
        """Add a key with its value (show_values=True)."""
        if not self.show_values:
            raise TypeError("HashTableView.put: this table has no values; use insert(key, bucket)")
        return self._add(str(key), value, bucket, "put")

    @op("long")
    def delete(self, key):
        key = str(key)
        self._check_key(key, "delete")
        b = self.where.pop(key)
        j = self.chains[b].index(key)
        self.chains[b].pop(j)
        self.value.pop(key)
        self.estate.pop(key)
        grp = self.cells.pop(key)
        self.remove(grp)                      # (VGroup.remove) FadeOut shows it during the animation only
        anims = [FadeOut(grp)]
        if self.mode == "open":
            self.tomb.add(b)
            self.tomb_cells[b] = self._tombstone(b)
            self.add(self.tomb_cells[b])
            anims.append(FadeIn(self.tomb_cells[b]))
        else:                                 # later entries move one place towards the bucket
            for k in self.chains[b][j:]:
                anims.append(self.cells[k].animate.shift(self._step_back()))
        return anims

    def _step_back(self):
        d = (self.entry_w + LINK) * LEFT if self.orient == "column" else (CELL_H + LINK) * UP
        return d * self.s

    @op()
    def set_bucket_state(self, bucket: int, state: str):
        self._check_bucket(bucket, "set_bucket_state")
        st = theme.STATES[state]
        self.bstate[bucket] = state
        fill_op = 1 if self.mode == "chain" else 0.35
        return [self.buckets[bucket].animate.set_fill(st["fill"], opacity=fill_op).set_stroke(st["stroke"], width=3),
                self.index[bucket].animate.set_color(theme.MUTED if state == "default" else st["stroke"])]

    @op()
    def set_entry_state(self, key, state: str):
        key = str(key)
        self._check_key(key, "set_entry_state")
        return self._entry_state_anims(key, state)

    @op()
    def set_value(self, key, value):
        key = str(key)
        self._check_key(key, "set_value")
        if not self.show_values:
            raise TypeError("HashTableView.set_value: this table has no values (show_values=False)")
        cell = self.cells[key][0]
        old = cell[2]
        new = self._text(value, self.entry_w / 2, theme.STATES[self.estate[key]]["text"])
        new.scale(self.s).move_to(old)
        self.value[key] = value
        return Transform(old, new)
