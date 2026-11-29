"""Re-check and re-render the scene code of an earlier run with the CURRENT library (no model calls).

For every scene: the code that passed (or, for a failed scene, its last try) is checked again with
all checks of llm_video.check_scene; scenes that pass are rendered with voice and combined.
Use it after a library fix to see what the fix changes on the same model output.

    python -m cinelearn.rerender --src results/run1/counting_sort --out results/rerender/counting_sort
"""
import argparse
import json
import os
import shutil
import time

from cinelearn.llm_video import check_scene, render, write
from cinelearn.spec import TopicSpec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="result folder of one topic from llm_video")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    src = json.load(open(os.path.join(a.src, "report.json"), encoding="utf-8"))
    # the topic folder is the one holding spec/ (older reports have no "topic" key)
    prefix = next(d for d in sorted(os.listdir(a.src)) if os.path.isdir(os.path.join(a.src, d, "spec")))
    sdir, tdir = os.path.join(a.src, prefix), os.path.join(a.out, prefix)
    topic = TopicSpec(**json.load(open(os.path.join(sdir, "spec", "topic.json"), encoding="utf-8")))
    name = topic.topic
    trace = json.load(open(os.path.join(sdir, "spec", "trace.json"), encoding="utf-8"))
    shutil.copytree(os.path.join(sdir, "spec"), os.path.join(tdir, "spec"), dirs_exist_ok=True)
    outline = f"{prefix}_scene_outline.txt"          # combine_videos reads the scene count from it
    shutil.copy(os.path.join(sdir, outline), os.path.join(tdir, outline))
    report = {"topic": name, "rerendered_from": a.src, "scenes": {}}
    for sname, s in src.get("scenes", {}).items():
        n = int(sname[5:])
        ver = s.get("final") or f"v{len(s['tries']) - 1}"
        fname = f"{prefix}_{sname}_{ver}.py"
        code = open(os.path.join(sdir, sname, "code", fname), encoding="utf-8").read()
        write(os.path.join(tdir, sname, "code", fname), code)
        probs, info = check_scene(code, f"Scene{n}", topic, trace, os.path.join(a.out, "work", sname))
        failed = [k for k, v in probs.items() if v]
        report["scenes"][sname] = {"title": s.get("title"), "was": s["status"], "final": ver,
                                   "status": "failed" if failed else "ok", "failed_checks": failed,
                                   "problems": {k: v for k, v in probs.items() if v}}
        print(f"{sname}: was {s['status']:<17} now {'failed ' + ','.join(failed) if failed else 'ok'}", flush=True)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))
    render(tdir, prefix, report["scenes"])
    from cinelearn.combine import combine_videos
    combine_videos(a.out, name, partial=True)
    report["seconds"] = round(time.time() - t0, 1)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))
    print(f"done {report['seconds']} s", flush=True)


if __name__ == "__main__":
    main()
