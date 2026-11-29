"""Summarise one tagged run in results/<tag>/ (made by eval_runs/run_set.sh).

Usage: python eval_runs/summary.py <tag> [<tag> ...]    (several tags: one table per tag)
A scene passes when it passes all checks within the tries (status ok / ok_after_N_retry);
"rendered" counts scenes whose final video rendered.
"""
import json
import os
import sys
from collections import Counter

ROOT = os.environ.get("CL_RESULTS", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results"))


def summary(tag):
    base = os.path.join(ROOT, tag)
    tot = Counter()
    lines = [f"## {tag}", "", "| topic | scenes passed | first try | rendered | minutes | failed checks (all tries) |",
             "|---|---|---|---|---|---|"]
    topics = [l.split("\t")[0] for l in open(os.path.join(base, "topic_list.txt")).read().splitlines() if l]
    for t in topics:
        p = os.path.join(base, t, "report.json")
        if not os.path.exists(p):
            lines.append(f"| {t} | no report | | | | |")
            tot["no_report"] += 1
            continue
        r = json.load(open(p))
        sc = r.get("scenes", {})
        ok = [s for s in sc.values() if s["status"] != "failed"]
        first = [s for s in sc.values() if s["status"] == "ok"]
        rend = [s for s in sc.values() if s.get("render", {}).get("ok")]
        fails = Counter(k for s in sc.values() for tr in s["tries"] for k in tr["failed_checks"])
        lines.append(f"| {t} | {len(ok)}/{len(sc)} | {len(first)} | {len(rend)} | "
                     f"{round(r.get('seconds', 0) / 60, 1)} | {dict(fails)} |")
        tot.update({"pass": len(ok), "n": len(sc), "first": len(first), "rend": len(rend)})
        tot.update({f"check_{k}": v for k, v in fails.items()})
    lines += ["", f"total: {tot['pass']}/{tot['n']} scenes passed, {tot['first']} first try, "
                  f"{tot['rend']} rendered; topics without report: {tot['no_report']}",
              "failed checks: " + str({k[6:]: v for k, v in tot.items() if k.startswith('check_')}), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    print("\n".join(summary(t) for t in sys.argv[1:]))
