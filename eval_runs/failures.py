"""Why scenes failed in one tagged run: every problem of every try, and the last try of failed scenes.

Usage: python eval_runs/failures.py <tag> [topic_slug ...]
"""
import json
import os
import sys

ROOT = os.environ.get("CL_RESULTS", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results"))


def main(tag, topics):
    base = os.path.join(ROOT, tag)
    if not topics:
        topics = [l.split("\t")[0] for l in open(os.path.join(base, "topic_list.txt")).read().splitlines() if l]
    for t in topics:
        p = os.path.join(base, t, "report.json")
        if not os.path.exists(p):
            continue
        r = json.load(open(p))
        for n, s in r.get("scenes", {}).items():
            if not any(tr["failed_checks"] for tr in s["tries"]):
                continue
            print(f"## {t} {n} [{s['status']}] {s.get('title', '')}")
            for k, tr in enumerate(s["tries"]):
                for c, ps in tr.get("problems", {}).items():
                    for q in (ps if isinstance(ps, list) else [ps]):
                        if "skipped" in str(q):
                            continue
                        print(f"  try{k} {c}: {str(q)[:260]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
