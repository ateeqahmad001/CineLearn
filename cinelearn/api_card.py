"""The API card for planner prompts, generated from registry.py and layout.py.

OP_DOCS holds the one-line meaning of each op; tests check it covers the registry exactly.
"""
from cinelearn import layout, registry

COMPONENT_DOCS = {
    "ArrayRow": "a row of boxed values with index numbers below and named pointers above (one lane per pointer)",
    "VarPanel": "a framed panel of 'name = value' rows for variables the viewer should watch",
    "Bullets": "up to 5 short text items, revealed one at a time",
    "Formula": "one LaTeX math formula that can change into another",
    "GraphView": ("a small graph: circles with their id, edges as lines (arrows if directed) with optional "
                  "weights, a small tag under each node; positions are computed for you, each connected "
                  "component separately"),
    "TreeView": ("a rooted tree, or a forest of several trees side by side (e.g. disjoint sets); each "
                 "node is a short label (drawn as a circle) or a list of values (drawn as a small row of "
                 "cells); positions are computed for you, also after set_parent moves a node"),
    "SequenceView": ("a queue (a row; push adds at the back, pop removes the front) or a stack (a column; "
                     "push and pop at the top), with front/back or top markers; empty places up to capacity "
                     "are drawn faintly"),
    "GridView": ("a table of cells in rows and columns, with optional row and column headers (a "
                 "dynamic-programming table, a matrix, a board); cell (r, c) is row r, column c"),
    "HashTableView": ("a hash table: m numbered buckets; mode chain = each bucket has a linked chain of "
                      "entries, mode open = one entry per bucket (open addressing; delete leaves a 'del' "
                      "tombstone that a later insert replaces). You compute the bucket yourself (the hash "
                      "and any probing) and pass it in; entries are found by key. Buckets are drawn in a "
                      "column or a row, whichever fits the space better"),
}

OP_DOCS = {
    ("ArrayRow", "set_state"): "colour cell i by a state",
    ("ArrayRow", "set_range_state"): "colour cells lo..hi (inclusive) by a state",
    ("ArrayRow", "focus"): "dim every cell outside lo..hi, un-dim cells inside it; lo > hi dims all",
    ("ArrayRow", "set_value"): "replace the value in cell i",
    ("ArrayRow", "swap"): "swap cells i and j with an arc animation",
    ("ArrayRow", "copy_value"): ("call it on the row the value comes FROM: dst[j] = this[i], the value of cell i "
                                 "flies into cell j of row `to` (this row if `to` is left out); cell i keeps its "
                                 "value. Use it whenever a value goes to another place: a shift "
                                 "(arr.copy_value(i=2, j=3)), writing into a temp or output row "
                                 "(arr.copy_value(i=0, j=1, to=out)), writing back (out.copy_value(i=1, j=0, to=arr))"),
    ("ArrayRow", "point"): "show pointer `name` above cell i the first time, move it there after that",
    ("ArrayRow", "remove_pointer"): "hide pointer `name`",
    ("VarPanel", "set"): "change the value shown for variable `name`",
    ("VarPanel", "set_state"): "colour the value of variable `name` by a state",
    ("Bullets", "reveal"): "show item i",
    ("Bullets", "reveal_all"): "show every item not shown yet",
    ("Bullets", "set_state"): "colour item i by a state",
    ("Formula", "transform_to"): "morph the formula into a new LaTeX formula",
    ("Formula", "set_state"): "colour the formula by a state",
    ("GraphView", "set_node_state"): "colour a node by a state",
    ("GraphView", "set_edge_state"): "colour and thicken edge u-v by a state (undirected: either order)",
    ("GraphView", "node_label"): "set the small tag under a node, e.g. a distance or a group; an empty text clears it",
    ("GraphView", "reveal_node"): "show a hidden node",
    ("GraphView", "reveal_edge"): "show a hidden edge u-v (and its end nodes if hidden)",
    ("GraphView", "reveal_all"): "show every hidden node and edge",
    ("TreeView", "reveal"): "show a hidden node and the line to its parent",
    ("TreeView", "reveal_level"): "show every node at this depth (the root is depth 0)",
    ("TreeView", "set_state"): "colour a whole node (all its cells) by a state",
    ("TreeView", "set_cell_state"): "colour cell i of a list node by a state",
    ("TreeView", "set_value"): "replace a node's content (same number of cells for a list node)",
    ("TreeView", "set_parent"): ("hang a node (with its subtree) under another node, or make it a root "
                                 "with parent None; every node moves to its new place (a union, a "
                                 "rotation, path compression)"),
    ("SequenceView", "push"): "add a value (queue: at the back; stack: on top)",
    ("SequenceView", "pop"): "remove the next item (queue: the front, the rest move forward; stack: the top)",
    ("SequenceView", "set_state"): "colour item i by a state; i counts from the end pop uses: 0 = queue front / stack top",
    ("SequenceView", "set_value"): "replace the value of item i (0 = queue front / stack top)",
    ("GridView", "set_value"): "write a value into cell (r, c)",
    ("GridView", "set_state"): "colour cell (r, c) by a state",
    ("GridView", "set_row_state"): "colour every cell of row r by a state",
    ("GridView", "set_col_state"): "colour every cell of column c by a state",
    ("HashTableView", "insert"): "add a key to a bucket (chain: at the end of its chain; open: into the empty bucket)",
    ("HashTableView", "put"): "add a key with its value (only when show_values is true)",
    ("HashTableView", "delete"): "remove a key (chain: later entries move up; open: leaves a tombstone)",
    ("HashTableView", "set_bucket_state"): "colour a bucket, e.g. the bucket being probed",
    ("HashTableView", "set_entry_state"): "colour the entry with this key",
    ("HashTableView", "set_value"): "change the value of a key (only when show_values is true)",
}

STATE_DOCS = {
    "default": "normal", "active": "currently being processed", "compare": "being compared right now",
    "frontier": "waiting to be processed", "visited": "processed", "done": "finished",
    "found": "success / the answer", "discarded": "ruled out, shown dimmed", "error": "failure or conflict",
}

LIMIT_TEXT = {
    "ArrayRow": ("values: 1-{array_len} items, each at most {cell_chars} characters (\"\" is an empty cell, "
                 "e.g. a temp or output row to copy values into); pointers: at most {pointers} names; "
                 "label (optional): the row's name shown left of it, at most {label_chars} characters "
                 "(give one whenever a scene shows two or more rows, e.g. \"arr\" and \"prefix\")"),
    "VarPanel": "names: 1-{panel_names}; each value at most {panel_value_chars} characters",
    "Bullets": "items: 1-{bullets}, each at most {bullet_words} words",
    "Formula": "latex: one formula in LaTeX math mode (no $ signs)",
    "GraphView": ("nodes: 1-{graph_nodes} ids, each at most {graph_id_chars} characters; edges: at most "
                  "{graph_edges}, each [u, v] or [u, v, weight]; directed: true draws arrows; layout: auto, "
                  "layered (levels by distance from root), circle or grid; hidden: true starts empty; "
                  "node_label text at most {tag_chars} characters"),
    "TreeView": ("nodes: {{id: label or list}}, 1-{tree_nodes} nodes, at most {tree_levels} levels, "
                 "lists 1-{node_values} values, each label/value at most {cell_chars} characters; "
                 "parent: {{id: parent id}}, the root has none (or null); for a forest give every root "
                 "parent null (e.g. {{\"0\": null, \"1\": null}}: two single-node trees); children are drawn "
                 "left to right in the order of nodes; hidden: true starts with only the roots visible "
                 "(a tree that grows, e.g. built one node at a time: give the final tree with hidden "
                 "true and reveal each node when it is added); "
                 "side (binary trees, optional): {{child id: \"left\" or \"right\"}}, so an only child "
                 "still shows which side it is on; levels (optional): the most levels the tree will have "
                 "after set_parent calls, so it gets that room from the start"),
    "SequenceView": ("kind: \"queue\" or \"stack\"; items: starting values (queue front first, stack bottom "
                     "first), each at most {cell_chars} characters; capacity: the most items it will ever hold, "
                     "1-{seq_capacity} for a queue, 1-{stack_capacity} for a stack, default 6 (the validator tells you if a push goes past it); "
                     "label: optional caption, at most {label_chars} characters"),
    "GridView": ("values: a list of 1-{grid_rows} rows, each a list of 1-{grid_cols} cells (every row the "
                 "same length; more than {grid_rows} of something, like 10 buckets or 10 digits, go in "
                 "the columns), each value at most {cell_chars} characters (\"\" is an empty cell to fill "
                 "later); row_labels / col_labels (optional): one header per row / column, each at most "
                 "{head_chars} characters (e.g. the item or the capacity); label: optional caption, at most "
                 "{label_chars} characters"),
    "HashTableView": ("m: 1-{hash_buckets} buckets (numbered 0..m-1); mode: \"chain\" (default) or \"open\"; "
                      "max_chain: most entries in one chain, 1-{hash_chain}, default 3 (chain mode); "
                      "show_values: true draws key|value pairs (use put), false keys only (use insert); "
                      "entries: starting contents, each [key, bucket] or [key, bucket, value]; keys are "
                      "unique; keys and values at most {cell_chars} characters; label at most {label_chars} characters"),
}


# One neutral constructor call per component (no topic data); tests build each one for real.
USAGE = {
    "ArrayRow": 'ArrayRow(values=[4, 1, 7, 2], pointers=["i", "j"], label="arr")',
    "VarPanel": 'VarPanel(names=["i", "total"])',
    "Bullets": 'Bullets(items=["first idea", "second idea"])',
    "Formula": r'Formula(latex=r"T(n) = 2\,T(n/2) + n")',
    "GraphView": 'GraphView(nodes=["A", "B", "C"], edges=[["A", "B"], ["B", "C", 4]])',
    "TreeView": ('TreeView(nodes={"r": 8, "a": 3, "b": [1, 2]}, parent={"a": "r", "b": "r"}, '
                 'side={"a": "left", "b": "right"})'),
    "SequenceView": 'SequenceView(kind="stack", items=[1, 2], capacity=5)',
    "GridView": ('GridView(values=[[0, 0, 0], ["", "", ""]], row_labels=["r0", "r1"], '
                 'col_labels=["0", "1", "2"])'),
    "HashTableView": 'HashTableView(m=5, entries=[["k1", 0], ["k2", 3]])',
}


def plan_components() -> str:
    """The component list for the planning prompt: what each draws and the sizes it can draw,
    so the example data of every run fits the components of the scenes that show it."""
    return "\n".join(f"- {c}: {COMPONENT_DOCS[c].rstrip('.')}. Sizes: {LIMIT_TEXT[c].format(**registry.LIMITS)}"
                     for c in registry.REGISTRY)


def card(auto: bool = False) -> str:
    """auto=True: the library arranges the components (no layouts or slots in the card)."""
    if auto:
        lines = ["## Screen",
                 "The library arranges all components of a scene on one screen and sizes them. Keep a scene "
                 "to what fits together: usually 2 or 3 components, at most 4.",
                 "", "## Components"]
    else:
        lines = ["## Layouts and their slots (width x height in screen units; the full body is 13.2 x 4.9)"]
        for name, slots in layout.PRESETS.items():
            s = ", ".join(f"{k} ({b.w:.1f} x {b.h:.1f})" for k, b in slots.items())
            lines.append(f"- {name}: {s}")
        lines += ["", "## Components (put each in its own slot)"]
    for ctype, spec in registry.REGISTRY.items():
        init = ", ".join(f"{k}: {kind}{'' if req else ' (optional)'}" for k, (kind, req) in spec["init"].items())
        lines.append(f"### {ctype}: {COMPONENT_DOCS[ctype]}")
        lines.append(f"args: {init}")
        lines.append(f"example: {USAGE[ctype]}")
        lines.append(f"limits: {LIMIT_TEXT[ctype].format(**registry.LIMITS)}")
        lines.append("ops:")
        for op, args in spec["ops"].items():
            sig = ", ".join(f"{k}: {kind}" for k, kind in args.items())
            lines.append(f"- {op}({sig}): {OP_DOCS[(ctype, op)]}")
        lines.append("")
    lines.append("## States (use these names, never colours)")
    lines += [f"- {s}: {STATE_DOCS[s]}" for s in registry.STATES]
    lines += [
        "",
        "## Argument types",
        "- int: whole number; str: text; scalar: number, short text or True/False; state: one of the states above;",
        "  list: JSON list; str_list: list of texts; bool: true/false; dict: JSON object;",
        "  value: a scalar or a list of scalars; row: another ArrayRow variable of your scene (optional)",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(card())
