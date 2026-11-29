"""Run the topic spec's reference_impl on every run input and collect trace events.

The code comes from an LLM, so: an AST allowlist first, then a separate isolated
Python process (-I) with a timeout, in a temp dir under the output folder.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile

ALLOWED_IMPORTS = {"math", "collections", "heapq", "itertools", "functools"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "getattr",
                   "setattr", "delattr", "vars", "input", "breakpoint", "exit", "quit", "help"}
TIMEOUT_S = 10
MAX_EVENTS = 200

RUNNER = r'''
import copy, json, sys
import math, collections, heapq, itertools, functools
def plain(v):
    # a set or tuple in an event becomes a list (a set sorted), so small Python habits do not fail the plan
    if isinstance(v, (set, frozenset)):
        try:
            return [plain(x) for x in sorted(v)]
        except TypeError:
            return [plain(x) for x in sorted(v, key=repr)]
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    return v
class Trace:
    def __init__(self):
        self.events = []
    def emit(self, kind, **fields):
        for bad in ("kind", "seq"):
            if bad in fields:
                raise ValueError(f"trace.emit: '{bad}' is reserved, use another field name")
        # copy now: the reference code may change a list after emitting it (e.g. sorting in place)
        self.events.append({"seq": len(self.events), "kind": kind,
                            **{k: plain(copy.deepcopy(v)) for k, v in fields.items()}})
src = open(sys.argv[1], encoding="utf-8").read()
runs = json.load(open(sys.argv[2], encoding="utf-8"))
# the allowed modules are there even if the code forgets to import one
ns = {"math": math, "collections": collections, "heapq": heapq, "itertools": itertools, "functools": functools}
exec(compile(src, "reference_impl", "exec"), ns)
out = {}
for r in runs:
    t = Trace()
    ns["run"](r["input"], t)
    out[r["name"]] = t.events
print(json.dumps(out))
'''


class ExecError(Exception):
    pass


def check_ast(src: str):
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [f"reference_impl: syntax error line {e.lineno}: {e.msg}"]
    errs = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for m in mods:
                if m.split(".")[0] not in ALLOWED_IMPORTS:
                    errs.append(f"reference_impl line {node.lineno}: import of '{m}' not allowed (allowed: {sorted(ALLOWED_IMPORTS)})")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            errs.append(f"reference_impl line {node.lineno}: '{node.id}' not allowed")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            errs.append(f"reference_impl line {node.lineno}: attribute '{node.attr}' not allowed")
    runs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run"]
    if not runs or [a.arg for a in runs[0].args.args] != ["inp", "trace"]:
        errs.append("reference_impl: must define a top-level function run(inp, trace)")
    return errs + changing_list_problems(tree)


def _whole_names(expr):
    """Names used as a whole in an expression: dp, dp.copy(), [r[:] for r in dp], but not dp[i][w]
    (one cell of the table is not the table); dp[:] is the whole list."""
    inside = {id(n.value) for n in ast.walk(expr)
              if isinstance(n, ast.Subscript) and not isinstance(n.slice, ast.Slice)}   # dp[:] is a copy
    return {n.id for n in ast.walk(expr) if isinstance(n, ast.Name) and id(n) not in inside}


def changing_list_problems(tree):
    """A list the algorithm writes by index (dp[a] = ..., arr[i], arr[j] = ..., parent[x] = r) is the state
    the video shows, so the events must carry its current values. Without them the video can draw a
    dp table with values the algorithm never had, and no later check can see it. Flagged when the list
    (or a copy of it, like dp_display = [...dp...]) is missing from more than half of the events after
    it is created."""
    written, created, derived = set(), {}, {}
    stores = {}          # list name -> {(index, value)} of its index writes
    for node in ast.walk(tree):
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else [])
        for t in targets:
            if isinstance(t, ast.Name) and isinstance(node, ast.Assign):
                # a copy or a display form: dp_display = ['INF' if x == inf else str(x) for x in dp]
                derived.setdefault(t.id, set()).update(_whole_names(node.value))
            for sub in ast.walk(t):
                if isinstance(sub, ast.Subscript) and isinstance(sub.ctx, ast.Store):
                    base = sub.value
                    while isinstance(base, ast.Subscript):       # dp[i][w] = ...
                        base = base.value
                    if isinstance(base, ast.Name):
                        written.add(base.id)
                        if sub is t and getattr(node, "value", None) is not None:
                            stores.setdefault(base.id, set()).add((ast.dump(sub.slice), ast.dump(node.value)))
                elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    created[sub.id] = min(created.get(sub.id, node.lineno), node.lineno)
    # a mirror filled alongside counts as the same state: memo[k] = result; memo_list[k] = result
    # (a dict memo shown through the list memo_list)
    for x in written:
        for y in written:
            if x != y and stores.get(x, set()) & stores.get(y, set()):
                derived.setdefault(y, set()).add(x)
    emits = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "emit"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "trace"):
            names = {n for kw in node.keywords for n in _whole_names(kw.value)}
            # memo=memo_list.copy(): the field is named memo (but dp=dp[i][j] is one cell, not the table)
            names |= {kw.arg for kw in node.keywords if kw.arg and not (
                isinstance(kw.value, ast.Subscript) and not isinstance(kw.value.slice, ast.Slice))}
            if any(kw.arg is None for kw in node.keywords):
                continue                                          # trace.emit(..., **state): cannot tell
            emits.append((node.lineno, names))

    def carries(names, x):
        return x in names or any(x in derived.get(n, ()) for n in names)

    errs = []
    for x in sorted(written):
        after = [(line, names) for line, names in emits if line > created.get(x, 0)]
        missing = sorted(line for line, names in after if not carries(names, x))
        if len(after) >= 2 and len(missing) * 2 > len(after):
            errs.append(f"reference_impl: {x} is changed while the algorithm runs ({x}[...] = ...), but the "
                        f"trace.emit calls on lines {missing} leave it out. Add {x}={x} (as a list) to the events "
                        f"after {x} is created, so each event shows its current values and the video can show "
                        f"it change with the right numbers")
    return errs


def input_size_problems(runs, max_chars, code=""):
    """A list of distinct words in a run input is data the video draws: each word in one cell, one tree
    level per letter (a trie), one table entry. A word like 'apricot' gives a trie of 8 levels, more than
    a scene can draw (6), and no scene code can fix data that comes from the plan. A list where a word repeats ('union', 'union', ...) or with spaces ('enqueue 10') is a list of
    operations, which is told rather than drawn, so it is left alone; so is a word the code itself names
    (if op == "union"): an operation name, not data."""
    errs = []
    try:
        named = {n.value for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    except SyntaxError:
        named = set()

    def walk(v, where):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{where}.{k}")
            return
        if not isinstance(v, list):
            return
        words = [x for x in v if isinstance(x, str)]
        if words and len(words) == len(v) and len(set(words)) == len(words) and all(x.isalnum() for x in words):
            long = [x for x in words if len(x) > max_chars and x not in named]
            if long:
                errs.append(f"runs: {where} has {long}, longer than {max_chars} characters. A value in a list "
                            f"is drawn in one cell, one tree level per letter or one table entry, so it would "
                            f"not fit: use values of at most {max_chars} characters that show the same case. "
                            f"Pick other real, complete words of that length; do not cut a long word "
                            f"('{long[0][:max_chars]}' from '{long[0]}' means nothing to a viewer)")
        for x in v:
            if isinstance(x, (list, dict)):
                walk(x, where)

    for r in runs:
        walk(r["input"], f"run '{r['name']}' input")
    return errs


def _json_ok(v):
    if isinstance(v, (int, float, str, bool)) or v is None:
        return True
    if isinstance(v, list):
        return all(_json_ok(x) for x in v)
    return False


def execute(src: str, runs: list, work_dir: str) -> dict:
    """runs: [{"name", "input"}]. Returns {run_name: [events]} or raises ExecError."""
    errs = check_ast(src)
    if errs:
        raise ExecError(errs)
    os.makedirs(work_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        paths = {k: os.path.join(tmp, k) for k in ("impl.py", "runs.json", "runner.py")}
        with open(paths["impl.py"], "w", encoding="utf-8") as f:
            f.write(src)
        with open(paths["runs.json"], "w", encoding="utf-8") as f:
            json.dump(runs, f)
        with open(paths["runner.py"], "w", encoding="utf-8") as f:
            f.write(RUNNER)
        try:
            res = subprocess.run([sys.executable, "-I", paths["runner.py"], paths["impl.py"], paths["runs.json"]],
                                 cwd=tmp, capture_output=True, text=True, errors="replace", timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise ExecError([f"reference_impl: timed out after {TIMEOUT_S} s (infinite loop?)"])
    if res.returncode != 0:
        tail = "\n".join(res.stderr.strip().splitlines()[-15:])
        raise ExecError([f"reference_impl failed:\n{tail}"])
    trace = json.loads(res.stdout)
    errs = []
    for name, events in trace.items():
        if not events:
            errs.append(f"run '{name}': no events emitted")
        if len(events) > MAX_EVENTS:
            errs.append(f"run '{name}': {len(events)} events; max {MAX_EVENTS}")
        for e in events:
            for k, v in e.items():
                if not _json_ok(v):
                    errs.append(f"run '{name}' event {e['seq']} '{e['kind']}': field '{k}' is not a number, string, boolean or list"
                                + (" (it is a dict: emit a list, e.g. the values in a fixed order of the keys, "
                                   "and name that order in another field)" if isinstance(v, dict) else ""))
    if errs:
        raise ExecError(errs)
    return trace


def event_schema(trace: dict) -> dict:
    """{run: {kind: {"fields": [...], "count": n, "sample": first event}}} for prompts and logs."""
    out = {}
    for name, events in trace.items():
        kinds = {}
        for e in events:
            k = kinds.setdefault(e["kind"], {"fields": sorted(f for f in e if f not in ("seq", "kind")), "count": 0, "sample": e})
            k["count"] += 1
        out[name] = kinds
    return out
