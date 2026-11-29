"""GridView: a table of cells with optional row and column headers.

Generic: dynamic-programming tables (knapsack, edit distance, LCS, coin change by item), matrices,
adjacency matrices, game boards. Cell (r, c) is row r, column c, both from 0.
"""
from manim import DOWN, LEFT, RIGHT, UP, RoundedRectangle, Text, Transform, VGroup

from cinelearn.lib import theme
from cinelearn.lib.component import Component, op

CELL_W = 0.9          # same cell size as ArrayRow
CELL_GAP = 0.08
HEAD_GAP = 0.15
ROOMY_ROWS = 5        # up to this many rows, square cells; more rows get shorter cells (see __init__)
TALL_H = 4.2          # total cell height a table of many rows may use, before fit() scales it


class GridView(Component):
    """Ops: set_value(r, c, value), set_state(r, c, state), set_row_state(r, state),
    set_col_state(c, state)."""
    min_font = theme.SMALL_SIZE

    def __init__(self, values, row_labels=None, col_labels=None, label=None):
        super().__init__()
        self.values = [list(r) for r in values]
        self.rows, self.cols = len(self.values), len(self.values[0])
        self.states = [["default"] * self.cols for _ in range(self.rows)]
        # A table of more than ROOMY_ROWS rows gets shorter cells (and values sized to them), so a table at
        # the stated limit (8 rows) fits the screen at a readable size. With full-size cells a 7 x 8 table
        # needs 5.7 units of height and the body has 4.9.
        self.ch = CELL_W if self.rows <= ROOMY_ROWS else round(TALL_H / self.rows, 3)
        st = theme.STATES["default"]
        grid = []
        for r in range(self.rows):
            row = []
            for c in range(self.cols):
                rect = RoundedRectangle(corner_radius=0.08, width=CELL_W, height=self.ch,
                                        fill_color=st["fill"], fill_opacity=1,
                                        stroke_color=st["stroke"], stroke_width=3)
                row.append(VGroup(rect, self._value_text(self.values[r][c], theme.CELL_SIZE, st["text"],
                                                         1.0).move_to(rect)))
            grid.append(VGroup(*row).arrange(RIGHT, buff=CELL_GAP))
        self.grid = VGroup(*grid).arrange(DOWN, buff=CELL_GAP)
        self.add(self.grid)
        if col_labels:
            self.col_heads = VGroup(*[
                self._head(h).next_to(self.grid[0][c], UP, buff=HEAD_GAP) for c, h in enumerate(col_labels)])
            self.add(self.col_heads)
        if row_labels:
            self.row_heads = VGroup(*[
                self._head(h).next_to(self.grid[r], LEFT, buff=HEAD_GAP) for r, h in enumerate(row_labels)])
            # right-align the row headers against the table
            right = min(h.get_left()[0] for h in self.row_heads) + max(h.width for h in self.row_heads)
            for h in self.row_heads:
                h.shift(RIGHT * (right - h.get_right()[0]))
            self.add(self.row_heads)
        if label:
            self.caption = Text(label, font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)
            self.caption.next_to(self.col_heads if col_labels else self.grid, UP, buff=HEAD_GAP)
            self.add(self.caption)

    def on_screen_values(self):
        return [str(v) for row in self.values for v in row if str(v) != ""] + self._caption_text()

    def _head(self, h):
        return Text(str(h), font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.MUTED)

    def _value_text(self, v, size, color, s):
        blank = str(v) == ""
        txt = Text("0" if blank else str(v), font=theme.FONT, font_size=size, color=color)
        max_w = CELL_W * 0.8 * s
        if txt.width > max_w:
            txt.scale_to_fit_width(max_w)
        max_h = self.ch * 0.55 * s
        if txt.height > max_h:
            txt.scale_to_fit_height(max_h)
        if blank:
            txt.set_opacity(0)
        return txt

    def _state_anims(self, cells, state):
        st = theme.STATES[state]
        anims = []
        for r, c in cells:
            rect, txt = self.grid[r][c]
            anims.append(rect.animate.set_fill(st["fill"], opacity=1).set_stroke(st["stroke"], width=3))
            anims.append(txt.animate.set_color(st["text"]))
            self.states[r][c] = state
        return anims

    @op()
    def set_value(self, r: int, c: int, value):
        """Write a value into cell (r, c)."""
        rect, txt = self.grid[r][c]
        new = self._value_text(value, self.font(theme.CELL_SIZE), theme.STATES[self.states[r][c]]["text"], self.s)
        new.move_to(rect)
        self.values[r][c] = value
        return Transform(txt, new)

    @op()
    def set_state(self, r: int, c: int, state: str):
        return self._state_anims([(r, c)], state)

    @op()
    def set_row_state(self, r: int, state: str):
        return self._state_anims([(r, c) for c in range(self.cols)], state)

    @op()
    def set_col_state(self, c: int, state: str):
        return self._state_anims([(r, c) for r in range(self.rows)], state)
