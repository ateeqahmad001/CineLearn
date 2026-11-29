"""Node positions for GraphView (pure Python + networkx, no manim).

Each connected component is laid out on its own, then the components are placed side by
side in the order of their first node. Positions are in "node units": the closest two
nodes of a component are SPACING apart. Deterministic: the same graph always gives the
same picture (Kamada-Kawai starts from a circular layout, no random seed involved).
"""
import math
from collections import deque

import networkx as nx

from cinelearn.registry import GRAPH_LAYOUTS as LAYOUTS

SPACING = 1.4        # distance between the two closest nodes of a component
LEVEL_STEP = 1.15    # layered only: distance between levels (tighter, so deep graphs stay readable)
COMP_GAP = 1.2       # gap between the bounding boxes of neighbouring components


def components(nodes, edges):
    """Connected components (ignoring direction), each a list in `nodes` order;
    components ordered by their first node."""
    g = nx.Graph()
    g.add_nodes_from(nodes)
    g.add_edges_from((e[0], e[1]) for e in edges)
    order = {n: i for i, n in enumerate(nodes)}
    comps = [sorted(c, key=order.get) for c in nx.connected_components(g)]
    return sorted(comps, key=lambda c: order[c[0]])


def _bfs_levels(comp, adj, root):
    level, q = {root: 0}, deque([root])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in level:
                level[v] = level[u] + 1
                q.append(v)
    return level


def _layered(comp, adj, root):
    level = _bfs_levels(comp, adj, root)
    rows = {}
    for n in comp:                       # list order inside a level, then barycentre sort
        rows.setdefault(level[n], []).append(n)
    pos = {}
    for d in sorted(rows):
        row = rows[d]
        if d:
            def bary(n):
                xs = [pos[m][0] for m in adj[n] if m in pos and level[m] == d - 1]
                return sum(xs) / len(xs) if xs else 0.0
            row = sorted(row, key=bary)  # stable: ties keep list order
        for i, n in enumerate(row):
            pos[n] = (i - (len(row) - 1) / 2, -d)
    return pos


def _circle(comp):
    k = len(comp)
    if k == 1:
        return {comp[0]: (0.0, 0.0)}
    r = 0.5 / math.sin(math.pi / k) if k > 2 else 0.5
    # first node on top, then clockwise
    return {n: (r * math.sin(2 * math.pi * i / k), r * math.cos(2 * math.pi * i / k)) for i, n in enumerate(comp)}


def _grid(comp):
    cols = math.ceil(math.sqrt(len(comp)))
    return {n: (i % cols, -(i // cols)) for i, n in enumerate(comp)}


def crossings(pos, edges):
    """Number of edge pairs that cross (edges sharing an end node never count)."""
    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-9 else (1 if v > 0 else -1)
    segs = [(e[0], e[1]) for e in edges if e[0] in pos and e[1] in pos]
    n = 0
    for i, (a, b) in enumerate(segs):
        for c, d in segs[i + 1:]:
            if {a, b} & {c, d}:
                continue
            p1, p2, p3, p4 = pos[a], pos[b], pos[c], pos[d]
            if orient(p1, p2, p3) * orient(p1, p2, p4) < 0 and orient(p3, p4, p1) * orient(p3, p4, p2) < 0:
                n += 1
    return n


def _auto(comp, edges):
    """Kamada-Kawai from a few fixed starting layouts; the result with the fewest edge
    crossings (then fewest edges through nodes, then most even spacing) wins.
    All starts are fixed (no randomness), so the choice is the same on every run."""
    if len(comp) <= 2:
        return {n: (float(i), 0.0) for i, n in enumerate(comp)}
    g = nx.Graph()
    g.add_nodes_from(comp)
    sub = [e for e in edges if e[0] in g and e[1] in g]
    g.add_edges_from((e[0], e[1]) for e in sub)
    starts = [None]                                   # networkx default: circular start
    if nx.check_planarity(g)[0]:
        starts.append(nx.planar_layout(g))
    starts += [nx.spring_layout(g, seed=s) for s in range(4)]
    best, best_score = None, None
    for start in starts:
        p = nx.kamada_kawai_layout(g, pos=start, weight=None)
        p = _normalise({n: (float(p[n][0]), float(p[n][1])) for n in comp})
        pts = list(p.values())
        dists = [math.dist(a, b) for i, a in enumerate(pts) for b in pts[i + 1:]]
        score = (crossings(p, sub), len(edge_node_conflicts(p, sub, 0.5)), round(max(dists) / min(dists), 3))
        if best_score is None or score < best_score:
            best, best_score = p, score
    return best


def _normalise(pos):
    """Scale so the closest pair is SPACING apart; centre on (0, 0)."""
    pts = list(pos.values())
    if len(pts) > 1:
        dmin = min(math.dist(a, b) for i, a in enumerate(pts) for b in pts[i + 1:])
        s = SPACING / dmin if dmin > 1e-9 else 1.0
    else:
        s = 1.0
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    return {n: ((x - cx) * s, (y - cy) * s) for n, (x, y) in pos.items()}


def layout(nodes, edges, kind="auto", root=None):
    """{node: (x, y)} for the whole graph, centred on (0, 0)."""
    if kind not in LAYOUTS:
        raise ValueError(f"unknown layout '{kind}'; use one of {list(LAYOUTS)}")
    adj = {n: [] for n in nodes}
    for e in edges:
        adj[e[0]].append(e[1])
        adj[e[1]].append(e[0])
    order = {n: i for i, n in enumerate(nodes)}
    for n in adj:
        adj[n].sort(key=order.get)
    placed, x = {}, 0.0
    for comp in components(nodes, edges):
        if kind == "layered":
            # rows are unit-spaced already: SPACING within a level, LEVEL_STEP between levels
            p = _layered(comp, adj, root if root in comp else comp[0])
            p = {n: (x_ * SPACING, y_ * LEVEL_STEP) for n, (x_, y_) in p.items()}
        else:
            p = _circle(comp) if kind == "circle" else _grid(comp) if kind == "grid" else _auto(comp, edges)
            p = _normalise(p)
        left = min(v[0] for v in p.values())
        right = max(v[0] for v in p.values())
        shift = x - left
        for n, (px, py) in p.items():
            placed[n] = (px + shift, py)
        x += right - left + COMP_GAP + SPACING / 2
    xs = [v[0] for v in placed.values()]
    ys = [v[1] for v in placed.values()]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return {n: (px - cx, py - cy) for n, (px, py) in placed.items()}


def edge_node_conflicts(pos, edges, radius):
    """Edges that pass within `radius` of a node that is not one of their ends."""
    out = []
    for e in edges:
        (ax, ay), (bx, by) = pos[e[0]], pos[e[1]]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1e-9
        for n, (px, py) in pos.items():
            if n in (e[0], e[1]):
                continue
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
            if math.dist((px, py), (ax + t * dx, ay + t * dy)) < radius:
                out.append((e[0], e[1], n))
    return out
