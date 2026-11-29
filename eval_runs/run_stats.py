"""Compare result folders: per topic, the plan, scenes passed, scenes passed on the first try, which
checks failed (counted over every try), and which pictures the final scenes use.

Usage: python eval_runs/run_stats.py results/<tag> [<tag folder> ...]
"""
import glob
import json
import os
import re
import sys
from collections import Counter

PICTURES = ["ArrayRow", "GridView", "TreeView", "GraphView", "SequenceView", "HashTableView", "VarPanel",
            "Bullets", "Formula"]


def final_code(topic_dir, slug, n, final):
    paths = glob.glob(os.path.join(topic_dir, "*", f"scene{n}", "code", f"*_scene{n}_{final}.py"))
    return open(paths[0], encoding="utf-8").read() if paths else ""


def topic_stats(topic_dir):
    slug = os.path.basename(topic_dir.rstrip("/"))
    path = os.path.join(topic_dir, "report.json")
    if not os.path.exists(path):
        return {"slug": slug, "state": "no report (crashed or running)"}
    r = json.load(open(path, encoding="utf-8"))
    plan = r.get("topic_spec") or {}
    attempts = plan.get("attempts", [])
    plan_errs = [e for a in attempts for e in (a.get("errors") or [])]
    scenes = r.get("scenes") or {}
    if not isinstance(scenes, dict) or not scenes:
        return {"slug": slug, "state": f"plan failed after {len(attempts)} tries", "plan_errors": plan_errs}
    ok = first = 0
    fails = Counter()
    pics = Counter()
    for key, s in scenes.items():
        n = int(key.replace("scene", ""))
        if s.get("status", "").startswith("ok"):
            ok += 1
            first += s["status"] == "ok"
            code = final_code(topic_dir, slug, n, s.get("final", ""))
            for p in PICTURES:
                if re.search(rf"\b{p}\(", code):
                    pics[p] += 1
            if "set_parent(" in code:
                pics["forest set_parent"] += 1
            if re.search(r"ArrayRow\([^)]*label=", code):
                pics["ArrayRow label"] += 1
        for t in s.get("tries", []):
            fails.update(t.get("failed_checks", []))
    return {"slug": slug, "state": "ok", "plan_tries": len(attempts), "plan_errors": plan_errs,
            "scenes": len(scenes), "ok": ok, "first": first, "fails": dict(fails), "pictures": dict(pics)}


def main():
    for tag_dir in sys.argv[1:]:
        print(f"## {os.path.basename(tag_dir.rstrip('/'))}")
        tot = Counter()
        for topic_dir in sorted(glob.glob(os.path.join(tag_dir, "*", ""))):
            st = topic_stats(topic_dir)
            if st["state"] != "ok":
                print(f"  {st['slug'][:44]:44s} {st['state']}")
                for e in st.get("plan_errors", [])[:3]:
                    print(f"      plan: {str(e)[:150]}")
                tot["topics"] += 1
                continue
            tot.update(topics=1, videos=st["ok"] > 0, scenes=st["scenes"], ok=st["ok"], first=st["first"])
            tot.update({f"fail:{k}": v for k, v in st["fails"].items()})
            print(f"  {st['slug'][:44]:44s} {st['ok']}/{st['scenes']} ok, {st['first']} first try, "
                  f"plan tries {st['plan_tries']}; fails {st['fails']}; pictures {st['pictures']}")
            for e in st["plan_errors"][:3]:
                print(f"      plan: {str(e)[:150]}")
        fails = {k[5:]: v for k, v in tot.items() if k.startswith("fail:")}
        print(f"  TOTAL topics {tot['topics']}, with a video {tot['videos']}, scenes {tot['ok']}/{tot['scenes']}, "
              f"first try {tot['first']}; failed checks over all tries {fails}")


if __name__ == "__main__":
    main()
