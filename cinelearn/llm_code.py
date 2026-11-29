"""The checks a scene's code must pass (used by llm_video), plus a small test where the LLM writes ONE
scene's Python code with the cinelearn library.

    python -m cinelearn.llm_code --out results/code_test [--tries 2]

Test task: Binary Search scene 3, "trace a successful search for 11". The trace of the "found"
run comes from the hand-written topic.json (so only the coding is tested); the only example
is the compiled "Finding the Maximum" scene 2. No repair loop: each try is a fresh sample.

Per try it writes <out>/tryK/Scene3.py (+ raw answer and thinking) and checks:
  static     only `from cinelearn.lib import *`; only library calls; no Manim, no coordinates
  preflight  manim --dry_run with stub TTS; layout report (as in run_spec)
  numbers    every number spoken (from the preflight report) is in the trace or the input
Render the chosen try afterwards with:  python -m manim -qh <out>/tryK/Scene3.py Scene3 --media_dir <out>/tryK/media
"""
import argparse
import ast
import json
import math
import os
import re
import subprocess
import sys
import time

import requests

from cinelearn import api_card, executor, registry
from cinelearn import compile as cc
from cinelearn.spec import SceneSpec, TopicSpec, expand_scene

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEMPERATURE = 0.7
CLASS = "Scene3"
GOAL = "trace a successful search for 11"
RUN = "found"

SCENE_METHODS = {"setup_scene", "place", "step", "show", "hide", "beat", "end_scene"}
COMPONENTS = set(registry.REGISTRY)
OPS = {op for spec in registry.REGISTRY.values() for op in spec["ops"]}
# Python builtins that are harmless in a scene file (loops over a list, str(), len() ...)
SAFE_BUILTINS = {"range", "len", "str", "int", "enumerate", "zip", "list", "min", "max", "abs", "print", "round"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def example_code(tmp, auto=False):
    """Compile the Finding-the-Maximum example scene with our own compiler."""
    ex = os.path.join(HERE, "prompts", "example")
    topic = TopicSpec(**load_json(os.path.join(ex, "topic.json")))
    trace = executor.execute(topic.reference_impl, [r.model_dump() for r in topic.runs], tmp)
    scene = SceneSpec(**load_json(os.path.join(ex, "scene2.json")))
    comps, steps = expand_scene(scene, topic, trace)
    code = cc.compile_scene(2, scene.title, scene.layout, comps, steps, "example", cc.pointer_order([comps]),
                            auto=auto)
    return "\n".join(l for l in code.splitlines() if not l.startswith("# Compiled by"))


def trace_table(events):
    lines = []
    for k, e in enumerate(events, 1):
        fields = ", ".join(f"{f}={v}" for f, v in e.items() if f not in ("seq", "kind"))
        lines.append(f"{k}. {e['kind']}: {fields}")
    return "\n".join(lines)


def static_check(code, cls=CLASS):
    """Only the library: one import, only allowed calls. Returns a list of problems."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return syntax_message(code, e)
    probs = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if not (isinstance(node, ast.ImportFrom) and node.module == "cinelearn.lib"):
                probs.append(f"line {node.lineno}: import not allowed ({ast.unparse(node)})")
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id not in COMPONENTS | SAFE_BUILTINS:
                probs.append(f"line {node.lineno}: call to '{f.id}' (not a library component)")
            elif isinstance(f, ast.Attribute):
                owner_self = isinstance(f.value, ast.Name) and f.value.id == "self"
                if owner_self and f.attr not in SCENE_METHODS:
                    probs.append(f"line {node.lineno}: self.{f.attr}() is not a CineScene method")
                elif not owner_self and f.attr not in OPS and f.attr not in {"append", "format", "items"}:
                    probs.append(f"line {node.lineno}: .{f.attr}() is not a library op")
    probs += signature_check(tree)
    classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
    if classes != [cls]:
        probs.append(f"expected exactly one class {cls}, found {classes}")
    return probs


_STRING = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')


def syntax_message(code, e):
    """Syntax error with the line quoted. An unclosed bracket is reported by Python on a LATER
    line, so name the line that opened it."""
    lines = code.splitlines()
    n = e.lineno or 0
    quote = lambda k: lines[k - 1].strip() if 0 < k <= len(lines) else ""
    msg = [f"syntax error line {n}: {e.msg}: {quote(n)}"]
    depth, opener = 0, None
    for k, line in enumerate(lines[:n], 1):
        text = _STRING.sub('""', line.split("#")[0] if "#" in line and '"' not in line and "'" not in line else line)
        for ch in text:
            if ch in "([{":
                if depth == 0:
                    opener = k
                depth += 1
            elif ch in ")]}":
                depth = max(depth - 1, 0)
    if depth > 0 and opener is not None and opener != n:
        msg.append(f"line {opener} opens a bracket that is never closed (count its ( and )): {quote(opener)}")
    return msg


def _sig(params):
    return "(" + ", ".join(params) + ")"


def _arg_problems(where, given_pos, given_kw, params, required):
    """Compare a call's arguments with a registry signature (params in order, required subset)."""
    probs = []
    if given_pos > len(params):
        probs.append(f"{where} takes {_sig(params)}; got {given_pos} positional arguments")
    named = set(params[:given_pos]) | set(given_kw)
    unknown = [k for k in given_kw if k not in params]
    if unknown:
        probs.append(f"{where} takes {_sig(params)}; got unknown argument(s) {unknown}")
    missing = [p for p in required if p not in named]
    if missing and not unknown:
        probs.append(f"{where} takes {_sig(params)}; missing {missing}")
    return probs


def _empty_latex(call):
    arg = next((k.value for k in call.keywords if k.arg == "latex"), call.args[0] if call.args else None)
    val = _literal(arg) if arg is not None else None
    return isinstance(val, str) and not val.strip()


def _literal(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return None


def layout_fix(places):
    """One line with the whole fix for slot problems: a layout with enough slots and a slot for every
    placed component (slot names that layout already has are kept, the others get its free slots)."""
    from cinelearn import layout
    n = len(places)
    fits = [(name, sl) for name, sl in layout.PRESETS.items() if len(sl) >= n]
    if not fits:
        most = max(len(sl) for sl in layout.PRESETS.values())
        return (f"Fix: the scene places {n} components, but a layout holds at most {most}; show fewer "
                f"components (put their information in the narration or in a VarPanel)")
    # prefer the layout that keeps most of the slot names already written, then the fewest slots
    name, sl = max(fits, key=lambda f: (sum(s in f[1] for _, s in places), -len(f[1])))
    plan, taken = [], set()
    for var, s in places:
        keep = s in sl and s not in taken
        taken |= {s} if keep else set()
        plan.append((var, s if keep else None))
    free = [s for s in sl if s not in taken]
    plan = [(var, s if s is not None else free.pop(0)) for var, s in plan]
    return (f"Fix: setup_scene(..., layout_name=\"{name}\") and place "
            + ", ".join(f"{var} in \"{s}\"" for var, s in plan) + f" (the slots of {name}: {list(sl)})")


def layout_check(tree):
    """Layout name exists; each self.place slot is in that layout and used once; VarPanel names exist."""
    from cinelearn import layout
    probs, slots, used, panel_names, places, slot_bad = [], None, {}, {}, [], False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setup_scene":
            arg = next((k.value for k in node.keywords if k.arg == "layout_name"), node.args[1] if len(node.args) > 1 else None)
            name = _literal(arg) if arg is not None else None
            if isinstance(name, str):
                if name in layout.PRESETS:
                    slots = layout.PRESETS[name]
                else:
                    probs.append(f"line {node.lineno}: unknown layout '{name}' (layouts: {sorted(layout.PRESETS)})")
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)):
            continue
        call = node.value
        if not (isinstance(call.func, ast.Attribute) and call.func.attr == "place" and call.args):
            continue
        comp = call.args[0].func.id if isinstance(call.args[0], ast.Call) and isinstance(call.args[0].func, ast.Name) else "?"
        var = node.targets[0].id if isinstance(node.targets[0], ast.Name) else "?"
        slot_node = next((k.value for k in call.keywords if k.arg == "slot"), call.args[1] if len(call.args) > 1 else None)
        slot = _literal(slot_node) if slot_node is not None else None
        if isinstance(slot, str):
            places.append((var, slot))
        if isinstance(slot, str) and slots is not None:
            if slot not in slots:
                slot_bad = True
                probs.append(f"line {node.lineno}: slot '{slot}' is not in this layout (slots: {sorted(slots)})")
            elif slot in used:
                slot_bad = True
                free = sorted(set(slots) - set(used))
                bigger = sorted(n for n, s in layout.PRESETS.items() if len(s) > len(slots))
                hint = f"free slots: {free}" if free else \
                    f"this layout has only {len(slots)} slots; layouts with more: {bigger}" if bigger else "no layout has more slots"
                probs.append(f"line {node.lineno}: slot '{slot}' already holds '{used[slot]}'; one component per slot ({hint})")
            else:
                used[slot] = var
        if comp == "VarPanel":
            names_node = next((k.value for k in call.args[0].keywords if k.arg == "names"),
                              call.args[0].args[0] if call.args[0].args else None)
            names = _literal(names_node) if names_node is not None else None
            if isinstance(names, list):
                panel_names[var] = names
    if slot_bad:
        probs.append(layout_fix(places))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                and node.func.value.id in panel_names and node.func.attr in ("set", "set_state"):
            arg = next((k.value for k in node.keywords if k.arg == "name"), node.args[0] if node.args else None)
            name = _literal(arg) if arg is not None else None
            names = panel_names[node.func.value.id]
            if isinstance(name, str) and name not in names:
                probs.append(f"line {node.lineno}: VarPanel '{node.func.value.id}' has no variable '{name}' "
                             f"(its names: {names}); add it to names=[...] or use one of them")
    return probs


def signature_check(tree):
    """Constructors and ops must match the registry; components must be created in self.place(...).

    Variable types come from assignments `name = self.place(Comp(...), "slot")`.
    """
    probs, types, placed_calls = [], {}, set()
    probs += layout_check(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "place" \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "self" and node.args:
            inner = node.args[0]
            if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id in COMPONENTS:
                placed_calls.add(id(inner))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Attribute) and call.func.attr == "place" and call.args \
                    and isinstance(call.args[0], ast.Call) and isinstance(call.args[0].func, ast.Name):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        types[tgt.id] = call.args[0].func.id
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        kws = [k.arg for k in node.keywords if k.arg is not None]
        if isinstance(f, ast.Name) and f.id in COMPONENTS:
            comp = f.id
            if id(node) not in placed_calls:
                probs.append(f"line {node.lineno}: {comp}(...) must be created with "
                             f"name = self.place({comp}(...)) before its ops are used")
            if comp == "Formula" and _empty_latex(node):
                probs.append(f"line {node.lineno}: Formula latex is empty; give a formula")
            init = registry.REGISTRY[comp]["init"]
            probs += [f"line {node.lineno}: {p}" for p in _arg_problems(
                comp, len(node.args), kws, list(init), [k for k, (_, req) in init.items() if req])]
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in types:
            comp = types[f.value.id]
            ops = registry.REGISTRY[comp]["ops"]
            if f.attr not in ops:
                probs.append(f"line {node.lineno}: {comp} has no op '{f.attr}' (ops: {sorted(ops)})")
                continue
            if f.attr == "transform_to" and _empty_latex(node):
                probs.append(f"line {node.lineno}: {comp}.transform_to latex is empty; give a formula")
            params = list(ops[f.attr])
            required = [k for k, kind in ops[f.attr].items() if kind != "row"]    # a target row is optional
            found = _arg_problems(f"{comp}.{f.attr}", len(node.args), kws, params, required)
            unknown = [k for k in kws if k not in params]
            other = [o for o, a in ops.items() if o != f.attr and unknown and all(k in a for k in unknown)]
            if found and other:            # the argument belongs to a sibling op: name it
                found[-1] += "; " + " or ".join(f"{comp}.{o}({', '.join(ops[o])})" for o in other) + \
                             f" takes {unknown}: use it in its own self.beat(...)"
            probs += [f"line {node.lineno}: {p}" for p in found]
    return probs


def preflight(path, cls, work_dir):
    """Dry run with stub TTS. Returns (report or None, error lines)."""
    rep = os.path.join(work_dir, f"{cls}_preflight.json")
    if os.path.exists(rep):
        os.remove(rep)
    env = dict(os.environ, PYTHONPATH=ROOT, CINELEARN_PREFLIGHT="1", CINELEARN_REPORT=rep)
    p = subprocess.run([sys.executable, "-m", "manim", "-ql", "--dry_run", path, cls, "--media_dir",
                        os.path.join(work_dir, "media"), "--progress_bar", "none"],
                       cwd=ROOT, env=env, capture_output=True, text=True, errors="replace")
    if p.returncode != 0 or not os.path.exists(rep):
        return None, crash_message(p.stderr, path)
    return load_json(rep), []


def crash_message(stderr, path):
    """The scene's own line that failed and the error text, without manim's traceback boxes
    (those show library internals the model cannot change)."""
    lines = stderr.replace("\r", "").splitlines()
    k = max((i for i, l in enumerate(lines) if re.match(r"^[A-Za-z_][\w.]*(Error|Exception)\b", l)), default=None)
    if k is None:
        return [l for l in lines if l.strip()][-6:]
    err = " ".join(l.strip() for l in lines[k:] if l.strip())
    name = re.escape(os.path.basename(path))
    nums = [int(m.group(1)) for l in lines[:k] for m in [re.search(name + r":(\d+)", l)] if m]
    if not nums:
        return [err]
    try:
        src = open(path, encoding="utf-8").read().splitlines()[nums[-1] - 1].strip()
    except (OSError, IndexError):
        src = "?"
    return [f"line {nums[-1]} of your code: {src}", err]


def split_beats(code, conflicts):
    """Split each self.beat(...) call whose ops change the same element into consecutive beats,
    keeping the written order: a new beat starts at the first op that clashes with one already in the
    current beat. conflicts: the preflight report's "beat_conflicts" ({line, n_ops, pairs}); a line
    run several times (a loop) adds up its pairs. Returns (new code, number of calls split), or
    (None, 0) when nothing could be split (a call built as self.beat(*ops), a beat that is not a
    statement of its own, ...); then the model gets the conflict message as before.
    Why: over all past runs 44 tries had a beat conflict and in 36 it was the only problem; each cost a
    model retry (and 8 scenes still failed with one), though the fix is mechanical."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None, 0
    calls = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "beat"
                and isinstance(node.value.func.value, ast.Name) and node.value.func.value.id == "self"):
            calls.append(node)
    pairs = {}                                      # statement -> set of clashing arg index pairs
    for c in conflicts:
        line = c.get("line")
        hits = [s for s in calls if line is not None and s.lineno <= line <= s.end_lineno]
        if len(hits) != 1:
            continue
        s = hits[0]
        args = s.value.args
        if s.value.keywords or any(isinstance(a, ast.Starred) for a in args) or len(args) != c.get("n_ops"):
            continue
        pairs.setdefault(s, set()).update(tuple(p) for p in c["pairs"])
    lines = code.split("\n")
    done = 0
    for s in sorted(pairs, key=lambda s: s.lineno, reverse=True):     # bottom up: line numbers stay valid
        first, last = lines[s.lineno - 1], lines[s.end_lineno - 1]
        if first[:s.col_offset].strip() or last[s.end_col_offset:].strip().split("#")[0].strip():
            continue                                # not alone on its lines
        clash = pairs[s]
        groups = [[]]
        for i in range(len(s.value.args)):
            if any((j, i) in clash or (i, j) in clash for j in groups[-1]):
                groups.append([])
            groups[-1].append(i)
        if len(groups) < 2:
            continue
        indent = first[:s.col_offset]
        seg = [ast.get_source_segment(code, a) for a in s.value.args]
        new = [f"{indent}self.beat({', '.join(seg[i] for i in g)})" for g in groups]
        lines[s.lineno - 1:s.end_lineno] = new
        done += 1
    return ("\n".join(lines), done) if done else (None, 0)


def formula_strings(code):
    """String literals passed to Formula(...) or .transform_to(...), for the LaTeX check."""
    out = []
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if name in ("Formula", "transform_to"):
                vals = list(node.args) + [k.value for k in node.keywords if k.arg == "latex"]
                out += [v.value for v in vals if isinstance(v, ast.Constant) and isinstance(v.value, str)]
    return out


def _number_ok(num, allowed):
    """A number said in the narration is in the trace; a decimal may be a trace value rounded or cut to
    the same number of decimal places ("1.33" for 1.3333...). Whole numbers must match exactly."""
    v = round(float(num), 6)
    if v in allowed:
        return True
    if "." not in num:
        # "13 is 1101 in binary": the binary form of a trace number (2+ digits of only 0 and 1)
        return len(num) >= 2 and set(num) <= {"0", "1"} and int(num, 2) in allowed
    d = len(num.split(".")[1])
    return any(round(x, d) == v or int(x * 10 ** d) / 10 ** d == v for x in allowed if isinstance(x, float))


def _derived_numbers(text, allowed):
    """Results of correct calculations said in one narration whose numbers all come from the trace
    ("6 multiplied by 3 equals 18"): such a result is grounded too. A false one is left to the facts check."""
    toks = _fact_tokens(text)
    out = set()
    for s, e in sorted(set(_arith_runs(toks).values())):
        part = toks[s:e]
        if not any(t in _OPS for t in part):
            continue
        if not all(_number_ok(t, allowed | out) for t in part if _is_num(t)):
            continue
        vals = _run_values(toks, s, e)
        j = e
        while j < len(toks) and toks[j] in (",", "which"):
            j += 1
        if vals is None or j >= len(toks) or toks[j] not in _RESULT:
            continue
        j += 1
        if toks[j:j + 2] == ["equal", "to"]:
            j += 2
        got = _spoken_num(toks, j)
        if got is not None and any(abs(v - got[0]) < 1e-9 for v in vals):
            out.add(round(got[0], 6))
    return out


def numbers_check(narrations, allowed):
    probs = []
    for k, text in enumerate(narrations, 1):
        ok = set(allowed) | _derived_numbers(text, set(allowed))
        for num in re.findall(r"\d+(?:\.\d+)?", text):
            if not _number_ok(num, ok):
                probs.append(f"step {k}: number {num} is not in the trace or the input: {text!r}")
    return probs


# --- facts check: a comparison or a sum said with two numbers must be true ("9 is less than 4" is not) ---
_WORDNUM = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
# a number right after one of these words names a place, not a value ("index 3 is less than ...")
_PLACE = {"index", "indices", "position", "positions", "pos", "step", "steps", "row", "rows", "column",
          "columns", "col", "level", "levels", "pass", "round", "iteration", "cell", "slot", "bucket",
          "entry", "line", "item", "node", "vertex", "edge", "depth", "layer", "phase", "case", "run",
          "scene", "part", "figure", "page", "number", "id"}
_LT, _LE, _GT, _GE, _EQ, _NE = "lt", "le", "gt", "ge", "eq", "ne"
_NEG = {_LT: _GE, _GE: _LT, _GT: _LE, _LE: _GT, _EQ: _NE, _NE: _EQ}
_SAY = {_LT: "less than", _LE: "at most", _GT: "greater than", _GE: "at least", _EQ: "equal to",
        _NE: "different from"}
# (words, relation, verb): an adjective phrase needs "is" / "which" / a comma between the number and it
# ("5 is less than 7"); "5 less than 7" is a difference ("the sum is 2 more than 3"), not a claim
_CMP = sorted([
    (("less", "than", "or", "equal", "to"), _LE, False), (("smaller", "than", "or", "equal", "to"), _LE, False),
    (("greater", "than", "or", "equal", "to"), _GE, False), (("larger", "than", "or", "equal", "to"), _GE, False),
    (("bigger", "than", "or", "equal", "to"), _GE, False), (("at", "most"), _LE, False),
    (("at", "least"), _GE, False), (("no", "more", "than"), _LE, False), (("no", "greater", "than"), _LE, False),
    (("no", "larger", "than"), _LE, False), (("no", "less", "than"), _GE, False),
    (("no", "smaller", "than"), _GE, False), (("less", "than"), _LT, False), (("smaller", "than"), _LT, False),
    (("fewer", "than"), _LT, False), (("lower", "than"), _LT, False), (("greater", "than"), _GT, False),
    (("larger", "than"), _GT, False), (("bigger", "than"), _GT, False), (("more", "than"), _GT, False),
    (("higher", "than"), _GT, False), (("equal", "to"), _EQ, False), (("the", "same", "as"), _EQ, False),
    (("different", "from"), _NE, False), (("equals",), _EQ, True), (("matches",), _EQ, True),
    (("exceeds",), _GT, True), (("does", "not", "match"), _NE, True), (("doesn't", "match"), _NE, True),
    (("does", "not", "equal"), _NE, True), (("doesn't", "equal"), _NE, True), (("differs", "from"), _NE, True),
], key=lambda c: -len(c[0]))
_COPULA = {"is", "are", "was", "remains", "stays", "isn't", "aren't", ",", "which", "still"}
_FILL = _COPULA | {"now", "also", "then", "clearly", "not", "no", "longer", "indeed", ")", "that"}
_RESULT = {"is", "equals", "gives", "makes", "becomes", "="}
_APPROX = {"approximately", "about", "roughly", "around", "nearly", "almost"}
_HYPO = {"if", "whether", "unless", "suppose", "imagine", "would", "could", "might", "should"}
_OPS = {"+", "-", "*", "/", "**", "%"}
_SPOKEN_OP = {"plus": "+", "minus": "-", "times": "*", "mod": "%", "modulo": "%"}
# a number right after one of these is inside an expression the check cannot read ("mid plus 1", "log 8")
_IN_EXPR = {"[", "of", "plus", "minus", "times", "mod", "modulo", "by", "over", "log", "sqrt", "root", "ln"}
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-z]+(?:'[a-z]+)?|\*\*|[-+*/^()\[\],.?!;:=]")


def _fact_tokens(text):
    """Lower-case tokens with spoken arithmetic turned into symbols ("4 divided by 2" -> 4 / 2)."""
    raw = _TOKEN.findall(text.lower().replace("×", "*").replace("−", "-"))
    out, i = [], 0
    while i < len(raw):
        t = raw[i]
        nxt = raw[i + 1] if i + 1 < len(raw) else ""
        if t == "divided" and nxt == "by":
            out.append("/"); i += 2; continue
        if t == "multiplied" and nxt == "by":
            out.append("*"); i += 2; continue
        if raw[i:i + 4] == ["to", "the", "power", "of"]:
            out.append("**"); i += 4; continue
        if t in _SPOKEN_OP and (out and (_is_num(out[-1]) or out[-1] == ")")
                                or t == "minus") and (_is_num(nxt) or nxt == "("):
            out.append(_SPOKEN_OP[t]); i += 1; continue
        out.append("**" if t == "^" else t)
        i += 1
    return out


def _is_num(t):
    return bool(t) and t[0].isdigit()


def _arith_runs(toks):
    """{token index: (start, end)} for every maximal run of numbers, operators and brackets."""
    runs, i = {}, 0
    while i < len(toks):
        if _is_num(toks[i]) or toks[i] in _OPS or toks[i] in "()":
            j = i
            while j < len(toks) and (_is_num(toks[j]) or toks[j] in _OPS or toks[j] in "()"):
                j += 1
            s, e = i, j
            while s < e and toks[s] == ")":
                s += 1
            while e > s and toks[e - 1] == "(":
                e -= 1
            for k in range(s, e):
                runs[k] = (s, e)
            i = j
        else:
            i += 1
    return runs


def _run_values(toks, s, e):
    """The values a spoken expression can mean (left to right or by precedence; / exact or whole),
    or None when it is not a plain expression (a variable before it, an index in brackets, ...)."""
    part = toks[s:e]
    if not any(_is_num(t) for t in part):
        return None
    if not any(t in _OPS for t in part):
        while part and part[0] == "(" and part[-1] == ")":
            part = part[1:-1]
        return {float(part[0])} if len(part) == 1 and _is_num(part[0]) else None
    before = toks[s - 1] if s else ""
    after = toks[e] if e < len(toks) else ""
    if part[0] in _OPS and not (part[0] == "-" and not (before[:1].isalnum() or before in ")]")):
        return None                 # "mid + 1": an operator after a variable
    if before == "[" or after == "]" or (before[:1].isalpha() and before not in _FILL | _RESULT
                                         and part[0] == "-"):
        return None
    if before in _IN_EXPR:
        return None
    vals = set()
    for div in ("/", "//"):
        expr = " ".join(div if t == "/" else t for t in part)
        cands = [expr]
        if "(" not in part:         # also left to right, the way a sentence is said
            toks2 = [div if t == "/" else t for t in part]
            acc = toks2[0]
            for k in range(1, len(toks2) - 1, 2):
                acc = f"({acc} {toks2[k]} {toks2[k + 1]})"
            cands.append(acc)
        for c in cands:
            try:
                v = eval(c, {"__builtins__": {}}, {})
            except Exception:
                return None
            if isinstance(v, (int, float)) and math.isfinite(v):
                vals.add(float(v))
    return vals or None


def _spoken_num(toks, i):
    """(value, decimals, end index) of a number said at toks[i] ("-1", "minus 1", "zero"), or None."""
    sign = 1
    if i < len(toks) and toks[i] in ("-", "minus") and i + 1 < len(toks) and _is_num(toks[i + 1]):
        sign, i = -1, i + 1
    if i >= len(toks):
        return None
    t = toks[i]
    if _is_num(t):
        return sign * float(t), len(t.split(".")[1]) if "." in t else 0, i + 1
    if t in _WORDNUM:
        return sign * float(_WORDNUM[t]), 0, i + 1
    return None


def _holds(rel, a, b, tol):
    return {_LT: a < b - tol, _LE: a <= b + tol, _GT: a > b + tol, _GE: a >= b - tol,
            _EQ: abs(a - b) <= tol, _NE: abs(a - b) > tol}[rel]


def _fmt(v):
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def _clause_facts(toks):
    """Problems for one clause: false comparisons and false sums."""
    if not toks or "?" in toks or _HYPO & set(toks):
        return []
    probs = []
    runs = _arith_runs(toks)
    # 1. "4 divided by 2 is 2", "(0 + 5) / 2 equals 2", "3 times 5, which is 15"
    seen = set()
    for k, (s, e) in sorted(runs.items()):
        if (s, e) in seen or not any(t in _OPS for t in toks[s:e]):
            continue
        seen.add((s, e))
        vals = _run_values(toks, s, e)
        j = e
        while j < len(toks) and toks[j] in (",", "which"):
            j += 1
        if vals is None or j >= len(toks) or toks[j] not in _RESULT:
            continue
        j += 1
        if j + 1 < len(toks) and toks[j] == "equal" and toks[j + 1] == "to":
            j += 2
        approx = j < len(toks) and toks[j] in _APPROX
        j += approx
        got = _spoken_num(toks, j)
        if got is None or (got[2] < len(toks) and (toks[got[2]] in _OPS or toks[got[2]] == "(")):
            continue
        said, dec, _ = got
        tol = max(0.5 * 10 ** -dec, 0.05 * abs(said)) if approx else (0.5 * 10 ** -dec if dec else 1e-9)
        if not any(abs(v - said) <= tol for v in vals):
            expr = " ".join(toks[s:e])
            probs.append(f"says {expr} is {_fmt(said)}, but {expr} is {_fmt(min(vals, key=lambda v: abs(v - said)))}")
    # 2. "9 is less than 4", "the value 5, which is greater than the target 7", "1 is not equal to 1"
    i = 0
    while i < len(toks):
        hit = next((c for c in _CMP if tuple(toks[i:i + len(c[0])]) == c[0]), None)
        if hit is None:
            i += 1
            continue
        words, rel, verb = hit
        end = i + len(words)
        # left: back over filler words to a number
        p, filler = i - 1, []
        while p >= 0 and toks[p] in _FILL:
            filler.append(toks[p]); p -= 1
        neg = sum(f in ("not", "isn't", "aren't") or f == "longer" for f in filler) % 2 == 1
        ok_link = verb or bool(_COPULA & set(filler))
        left = None
        if p >= 0 and _is_num(toks[p]) and ok_link:
            s, e = runs.get(p, (p, p + 1))
            left = _run_values(toks, s, e)
            prev = toks[s - 1] if s else ""
            if s and prev == "-" and (s < 2 or not (_is_num(toks[s - 2]) or toks[s - 2] == ")")):
                left = {-v for v in left} if left and len(left) == 1 else None
                prev = toks[s - 2] if s >= 2 else ""
            if prev in _PLACE or prev in _IN_EXPR or (prev == "," and s >= 2 and _is_num(toks[s - 2])):
                left = None          # "index 3 is ...", "prefix[2] equals", "mid plus 1 equals", a list "0, 1, 2"
        # right: past at most 4 words ("the target", "the maximum of") to a number
        q = end
        n_words = 0
        while q < len(toks) and not _is_num(toks[q]) and toks[q] not in ("-", "minus") and toks[q] not in _WORDNUM:
            if toks[q] in _PLACE or toks[q] in ("at", "and", "or", "but", "so", "because", "while", ",", "[",
                                                "times", "plus") or not (toks[q][:1].isalpha() or toks[q] == "("):
                q = len(toks)
                break
            n_words += 1
            q += 1
            if n_words > 4:
                q = len(toks)
                break
        got = _spoken_num(toks, q) if q < len(toks) else None
        if left is not None and got is not None:
            said, dec, qend = got
            after = toks[qend] if qend < len(toks) else ""
            if after not in _OPS and after not in ("[", "(", "times", "plus", "minus", "divided"):
                # "since 9 is less than 4 is false": the sentence itself denies the claim
                denied = toks[qend:qend + 2] in (["is", "false"], ["is", "wrong"], ["isn't", "true"])
                r = _NEG[rel] if neg != denied else rel
                tol = 0.5 * 10 ** -dec if dec else 1e-9
                if not any(_holds(r, a, said, tol) for a in left):
                    claim = " ".join(words) if verb else f"is {'not ' if neg else ''}{_SAY[rel]}"
                    if verb and neg:
                        claim = f"is not {_SAY[rel]}"
                    probs.append(f"says {_fmt(min(left))} {claim} {_fmt(said)}, which is false")
        i = end
    return probs


def facts_check(narrations):
    """A comparison or a calculation said with plain numbers must be true. The numbers check only asks
    whether each number is in the trace, so "the value at index 4 is 9, which is less than 4" and
    "(0 plus 4) divided by 2 is 3" pass it.
    Only claims between two numbers are checked; a claim about a named value ("matches the maximum")
    or a reason ("it cannot fit") is not."""
    probs = []
    for k, text in enumerate(narrations, 1):
        toks = _fact_tokens(text)
        clause = []
        for t in toks + ["."]:
            if t in (".", "!", ";", "?"):
                if t == "?":
                    clause.append(t)
                for p in _clause_facts(clause):
                    probs.append(f"step {k}: the narration {p}: {text!r}. Say what the trace shows")
                clause = []
            else:
                clause.append(t)
    return probs


_VALUE_TOKEN = re.compile(r"-?\d+(?:\.\d+)?|[^\W\d_]+|[^\s\w,]")


def _value_tokens(v, out):
    """The tokens a value is drawn as: numbers, words, and single symbols such as brackets."""
    if isinstance(v, bool) or v is None:
        return out
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (list, tuple)):
        for x in v:
            _value_tokens(x, out)
    elif isinstance(v, dict):
        for k, x in v.items():
            _value_tokens(k, out)
            _value_tokens(x, out)
    else:
        out += [t.lower() for t in _VALUE_TOKEN.findall(str(v))]
    return out


def _field_need(value):
    """{token: count} the screen must show for one input field, or None if the field is not data to draw."""
    if not isinstance(value, (list, tuple, dict, str)) or not value:
        return None
    if isinstance(value, str):
        if len(value) > 1 and value.isalnum():
            need = {}
            for ch in value.lower():              # a string drawn one character per cell
                need[ch] = need.get(ch, 0) + 1
            return need
        return {t: 1 for t in _value_tokens(value, [])}
    toks = _value_tokens(value, [])
    if all(not isinstance(x, (list, tuple, dict)) for x in value) and not isinstance(value, dict):
        need = {}
        for t in toks:                            # a flat list: every value, with its count
            need[t] = need.get(t, 0) + 1
        return need
    # pairs, operations, edges, a dict: each value once (a graph draws node A once, not per edge); when
    # there are numbers, only the numbers ("find 4": the word find names an operation, it is not data)
    nums = [t for t in toks if re.fullmatch(r"-?\d+(?:\.\d+)?", t)]
    return {t: 1 for t in (nums or toks)}


def inputs_check(steps, runs):
    """Data the narration talks about must be on screen. A 0/1 Knapsack scene, for example, could talk
    about the items and never draw their weights and values. A list, table or string of a run's input counts as talked about when the narration says at
    least half of its values, and at least two of them (or the whole string); then all of them must appear in the values the scene's components show at
    some step (index labels and table headers do not count). The scene passes if, for some run, every
    field it talks about is shown. A single number (a target, a capacity) may be said only."""
    have = {}
    for st in steps:
        for comp, vals in (st.get("values") or {}).items():
            counts = {}
            for t in _value_tokens(vals, []):
                counts[t] = counts.get(t, 0) + 1
            best = have.setdefault(comp, {})
            for t, c in counts.items():
                best[t] = max(best.get(t, 0), c)
    total = {}
    for counts in have.values():
        for t, c in counts.items():
            total[t] = total.get(t, 0) + c
    said = set(_value_tokens([st.get("narration", "") for st in steps], []))
    best = None
    for name, run_input in runs:
        talked, missing = 0, []
        for field, value in (run_input or {}).items():
            need = _field_need(value)
            if not need:
                continue
            spoken = [t for t in need if t in said and (len(t) > 1 or t.isdigit())]
            whole = isinstance(value, str) and value.lower() in said
            if not whole and (len(spoken) < 2 or len(spoken) * 2 < len(need)):
                continue                          # the scene does not talk about this field (one number
                                                  # said may be a coincidence: "weighs 1")
            talked += 1
            if isinstance(value, str) and value.lower() in total:
                continue                          # the whole word on screen ("pattern: abab")
            gone = sorted(t for t, c in need.items() if total.get(t, 0) < c)
            if gone:
                missing.append((field, value, gone))
        if talked and not missing:
            return []
        if missing and (best is None or len(missing) < len(best[1])):
            best = (name, missing)
    if best is None:
        return []
    probs = []
    for field, value, gone in best[1]:
        shown = json.dumps(value) if not isinstance(value, str) else repr(value)
        probs.append(f"the narration talks about the input {field} = {shown} of run {best[0]!r}, but it is not "
                     f"on screen (missing: {', '.join(gone[:8])}); the viewer only hears it. Show it in the "
                     f"first step that talks about it: a list as an ArrayRow with label=\"{field[:6]}\", a list "
                     f"of pairs or a table as a GridView (one row per item, or one row per field), a string as "
                     f"an ArrayRow of its characters, or the values in a Bullets or VarPanel line")
    return probs


HIGHLIGHT_STATES = {"compare", "found", "active"}


def ops_check(steps, events):
    """Op arguments must match the trace step the sentence is about.

    Alignment: walking the trace in order, each scene step is matched to the event (at or
    after the previous match) that contains the most numbers used in the step (narration +
    op arguments); on a tie, the event that the named op arguments (point/set name=X)
    agree with wins, then the earlier one. Steps without numbers are not matched.
    Limit: a wrong value is only caught if the matched event has a field of that name.
    Checks against that event:
      point(name=X, i=k)          k == event[X]   if the event has a field X
      VarPanel.set(name=X, v)     v == event[X]   if the event has a field X
      set_state(i, highlight)     i is one of the event's numbers (compare/found/active only, and
                                  only if the sentence says >= 2 of the event's numbers, i.e. it
                                  clearly describes that trace step)
    Returns (problems, alignment) where alignment lists the matched event per step.
    """
    def nums_of(value, out):
        flat_numbers(value, out)
        return out

    probs, alignment, pos = [], [], 0
    ev_nums = [nums_of({k: v for k, v in e.items() if k not in ("seq", "kind")}, set()) for e in events]
    for k, st in enumerate(steps, 1):
        said = {int(n) for n in re.findall(r"\d+", st["narration"])}
        used = set(said)
        for o in st.get("ops", []):
            nums_of(o["args"], used)
        if not used:
            alignment.append(None)
            continue
        def agreement(j):
            # named op arguments that agree minus those that disagree with event j (tie-breaker only)
            score, e = 0, events[j]
            for o in st.get("ops", []):
                name, args = o["args"].get("name"), o["args"]
                val = args.get("i") if o["op"] == "point" else args.get("value") if o["op"] == "set" else None
                if name in e and val is not None:
                    score += 1 if val == e[name] else -1
            return score
        best = max(range(pos, len(events)), key=lambda j: (len(used & ev_nums[j]), agreement(j), -j), default=None)
        if best is None:
            alignment.append(None)
            continue
        pos, e = best, events[best]
        alignment.append(f"{best + 1}. {e['kind']}")
        for o in st.get("ops", []):
            args, comp = o["args"], o["obj"].split("#")[0]
            name = args.get("name")
            where = f"step {k} ({st['narration'][:60]!r}) matched to trace step {best + 1} '{e['kind']}'"
            if o["op"] == "point" and name in e and args.get("i") != e[name]:
                probs.append(f"{where}: pointer '{name}' at {args.get('i')}, but {name} = {e[name]} in that step")
            elif comp == "VarPanel" and o["op"] == "set" and name in e and args.get("value") != e[name]:
                probs.append(f"{where}: panel {name} set to {args.get('value')!r}, but {name} = {e[name]} in that step")
            elif o["op"] == "set_state" and args.get("state") in HIGHLIGHT_STATES and "i" in args \
                    and len(said & ev_nums[best]) >= 2 and args["i"] not in ev_nums[best]:
                probs.append(f"{where}: set_state(i={args['i']}, {args['state']!r}), but {args['i']} is not a number of that step")
    return probs, alignment


def _scalar_list(v):
    return isinstance(v, list) and len(v) > 0 and all(
        isinstance(x, (int, float, str)) and not isinstance(x, bool) for x in v)


def _same(a, b):
    return len(a) == len(b) and all(str(x) == str(y) for x, y in zip(a, b))


def _scalar_align(steps, events, min_common=2):
    """Event index per step for the shown check, or None. Like ops_check's walk through the trace, but
    only an event's single-number fields count (i, j, key, mid ...), never whole lists: an event that
    holds the whole array contains every number, so lists would match any sentence. A step is matched
    only when it shares at least `min_common` numbers with the event (narration + op arguments)."""
    ev = []
    for e in events:
        nums = set()
        for f, v in e.items():
            if f not in ("seq", "kind") and not isinstance(v, (list, dict)):
                flat_numbers(v, nums)
        ev.append(nums)
    idx, pos = [], 0
    for st in steps:
        used = {int(n) for n in re.findall(r"\d+", st["narration"])}
        for o in st.get("ops", []):
            flat_numbers(o["args"], used)
        best = max(range(pos, len(events)), key=lambda j: (len(used & ev[j]), -j), default=None)
        if best is None or len(used & ev[best]) < min_common:
            idx.append(None)
            continue
        pos = best
        idx.append(best)
    return idx


def grid_check(steps, events):
    """A table that stands for a 2-D trace field must show that field's values when the scene ends.

    Binding: a trace field whose value is a list of lists of the table's shape. The scene's range ends
    at the last trace step matched by _scalar_align; the table at the scene's last step must agree with
    the field in one of the events from one before that step to the end of the run (in-place DP tables
    hold the not-yet-computed cells at their start value, so they agree too). Blank cells ("") are not
    judged (not filled yet). Without this check a 0/1 Knapsack row could show [0, 0, 3, 0, 0, 0] where
    the trace has [0, 0, 3, 3, 3, 3]."""
    if not steps or not steps[-1].get("grids"):
        return []
    idx = [a for a in _scalar_align(steps, events) if a is not None]
    if len(set(idx)) < 2:
        return []
    hi = max(idx)
    probs = []
    for name, vals in steps[-1]["grids"].items():
        shape = (len(vals), len(vals[0]))
        found = {}
        for j, e in enumerate(events):
            for f, v in e.items():
                if (isinstance(v, list) and len(v) == shape[0] and all(isinstance(r, list) and len(r) == shape[1]
                                                                        for r in v)):
                    found.setdefault(f, []).append((j, v))
        if not found:
            continue
        def diffs(v):
            return [(r, c, vals[r][c], v[r][c]) for r in range(shape[0]) for c in range(shape[1])
                    if str(vals[r][c]) != "" and str(vals[r][c]) != str(v[r][c])]
        ok, best = False, None
        for f, seq in found.items():
            for j, v in seq:
                if j < hi - 1:
                    continue
                d = diffs(v)
                if not d:
                    ok = True
                    break
                if best is None or len(d) < len(best[2]):
                    best = (f, j, d)
            if ok:
                break
        if not ok and best:
            f, j, d = best
            cells = ", ".join(f"({r}, {c}) shows {a} but {f}[{r}][{c}] is {b}" for r, c, a, b in d[:4])
            probs.append(f"{name} at the end of the scene does not match the trace field {f} (trace step "
                         f"{j}): {cells}" + (f", and {len(d) - 4} more" if len(d) > 4 else "")
                         + ". Write each cell with set_value in the step that computes it, using that "
                           "step's value.")
    return probs


def shown_check(steps, events):
    """A row that stands for a changing trace list must not stay frozen while the scene walks through
    the changes (the scene would only recolour cells while the narration says values move).

    Binding: a row stands for trace field F when its values, the first time it is on screen, equal F
    in some event. Only F's values of the row's length count, and only runs of them without a value
    of another length in between (a field may hold different lists over time: the current part of
    the array, the left half of each merge); the runs that contain the row's values are its timeline.
    Range: the trace events the scene covers, from the first to the last step matched by
    _scalar_align (single-number fields only, >= 2 shared numbers), plus one event before it (a
    trace may log a change one event early); not after it (the scene may end before the next change).
    Rule: if the timeline holds two different lists inside that range, some value must move on screen
    during the scene: the scene fails only when no ArrayRow changes at all (a row that is only a
    source, e.g. the halves being merged, may stay fixed while another row fills). Per-step matching
    and field contents are too unreliable to judge each step or each row (a field can hold a new
    list of the same length from another sub-problem), so the rule only asks whether anything moves.
    """
    if not steps or "shown" not in steps[0]:
        return []
    idx = [a for a in _scalar_align(steps, events) if a is not None]
    if len(set(idx)) < 2:
        return []                      # matched to one trace event at most: the scene does not walk through changes
    lo, hi = max(min(idx) - 1, 0), max(idx)
    rows = {r for st in steps for r in st["shown"]}
    for r in rows:
        shown = [s["shown"][r] for s in steps if r in s["shown"]]
        if any(not _same(shown[0], v) for v in shown[1:]):
            return []                  # values move somewhere on screen (a source row may stay fixed)
    probs, seen = [], set()
    for st in steps:
        for row, vals in st["shown"].items():
            if row in seen:
                continue
            seen.add(row)
            shown = [s["shown"][row] for s in steps if row in s["shown"]]
            if any(not _same(shown[0], v) for v in shown[1:]):
                continue                                   # the row changes: fine
            for f in sorted({f for e in events for f in e if f not in ("seq", "kind")}):
                # the field's values in order; a run of same-length values is one list changing, a
                # value of another length in between starts another list (another part, a new call)
                runs, cur = [], []
                for j, e in enumerate(events):
                    v = e.get(f)
                    if not _scalar_list(v):
                        continue
                    if len(v) == len(vals):
                        cur.append((j, v))
                    elif cur:
                        runs.append(cur)
                        cur = []
                if cur:
                    runs.append(cur)
                mine = [r for r in runs if any(_same(vals, v) for _, v in r)]
                if not mine:
                    continue                               # not bound to this field
                inside = [(j, v) for r in mine for j, v in r if lo <= j <= hi]
                changes = [(j, v) for j, v in inside if not _same(v, inside[0][1])] if inside else []
                if changes:
                    j1, v1 = changes[-1]
                    probs.append(
                        f"{row} shows {vals} in every step, but in the trace steps this scene covers "
                        f"({lo + 1} '{events[lo]['kind']}' to {hi + 1} '{events[hi]['kind']}') the {f} changes from "
                        f"{inside[0][1]} to {v1} (trace step {j1 + 1} '{events[j1]['kind']}'). Changing colours "
                        f"does not move values: in the step that describes each change, move the values with "
                        f"copy_value(i, j) (a value goes to another cell or row, like a[j] = a[i]), swap(i, j), "
                        f"or set_value(i, value)")
                break
    return probs


def _seq_like(vals):
    """A trace list that behaves like a stack or a queue: from one event to the next it gains or loses at
    most one item, at one of its ends. A heap (a priority queue kept as an array) reorders its items,
    so a picture of it may legitimately show another order; it is not judged."""
    for a, b in zip(vals, vals[1:]):
        if a == b:
            continue
        if len(b) == len(a) + 1 and (b[:-1] == a or b[1:] == a):
            continue
        if len(b) == len(a) - 1 and (a[:-1] == b or a[1:] == b):
            continue
        return False
    return True


def _norm_name(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def seq_check(steps, events):
    """A stack or queue on screen must hold its items in an order the trace list it stands for has.
    Example (Queue Using Two Stacks): the trace moves C, then B, then A onto the out-stack. A scene that
    moves A first shows [A, B, C] where the trace has [C, B, A], and then dequeues A from the bottom of
    a stack.
    Binding: the field whose name matches the view's label (out-stack and out_stack), else the one
    field that holds one of the view's states (two items or more). Only a state with the same items as
    a field value in another order is flagged; other differences are left to the other checks."""
    views = {}
    for st in steps:
        for name, d in (st.get("seqs") or {}).items():
            views.setdefault(name, []).append((st["n"], d["items"], d.get("label", ""), d.get("kind", "")))
    if not views:
        return []
    fields = {}
    for f in {f for e in events for f in e if f not in ("seq", "kind")}:
        vals = [[str(x) for x in e[f]] for e in events
                if isinstance(e.get(f), list) and all(isinstance(x, (int, float, str)) and not isinstance(x, bool)
                                                      for x in e[f])]
        if any(len(v) >= 2 for v in vals) and _seq_like(vals):
            fields[f] = vals
    probs = []
    for name, states in sorted(views.items()):
        lab = _norm_name(states[0][2])
        bound = [f for f in fields if lab and (_norm_name(f) == lab or _norm_name(f) in lab or lab in _norm_name(f))]
        if len(bound) != 1:
            bound = [f for f in fields if any(len(s) >= 2 and s in fields[f] for _, s, _, _ in states)]
        if len(bound) != 1:
            continue
        f = bound[0]
        for n, s, label, kind in states:
            if len(s) < 2 or s in fields[f]:
                continue
            same = next((v for v in fields[f] if sorted(v) == sorted(s)), None)
            if same is None:
                continue
            what = f"the {kind} '{label}'" if label else f"a {kind or 'SequenceView'}"
            order = "front to back" if kind == "queue" else "bottom to top"
            rule = ("a queue adds at the back and removes from the front" if kind == "queue"
                    else "a stack adds and removes only at its top")
            probs.append(f"step {n}: {what} shows {s} ({order}), but the trace's {f} never holds these items "
                         f"in this order: it holds {same}. {rule.capitalize()}: push and pop one item per step "
                         f"in the order the trace does, so the picture shows {same} ({order})")
            break
    return probs


def flat_numbers(value, out):
    if isinstance(value, bool):
        return
    if isinstance(value, float) and not math.isfinite(value):
        return                       # infinity ("not reached yet", as in Dijkstra) is not a spoken number
    if isinstance(value, (int, float)):
        out.add(int(value))
        out.add(round(float(value), 6))      # "1.25" is said as one number
    elif isinstance(value, str):
        out.add(len(value))          # "a string of 6 brackets": its length, like a list's
        # a number written in a string is a number of the run: node "5", "push 7", the bits "1100"
        # (BST node ids are often strings; over past runs 54 of 114 numbers-check flags were such numbers)
        for m in re.findall(r"-?\d+(?:\.\d+)?", value):
            f = float(m)
            if f == int(f):
                out.add(int(f))
            out.add(round(f, 6))
    elif isinstance(value, (list, tuple)):
        out.add(len(value))          # "5 keys", "an array of 8": the count of a list is a trace number too
        for v in value:
            flat_numbers(v, out)
    elif isinstance(value, dict):
        for v in value.values():
            flat_numbers(v, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--tries", type=int, default=2)
    ap.add_argument("--model", default="Qwen/Qwen3-14B-AWQ")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    spec_dir = os.path.join(HERE, "specs", "binary_search")
    topic = TopicSpec(**load_json(os.path.join(spec_dir, "topic.json")))
    trace = executor.execute(topic.reference_impl, [r.model_dump() for r in topic.runs], os.path.join(a.out, "tmp"))
    run_input = next(r.input for r in topic.runs if r.name == RUN)
    prompt = read(os.path.join(HERE, "prompts", "prompt_code.txt"))
    for k, v in {"TOPIC": topic.topic, "GOAL": GOAL, "CLASS": CLASS, "RUN": RUN, "INPUT": json.dumps(run_input),
                 "TRACE_TABLE": trace_table(trace[RUN]), "API_CARD": api_card.card(),
                 "EXAMPLE_CODE": example_code(os.path.join(a.out, "tmp"))}.items():
        prompt = prompt.replace(f"<<{k}>>", v)
    assert "<<" not in prompt
    with open(os.path.join(a.out, "prompt.txt"), "w", encoding="utf-8") as f:
        f.write(prompt)
    allowed = set()
    flat_numbers(run_input, allowed)
    for e in trace[RUN]:
        flat_numbers({k: v for k, v in e.items() if k != "seq"}, allowed)

    url = os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8765/v1").rstrip("/") + "/chat/completions"
    summary = []
    for t in range(a.tries):
        tdir = os.path.join(a.out, f"try{t}")
        os.makedirs(tdir, exist_ok=True)
        print(f"try {t}: asking {a.model} ...", flush=True)
        t0 = time.time()
        r = requests.post(url, json={"model": a.model, "temperature": TEMPERATURE,
                                     "messages": [{"role": "user", "content": prompt}]}, timeout=3600)
        r.raise_for_status()
        out = r.json()
        msg, finish = out["choices"][0]["message"], out["choices"][0].get("finish_reason")
        content = msg.get("content") or ""
        thinking = msg.get("reasoning_content") or msg.get("reasoning") or ""
        secs = round(time.time() - t0, 1)
        with open(os.path.join(tdir, "answer.txt"), "w", encoding="utf-8") as f:
            f.write(content)
        with open(os.path.join(tdir, "thinking.txt"), "w", encoding="utf-8") as f:
            f.write(thinking)
        m = re.search(r"```python\s*(.*?)```", content, re.DOTALL)
        code = (m.group(1) if m else content).strip() + "\n"
        path = os.path.join(tdir, f"{CLASS}.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        res = {"try": t, "seconds": secs, "finish_reason": finish, "usage": out.get("usage", {}),
               "thinking_chars": len(thinking), "code_lines": code.count("\n")}
        res["static"] = static_check(code)
        rep = os.path.join(tdir, "preflight.json")
        env = dict(os.environ, PYTHONPATH=ROOT, CINELEARN_PREFLIGHT="1", CINELEARN_REPORT=rep)
        p = subprocess.run([sys.executable, "-m", "manim", "-ql", "--dry_run", path, CLASS, "--media_dir",
                            os.path.join(tdir, "media"), "--progress_bar", "none"],
                           cwd=ROOT, env=env, capture_output=True, text=True, errors="replace")
        if p.returncode != 0 or not os.path.exists(rep):
            tail = [l for l in p.stderr.strip().splitlines() if l.strip()][-6:]
            res["preflight"] = {"ok": False, "error": tail}
            res["numbers"] = ["not checked (preflight failed)"]
        else:
            report = load_json(rep)
            res["preflight"] = {"ok": not report["violations"], "violations": report["violations"],
                                "steps": len(report["steps"])}
            res["numbers"] = numbers_check([s["narration"] for s in report["steps"]], allowed)
            res["ops_warnings"], res["alignment"] = ops_check(report["steps"], trace[RUN])  # warning only
            res["narration"] = [s["narration"] for s in report["steps"]]
        res["passed"] = not res["static"] and res["preflight"]["ok"] and not res["numbers"]
        summary.append(res)
        print(json.dumps({k: v for k, v in res.items() if k != "narration"}, indent=1), flush=True)
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)
    passed = [s["try"] for s in summary if s["passed"]]
    print(f"\npassed tries: {passed if passed else 'none'}")


if __name__ == "__main__":
    main()
