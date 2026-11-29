"""GraphView: nodes (circles with their id) and edges (lines or arrows, optional weights).

Generic: any small graph. Positions come from cinelearn/graph_layout.py (one layout per
connected component, components side by side); the planner gives only nodes, edges and
a layout name. A small tag next to each node shows per-node values (distance, group,
order); it sits on the side of the node that is farthest from the node's edges.

Sizing: when the slot has room, fit() spreads the node positions out (up to SPREAD_MAX
times) while circles and text keep their size; only when space is short is the whole
graph scaled down, as for every other component.
"""
import math

from manim import Arrow, BackgroundRectangle, Circle, Line, Text, Transform, VGroup
import numpy as np

from cinelearn import graph_layout, registry
from cinelearn.lib import theme
from cinelearn.lib.component import Component, op
from cinelearn.lib.components.text import WARNINGS

NODE_R = 0.4
TAG_GAP = 0.1
EDGE_W = 2.5
EDGE_W_MARKED = 5.0
SPREAD_MAX = 1.8          # at most this much wider spacing than the layout's own
TAG_SPACE = 0.45          # room a tag may need next to a node, kept free at the slot edge
PAIR_OFF = 0.13           # a directed edge whose reverse edge also exists is drawn this far to its side
# tag directions in order of preference (the first wins ties): below, above, right, left, diagonals
TAG_DIRS = [(0, -1), (0, 1), (1, 0), (-1, 0), (1, -1), (-1, -1), (1, 1), (-1, 1)]

edge_key = registry.graph_edge_key   # one definition for validator and component


class GraphView(Component):
    """Ops: set_node_state(node, state), set_edge_state(u, v, state), node_label(node, text),
    reveal_node(node), reveal_edge(u, v), reveal_all()."""
    min_font = theme.SMALL_SIZE

    def __init__(self, nodes, edges, directed=False, layout="auto", root=None, hidden=False):
        super().__init__()
        self.directed = directed
        self.hidden = hidden
        self.layout_kind = layout
        self.ids = [str(n) for n in nodes]
        self.edge_list = [[str(e[0]), str(e[1])] + list(e[2:]) for e in edges]
        self.pos = graph_layout.layout(self.ids, self.edge_list, layout, None if root is None else str(root))
        for u, v, n in graph_layout.edge_node_conflicts(self.pos, self.edge_list, NODE_R + 0.1):
            WARNINGS.append(f"GraphView: edge {u}-{v} passes through node {n}; try another layout")
        self._build(self.pos)

    # ---- drawing -----------------------------------------------------------
    def _build(self, pos):
        self.remove(*self.submobjects)
        st = theme.STATES["default"]
        self.nodes, self.tags, self.edges, self.weights, self.tag_dir = {}, {}, {}, {}, {}
        self.tag_value = {}
        for n in self.ids:
            c = Circle(radius=NODE_R, fill_color=st["fill"], fill_opacity=1, stroke_color=st["stroke"], stroke_width=3)
            c.move_to([pos[n][0], pos[n][1], 0])
            label = Text(n, font=theme.FONT, font_size=theme.BODY_SIZE, color=st["text"])
            if label.width > NODE_R * 1.5:
                label.scale_to_fit_width(NODE_R * 1.5)
            self.nodes[n] = VGroup(c, label.move_to(c))
            self.tag_dir[n] = self._free_direction(n, pos)
            self.tags[n] = self._tag_text(n, "", theme.SMALL_SIZE)
        pairs = {(e[0], e[1]) for e in self.edge_list}
        for e in self.edge_list:
            u, v = e[0], e[1]
            a, b = np.array([*pos[u], 0.0]), np.array([*pos[v], 0.0])
            d = (b - a) / (np.linalg.norm(b - a) or 1)
            side = np.array([-d[1], d[0], 0.0])
            # u->v and v->u both exist: draw them side by side, each with its own weight on its own side.
            # On one shared line, B->C (2) and C->B (-1) would cover each other and only one weight is readable.
            paired = self.directed and u != v and (v, u) in pairs
            if paired:
                a, b = a + side * PAIR_OFF, b + side * PAIR_OFF
            if self.directed:
                line = Arrow(a, b, buff=NODE_R, stroke_width=EDGE_W, color=theme.MUTED,
                             tip_length=0.22, max_tip_length_to_length_ratio=0.3)
            else:
                line = Line(a, b, buff=NODE_R, stroke_width=EDGE_W, color=theme.MUTED)
            key = edge_key(u, v, self.directed)
            self.edges[key] = line
            if len(e) > 2:
                w = Text(str(e[2]), font=theme.FONT, font_size=theme.SMALL_SIZE, color=theme.TEXT)
                normal = side.copy()
                if not paired and (normal[1] < 0 or (abs(normal[1]) < 1e-9 and normal[0] < 0)):
                    normal = -normal          # weights sit above / left of their edge (a pair: on its own side)
                w.move_to((a + b) / 2 + normal * (0.1 + max(w.width, w.height) / 2))
                self.weights[key] = VGroup(BackgroundRectangle(w, color=theme.BG, fill_opacity=1, buff=0.04), w)
        # edges under nodes; weights and tags on top
        self.add(*self.edges.values(), *self.nodes.values(), *self.weights.values(), *self.tags.values())
        self.shown_nodes = {n: not self.hidden for n in self.ids}
        self.shown_edges = {k: not self.hidden for k in self.edges}
        if self.hidden:
            for m in [*self.nodes.values(), *self.edges.values(), *self.weights.values()]:
                m.set_opacity(0)

    def _free_direction(self, n, pos):
        """The tag direction with the largest angle to every edge at node n."""
        angles = []
        for e in self.edge_list:
            if n in (e[0], e[1]):
                m = e[1] if e[0] == n else e[0]
                angles.append(math.atan2(pos[m][1] - pos[n][1], pos[m][0] - pos[n][0]))
        if not angles:
            return TAG_DIRS[0]

        def clearance(d):
            a = math.atan2(d[1], d[0])
            return min(abs((a - b + math.pi) % (2 * math.pi) - math.pi) for b in angles)
        best = max(clearance(d) for d in TAG_DIRS)
        return next(d for d in TAG_DIRS if clearance(d) > best - 0.05)   # near-ties: earlier wins

    def _tag_text(self, n, text, size):
        # an empty tag is an invisible "Hg", so the tag's full height is reserved from the start
        # and fit() leaves room for any later tag
        t = Text(text if text else "Hg", font=theme.FONT, font_size=size, color=theme.MUTED)
        if not text:
            t.set_opacity(0)
        dx, dy = self.tag_dir[n]
        circle = self.nodes[n][0]
        r = circle.width / 2
        # put the tag's nearest corner/edge just outside the circle in direction (dx, dy)
        norm = math.hypot(dx, dy)
        ux, uy = dx / norm, dy / norm
        off = r + TAG_GAP * self.s
        cx = circle.get_x() + ux * off + dx * t.width / 2
        cy = circle.get_y() + uy * off + dy * t.height / 2
        t.move_to([cx, cy, 0])
        return t

    def fit(self, box, slot="?"):
        """Spread positions to use the slot (nodes keep their size), then the usual fit."""
        xs = [p[0] for p in self.pos.values()]
        ys = [p[1] for p in self.pos.values()]
        span_w, span_h = max(xs) - min(xs), max(ys) - min(ys)
        room_w = box.w - 2 * (NODE_R + TAG_SPACE)
        room_h = box.h - 2 * (NODE_R + TAG_SPACE)
        kx = min(SPREAD_MAX, room_w / span_w) if span_w > 1e-9 else 1.0
        ky = min(SPREAD_MAX, room_h / span_h) if span_h > 1e-9 else 1.0
        if self.layout_kind == "layered":
            # levels are rows: spacing inside a row and between rows may differ
            kx, ky = max(kx, 1.0), max(ky, 1.0)
        else:
            # keep the shape of auto / circle / grid layouts
            kx = ky = max(min(kx, ky), 1.0)
        if kx > 1.0 or ky > 1.0:
            self._build({n: (x * kx, y * ky) for n, (x, y) in self.pos.items()})
        return super().fit(box, slot)

    def _key(self, u, v):
        return edge_key(u, v, self.directed)

    # ---- ops ---------------------------------------------------------------
    @op()
    def set_node_state(self, node, state: str):
        st = theme.STATES[state]
        c, label = self.nodes[str(node)]
        # no opacity given: a hidden node keeps opacity 0 and shows the colour when revealed
        return [c.animate.set_fill(st["fill"]).set_stroke(st["stroke"]), label.animate.set_color(st["text"])]

    @op()
    def set_edge_state(self, u, v, state: str):
        line = self.edges[self._key(u, v)]
        color = theme.MUTED if state == "default" else theme.STATES[state]["stroke"]
        width = EDGE_W if state in ("default", "discarded") else EDGE_W_MARKED
        return line.animate.set_color(color).set_stroke(width=width)   # stroke width does not scale with fit

    @op()
    def node_label(self, node, text: str):
        """Small tag next to the node; "" clears it."""
        n = str(node)
        text, old = str(text), self.tag_value.get(n, "")
        self.tag_value[n] = text
        tag = self.tags[n]
        if not text:                          # clear: fade out, keep the shape
            return tag.animate.set_opacity(0) if old else None
        new = self._tag_text(n, text, self.font(theme.SMALL_SIZE))
        if not old:                           # empty -> text: no morph from the invisible placeholder
            tag.become(new.copy().set_opacity(0))
            return tag.animate.set_opacity(1)
        return Transform(tag, new)

    def _reveal(self, nodes, keys):
        anims = []
        for n in nodes:
            if not self.shown_nodes[n]:
                self.shown_nodes[n] = True
                anims.append(self.nodes[n].animate.set_opacity(1))
        for k in keys:
            if not self.shown_edges[k]:
                self.shown_edges[k] = True
                anims.append(self.edges[k].animate.set_opacity(1))
                if k in self.weights:
                    anims.append(self.weights[k].animate.set_opacity(1))
        return anims

    @op()
    def reveal_node(self, node):
        return self._reveal([str(node)], [])

    @op()
    def reveal_edge(self, u, v):
        """Show a hidden edge (and its two end nodes if they are still hidden)."""
        return self._reveal([str(u), str(v)], [self._key(u, v)])

    @op()
    def reveal_all(self):
        return self._reveal(self.ids, list(self.edges))
