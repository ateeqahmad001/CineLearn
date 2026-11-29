"""Spec folder -> trace -> validated scenes -> compiled code -> preflight -> render -> combine.

    python -m cinelearn.run_spec --spec cinelearn/specs/binary_search --output_dir <dir> \
        [--quality h|l] [--scenes 1 3] [--no_render] [--silent] [--combine]

Output follows TEA's layout (<dir>/<topic>/sceneN/code/<topic>_sceneN_v0.py, media/, ...)
plus <dir>/<topic>/spec/ with the specs, trace.json and validation_log.json.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

from pydantic import ValidationError

from cinelearn import compile as cc
from cinelearn import executor
from cinelearn.spec import SceneSpec, SpecError, TopicSpec, expand_scene, pydantic_errors

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root


def file_prefix(topic: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", topic.lower())


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def manim(args, env_extra, log_path):
    env = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""), **env_extra)
    t0 = time.time()
    res = subprocess.run([sys.executable, "-m", "manim", *args, "--progress_bar", "none"],
                         cwd=ROOT, env=env, capture_output=True, text=True, errors="replace")
    if res.returncode != 0:
        write(log_path, res.stderr)
    return res.returncode == 0, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--output_dir", required=True)
    ap.add_argument("--quality", choices=["l", "h"], default="h")
    ap.add_argument("--scenes", nargs="+", type=int)
    ap.add_argument("--no_render", action="store_true", help="stop after preflight")
    ap.add_argument("--silent", action="store_true", help="render without TTS (layout checks only)")
    ap.add_argument("--combine", action="store_true", help="combine with TEA's combine_videos (needs -qh)")
    ap.add_argument("--combine_partial", action="store_true",
                    help="combine the scenes that rendered into <topic>_combined_partial.mp4 (needs -qh)")
    ap.add_argument("--skip_missing", action="store_true",
                    help="drop scenes without a sceneN.json (failed in planning) and renumber the rest 1..k")
    a = ap.parse_args()

    log = {"spec": a.spec, "errors": [], "scenes": {}}
    # 1. topic spec
    try:
        topic = TopicSpec(**load_json(os.path.join(a.spec, "topic.json")))
    except ValidationError as e:
        sys.exit("\n".join(pydantic_errors(e, "topic.json")))
    prefix = file_prefix(topic.topic)
    tdir = os.path.join(a.output_dir, prefix)
    sdir = os.path.join(tdir, "spec")
    os.makedirs(sdir, exist_ok=True)
    shutil.copy(os.path.join(a.spec, "topic.json"), sdir)

    # Scene files are read by their original number; with --skip_missing the present
    # scenes are renumbered 1..k (TEA's combine expects scenes 1..k without gaps).
    source_n = {s.n: s.n for s in topic.scenes}
    if a.skip_missing:
        present = [s for s in topic.scenes if os.path.exists(os.path.join(a.spec, f"scene{s.n}.json"))]
        dropped = [s.n for s in topic.scenes if s not in present]
        source_n = {new: s.n for new, s in enumerate(present, 1)}
        topic = topic.model_copy(update={"scenes": [s.model_copy(update={"n": new}) for new, s in enumerate(present, 1)]})
        log["renumbered"] = {f"scene{new}": f"scene{old}" for new, old in source_n.items()}
        log["dropped"] = dropped
        print(f"skip_missing: dropped scenes {dropped}; renumbered {log['renumbered']}")

    # 2. trace by execution
    try:
        trace = executor.execute(topic.reference_impl, [r.model_dump() for r in topic.runs], os.path.join(tdir, "tmp"))
    except executor.ExecError as e:
        sys.exit("\n".join(e.args[0]))
    write(os.path.join(sdir, "trace.json"), json.dumps(trace, indent=1))
    write(os.path.join(sdir, "event_schema.json"), json.dumps(executor.event_schema(trace), indent=1))
    print(f"trace: " + ", ".join(f"{k}: {len(v)} events" for k, v in trace.items()))

    # 3. validate + expand + compile every scene
    scenes = [s for s in topic.scenes if not a.scenes or s.n in a.scenes]
    expanded = {}
    for entry in topic.scenes:   # expand all scenes, so pointer colours are video-wide
        if entry.mode != "library":
            log["errors"].append(f"scene {entry.n}: mode '{entry.mode}' not supported in the slice")
            continue
        path = os.path.join(a.spec, f"scene{source_n[entry.n]}.json")
        raw = load_json(path)
        raw["n"] = entry.n
        write(os.path.join(sdir, f"scene{entry.n}.json"), json.dumps(raw, indent=1))
        try:
            scene = SceneSpec(**raw)
            comps, steps = expand_scene(scene, topic, trace)
        except ValidationError as e:
            log["errors"] += pydantic_errors(e, f"scene{entry.n}.json"); continue
        except SpecError as e:
            log["errors"] += e.errors; continue
        expanded[entry.n] = (scene, comps, steps, raw)

    # compile every formula once and read LaTeX's log (errors don't always fail the run)
    formulas = []
    for n, (_, comps, steps, _) in expanded.items():
        formulas += [c["args"]["latex"] for c in comps if c["type"] == "Formula"]
        formulas += [o["args"]["latex"] for st in steps for beat in st["beats"] for o in beat
                     if o["do"] == "transform_to"]
    if formulas:
        from cinelearn.lib.latex import check_formulas
        log["errors"] += check_formulas(formulas, os.path.join(tdir, "tmp"))
        print(f"latex check: {len(set(formulas))} formulas")
    pointers = cc.pointer_order([expanded[n][1] for n in sorted(expanded)])
    compiled = {}
    for entry in scenes:
        if entry.n not in expanded:
            continue
        scene, comps, steps, raw = expanded[entry.n]
        code = cc.compile_scene(entry.n, scene.title, scene.layout, comps, steps, f"spec/scene{entry.n}.json", pointers)
        cdir = os.path.join(tdir, f"scene{entry.n}", "code")
        code_path = os.path.join(cdir, f"{prefix}_scene{entry.n}_v0.py")
        write(code_path, code)
        write(os.path.join(tdir, f"scene{entry.n}", f"{prefix}_scene{entry.n}_implementation_plan.txt"), cc.tea_plan(entry.n, raw))
        compiled[entry.n] = code_path
        log["scenes"][entry.n] = {"steps": len(steps), "beats": sum(len(s["beats"]) for s in steps),
                                  "words": sum(len(s["narration"].split()) for s in steps)}
    write(os.path.join(tdir, f"{prefix}_scene_outline.txt"), cc.tea_outline(topic))
    if log["errors"]:
        write(os.path.join(sdir, "validation_log.json"), json.dumps(log, indent=1))
        sys.exit("validation failed:\n  " + "\n  ".join(log["errors"]))
    print(f"compiled scenes {sorted(compiled)}")

    # 4. preflight: dry run, no TTS, layout report
    media = os.path.join(tdir, "media")
    for n, code_path in compiled.items():
        rep = os.path.join(tdir, f"scene{n}", "preflight.json")
        ok, dt = manim(["-ql", "--dry_run", code_path, f"Scene{n}", "--media_dir", media],
                       {"CINELEARN_PREFLIGHT": "1", "CINELEARN_REPORT": rep},
                       os.path.join(os.path.dirname(code_path), f"{prefix}_scene{n}_v0_preflight_error.log"))
        report = load_json(rep) if ok and os.path.exists(rep) else {"violations": ["preflight run failed"], "warnings": []}
        log["scenes"][n]["preflight"] = {"ok": ok and not report["violations"], "violations": report["violations"],
                                         "warnings": report["warnings"], "seconds": round(dt, 1)}
        print(f"preflight scene {n}: {'ok' if log['scenes'][n]['preflight']['ok'] else 'FAILED'} ({dt:.0f} s) "
              f"{report['violations'][:3]}")
    write(os.path.join(sdir, "validation_log.json"), json.dumps(log, indent=1))
    if not all(s["preflight"]["ok"] for s in log["scenes"].values()):
        sys.exit("preflight failed; see validation_log.json")
    if a.no_render:
        return

    # 5. render (same media layout as TEA's render_scene)
    env = {"CINELEARN_PREFLIGHT": "1"} if a.silent else {}
    for n, code_path in compiled.items():
        scene_dir = os.path.join(tdir, f"scene{n}")
        ok, dt = manim([f"-q{a.quality}", code_path, f"Scene{n}", "--media_dir", media], env,
                       os.path.join(os.path.dirname(code_path), f"{prefix}_scene{n}_v0_error.log"))
        log["scenes"][n]["render"] = {"ok": ok, "seconds": round(dt, 1)}
        if ok:
            write(os.path.join(scene_dir, "succ_rendered.txt"), "")
        print(f"render scene {n}: {'ok' if ok else 'FAILED'} ({dt:.0f} s)")
    write(os.path.join(sdir, "validation_log.json"), json.dumps(log, indent=1))

    # 6. combine (code taken from TEA, cinelearn/combine.py)
    if a.combine or a.combine_partial:
        from cinelearn.combine import combine_videos
        if a.combine:
            combine_videos(a.output_dir, topic.topic)
        if a.combine_partial:
            combine_videos(a.output_dir, topic.topic, partial=True)


if __name__ == "__main__":
    main()
