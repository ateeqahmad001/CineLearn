"""Text components: TitleText, Bullets, Formula."""

from manim import BOLD, LEFT, RIGHT, UP, DOWN, MathTex, Text, Transform, VGroup

from cinelearn.lib import theme
from cinelearn.lib.component import Component, op
from cinelearn.lib.latex import TEMPLATE

# LaTeX problems found at runtime (the validator should catch them earlier).
WARNINGS = []

# Never break a line next to these, so "low = mid + 1" stays on one line.
OPERATORS = {"+", "-", "=", "<", ">", "<=", ">=", "*", "/", "x", "×", "->", "→", "≤", "≥"}


def chunks(text):
    """Split into wrap units: an operator is glued to the words on both sides."""
    out, glue = [], False
    for tok in text.split():
        if out and (glue or tok in OPERATORS):
            out[-1] += " " + tok
        else:
            out.append(tok)
        glue = tok in OPERATORS
    return out


def wrap_chunks(text, width):
    """Greedy wrap of chunks to at most `width` characters per line (a chunk is never split)."""
    lines = []
    for c in chunks(text):
        if lines and len(lines[-1]) + 1 + len(c) <= width:
            lines[-1] += " " + c
        else:
            lines.append(c)
    return lines


class TitleText(Component):
    """Scene title in the title band. Ops: change(text)."""
    min_font = theme.TITLE_SIZE
    max_up = 1.0          # the title keeps its size

    def __init__(self, text: str):
        super().__init__()
        self.text = Text(text, font=theme.FONT, font_size=theme.TITLE_SIZE, color=theme.TEXT, weight=BOLD)
        self.add(self.text)

    @op("long")
    def change(self, text: str):
        new = Text(text, font=theme.FONT, font_size=self.font(theme.TITLE_SIZE), color=theme.TEXT, weight=BOLD)
        new.move_to(self.text)
        if new.width > self.box.w:
            new.scale_to_fit_width(self.box.w)
        return Transform(self.text, new)


class Bullets(Component):
    """Up to 5 short items, revealed one at a time.
    Ops: reveal(i), reveal_all(), set_state(i, state)."""
    min_font = theme.BODY_SIZE
    max_up = 1.2          # body text grows only a little
    ROW_GAP = 0.32

    def __init__(self, items):
        super().__init__()
        self.items = [str(x) for x in items]
        self.shown = [False] * len(self.items)
        self.wraps = [None] * len(self.items)
        self._build()

    def _row(self, item, wrap):
        text = "\n".join(wrap_chunks(item, wrap)) if wrap else item
        dot = Text("•", font=theme.FONT, font_size=theme.BODY_SIZE, color=theme.MUTED)
        body = Text(text, font=theme.FONT, font_size=theme.BODY_SIZE, color=theme.TEXT, line_spacing=0.9)
        return VGroup(dot, body).arrange(RIGHT, buff=0.22, aligned_edge=UP)

    def _build(self):
        self.remove(*self.submobjects)
        rows = [self._row(item, wrap) for item, wrap in zip(self.items, self.wraps)]
        self.rows = VGroup(*rows).arrange(DOWN, buff=self.ROW_GAP, aligned_edge=LEFT)
        self.add(self.rows)
        for row, shown in zip(self.rows, self.shown):
            if not shown:
                row.set_opacity(0)

    def _wrap_for(self, width):
        """Line length per item so each row is at most `width` wide (natural size)."""
        wraps = []
        for item in self.items:
            wrap = len(item)
            while self._row(item, wrap).width > width and wrap > 8:
                wrap -= 1
            wraps.append(wrap if wrap < len(item) else None)
        return wraps

    def est_scale(self, box):
        # text rewraps to the box: estimate from its area (the trial fit gives the exact scale)
        w, h = self.width, self.height
        if w <= 1e-6 or h <= 1e-6:
            return 0.0
        return min(self.max_up, (0.5 * box.w * box.h / (w * h)) ** 0.5)

    def fit(self, box, slot="?"):
        # A short wide slot needs smaller text with longer lines, not narrow wrapping at full size:
        # try scales from 1 down to the readable floor and keep the largest one whose rows fit.
        floor = theme.MIN_FONT / self.min_font
        best = None
        for k in range(11):
            s = 1 - (1 - floor) * k / 10
            self.wraps = self._wrap_for(box.w / s)
            self._build()
            if self.width * s <= box.w + 1e-6 and self.height * s <= box.h + 1e-6:
                best = self.wraps
                break
        if best is None:                  # nothing fits: wrap at the floor so the error shows the real need
            self.wraps = self._wrap_for(box.w / floor)
            self._build()
        return super().fit(box, slot)

    def _reveal_anim(self, i):
        row = self.rows[i]
        self.shown[i] = True
        row.shift(LEFT * 0.2)
        return row.animate.set_opacity(1).shift(RIGHT * 0.2)

    @op()
    def reveal(self, i: int):
        if self.shown[i]:
            return None
        return self._reveal_anim(i)

    @op("long")
    def reveal_all(self):
        return [self._reveal_anim(i) for i, shown in enumerate(self.shown) if not shown]

    @op()
    def set_state(self, i: int, state: str):
        dot, body = self.rows[i]
        if not self.shown[i]:
            # Hidden item: change the colour without animating (an animation would
            # fight with a reveal in the same beat and leave the item invisible).
            body.set_color(theme.text_color(state))
            body.set_opacity(0)
            return None
        return body.animate.set_color(theme.text_color(state))


class Formula(Component):
    """One MathTex formula. Ops: transform_to(latex), set_state(state)."""
    min_font = theme.FORMULA_SIZE

    def __init__(self, latex: str):
        super().__init__()
        self.tex = self._make(latex, theme.FORMULA_SIZE)
        self.add(self.tex)

    @staticmethod
    def _make(latex, size):
        if not str(latex).strip():
            raise ValueError(r'Formula: latex is empty; give a formula, e.g. Formula(latex=r"\text{steps} = n - 1")')
        try:
            return MathTex(latex, font_size=size, color=theme.TEXT, tex_template=TEMPLATE)
        except Exception as e:  # LaTeX failed: show the source as text instead of crashing
            WARNINGS.append(f"LaTeX failed for {latex!r}: {str(e).splitlines()[-1] if str(e) else e}")
            return Text(latex, font=theme.MONO, font_size=size * 0.6, color=theme.TEXT)

    @op("long")
    def transform_to(self, latex: str):
        new = self._make(latex, self.font(theme.FORMULA_SIZE))
        new.set_color(self.tex.get_color())
        new.move_to([self.box.cx, self.box.cy, 0])
        if new.width > self.box.w:
            new.scale_to_fit_width(self.box.w)
        return Transform(self.tex, new)

    @op()
    def set_state(self, state: str):
        return self.tex.animate.set_color(theme.text_color(state))
