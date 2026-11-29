""""No library" baseline: the model writes ONE Manim script for the whole topic
from the topic name and description only. No plan, no reference code, no trace, no checks, no API card.
The only help is the same retry budget as a pipeline scene (MAX_RETRIES = 2): if the script does not
render, the model gets the error and tries again. Narration is asked for as '# SAY:' comment lines,
so the narration text can be graded the same way as the pipeline's voiceover text.

Usage: python -m cinelearn.baseline --topic "<name>" --topics_file <json> --out <dir> --model <id>
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

from cinelearn import llm_plan

MAX_RETRIES = 2
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROMPT = """Write a Manim Community Edition (v0.18) Python script for an educational video that explains
the following data structures and algorithms topic to a student.

Topic: {topic}
Description: {description}

Requirements:
- One file, one class `TopicVideo(Scene)` with a `construct` method. Import only from manim (and the
  Python standard library).
- The video should be about 2 to 3 minutes long: introduce the idea, show the algorithm step by step on a
  small concrete example with animations, and end with a short summary (including the complexity).
- Before each part of the animation, write the narration a teacher would say as comment lines that start
  with `# SAY:` (one or more lines). These comments are the voiceover script.
- Keep all text and shapes inside the frame and do not let them overlap.

Answer with the complete script in one ```python code block."""

REPAIR = """The script failed to render. The error was:

{error}

Fix the problem and answer with the complete corrected script in one ```python code block."""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--topics_file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", required=True)
    a = ap.parse_args()
    t_start = time.time()
    description = {t["theorem"]: t["description"]
                   for t in json.load(open(a.topics_file, encoding="utf-8"))}[a.topic]
    client = llm_plan.Client(os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8765/v1"), a.model, guided=False)
    messages = [{"role": "user", "content": PROMPT.format(topic=a.topic, description=description)}]
    media = os.path.join(a.out, "media")
    report = {"topic": a.topic, "model": a.model, "mode": "baseline", "tries": [], "status": "failed"}
    for t in range(MAX_RETRIES + 1):
        res = client.chat(messages)
        write(os.path.join(a.out, "llm", f"try{t}_answer.txt"), res["content"])
        write(os.path.join(a.out, "llm", f"try{t}_thinking.txt"), res["reasoning"])
        m = re.search(r"```python\s*(.*?)```", res["content"], re.DOTALL)
        code = (m.group(1) if m else res["content"]).strip() + "\n"
        path = os.path.join(a.out, "code", f"baseline_v{t}.py")
        write(path, code)
        t0 = time.time()
        try:
            p = subprocess.run([sys.executable, "-m", "manim", "-qh", path, "TopicVideo", "--media_dir", media,
                                "--progress_bar", "none"], cwd=a.out, capture_output=True, text=True,
                               errors="replace", timeout=1200)
            ok, err = p.returncode == 0, p.stderr[-3000:]
        except subprocess.TimeoutExpired:
            ok, err = False, "rendering took longer than 20 minutes (timeout)"
        report["tries"].append({"render_ok": ok, "llm_seconds": res["seconds"],
                                "render_seconds": round(time.time() - t0, 1), "finish_reason": res["finish_reason"]})
        print(f"try {t}: render {'ok' if ok else 'FAILED'}", flush=True)
        if ok:
            report["status"] = "ok" if t == 0 else f"ok_after_{t}_retry"
            report["final"] = f"v{t}"
            say = [ln.split("# SAY:", 1)[1].strip() for ln in code.splitlines() if "# SAY:" in ln]
            write(os.path.join(a.out, "narration.txt"), "\n".join(say) + "\n")
            break
        write(os.path.join(a.out, "code", f"baseline_v{t}_error.log"), err)
        messages += [{"role": "assistant", "content": res["content"]},
                     {"role": "user", "content": REPAIR.format(error=err)}]
    report["seconds"] = round(time.time() - t_start, 1)
    write(os.path.join(a.out, "report.json"), json.dumps(report, indent=1))
    print(f"status {report['status']}  total {report['seconds']} s", flush=True)


if __name__ == "__main__":
    main()
