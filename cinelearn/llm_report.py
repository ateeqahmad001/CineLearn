"""Summarise several llm_plan runs and pick the best one to render.

    python -m cinelearn.llm_report results/plan1 results/plan2 ...

Errors are classified again here from their messages (the tags stored in llm_log.json are
too coarse and are ignored). A mistake is counted once per attempt even
if it produced several messages, and per spec we note whether it was present on the first
try or introduced by a repair.

Best run = all specs valid first, then fewest failed specs, then fewest repair rounds.
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict

# (category, patterns) in priority order; the first match wins.
CATEGORIES = [
    ("json", [r"not valid JSON", r"no JSON object", r"cut off at max_tokens"]),
    ("code: disallowed", [r"reference_impl line", r"must define a top-level", r"syntax error"]),
    ("code: run failed", [r"reference_impl failed", r"timed out", r"no events emitted", r"is reserved", r"events; max"]),
    ("N1 placeholder left", [r"must be exactly one event field name"]),
    ("N2 literal number", [r"literal number"]),
    ("N3 too few steps", [r"step\(s\) after expanding walks; at least"]),
    ("N4 same sentence", [r"is spoken \d+ times"]),
    ("narration", [r"narration"]),
    ("latex", [r"LaTeX"]),
    ("same element in one beat", [r"same element"]),
    ("shown too late", [r"not shown yet"]),
    ("slot used twice", [r"already used"]),
    ("slot not in layout", [r"not in layout"]),
    ("set_state given a range", [r"set_state: (missing arg 'i'|unknown arg '(lo|hi)')"]),
    ("unknown op", [r"has no op"]),
    ("placeholder misuse", [r"placeholder in", r"is not a field of event", r"never occurs in run", r"not in trace"]),
    ("bad $run reference", [r"bad reference", r"no key"]),
    ("arg name/type", [r"missing arg", r"unknown arg", r"must be (int|str|scalar|state|bool|list|str_list)"]),
    ("content limit", [r"more than \d+ words", r"longer than", r"outside \d", r"not declared in pointers",
                       r"not in names", r"items; allowed", r"entries", r"at most \d+ pointers", r"steps after expanding"]),
    ("topic rules", [r"topic: must be exactly", r"mode must be", r"n must be"]),
    ("schema", [r"Field required", r"Extra inputs", r"Input should", r"String should", r"List should", r"Dictionary"]),
]


def category(err):
    for name, pats in CATEGORIES:
        if any(re.search(p, err) for p in pats):
            return name
    return "other"


def load(run_dir):
    with open(os.path.join(run_dir, "llm_log.json"), encoding="utf-8") as f:
        return json.load(f)


def main(dirs):
    rows = []
    # per category: specs where it appeared on the first try / was introduced by a repair / was still there at the end
    first_try, introduced, unresolved = Counter(), Counter(), Counter()
    examples = {}
    for d in dirs:
        if not os.path.exists(os.path.join(d, "llm_log.json")):
            print(f"{d}: no llm_log.json (run not finished?)")
            continue
        run = os.path.basename(os.path.normpath(d))
        log = load(d)
        specs = log["specs"]
        st = Counter(s["status"] for s in specs.values())
        for name, s in specs.items():
            seen = set()
            cats_per_try = [{category(e) for e in at["errors"]} for at in s["attempts"]]
            for k, at in enumerate(s["attempts"]):
                for e in at["errors"]:
                    examples.setdefault(category(e), f"{run} {name} try{k}: {e[:150]}")
            for k, cats in enumerate(cats_per_try):
                for c in cats - seen:
                    (first_try if k == 0 else introduced)[c] += 1
                seen |= cats
            if s["status"] == "failed":
                for c in cats_per_try[-1]:
                    unresolved[c] += 1
        rows.append({"run": run, "dir": d, "scenes": sum(1 for k in specs if k.startswith("scene")),
                     "specs": len(specs), "first": st["valid_first_try"],
                     "after": sum(v for k, v in st.items() if k.startswith("valid_after")),
                     "failed": st["failed"], "rounds": sum(len(s["attempts"]) - 1 for s in specs.values()),
                     "seconds": log.get("seconds"), "complete": st["failed"] == 0 and "topic" in specs})

    print(f"{'run':<5} {'scenes':>6} {'specs':>5} {'1st try':>7} {'repair':>6} {'failed':>6} {'rounds':>6} {'time':>7}")
    for r in rows:
        print(f"{r['run']:<5} {r['scenes']:>6} {r['specs']:>5} {r['first']:>7} {r['after']:>6} {r['failed']:>6} "
              f"{r['rounds']:>6} {r['seconds']:>6}s")
    tot = {k: sum(r[k] for r in rows) for k in ("specs", "first", "after", "failed", "rounds")}
    print(f"{'all':<5} {'':>6} {tot['specs']:>5} {tot['first']:>7} {tot['after']:>6} {tot['failed']:>6} {tot['rounds']:>6}")

    cats = sorted(set(first_try) | set(introduced), key=lambda c: -(first_try[c] + introduced[c]))
    print("\nmistakes, counted in specs (one spec counts once per category):")
    print(f"  {'category':<26} {'1st try':>7} {'by repair':>9} {'unfixed':>7}   example")
    for c in cats:
        print(f"  {c:<26} {first_try[c]:>7} {introduced[c]:>9} {unresolved[c]:>7}   {examples[c]}")
    if rows:
        best = sorted(rows, key=lambda r: (not r["complete"], r["failed"], r["rounds"]))[0]
        print(f"\nbest run: {best['run']} ({best['dir']}), complete={best['complete']}")


if __name__ == "__main__":
    main(sys.argv[1:])
