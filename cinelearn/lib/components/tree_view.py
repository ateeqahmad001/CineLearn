"""TreeView: a rooted tree whose nodes are either short labels (drawn as circles) or
lists of values (drawn as a mini row of cells).

Generic: recursion trees (split arrays), binary search trees, heaps, call trees.
Positions are computed here (tidy layout: a parent is centred over its children,
each level at a fixed height); the planner only gives nodes and parents, and for
binary trees optionally which side ("left"/"right") a child is on.
"""
import numpy as np
from manim import Circle, Line, Rectangle, RIGHT, RoundedRectangle, Text, Transform, VGroup

from cinelearn import registry
from cinelearn.lib import theme
from cinelearn.lib.component import FILL, Component, op

CELL_W = 0.9          # same cell size as ArrayRow
CELL_GAP = 0.12
NODE_D = 0.9          # circle diameter for label nodes
SIB_GAP = 0.45        # horizontal gap between neighbouring subtrees
LEVEL_GAP = 0.7       # vertical gap between levels


def tree_shape(nodes, parent, side=None):
    """(roots, children, depth). Several roots make a forest, drawn side by side in the order of
    `nodes`. Children keep the order of `nodes`, except that a "left" child comes before a "right"
    one. ValueError on a bad tree."""
    depth, err = registry.tree_depths(nodes, parent)
    if err:
        raise ValueError(err)
    par = {str(k): (None if p is None else str(p)) for k, p in parent.items()}
    ids = [str(k) for k in nodes]
    side = {str(k): v for k, v in (side or {}).items()}
    rank = {"left": 0, "right": 1}
    children = {k: sorted([c for c in ids if par.get(c) == k], key=lambda c: rank.get(side.get(c), 0))
                for k in ids}
    roots = [k for k in ids if depth[k] == 0]
    return roots, children, depth


class TreeView(Component):
    """A tree, or a forest when several nodes have parent None. Ops: reveal(node), reveal_level(depth), set_state(node, state), set_parent(node, parent),
    set_cell_state(node, i, state), set_value(node, value)."""
    min_font = theme.CELL_SIZE

    def on_screen_values(self):
        out = []
        for k, v in self.values.items():
            if self.shown.get(k):
                out += [str(x) for x in v] if isinstance(v, list) else [str(v)]
        return out

    def __init__(self, nodes, parent, hidden=False, side=None, levels=None):
        super().__init__()
        self.roots, self.children, self.level = tree_shape(nodes, parent, side)
        self.ids = [str(k) for k in nodes]
        self.par = {k: None for k in self.ids}
        self.par.update({str(k): (None if p is None else str(p)) for k, p in parent.items()})
        self.side = {str(k): v for k, v in (side or {}).items()}
        self.values = {str(k): (list(v) if isinstance(v, (list, tuple)) else v) for k, v in nodes.items()}
        self.shown = {k: (not hidden or k in self.roots) for k in self.values}
        self.node_state = {k: "default" for k in self.values}
        self.cell_states = {k: ["default"] * len(v) for k, v in self.values.items() if isinstance(v, list)}

        self.nodes = {k: self._make_node(v) for k, v in self.values.items()}
        self.unit_w = {k: n.width for k, n in self.nodes.items()}      # sizes before fit() scales
        self.unit_h = {k: n.height for k, n in self.nodes.items()}
        for k, (x, y) in self._positions().items():
            self.nodes[k].move_to([x, y, 0])
        # one edge per node, child to parent; a root's edge is an invisible stub, so set_parent can
        # turn it into a real edge later (and a node that becomes a root hides its edge)
        self.edges = {k: self._edge_line(k, {c: n.get_center() for c, n in self.nodes.items()}, 1.0)
                      for k in self.ids}
        # edges first so they are drawn under the nodes
        self.add(*self.edges.values(), *self.nodes.values())
        for k, ok in self.shown.items():
            if not ok:
                self.nodes[k].set_opacity(0)
                self.edges[k].set_opacity(0)
        # levels: room for a tree that set_parent will make deeper (an invisible strut, so the scene
        # layout gives the tree that height from the start)
        have = max(self.level.values()) + 1
        if levels and levels > have:
            top = max(n.get_top()[1] for n in self.nodes.values())
            h = levels * CELL_W + (levels - 1) * LEVEL_GAP
            self.add(Rectangle(width=0.01, height=h, stroke_width=0, fill_opacity=0)
                     .move_to([self.nodes[self.ids[0]].get_x(), top - h / 2, 0]))

    def fit(self, box, slot="?"):
        out = super().fit(box, slot)
        self.top_y = max(n.get_top()[1] for n in self.nodes.values())   # set_parent keeps the roots here
        return out

    def _edge_line(self, k, centers, s):
        """The edge from k's parent down to k, for node centers `centers` at scale s (an invisible stub
        for a root or a node whose parent or itself is hidden)."""
        c = centers[k]
        q = self.par[k]
        if q is None:
            return Line(c, c + [0, 0.01, 0], stroke_width=0, stroke_opacity=0)
        a = centers[q] + [0, -self.unit_h[q] * s / 2, 0]
        b = c + [0, self.unit_h[k] * s / 2, 0]
        line = Line(a, b, stroke_color=theme.MUTED, stroke_width=2.5, buff=0.06 * s)
        if not (self.shown.get(k) and self.shown.get(q)):
            line.set_stroke(opacity=0)
        return line

    # ---- drawing -----------------------------------------------------------
    def _text(self, v, size, color, max_w):
        txt = Text(str(v), font=theme.FONT, font_size=size, color=color)
        if txt.width > max_w:
            txt.scale_to_fit_width(max_w)
        return txt

    def _make_node(self, v):
        st = theme.STATES["default"]
        if isinstance(v, list):
            cells = []
            for x in v:
                rect = RoundedRectangle(corner_radius=0.08, width=CELL_W, height=CELL_W,
                                        fill_color=st["fill"], fill_opacity=1,
                                        stroke_color=st["stroke"], stroke_width=3)
                cells.append(VGroup(rect, self._text(x, theme.CELL_SIZE, st["text"], CELL_W * 0.8).move_to(rect)))
            return VGroup(*cells).arrange(RIGHT, buff=CELL_GAP)
        circ = Circle(radius=NODE_D / 2, fill_color=st["fill"], fill_opacity=1,
                      stroke_color=st["stroke"], stroke_width=3)
        return VGroup(VGroup(circ, self._text(v, theme.CELL_SIZE, st["text"], NODE_D * 0.75).move_to(circ)))

    def _positions(self):
        """{node: (x, y)} in unit size (before fit() scales). Bottom-up: neighbouring child subtrees
        are packed SIB_GAP apart, level by level (contours), and the parent sits over the midpoint of
        its first and last child. The trees of a forest are packed the same way, 2 * SIB_GAP apart."""

        def build(k):
            # returns ({node: x relative to k}, {level below k: (left, right)} relative to k)
            own = self.unit_w[k] / 2
            kids = self.children[k]
            if not kids:
                return {k: 0.0}, {0: (-own, own)}
            pos, contour, x = {}, {}, 0.0
            for i, c in enumerate(kids):
                cpos, ccont = build(c)
                if i:
                    # shift this child right until every shared level is SIB_GAP clear
                    need = max(contour[d + 1][1] - ccont[d][0] + SIB_GAP for d in ccont if d + 1 in contour)
                    x = need
                for n, px in cpos.items():
                    pos[n] = px + x
                for d, (l, r) in ccont.items():
                    l, r = l + x, r + x
                    contour[d + 1] = (min(contour[d + 1][0], l), max(contour[d + 1][1], r)) if d + 1 in contour else (l, r)
            mid = (pos[kids[0]] + pos[kids[-1]]) / 2
            if len(kids) == 1 and self.side.get(kids[0]) in ("left", "right"):
                # an only child keeps its side: it sits where it would next to a sibling of its size
                d = (self.unit_w[kids[0]] + SIB_GAP) / 2
                mid += d if self.side[kids[0]] == "left" else -d
            pos = {n: px - mid for n, px in pos.items()}
            contour = {d: (l - mid, r - mid) for d, (l, r) in contour.items()}
            pos[k], contour[0] = 0.0, (-own, own)
            return pos, contour

        pos, contour = {}, {}
        for i, r in enumerate(self.roots):
            rpos, rcont = build(r)
            x = 0.0
            if i:
                x = max(contour[d][1] - rcont[d][0] + 2 * SIB_GAP for d in rcont if d in contour)
            for n, px in rpos.items():
                pos[n] = px + x
            for d, (l, r_) in rcont.items():
                l, r_ = l + x, r_ + x
                contour[d] = (min(contour[d][0], l), max(contour[d][1], r_)) if d in contour else (l, r_)
        return {k: (x, -self.level[k] * (CELL_W + LEVEL_GAP)) for k, x in pos.items()}

    # ---- ops ---------------------------------------------------------------
    def _parts(self, k):
        """(shape, text) for every cell of node k (one pair for a label node)."""
        return [(g[0], g[1]) for g in self.nodes[k]]

    def _paint(self, pairs, state):
        st = theme.STATES[state]
        anims = []
        for shape, txt in pairs:
            # no opacity given, so a hidden node keeps opacity 0 and shows the colour when revealed
            anims.append(shape.animate.set_fill(st["fill"]).set_stroke(st["stroke"]))
            anims.append(txt.animate.set_color(st["text"]))
        return anims

    def _reveal(self, ids):
        anims = []
        for k in ids:
            if self.shown[k]:
                continue
            self.shown[k] = True
            anims.append(self.nodes[k].animate.set_opacity(1))
            if k in self.edges:
                anims.append(self.edges[k].animate.set_opacity(1))
        return anims

    @op()
    def reveal(self, node):
        """Show node `node` and the line to its parent (nodes start hidden when hidden=True)."""
        return self._reveal([str(node)])

    @op()
    def reveal_level(self, depth: int):
        """Show every node at this depth (root = depth 0)."""
        return self._reveal([k for k, d in self.level.items() if d == depth])

    @op()
    def set_state(self, node, state: str):
        """Colour the whole node (every cell of a list node)."""
        k = str(node)
        self.node_state[k] = state
        if k in self.cell_states:
            self.cell_states[k] = [state] * len(self.cell_states[k])
        return self._paint(self._parts(k), state)

    @op()
    def set_cell_state(self, node, i: int, state: str):
        """Colour cell i of a list node."""
        k = str(node)
        self.cell_states[k][i] = state
        return self._paint([self._parts(k)[i]], state)

    @op()
    def set_value(self, node, value):
        """Replace a node's content: a list of the same length for a list node, a label otherwise."""
        k = str(node)
        new_vals = list(value) if isinstance(value, (list, tuple)) else [value]
        old = self.values[k]
        self.values[k] = list(value) if isinstance(old, list) else value
        states = self.cell_states.get(k, [self.node_state[k]])
        max_w = (CELL_W * 0.8 if isinstance(old, list) else NODE_D * 0.75) * self.s
        anims = []
        for (shape, txt), v, s in zip(self._parts(k), new_vals, states):
            new = self._text(v, self.font(theme.CELL_SIZE), theme.STATES[s]["text"], max_w)
            new.move_to(shape).set_opacity(1 if self.shown[k] else 0)
            anims.append(Transform(txt, new))
        return anims

    @op("long")
    def set_parent(self, node, parent):
        """Hang `node` (with its subtree) under `parent`, or make it a root with parent None (a union,
        a rotation, path compression). The whole forest is laid out again and every node moves to its
        new place; the tree shrinks if the new shape needs more room than its slot."""
        k = str(node)
        q = None if parent is None else str(parent)
        down, todo = set(), [k]
        while todo:
            n = todo.pop()
            down.add(n)
            todo += self.children[n]
        if q is not None and q in down:
            raise ValueError(f"TreeView.set_parent(node, parent): '{q}' is in the subtree of '{k}', so "
                             f"hanging '{k}' under it would make a cycle")
        old = self.par[k]
        if old == q:
            return None
        self.par[k] = q
        rank = {"left": 0, "right": 1}
        self.side.pop(k, None)                       # a moved node keeps no left/right side
        self.children = {n: sorted([c for c in self.ids if self.par[c] == n],
                                   key=lambda c: rank.get(self.side.get(c), 0)) for n in self.ids}
        self.roots = [n for n in self.ids if self.par[n] is None]
        level, todo = {r: 0 for r in self.roots}, list(self.roots)
        while todo:
            n = todo.pop()
            for c in self.children[n]:
                level[c] = level[n] + 1
                todo.append(c)
        if max(level.values()) + 1 > registry.LIMITS["tree_levels"]:
            raise ValueError(f"TreeView.set_parent: the tree would have {max(level.values()) + 1} levels; "
                             f"at most {registry.LIMITS['tree_levels']}")
        self.level = level
        pos = self._positions()
        x0 = min(x - self.unit_w[n] / 2 for n, (x, y) in pos.items())
        x1 = max(x + self.unit_w[n] / 2 for n, (x, y) in pos.items())
        y0 = min(y - self.unit_h[n] / 2 for n, (x, y) in pos.items())
        y1 = max(y + self.unit_h[n] / 2 for n, (x, y) in pos.items())
        s = min(self.s, self.box.w * FILL / (x1 - x0), self.box.h * FILL / (y1 - y0))
        # centred across, the roots as high as at the start (the tree grows downwards, as it is read)
        cx = (x0 + x1) / 2
        top = min(self.top_y, self.box.cy + self.box.h * FILL / 2)
        if top - s * (y1 - y0) < self.box.cy - self.box.h / 2:
            top = self.box.cy - self.box.h / 2 + s * (y1 - y0)
        centers = {n: np.array([self.box.cx + s * (x - cx), top - s * (y1 - y), 0.0])
                   for n, (x, y) in pos.items()}
        anims = [self.nodes[n].animate.scale(s / self.s).move_to(centers[n]) for n in self.ids]
        for n in self.ids:
            anims.append(Transform(self.edges[n], self._edge_line(n, centers, s)))
        self.s = s
        return anims
