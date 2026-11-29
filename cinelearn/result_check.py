"""Does the plan's reference implementation compute the right answer?

Every check of a scene compares the video with the trace, so a wrong reference implementation makes
a whole video wrong while every check passes. Real cases: a Heap Sort plan ended with
[3, 1, 4, 5, 6, 8] (an off-by-one heap size), a Floyd plan said a list without a cycle has one, and a
BFS plan emitted an `order` without the start node.

Two model calls per run, neither sees the code:
1. from the topic, the run input and the names of the fields of the run's last event, work out by hand
   the fields that hold the result;
2. where a field differs (after forgiving the form: a dict against the list of its values, '1' against
   1, a value against a one-item list), show both and ask whether the code's value is wrong or both
   agree (another form, another meaning of the field, another valid convention).
Only "code_wrong" becomes a plan error. Measured on 139 runs of past plans: stage 1 differed on 23,
stage 2 kept 15, among them all the real bugs above (Heap Sort, Floyd, BFS x3).
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor

EXPECT = """Topic: "{topic}". {desc}
A correct implementation of this algorithm is run on this input:
{inp}
Its last trace event has kind "{kind}" and these fields: {fields}.
Work out by hand what a CORRECT implementation must give for the fields that hold the algorithm's
result (the answer it computes, like the sorted array, the distances, whether a cycle exists, the
index found). Leave out counters, step numbers, indices of loops and other bookkeeping, and any field
whose value depends on implementation details. Answer with JSON only: {{"expected": {{"<field>": <value>, ...}}}}
(an empty object if no field holds a result)."""

JUDGE = """Topic: "{topic}". {desc}
Input of one run: {inp}
The reference implementation's last trace event is: {last}
A separate hand computation of the result gave: {exp}
Decide, for a CORRECT implementation of this algorithm on this input:
- "code_wrong": the event holds a wrong result (a wrong value, a missing or extra item, a wrong yes/no).
- "agree": both say the same thing in a different form, or the field means something else than the
  hand computation assumed (a count instead of a list, a step counter, a different but valid convention
  or tie-break), or the hand computation is the one that is wrong.
Check by working through the algorithm on the input. Answer with JSON only:
{{"verdict": "code_wrong" or "agree", "field": "<field>", "why": "<one sentence>"}}"""


def _ask(client, prompt):
    try:
        out = client.chat([{"role": "user", "content": prompt}])["content"] or ""
        return json.loads(re.search(r"\{.*\}", out, re.S).group(0))
    except Exception:           # no answer is no evidence: the check stays silent
        return None


def norm(v):
    """One form for values that mean the same: inf, 2.0 and 2, '3' and 3, 'true' and True."""
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        if v in (float("inf"), float("-inf")):
            return "inf" if v > 0 else "-inf"
        return int(v) if v == int(v) else round(v, 6)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("inf", "infinity", "float('inf')"):
            return "inf"
        if s in ("true", "false"):
            return s == "true"
        try:
            return norm(float(s))
        except ValueError:
            return v.strip()
    if isinstance(v, (list, tuple)):
        return [norm(x) for x in v]
    if isinstance(v, dict):
        return {str(k): norm(x) for k, x in v.items()}
    return v


def same(expected, actual):
    a, b = norm(expected), norm(actual)
    if a == b:
        return True
    if isinstance(a, dict) and isinstance(b, list):       # {'A': 0, 'B': 1} against [0, 1]
        return list(a.values()) == b
    if isinstance(b, dict) and isinstance(a, list):
        return list(b.values()) == a
    if isinstance(b, list) and len(b) == 1 and not isinstance(a, list):     # 1 against ['1']
        return b[0] == a
    if isinstance(a, list) and len(a) == 1 and not isinstance(b, list):
        return a[0] == b
    return False


def result_problems(client, topic, description, runs, trace):
    """runs: [{"name", "input"}]; trace: {name: [events]}. Returns (errors, notes): errors for runs
    whose result the judge calls wrong, notes for every comparison (for the log)."""
    jobs = []
    for r in runs:
        ev = trace.get(r["name"]) or []
        if not ev:
            continue
        last = ev[-1]
        fields = [k for k in last if k not in ("seq", "kind")]
        if fields:
            jobs.append((r, last, EXPECT.format(topic=topic, desc=description, inp=json.dumps(r["input"]),
                                                kind=last.get("kind"), fields=fields)))
    with ThreadPoolExecutor(max(1, len(jobs))) as ex:
        answers = list(ex.map(lambda j: _ask(client, j[2]), jobs))
    differ = []
    for (r, last, _), ans in zip(jobs, answers):
        exp = (ans or {}).get("expected")
        if not isinstance(exp, dict):
            continue
        diff = {k: v for k, v in exp.items() if k in last and not same(v, last[k])}
        if diff:
            differ.append((r, last, diff))
    judge = [JUDGE.format(topic=topic, desc=description, inp=json.dumps(r["input"]),
                          last=json.dumps(last, default=str), exp=json.dumps(diff, default=str))
             for r, last, diff in differ]
    with ThreadPoolExecutor(max(1, len(judge))) as ex:
        verdicts = list(ex.map(lambda p: _ask(client, p), judge))
    errs, notes = [], []
    for (r, last, diff), v in zip(differ, verdicts):
        verdict = (v or {}).get("verdict")
        notes.append({"run": r["name"], "expected": diff, "verdict": verdict, "why": (v or {}).get("why")})
        if verdict != "code_wrong":
            continue
        got = ", ".join(f"{k}={json.dumps(last[k], default=str)}" for k in diff)
        want = ", ".join(f"{k}={json.dumps(x, default=str)}" for k, x in diff.items())
        errs.append(f"reference_impl: run '{r['name']}' ends with {got}, but working the algorithm through by "
                    f"hand on this input gives {want} ({(v or {}).get('why', '')}). Run your code on this input "
                    f"in your head: if it is wrong, fix it (the video will show what it computes); if the field "
                    f"means something else, like a count or a step number, give it a name that says so")
    return errs, notes
