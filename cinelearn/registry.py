"""What a spec may use: components, constructor args, ops and their argument types.

Pure Python (no manim) so the validator and the planner prompt can use it.
The tests check that every op here exists on the manim component.
"""

STATES = ["active", "compare", "default", "discarded", "done", "error", "found", "frontier", "visited"]

# arg type names: int, bool, str, scalar (int/float/str), state, list, str_list
REGISTRY = {
    "ArrayRow": {
        "init": {"values": ("list", True), "show_indices": ("bool", False), "pointers": ("str_list", False),
                 "label": ("str", False)},
        "ops": {
            "set_state": {"i": "int", "state": "state"},
            "set_range_state": {"lo": "int", "hi": "int", "state": "state"},
            "focus": {"lo": "int", "hi": "int"},
            "set_value": {"i": "int", "value": "scalar"},
            "swap": {"i": "int", "j": "int"},
            "copy_value": {"i": "int", "j": "int", "to": "row"},
            "point": {"name": "str", "i": "int"},
            "remove_pointer": {"name": "str"},
        },
    },
    "VarPanel": {
        "init": {"names": ("str_list", True)},
        "ops": {"set": {"name": "str", "value": "scalar"}, "set_state": {"name": "str", "state": "state"}},
    },
    "Bullets": {
        "init": {"items": ("str_list", True)},
        "ops": {"reveal": {"i": "int"}, "reveal_all": {}, "set_state": {"i": "int", "state": "state"}},
    },
    "Formula": {
        "init": {"latex": ("str", True)},
        "ops": {"transform_to": {"latex": "str"}, "set_state": {"state": "state"}},
    },
    "TreeView": {
        "init": {"nodes": ("dict", True), "parent": ("dict", True), "hidden": ("bool", False),
                 "side": ("dict", False), "levels": ("int", False)},
        "ops": {
            "reveal": {"node": "scalar"},
            "reveal_level": {"depth": "int"},
            "set_state": {"node": "scalar", "state": "state"},
            "set_cell_state": {"node": "scalar", "i": "int", "state": "state"},
            "set_value": {"node": "scalar", "value": "value"},
            "set_parent": {"node": "scalar", "parent": "node_or_none"},
        },
    },
    "GraphView": {
        "init": {"nodes": ("list", True), "edges": ("list", True), "directed": ("bool", False),
                 "layout": ("str", False), "root": ("scalar", False), "hidden": ("bool", False)},
        "ops": {
            "set_node_state": {"node": "scalar", "state": "state"},
            "set_edge_state": {"u": "scalar", "v": "scalar", "state": "state"},
            "node_label": {"node": "scalar", "text": "str"},
            "reveal_node": {"node": "scalar"},
            "reveal_edge": {"u": "scalar", "v": "scalar"},
            "reveal_all": {},
        },
    },
    "SequenceView": {
        "init": {"kind": ("str", True), "items": ("list", False), "capacity": ("int", False),
                 "label": ("str", False)},
        "ops": {
            "push": {"value": "scalar"},
            "pop": {},
            "set_state": {"i": "int", "state": "state"},
            "set_value": {"i": "int", "value": "scalar"},
        },
    },
    "GridView": {
        "init": {"values": ("list", True), "row_labels": ("list", False), "col_labels": ("list", False),
                 "label": ("str", False)},
        "ops": {
            "set_value": {"r": "int", "c": "int", "value": "scalar"},
            "set_state": {"r": "int", "c": "int", "state": "state"},
            "set_row_state": {"r": "int", "state": "state"},
            "set_col_state": {"c": "int", "state": "state"},
        },
    },
    "HashTableView": {
        "init": {"m": ("int", True), "mode": ("str", False), "entries": ("list", False),
                 "max_chain": ("int", False), "show_values": ("bool", False), "label": ("str", False)},
        "ops": {
            "insert": {"key": "scalar", "bucket": "int"},
            "put": {"key": "scalar", "value": "scalar", "bucket": "int"},
            "delete": {"key": "scalar"},
            "set_bucket_state": {"bucket": "int", "state": "state"},
            "set_entry_state": {"key": "scalar", "state": "state"},
            "set_value": {"key": "scalar", "value": "scalar"},
        },
    },
}

GRAPH_LAYOUTS = ("auto", "layered", "circle", "grid")
SEQ_KINDS = ("queue", "stack")
SEQ_DEFAULT_CAPACITY = 6
HASH_MODES = ("chain", "open")
HASH_DEFAULT_CHAIN = 3

LIMITS = {
    "array_len": 16, "cell_chars": 4, "pointers": 4,
    "panel_names": 6, "panel_value_chars": 8,
    "bullets": 5, "bullet_words": 12,
    "tree_nodes": 15, "tree_levels": 6, "node_values": 8,
    "graph_nodes": 10, "graph_edges": 15, "graph_id_chars": 3, "tag_chars": 4,
    "seq_capacity": 10, "stack_capacity": 8, "label_chars": 12,
    "hash_buckets": 11, "hash_chain": 4,
    "grid_rows": 8, "grid_cols": 12, "head_chars": 6,
}


def graph_edge_key(u, v, directed):
    """Edge identity: (u, v) for directed graphs, the sorted pair otherwise."""
    u, v = str(u), str(v)
    return (u, v) if directed else tuple(sorted((u, v)))


def _graph_problems(args):
    """Constructor checks for GraphView. Pure Python."""
    L, errs = LIMITS, []
    nodes = args["nodes"]
    if not all(_is_scalar(n) for n in nodes):
        return [f"nodes must be short ids (text or numbers), got {nodes!r}"]
    ids = [str(n) for n in nodes]
    if not 1 <= len(ids) <= L["graph_nodes"]:
        errs.append(f"nodes has {len(ids)} entries; allowed 1..{L['graph_nodes']}")
    dup = sorted({n for n in ids if ids.count(n) > 1})
    if dup:
        errs.append(f"duplicate node ids {dup}")
    long = [n for n in ids if len(n) > L["graph_id_chars"]]
    if long:
        errs.append(f"node ids {long} are longer than {L['graph_id_chars']} characters")
    edges, seen = args["edges"], set()
    directed = bool(args.get("directed", False))
    if len(edges) > L["graph_edges"]:
        errs.append(f"edges has {len(edges)} entries; at most {L['graph_edges']}")
    for e in edges:
        if not (isinstance(e, list) and len(e) in (2, 3) and all(_is_scalar(x) for x in e)):
            errs.append(f"edge {e!r} must be [u, v] or [u, v, weight]")
            continue
        u, v = str(e[0]), str(e[1])
        if u not in ids or v not in ids:
            errs.append(f"edge {e!r}: {[x for x in (u, v) if x not in ids]} not in nodes")
        elif u == v:
            errs.append(f"edge {e!r}: an edge from a node to itself is not allowed")
        key = graph_edge_key(u, v, directed)
        if key in seen:
            errs.append(f"edge {e!r} appears twice" + ("" if directed else " (direction does not matter here)"))
        seen.add(key)
        if len(e) == 3 and len(str(e[2])) > L["cell_chars"]:
            errs.append(f"edge {e!r}: weight longer than {L['cell_chars']} characters")
    lay = args.get("layout", "auto")
    if lay not in GRAPH_LAYOUTS:
        errs.append(f"layout '{lay}' unknown; use one of {list(GRAPH_LAYOUTS)}")
    if args.get("root") is not None and str(args["root"]) not in ids:
        errs.append(f"root '{args['root']}' not in nodes")
    return errs


def _is_scalar(v):
    return isinstance(v, (int, float, str, bool))


def tree_depths(nodes, parent):
    """({node id: depth}, None) for TreeView data, or (None, error message). Ids become strings.
    Used by the validator and by the TreeView component itself, so both agree."""
    nodes = {str(k): v for k, v in nodes.items()}
    parent = {str(k): (None if p is None else str(p)) for k, p in parent.items()}
    bad = [k for k in parent if k not in nodes] + sorted({p for p in parent.values() if p is not None and p not in nodes})
    if bad:
        return None, f"parent refers to ids that are not in nodes: {sorted(set(bad))} (nodes: {list(nodes)})"
    roots = [k for k in nodes if parent.get(k) is None]
    if not roots:
        return None, "no root: every node has a parent (a parent cycle); give the root parent null"
    if len(roots) > 1:
        # a forest (several trees side by side, e.g. union-find sets): each root must say so with
        # parent null, so a forgotten parent entry is not silently drawn as a separate tree
        missing = [k for k in roots if k not in parent]
        if missing:
            return None, (f"nodes {missing} have no entry in parent. For one tree, give every node except "
                          f"the root its parent id; for a forest (several trees), give each root parent null. "
                          f"A tree that grows during the scene is created whole: give every node its parent "
                          f"in the final tree, add hidden=True, and reveal(node) each node when it is added")
    depth = {r: 0 for r in roots}
    changed = True
    while changed:
        changed = False
        for k, p in parent.items():
            if p is not None and p in depth and k not in depth:
                depth[k] = depth[p] + 1
                changed = True
    loose = [k for k in nodes if k not in depth]
    if loose:
        return None, f"nodes {loose} are not connected to a root (parent cycle)"
    return depth, None


def _side_problems(args):
    """side = {child id: "left" | "right"} for binary trees. A parent's children either all
    have a side (at most one left and one right) or none has. Pure Python."""
    side = {str(k): v for k, v in (args.get("side") or {}).items()}
    parent = {str(k): (None if p is None else str(p)) for k, p in args["parent"].items()}
    nodes = [str(k) for k in args["nodes"]]
    errs = []
    for k, v in side.items():
        if k not in nodes:
            errs.append(f"side: '{k}' is not a node")
        elif parent.get(k) is None:
            errs.append(f"side: '{k}' is the root; only children have a side")
        elif v not in ("left", "right"):
            errs.append(f"side: '{k}' must be \"left\" or \"right\", got {v!r}")
    if errs:
        return errs
    for p in sorted({parent[k] for k in side}):
        kids = [c for c in nodes if parent.get(c) == p]
        missing = [c for c in kids if c not in side]
        if missing:
            errs.append(f"side: children {missing} of '{p}' have no side, but a sibling has one; "
                        f"give every child of '{p}' a side or none")
        for v in ("left", "right"):
            same = [c for c in kids if side.get(c) == v]
            if len(same) > 1:
                errs.append(f"side: '{p}' has {len(same)} {v} children {same}; at most one")
    return errs


# A whole list or set does not go into one value; the message names the components that show one.
LIST_HINT = ("a list or set does not fit in one value: show it with an ArrayRow (start with empty cells \"\" "
             "and fill them with set_value or copy_value) or a SequenceView")


def type_ok(kind, v):
    if kind == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if kind == "bool":
        return isinstance(v, bool)
    if kind == "str":
        return isinstance(v, str)
    if kind == "scalar":       # a value to show: number, text or True/False (shown as text)
        return _is_scalar(v)
    if kind == "state":
        return v in STATES
    if kind == "list":
        return isinstance(v, list)
    if kind == "str_list":
        return isinstance(v, list) and all(isinstance(x, str) for x in v)
    if kind == "dict":
        return isinstance(v, dict)
    if kind == "row":     # another ArrayRow (the object in scene code, its constructor args in checks) or None
        return v is None or type(v).__name__ == "ArrayRow" or (isinstance(v, dict) and "values" in v)
    if kind == "node_or_none":   # a node id, or None (the node becomes a root)
        return v is None or _is_scalar(v)
    if kind == "value":   # a scalar or a list of scalars
        return _is_scalar(v) or (isinstance(v, list) and all(_is_scalar(x) for x in v))
    raise ValueError(kind)


def check_init(ctype, args):
    """Content limits for constructor args (types are checked by the caller)."""
    errs, L = [], LIMITS
    if ctype == "ArrayRow":
        vals = args["values"]
        if not 1 <= len(vals) <= L["array_len"]:
            errs.append(f"values has {len(vals)} items; allowed 1..{L['array_len']}")
        long = [v for v in vals if len(str(v)) > L["cell_chars"]]
        if long:
            errs.append(f"values {long} are longer than {L['cell_chars']} characters")
        if len(args.get("pointers", [])) > L["pointers"]:
            errs.append(f"at most {L['pointers']} pointers")
        if len(args.get("label") or "") > L["label_chars"]:
            errs.append(f"label {args['label']!r} longer than {L['label_chars']} characters")
    elif ctype == "GridView":
        vals = args["values"]
        if not 1 <= len(vals) <= L["grid_rows"] or not all(isinstance(r, list) for r in vals):
            errs.append(f"values must be a list of 1..{L['grid_rows']} rows, each a list of cells")
            return errs
        widths = {len(r) for r in vals}
        if len(widths) != 1:
            errs.append(f"every row needs the same number of cells; row lengths are {[len(r) for r in vals]}")
        elif not 1 <= widths.pop() <= L["grid_cols"]:
            errs.append(f"rows have {len(vals[0])} cells; allowed 1..{L['grid_cols']}")
        bad = [v for r in vals for v in r if not _is_scalar(v)]
        if bad:
            errs.append(f"cells must be single values (numbers or short text), got {bad[:3]}")
        long = [v for r in vals for v in r if len(str(v)) > L["cell_chars"]]
        if long:
            errs.append(f"cell values {long[:5]} are longer than {L['cell_chars']} characters")
        for key, n in (("row_labels", len(vals)), ("col_labels", len(vals[0]) if vals else 0)):
            labs = args.get(key)
            if labs is None:
                continue
            if len(labs) != n:
                errs.append(f"{key} has {len(labs)} entries; the table has {n}")
            if any(len(str(h)) > L["head_chars"] for h in labs):
                errs.append(f"{key}: each at most {L['head_chars']} characters")
        if len(args.get("label") or "") > L["label_chars"]:
            errs.append(f"label {args['label']!r} longer than {L['label_chars']} characters")
    elif ctype == "VarPanel":
        if not 1 <= len(args["names"]) <= L["panel_names"]:
            errs.append(f"names: 1..{L['panel_names']} entries")
    elif ctype == "Bullets":
        items = args["items"]
        if not 1 <= len(items) <= L["bullets"]:
            errs.append(f"items: 1..{L['bullets']} entries")
        for it in items:
            if len(it.split()) > L["bullet_words"]:
                errs.append(f"item {it!r} has {len(it.split())} words; at most {L['bullet_words']}: "
                            f"cut it to a few key words (the narration says the full sentence)")
    elif ctype == "Formula":
        if not args["latex"].strip():
            errs.append(r'latex is empty; give a formula, e.g. Formula(latex=r"\text{steps} = n - 1")')
    elif ctype == "GraphView":
        errs += _graph_problems(args)
    elif ctype == "SequenceView":
        errs += _seq_problems(args)
    elif ctype == "HashTableView":
        errs += _hash_problems(args)
    elif ctype == "TreeView":
        nodes = args["nodes"]
        if not 1 <= len(nodes) <= L["tree_nodes"]:
            errs.append(f"nodes has {len(nodes)} entries; allowed 1..{L['tree_nodes']}")
        for k, v in nodes.items():
            vals = v if isinstance(v, list) else [v]
            if not all(_is_scalar(x) for x in vals):
                errs.append(f"node '{k}': value must be a short label or a list of values, got {v!r}")
            elif isinstance(v, list) and not 1 <= len(v) <= L["node_values"]:
                errs.append(f"node '{k}': list has {len(v)} values; allowed 1..{L['node_values']}")
            elif any(len(str(x)) > L["cell_chars"] for x in vals):
                errs.append(f"node '{k}': values longer than {L['cell_chars']} characters")
        if errs:
            return errs
        depth, err = tree_depths(args["nodes"], args["parent"])
        if err:
            errs.append(err)
        elif max(depth.values()) + 1 > L["tree_levels"]:
            errs.append(f"tree has {max(depth.values()) + 1} levels; at most {L['tree_levels']}")
        elif args.get("levels") is not None and not 1 <= args["levels"] <= L["tree_levels"]:
            errs.append(f"levels {args['levels']} outside 1..{L['tree_levels']}")
        else:
            errs += _side_problems(args)
    return errs


def _seq_problems(args):
    """Constructor checks for SequenceView. Pure Python."""
    L, errs = LIMITS, []
    kind = args["kind"]
    if kind not in SEQ_KINDS:
        errs.append(f"kind '{kind}' unknown; use one of {list(SEQ_KINDS)}")
    items = args.get("items", [])
    cap = args.get("capacity", SEQ_DEFAULT_CAPACITY)
    top = L["stack_capacity"] if kind == "stack" else L["seq_capacity"]
    if not 1 <= cap <= top:
        errs.append(f"capacity {cap} outside 1..{top} for a {kind}"
                    + (" (a taller stack is not readable on screen)" if kind == "stack" and cap > top else ""))
    if not all(_is_scalar(v) for v in items):
        errs.append(f"items must be short values (text or numbers), got {items!r}")
    else:
        long = [v for v in items if len(str(v)) > L["cell_chars"]]
        if long:
            errs.append(f"items {long} are longer than {L['cell_chars']} characters")
    if len(items) > cap:
        errs.append(f"items has {len(items)} values but capacity is {cap}; set capacity to {len(items)} or more")
    if len(args.get("label") or "") > L["label_chars"]:
        errs.append(f"label {args['label']!r} longer than {L['label_chars']} characters")
    return errs


def _hash_shape(init):
    """(mode, entries per bucket, show_values) with defaults."""
    mode = init.get("mode", "chain")
    per = 1 if mode == "open" else init.get("max_chain", HASH_DEFAULT_CHAIN)
    return mode, per, bool(init.get("show_values", False))


def _hash_problems(args):
    """Constructor checks for HashTableView. Pure Python."""
    L, errs = LIMITS, []
    m = args["m"]
    if not 1 <= m <= L["hash_buckets"]:
        errs.append(f"m={m} buckets; allowed 1..{L['hash_buckets']}")
    mode, per, values = _hash_shape(args)
    if mode not in HASH_MODES:
        return errs + [f"mode '{mode}' unknown; use one of {list(HASH_MODES)}"]
    if mode == "chain" and not 1 <= per <= L["hash_chain"]:
        errs.append(f"max_chain {per} outside 1..{L['hash_chain']}")
    if len(args.get("label") or "") > L["label_chars"]:
        errs.append(f"label {args['label']!r} longer than {L['label_chars']} characters")
    want = 3 if values else 2
    seen, count = set(), {}
    for e in args.get("entries", []):
        shape = "[key, bucket, value]" if values else "[key, bucket]"
        if not (isinstance(e, list) and len(e) == want and all(_is_scalar(x) for x in e)
                and isinstance(e[1], int)):
            errs.append(f"entry {e!r} must be {shape}" + (" (show_values is true)" if values else ""))
            continue
        key, b = str(e[0]), e[1]
        if not 0 <= b < m:
            errs.append(f"entry {e!r}: bucket {b} outside 0..{m - 1}")
        if key in seen:
            errs.append(f"entry {e!r}: key {key} appears twice (keys are unique)")
        seen.add(key)
        count[b] = count.get(b, 0) + 1
        if any(len(str(x)) > L["cell_chars"] for x in [e[0]] + ([e[2]] if values else [])):
            errs.append(f"entry {e!r}: keys and values at most {L['cell_chars']} characters")
    full = sorted(b for b, c in count.items() if c > per)
    if full:
        errs.append(f"buckets {full} get more than {per} entr{'y' if per == 1 else 'ies'}"
                    + (" (open mode: one per bucket)" if mode == "open" else "; raise max_chain"))
    return errs


def sim_start(ctype, init):
    """Starting state for components whose ops change their size (None for the others).
    The validator applies every valid op in order with sim_apply, so check_op can see
    e.g. how many items a stack holds at that moment."""
    if ctype == "SequenceView":
        items = init.get("items", [])
        return {"items": [str(v) for v in items] if isinstance(items, list) else [],
                "pushes": 0, "pops": 0}
    if ctype == "HashTableView":
        chains = {}
        entries = init.get("entries", [])
        for e in entries if isinstance(entries, list) else []:
            if isinstance(e, list) and len(e) >= 2:
                chains.setdefault(e[1], []).append(str(e[0]))
        return {"chains": chains, "tomb": set()}
    return None


def sim_apply(ctype, init, sim, op, args):
    """Apply one op (already checked by check_op) to the simulated state."""
    if sim is None:
        return
    if ctype == "HashTableView":
        if op in ("insert", "put"):
            sim["chains"].setdefault(args["bucket"], []).append(str(args["key"]))
            sim["tomb"].discard(args["bucket"])
        elif op == "delete":
            b = _hash_bucket_of(sim, args["key"])
            sim["chains"][b].remove(str(args["key"]))
            if init.get("mode", "chain") == "open":
                sim["tomb"].add(b)
        return
    if ctype != "SequenceView":
        return
    if op == "push":
        sim["items"].append(str(args["value"]))
        sim["pushes"] += 1
    elif op == "pop":
        k = 0 if init["kind"] == "queue" else -1
        sim["items"].pop(k)
        sim["pops"] += 1


def _seq_op_problems(init, sim, op, args):
    kind = init["kind"]
    name = kind if kind in SEQ_KINDS else "sequence"
    n = len(sim["items"]) if sim else len(init.get("items", []))
    cap = init.get("capacity", SEQ_DEFAULT_CAPACITY)
    if op == "push":
        if n >= cap:
            return [f"push: the {name} would hold {n + 1} items, but capacity is {cap}; "
                    f"set capacity to {n + 1} or more"]
        if len(str(args["value"])) > LIMITS["cell_chars"]:
            return [f"push: value {args['value']!r} longer than {LIMITS['cell_chars']} characters"]
    elif op == "pop":
        if n == 0:
            done = f" (pushes so far: {sim['pushes']}, pops: {sim['pops']})" if sim else ""
            return [f"pop: the {name} is empty{done}"]
    else:
        end = "front" if kind == "queue" else "top"
        if not 0 <= args["i"] < n:
            held = f"0..{n - 1}" if n else "it is empty"
            return [f"{op}: i={args['i']} but the {name} holds {n} items (0 = the {end}; {held})"]
        if op == "set_value" and len(str(args["value"])) > LIMITS["cell_chars"]:
            return [f"set_value: value {args['value']!r} longer than {LIMITS['cell_chars']} characters"]
    return []


def _hash_bucket_of(sim, key):
    key = str(key)
    return next((b for b, keys in sim["chains"].items() if key in keys), None)


def _hash_op_problems(init, sim, op, args):
    L = LIMITS
    m = init["m"]
    mode, per, values = _hash_shape(init)
    if sim is None:
        sim = sim_start("HashTableView", init)
    keys_now = [k for b in sorted(sim["chains"]) for k in sim["chains"][b]]
    if "bucket" in args and not 0 <= args["bucket"] < m:
        return [f"{op}: bucket {args['bucket']} outside 0..{m - 1}"]
    if op in ("insert", "put"):
        if op == "insert" and values:
            return ["insert: this table shows values (show_values is true); use put(key, value, bucket)"]
        if op == "put" and not values:
            return ["put: this table has no values; use insert(key, bucket), or set show_values to true"]
        key, b = str(args["key"]), args["bucket"]
        where = _hash_bucket_of(sim, key)
        if where is not None:
            return [f"{op}: key {key} is already in the table (bucket {where})"]
        held = sim["chains"].get(b, [])
        if len(held) >= per:
            if mode == "open":
                return [f"{op}: bucket {b} is occupied by {held[0]} (open mode); probe the next bucket "
                        f"and insert there, or use mode 'chain'"]
            more = f" (at most {L['hash_chain']})" if per + 1 > L["hash_chain"] else ""
            return [f"{op}: bucket {b} already holds {per} entries and max_chain is {per}; "
                    f"set max_chain to {per + 1}{more}"]
        texts = [args["key"]] + ([args["value"]] if op == "put" else [])
        if any(len(str(x)) > L["cell_chars"] for x in texts):
            return [f"{op}: keys and values at most {L['cell_chars']} characters"]
        return []
    if op in ("delete", "set_entry_state", "set_value"):
        if _hash_bucket_of(sim, args["key"]) is None:
            return [f"{op}: key {args['key']} is not in the table (keys now: {keys_now})"]
        if op == "set_value":
            if not values:
                return ["set_value: this table has no values (show_values is false)"]
            if len(str(args["value"])) > L["cell_chars"]:
                return [f"set_value: value {args['value']!r} longer than {L['cell_chars']} characters"]
    return []


def check_op(ctype, init, op, args, sim=None):
    """Content checks for one concrete op (indices in range, known names).
    sim: the state from sim_start / sim_apply for components that change size."""
    errs = []
    if ctype == "SequenceView":
        return _seq_op_problems(init, sim, op, args)
    if ctype == "HashTableView":
        return _hash_op_problems(init, sim, op, args)
    if ctype == "ArrayRow":
        n = len(init["values"])
        if op == "copy_value":
            to = args.get("to")
            m = len(to["values"]) if isinstance(to, dict) else n
            if not 0 <= args["i"] < n:
                errs.append(f"copy_value: i={args['i']} outside 0..{n - 1} of this row")
            if not 0 <= args["j"] < m:
                errs.append(f"copy_value: j={args['j']} outside 0..{m - 1} of the target row (it has {m} cells)")
            if to is None and args["i"] == args["j"]:
                errs.append(f"copy_value: i and j are the same cell ({args['i']})")
            return errs
        for k in ("i", "j"):
            if k in args and not 0 <= args[k] < n:
                errs.append(f"{op}: {k}={args[k]} outside 0..{n - 1}")
        if "name" in args and args["name"] not in init.get("pointers", []):
            errs.append(f"{op}: pointer '{args['name']}' not declared in pointers {init.get('pointers', [])}")
    elif ctype == "GridView":
        rows, cols = len(init["values"]), len(init["values"][0])
        if "r" in args and not 0 <= args["r"] < rows:
            errs.append(f"{op}: r={args['r']} outside 0..{rows - 1} (the table has {rows} rows)")
        if "c" in args and not 0 <= args["c"] < cols:
            errs.append(f"{op}: c={args['c']} outside 0..{cols - 1} (the table has {cols} columns)")
        if op == "set_value" and len(str(args["value"])) > LIMITS["cell_chars"]:
            errs.append(f"set_value: value {args['value']!r} longer than {LIMITS['cell_chars']} characters")
    elif ctype == "VarPanel":
        if args["name"] not in init["names"]:
            errs.append(f"{op}: '{args['name']}' not in names {init['names']}")
        if op == "set" and len(str(args["value"])) > LIMITS["panel_value_chars"]:
            hint = "; round it first, e.g. round(x, 2)" if isinstance(args["value"], float) else                 f"; {LIST_HINT}" if any(ch in str(args["value"]) for ch in ",[]{}") else ""
            errs.append(f"set: value {args['value']!r} longer than {LIMITS['panel_value_chars']} characters{hint}")
    elif ctype == "Bullets":
        if "i" in args and not 0 <= args["i"] < len(init["items"]):
            errs.append(f"{op}: i={args['i']} outside 0..{len(init['items']) - 1}")
    elif ctype == "GraphView":
        ids = [str(n) for n in init["nodes"]]
        directed = bool(init.get("directed", False))
        for k in ("node", "u", "v"):
            if k in args and str(args[k]) not in ids:
                errs.append(f"{op}: node '{args[k]}' not in nodes {ids}")
        if not errs and "u" in args:
            keys = {graph_edge_key(e[0], e[1], directed) for e in init["edges"]}
            if graph_edge_key(args["u"], args["v"], directed) not in keys:
                errs.append(f"{op}: there is no edge {args['u']}-{args['v']}"
                            + (" in that direction (the graph is directed)" if directed else ""))
        if op == "node_label" and len(args["text"]) > LIMITS["tag_chars"]:
            errs.append(f"node_label: text {args['text']!r} longer than {LIMITS['tag_chars']} characters")
    elif ctype == "TreeView":
        nodes = {str(k): v for k, v in init["nodes"].items()}
        if op == "reveal_level":
            depth, _ = tree_depths(init["nodes"], init["parent"])
            if args["depth"] not in set(depth.values()):
                errs.append(f"reveal_level: depth {args['depth']} not in the tree (0..{max(depth.values())})")
            return errs
        k = str(args["node"])
        if k not in nodes:
            return [f"{op}: node '{k}' not in nodes {list(nodes)}"]
        v = nodes[k]
        if op == "set_parent":
            q = args["parent"]
            if q is not None and str(q) not in nodes:
                errs.append(f"set_parent: parent '{q}' not in nodes {list(nodes)} (use None to make '{k}' a root)")
            elif q is not None and str(q) == k:
                errs.append(f"set_parent: a node cannot be its own parent ('{k}')")
            return errs
        if op == "set_cell_state":
            if not isinstance(v, list):
                errs.append(f"set_cell_state: node '{k}' is a label, not a list; use set_state")
            elif not 0 <= args["i"] < len(v):
                errs.append(f"set_cell_state: i={args['i']} outside 0..{len(v) - 1} for node '{k}'")
        if op == "set_value":
            new = args["value"]
            if isinstance(v, list) != isinstance(new, list):
                errs.append(f"set_value: node '{k}' holds {'a list' if isinstance(v, list) else 'a label'}; "
                            f"give {'a list' if isinstance(v, list) else 'a label'} too")
            elif isinstance(v, list) and len(new) != len(v):
                errs.append(f"set_value: node '{k}' has {len(v)} cells; the new list has {len(new)}")
            elif any(len(str(x)) > LIMITS["cell_chars"] for x in (new if isinstance(new, list) else [new])):
                errs.append(f"set_value: values longer than {LIMITS['cell_chars']} characters")
    return errs


def touches(ctype, init, op, args, sim=None):
    """Elements an op changes; two ops in one beat must not share one.
    sim: the state before this op (sim_start / sim_apply), for components that change size."""
    if ctype == "HashTableView":
        key = str(args.get("key"))
        if op == "set_bucket_state":
            return {("bucket", args["bucket"])}
        if op in ("insert", "put"):
            return {("chain", args["bucket"]), ("entry", key)}
        if op == "delete":
            # a chain delete moves every later entry of that chain
            b = _hash_bucket_of(sim, key) if sim else None
            chain = sim["chains"].get(b, []) if b is not None else []
            later = chain[chain.index(key) + 1:] if key in chain else []
            return {("chain", b), ("entry", key)} | {("entry", k) for k in later}
        return {("entry", key)}
    if ctype == "GridView":
        rows, cols = len(init["values"]), len(init["values"][0])
        if op == "set_row_state":
            return {("gcell", args["r"], c) for c in range(cols)}
        if op == "set_col_state":
            return {("gcell", r, args["c"]) for r in range(rows)}
        return {("gcell", args["r"], args["c"])}
    if ctype == "ArrayRow":
        if op in ("set_state", "set_value"):
            return {("cell", args["i"])}
        if op == "set_range_state":
            n = len(init["values"])
            return {("cell", i) for i in range(max(args["lo"], 0), min(args["hi"], n - 1) + 1)}
        if op == "focus":
            # which cells focus changes depends on their current states: assume all
            return {("cell", i) for i in range(len(init["values"]))}
        if op == "swap":
            return {("cell", args["i"]), ("cell", args["j"])}
        if op == "copy_value":
            # changes cell j of the target row only; with `to` that is another component
            return {("cell", args["j"])} if args.get("to") is None else {("copy_into", id(args["to"]), args["j"])}
        return {("ptr", args["name"])}
    if ctype == "VarPanel":
        return {("val", args["name"])}
    if ctype == "Bullets":
        if op == "reveal_all":
            return {("row", i) for i in range(len(init["items"]))}
        return {("row", args["i"])}
    if ctype == "GraphView":
        directed = bool(init.get("directed", False))
        if op == "reveal_all":
            return ({("gnode", str(n)) for n in init["nodes"]}
                    | {("edge", graph_edge_key(e[0], e[1], directed)) for e in init["edges"]})
        if op == "node_label":
            return {("tag", str(args["node"]))}
        if "u" in args:
            key = {("edge", graph_edge_key(args["u"], args["v"], directed))}
            if op == "reveal_edge":      # also reveals its end nodes
                key |= {("gnode", str(args["u"])), ("gnode", str(args["v"]))}
            return key
        return {("gnode", str(args["node"]))}
    if ctype == "SequenceView":
        # push and pop shift every position, so they change the whole sequence
        if op in ("push", "pop"):
            return {("seq",)} | {("item", i) for i in range(LIMITS["seq_capacity"])}
        return {("item", args["i"])}
    if ctype == "TreeView":
        nodes = {str(k): v for k, v in init["nodes"].items()}

        def whole(k):
            v = nodes[k]
            return {("node", k)} | {("cell", k, i) for i in range(len(v) if isinstance(v, list) else 0)}
        if op == "reveal_level":
            depth, _ = tree_depths(init["nodes"], init["parent"])
            return set().union(*[whole(k) for k, d in depth.items() if d == args["depth"]])
        if op == "set_parent":
            # every node may move to a new place: nothing else on this tree in the same beat
            return set().union(*[whole(n) for n in nodes])
        k = str(args["node"])
        if op == "set_cell_state":
            return {("cell", k, args["i"])}
        return whole(k)
    return {("tex",)}
