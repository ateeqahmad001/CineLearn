"""Frame geometry and layout presets (pure Python, no manim).

Frame 14.22 x 8 units, safe margin 0.5. A title band on top and a caption band at the
bottom are always reserved; the body between them is split by a named preset.
"""
from dataclasses import dataclass

FRAME_W = 14.222222222222221
FRAME_H = 8.0
MARGIN = 0.5
SAFE_L, SAFE_R = -FRAME_W / 2 + MARGIN, FRAME_W / 2 - MARGIN
SAFE_B, SAFE_T = -FRAME_H / 2 + MARGIN, FRAME_H / 2 - MARGIN

TITLE_H = 0.9
CAPTION_H = 0.8
BAND_GAP = 0.2
SLOT_GAP = 0.4


@dataclass(frozen=True)
class Box:
    cx: float
    cy: float
    w: float
    h: float

    @property
    def left(self):
        return self.cx - self.w / 2

    @property
    def right(self):
        return self.cx + self.w / 2

    @property
    def top(self):
        return self.cy + self.h / 2

    @property
    def bottom(self):
        return self.cy - self.h / 2


def box_from_edges(left, right, bottom, top) -> Box:
    return Box((left + right) / 2, (bottom + top) / 2, right - left, top - bottom)


TITLE_BOX = box_from_edges(SAFE_L, SAFE_R, SAFE_T - TITLE_H, SAFE_T)
CAPTION_BOX = box_from_edges(SAFE_L, SAFE_R, SAFE_B, SAFE_B + CAPTION_H)
BODY_BOX = box_from_edges(SAFE_L, SAFE_R, CAPTION_BOX.top + BAND_GAP, TITLE_BOX.bottom - BAND_GAP)
SAFE_BOX = box_from_edges(SAFE_L, SAFE_R, SAFE_B, SAFE_T)


def _split_h(box: Box, frac: float):
    """Split a box left/right; frac = share of the left part (gap excluded)."""
    usable = box.w - SLOT_GAP
    lw = usable * frac
    left = box_from_edges(box.left, box.left + lw, box.bottom, box.top)
    right = box_from_edges(left.right + SLOT_GAP, box.right, box.bottom, box.top)
    return left, right


def _split_v(box: Box, frac: float):
    """Split a box top/bottom; frac = share of the top part (gap excluded)."""
    usable = box.h - SLOT_GAP
    th = usable * frac
    top = box_from_edges(box.left, box.right, box.top - th, box.top)
    bottom = box_from_edges(box.left, box.right, box.bottom, top.bottom - SLOT_GAP)
    return top, bottom


def _presets():
    b = BODY_BOX
    left, right = _split_h(b, 0.5)
    main, side = _split_h(b, 0.64)
    side_top, side_bottom = _split_v(side, 0.5)
    main_top, main_bottom = _split_v(main, 0.5)
    top, bottom = _split_v(b, 0.5)
    return {
        "single": {"main": b},
        "split": {"left": left, "right": right},
        "main_side": {"main": main, "side": side},
        "main_side2": {"main": main, "side_top": side_top, "side_bottom": side_bottom},
        "main2_side": {"main_top": main_top, "main_bottom": main_bottom, "side": side},
        "stack": {"top": top, "bottom": bottom},
    }


PRESETS = _presets()


def slots(preset: str) -> dict:
    if preset not in PRESETS:
        raise KeyError(f"unknown layout '{preset}'; use one of {sorted(PRESETS)}")
    return PRESETS[preset]
# ---- automatic layout ------------------------------------------------------------------------
# The scene code does not choose a layout: the library tries every way to put its components in
# one or two columns / rows of the body and keeps the one where the text is largest (scene_base).

AUTO_FRACS = (0.36, 0.5, 0.64)      # share of the first column (or row) when there are two
AUTO_MAX_SUBSETS = 6                # above this many components only order-keeping splits are tried


def _line(box: Box, weights, vertical: bool):
    """Split a box into len(weights) boxes along one direction, sizes proportional to weights."""
    n, total = len(weights), float(sum(weights))
    usable = (box.h if vertical else box.w) - SLOT_GAP * (n - 1)
    out, edge = [], box.top if vertical else box.left
    for wt in weights:
        d = usable * wt / total
        if vertical:
            out.append(box_from_edges(box.left, box.right, edge - d, edge))
            edge -= d + SLOT_GAP
        else:
            out.append(box_from_edges(edge, edge + d, box.bottom, box.top))
            edge += d + SLOT_GAP
    return out


def _weights(sizes, idx, vertical):
    """Share of a line for each component: its natural height (in a column) or width (in a row),
    at least a quarter of the largest, so a small panel still gets a usable box."""
    raw = [sizes[i][1] if vertical else sizes[i][0] for i in idx]
    top = max(raw)
    return [max(r, top / 4) for r in raw]


def _groupings(n):
    """Ways to put components 0..n-1 into a first and a second group (component 0 always first)."""
    if n <= AUTO_MAX_SUBSETS:
        for mask in range(1, 2 ** (n - 1)):
            second = [i for i in range(1, n) if mask >> (i - 1) & 1]
            yield [i for i in range(n) if i not in second], second
    else:
        for k in range(1, n):
            yield list(range(k)), list(range(k, n))


def arrangements(sizes, body: Box = None):
    """Candidate arrangements for components with natural sizes [(w, h), ...] in placement order.

    Yields (description, [Box for each component]): all in one column, all in one row, and for every
    split into two groups: two columns side by side (each a column of components) or two rows one
    above the other (each a row of components), with the first group taking 36, 50 or 64 percent,
    or a share proportional to its natural size."""
    body = body or BODY_BOX
    n = len(sizes)
    if n == 0:
        return
    for vertical, name in ((True, "one column"), (False, "one row")):
        if n > 1 or vertical:
            yield name, _line(body, _weights(sizes, range(n), vertical), vertical)
    for g1, g2 in _groupings(n):
        for two_cols in (True, False):
            # inside a column components stack vertically; inside a row they sit side by side
            inner_vertical = two_cols
            if two_cols:
                nat1, nat2 = max(sizes[i][0] for i in g1), max(sizes[i][0] for i in g2)
            else:
                nat1, nat2 = max(sizes[i][1] for i in g1), max(sizes[i][1] for i in g2)
            prop = min(max(nat1 / (nat1 + nat2), 0.25), 0.75)
            for frac in sorted(set(AUTO_FRACS + (round(prop, 2),))):
                a, b = _split_h(body, frac) if two_cols else _split_v(body, frac)
                boxes = [None] * n
                for grp, box in ((g1, a), (g2, b)):
                    for i, bx in zip(grp, _line(box, _weights(sizes, grp, inner_vertical), inner_vertical)):
                        boxes[i] = bx
                kind = "two columns" if two_cols else "two rows"
                yield f"{kind} {[i + 1 for i in g1]} | {[i + 1 for i in g2]} ({frac:.2f})", boxes
