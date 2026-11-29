"""Ask the model again for the scenes that failed, keep the scenes that passed, and rebuild the video.

Works on a COPY: --src (a topic folder from llm_video or rerender, with report.json) is copied to --out
and only the copy is changed. The failed scenes get the same prompt, the same checks and the same
retries as in llm_video (code_scenes); a scene that still fails after all tries is asked again from
scratch, up to --rounds times (temperature 0.7, so each round is a new sample).

    python -m cinelearn.redo_scenes --src results/run1/bubble_sort --out results/redo/bubble_sort \
        --model Qwen/Qwen3-32B-AWQ
"""
import argparse
import json
import os
import shutil
import time

from cinelearn import llm_code, llm_plan
from cinelearn.llm_video import code_scenes, file_prefix, render, write
from cinelearn.spec import TopicSpec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--rounds", type=int, default=2)
    a = ap.parse_args()
    t0 = time.time()
    if os.path.exists(a.out):
        raise SystemExit(f"{a.out} exists; choose a new folder")
    # the old joined video is not copied: combine_videos never overwrites one, so the new scenes would be missing
    shutil.copytree(a.src, a.out, ignore=shutil.ignore_patterns("work", "tmp", "*_combined*.mp4", "*_combined*.srt"))
    report = json.load(open(os.path.join(a.out, "report.json"), encoding="utf-8"))
    prefix = next(d for d in sorted(os.listdir(a.out)) if os.path.isdir(os.path.join(a.out, d, "spec")))
    tdir = os.path.join(a.out, prefix)
    topic = TopicSpec(**json.load(open(os.path.join(tdir, "spec", "topic.json"), encoding="utf-8")))
    trace = json.load(open(os.path.join(tdir, "spec", "trace.json"), encoding="utf-8"))
    assert file_prefix(topic.topic) == prefix, (topic.topic, prefix)
    todo = [int(k[5:]) for k, s in report["scenes"].items() if s["status"] == "failed"]
    print(f"{topic.topic}: failed scenes {todo}", flush=True)
    client = llm_plan.Client(os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8765/v1"), a.model, guided=True)
    example = llm_code.example_code(os.path.join(a.out, "tmp"), auto=True)
    report["redo"] = {"from": a.src, "model": a.model, "rounds": {}}
    new = {}
    for r in range(1, a.rounds + 1):
        if not todo:
            break
        reps = code_scenes(client, topic, trace, a.out, tdir, prefix, os.path.join(a.out, "llm_redo", f"round{r}"),
                           example, only=todo)
        report["redo"]["rounds"][str(r)] = {k: {"status": v["status"],
                                                "failed_checks": [t["failed_checks"] for t in v["tries"]]}
                                            for k, v in reps.items()}
        for k, v in reps.items():
            if v["status"] != "failed":
                v["status"] = f"redo_round{r}_" + v["status"]
                new[k] = report["scenes"][k] = v
        todo = [n for n in todo if f"scene{n}" not in new]
        print(f"round {r}: fixed {sorted(new)}; still failing {todo}", flush=True)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))
    if new:
        render(tdir, prefix, new)
        from cinelearn.combine import combine_videos
        combine_videos(a.out, topic.topic, partial=True)
    report["redo"]["seconds"] = round(time.time() - t0, 1)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))
    print(f"done {report['redo']['seconds']} s; still failing {todo}", flush=True)


if __name__ == "__main__":
    main()
