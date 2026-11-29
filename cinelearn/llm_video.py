"""A whole video planned and coded by the LLM, using only the cinelearn library.

    python -m cinelearn.llm_video --topic "Binary Search" --out results/binary_search [--no_render]

1. topic.json: prompt A (llm_plan), guided JSON, schema + executed reference code, <= 2 repairs
2. per scene: the LLM writes SceneN.py (prompt_video_scene.txt); checks: static, preflight,
   numbers, LaTeX; op numbers (llm_code) are reported as warnings only; <= 2 retries with the previous code + errors
3. render the scenes that passed at -qh with voice; combine them with partial=True
Writes TEA's layout under <out>/<topic>/ plus <out>/llm/ (prompts, answers, thinking) and
<out>/report.json (per scene: tries, failed checks per try, final status).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

from pydantic import ValidationError

from cinelearn import api_card, executor, llm_code, llm_plan, registry, result_check
from cinelearn import compile as cc
from cinelearn.spec import TopicSpec, pydantic_errors

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAX_RETRIES = 2


def file_prefix(topic):
    return re.sub(r"[^a-z0-9_]+", "_", topic.lower())


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def plan_topic(client, topic_name, description, out, llm_dir):
    """Prompt A with guided JSON; returns (topic, topic_obj, trace, log) or raises SystemExit."""
    components = api_card.plan_components()
    ex_dir = os.path.join(HERE, "prompts", "example")
    prompt = llm_plan.fill(llm_plan.read(os.path.join(HERE, "prompts", "prompt_topic.txt")), TOPIC=topic_name,
                           DESCRIPTION=description, COMPONENTS=components,
                           EXAMPLE_TOPIC=llm_plan.read(os.path.join(ex_dir, "topic.json")).strip())
    state = {}

    def validate(obj):
        try:
            topic = TopicSpec(**obj)
        except ValidationError as e:
            return pydantic_errors(e, "topic")
        except TypeError:
            return ["the JSON must be an object"]
        errs = []
        if topic.topic != topic_name:
            errs.append(f"topic: must be exactly {topic_name!r}")
        if [s.n for s in topic.scenes] != list(range(1, len(topic.scenes) + 1)):
            errs.append("scenes: n must be 1, 2, 3, ... in order")
        runs = [r.model_dump() for r in topic.runs]
        errs += executor.input_size_problems(runs, registry.LIMITS["cell_chars"], topic.reference_impl)
        try:
            state["trace"] = executor.execute(topic.reference_impl, runs, os.path.join(out, "tmp"))
        except executor.ExecError as e:
            errs += e.args[0]
        state["topic"] = topic
        if not errs:
            # does the code compute the right answer? (only for an otherwise valid plan: no wasted calls)
            # a mismatch is an error on every try, the last one too, so wrong reference code never
            # reaches a video
            res_errs, notes = result_check.result_problems(client, topic_name, description, runs, state["trace"])
            log.setdefault("result_check", []).append(notes)
            errs += res_errs
        return errs

    log = {"attempts": []}
    obj = llm_plan.run_spec_loop(client, prompt, validate, TopicSpec.model_json_schema(), "topic", llm_dir, log)
    if obj is None:
        return None, None, None, log
    return state["topic"], obj, state["trace"], log


def scene_prompt(topic, entry, trace, example):
    runs = []
    for r in topic.runs:
        runs.append(f'Run "{r.name}", input: {json.dumps(r.input)}\n{llm_code.trace_table(trace[r.name])}')
    scene_list = "\n".join(f"{s.n}. {s.title}: {s.goal}" for s in topic.scenes)
    values = {"TOPIC": topic.topic, "SCENE_LIST": scene_list, "N": str(entry.n), "SCENE_TITLE": entry.title,
              "SCENE_GOAL": entry.goal, "SCENE_CHECKLIST": ", ".join(entry.checklist) or "-",
              "CLASS": f"Scene{entry.n}", "RUNS": "\n\n".join(runs), "API_CARD": api_card.card(auto=True),
              "EXAMPLE_CODE": example}
    return llm_plan.fill(llm_plan.read(os.path.join(HERE, "prompts", "prompt_video_scene.txt")), **values)


def check_scene(code, cls, topic, trace, work_dir):
    """All checks for one scene file. Returns (problems by check, info)."""
    from cinelearn.lib.latex import check_formulas
    probs = {"static": llm_code.static_check(code, cls)}
    path = os.path.join(work_dir, f"{cls}.py")
    write(path, code)
    report, err = (None, ["skipped: static check failed"]) if probs["static"] else llm_code.preflight(path, cls, work_dir)
    info = {}
    if report is None:
        probs["preflight"] = err
        return probs, info
    probs["preflight"] = report["violations"]
    if report.get("beat_conflicts"):
        info["beat_conflicts"] = report["beat_conflicts"]
    allowed = set()
    for r in topic.runs:
        llm_code.flat_numbers(r.input, allowed)
        for e in trace[r.name]:
            llm_code.flat_numbers({k: v for k, v in e.items() if k != "seq"}, allowed)
    narr = [s["narration"] for s in report["steps"]]
    probs["numbers"] = llm_code.numbers_check(narr, allowed)
    # a comparison or a sum said with two numbers must be true ("9 is less than 4")
    probs["facts"] = llm_code.facts_check(narr)
    # op numbers: use the run the scene fits best (fewest problems, then most aligned steps)
    best = None
    for r in topic.runs:
        p, align = llm_code.ops_check(report["steps"], trace[r.name])
        key = (len(p), -sum(a is not None for a in align))
        if best is None or key < best[0]:
            best = (key, r.name, p, align)
    # op numbers: a warning only (no general way to know whether a field is an index or a value,
    # or whether an event shows the state before or after a move)
    info["ops_warnings"] = best[2]
    # shown state: an ArrayRow that stands for a trace list must show its values (a failed check)
    probs["shown"] = (llm_code.shown_check(report["steps"], trace[best[1]])
                      + llm_code.grid_check(report["steps"], trace[best[1]])
                      + llm_code.seq_check(report["steps"], trace[best[1]]))
    # input data the narration talks about must be on screen
    probs["inputs"] = llm_code.inputs_check(report["steps"], [(r.name, r.input) for r in topic.runs])
    try:
        formulas = llm_code.formula_strings(code)
    except SyntaxError:
        formulas = []
    probs["latex"] = check_formulas(formulas, os.path.join(work_dir, "latex")) if formulas else []
    info.update({"steps": len(report["steps"]), "run": best[1], "alignment": best[3], "narration": narr})
    return probs, info


def code_scenes(client, topic, trace, out, tdir, prefix, llm_dir, example, only=None):
    """only: scene numbers to code (None = all); the prompt still lists every scene of the plan."""
    reports = {}
    repair = ("Your code did not pass these checks. Fix exactly these problems and keep everything else:\n\n"
              "<<ERRORS>>\n\nReturn the complete corrected file in one ```python block. No explanation.")
    for entry in topic.scenes:
        if only is not None and entry.n not in only:
            continue
        n, cls = entry.n, f"Scene{entry.n}"
        code_dir = os.path.join(tdir, f"scene{n}", "code")
        prompt = scene_prompt(topic, entry, trace, example)
        write(os.path.join(llm_dir, f"scene{n}_prompt.txt"), prompt)
        messages = [{"role": "user", "content": prompt}]
        rep = reports[f"scene{n}"] = {"title": entry.title, "tries": [], "status": "failed"}
        print(f"scene {n} ({entry.title})", flush=True)
        for t in range(MAX_RETRIES + 1):
            res = client.chat(messages)
            write(os.path.join(llm_dir, f"scene{n}_try{t}_answer.txt"), res["content"])
            write(os.path.join(llm_dir, f"scene{n}_try{t}_thinking.txt"), res["reasoning"])
            m = re.search(r"```python\s*(.*?)```", res["content"], re.DOTALL)
            code = (m.group(1) if m else res["content"]).strip() + "\n"
            write(os.path.join(code_dir, f"{prefix}_scene{n}_v{t}.py"), code)
            probs, info = check_scene(code, cls, topic, trace, os.path.join(out, "work", f"scene{n}_try{t}"))
            failed = [k for k, v in probs.items() if v]
            split = None
            if failed == ["preflight"] and info.get("beat_conflicts") and all(
                    "change the same element in one self.beat" in p for p in probs["preflight"]):
                # the only problem is ops that clash in one beat: split those beats in the code and
                # check again, instead of spending a model retry on a mechanical fix
                code2, k = llm_code.split_beats(code, info["beat_conflicts"])
                if code2 is not None:
                    probs2, info2 = check_scene(code2, cls, topic, trace,
                                                os.path.join(out, "work", f"scene{n}_try{t}_split"))
                    failed2 = [x for x, v in probs2.items() if v]
                    split = {"beats_split": k, "failed_checks_after": failed2}
                    print(f"  try {t}: split {k} beat(s) with clashing ops: "
                          f"{'ok' if not failed2 else 'still failed ' + ', '.join(failed2)}", flush=True)
                    if not failed2:
                        write(os.path.join(code_dir, f"{prefix}_scene{n}_v{t}_before_split.py"), code)
                        write(os.path.join(code_dir, f"{prefix}_scene{n}_v{t}.py"), code2)
                        code, probs, info, failed = code2, probs2, info2, failed2
            rep["tries"].append({"failed_checks": failed, "problems": probs, "seconds": res["seconds"],
                                 "finish_reason": res["finish_reason"], "thinking_chars": len(res["reasoning"]),
                                 **({"auto_split": split} if split else {}),
                                 **{k: v for k, v in info.items() if k != "narration"}})
            warn = len(info.get("ops_warnings", []))
            print(f"  try {t}: {'ok' if not failed else 'failed ' + ', '.join(failed)} ({res['seconds']} s)"
                  + (f", {warn} op-number warning(s)" if warn else ""), flush=True)
            if not failed:
                rep.update({"status": "ok" if t == 0 else f"ok_after_{t}_retry", "final": f"v{t}",
                            "narration": info["narration"], "run": info["run"]})
                break
            errors = [f"[{k}] {e}" for k in failed for e in probs[k]][:20]
            messages += [{"role": "assistant", "content": res["content"]},
                         {"role": "user", "content": repair.replace("<<ERRORS>>", "\n".join(errors))}]
    return reports


def render(tdir, prefix, reports):
    media = os.path.join(tdir, "media")
    for name, rep in reports.items():
        if rep["status"] == "failed":
            continue
        n = int(name[5:])
        path = os.path.join(tdir, name, "code", f"{prefix}_{name}_{rep['final']}.py")
        t0 = time.time()
        p = subprocess.run([sys.executable, "-m", "manim", "-qh", path, f"Scene{n}", "--media_dir", media,
                            "--progress_bar", "none"], cwd=ROOT, env=dict(os.environ, PYTHONPATH=ROOT),
                           capture_output=True, text=True, errors="replace")
        rep["render"] = {"ok": p.returncode == 0, "seconds": round(time.time() - t0, 1)}
        if p.returncode == 0:
            write(os.path.join(tdir, name, "succ_rendered.txt"), "")
        else:
            write(os.path.join(tdir, name, "code", f"{prefix}_{name}_{rep['final']}_error.log"), p.stderr)
        print(f"render {name}: {'ok' if p.returncode == 0 else 'FAILED'} ({rep['render']['seconds']} s)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--topics_file", default=os.path.join(ROOT, "eval_runs", "topics_100.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-14B-AWQ")
    ap.add_argument("--no_render", action="store_true")
    ap.add_argument("--reuse_spec", help="folder with topic.json + trace.json from an earlier run: skip prompt A, "
                                         "so only the scene code is written by this model")
    a = ap.parse_args()
    t_start = time.time()
    description = {t["theorem"]: t["description"] for t in json.load(open(a.topics_file, encoding="utf-8"))}[a.topic]
    llm_dir = os.path.join(a.out, "llm")
    os.makedirs(llm_dir, exist_ok=True)
    client = llm_plan.Client(os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8765/v1"), a.model, guided=True)
    report = {"topic": a.topic, "model": a.model, "max_retries": MAX_RETRIES}

    if a.reuse_spec:
        print(f"topic spec reused from {a.reuse_spec}", flush=True)
        topic_obj = json.load(open(os.path.join(a.reuse_spec, "topic.json"), encoding="utf-8"))
        trace = json.load(open(os.path.join(a.reuse_spec, "trace.json"), encoding="utf-8"))
        topic, log_a = TopicSpec(**topic_obj), {"reused": a.reuse_spec}
        if topic.topic != a.topic:
            raise SystemExit(f"--reuse_spec is for topic {topic.topic!r}, not {a.topic!r}")
    else:
        print("topic spec (prompt A, guided JSON)", flush=True)
        topic, topic_obj, trace, log_a = plan_topic(client, a.topic, description, a.out, llm_dir)
    report["topic_spec"] = log_a
    if topic is None:
        write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))
        raise SystemExit("topic spec failed after repairs; see report.json")
    prefix = file_prefix(topic.topic)
    tdir = os.path.join(a.out, prefix)
    write(os.path.join(tdir, "spec", "topic.json"), json.dumps(topic_obj, indent=1))
    write(os.path.join(tdir, "spec", "trace.json"), json.dumps(trace, indent=1))
    write(os.path.join(tdir, f"{prefix}_scene_outline.txt"), cc.tea_outline(topic))
    print("runs: " + ", ".join(f"{k} ({len(v)} events)" for k, v in trace.items()), flush=True)

    example = llm_code.example_code(os.path.join(a.out, "tmp"), auto=True)
    report["scenes"] = code_scenes(client, topic, trace, a.out, tdir, prefix, llm_dir, example)
    report["planning_seconds"] = round(time.time() - t_start, 1)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))

    if not a.no_render:
        render(tdir, prefix, report["scenes"])
        from cinelearn.combine import combine_videos
        combine_videos(a.out, topic.topic, partial=True)
    report["seconds"] = round(time.time() - t_start, 1)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))

    print(f"\n{'scene':<7} {'tries':>5} {'status':<16} {'render':<7} failed checks per try")
    for name, rep in report["scenes"].items():
        per_try = " | ".join(",".join(t["failed_checks"]) or "-" for t in rep["tries"])
        rnd = rep.get("render", {}).get("ok")
        print(f"{name:<7} {len(rep['tries']):>5} {rep['status']:<16} {'-' if rnd is None else 'ok' if rnd else 'FAIL':<7} {per_try}")
    print(f"total {report['seconds']} s (planning + coding {report['planning_seconds']} s)")


if __name__ == "__main__":
    main()
