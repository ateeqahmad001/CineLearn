"""Prepare the 100-topic runs for grading, on a PC that has a copy of the results.

For every topic folder of a run it writes, into <review dir>/<slug>/:
  grid.png       12 frames spread evenly over the final video (4 x 3, 480 px wide each)
  narration.txt  what is said (pipeline: the combined .srt text; baseline: the '# SAY:' lines)
  auto.json      automatic numbers: plan ok, plan tries, scenes ok / planned, video seconds
and one <review dir>/auto.csv with the automatic numbers of all topics.

Usage: python eval_runs/grade_prep.py <local run dir> <review dir> <pipeline|baseline> <topics file>
"""
import csv
import glob
import json
import os
import re
import subprocess
import sys


def video_seconds(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return round(float(p.stdout.strip()), 1)
    except ValueError:
        return 0.0


def make_grid(video, out_png, secs):
    # 12 frames at the middle of 12 equal parts of the video, as two images of 6 (2 across x 3 down,
    # 480 px each, so 960 px wide: viewed at full size, small text stays readable)
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    fps = 12 / max(secs, 1)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", video, "-vf",
                    f"fps={fps:.6f},scale=480:-1,tile=2x3", "-frames:v", "2", "-start_number", "1",
                    out_png.replace(".png", "%d.png")], check=False)


def srt_text(path):
    lines = []
    for ln in open(path, encoding="utf-8", errors="replace").read().splitlines():
        ln = ln.strip()
        if not ln or ln.isdigit() or "-->" in ln:
            continue
        lines.append(ln)
    return "\n".join(lines)


def pipeline_topic(d):
    a = {"mode": "pipeline", "plan_ok": False, "plan_tries": 0, "scenes_planned": 0, "scenes_ok": 0,
         "scenes_rendered": 0}
    rp = os.path.join(d, "report.json")
    if os.path.exists(rp):
        r = json.load(open(rp, encoding="utf-8"))
        spec = r.get("topic_spec") or {}
        a["plan_tries"] = len(spec.get("attempts", []))
        scenes = r.get("scenes") if isinstance(r.get("scenes"), dict) else {}
        a["plan_ok"] = bool(scenes)
        a["scenes_planned"] = len(scenes)
        a["scenes_ok"] = sum(s.get("status", "").startswith("ok") for s in scenes.values())
        a["scenes_rendered"] = sum(bool((s.get("render") or {}).get("ok")) for s in scenes.values())
        a["seconds_total"] = r.get("seconds_total") or r.get("seconds")
    vids = sorted(glob.glob(os.path.join(d, "*", "*_combined*.mp4")))
    full = [v for v in vids if "_partial" not in v]
    video = (full or vids or [None])[0]
    narration = ""
    if video:
        srt = video[:-4] + ".srt"
        if os.path.exists(srt):
            narration = srt_text(srt)
    # the combined file is named *_partial even when every scene rendered, so judge by the scene counts
    a["video_complete"] = bool(video) and a["scenes_planned"] > 0 and a["scenes_rendered"] == a["scenes_planned"]
    return a, video, narration


def baseline_topic(d):
    a = {"mode": "baseline", "plan_ok": None, "plan_tries": None, "scenes_planned": None, "scenes_ok": None}
    rp = os.path.join(d, "report.json")
    r = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    a["status"] = r.get("status", "no report")
    a["render_tries"] = len(r.get("tries", []))
    a["seconds_total"] = r.get("seconds")
    video = None
    if r.get("final"):
        v = glob.glob(os.path.join(d, "media", "videos", f"baseline_{r['final']}", "*", "TopicVideo.mp4"))
        video = v[0] if v else None
    narration = ""
    if r.get("final"):
        # '# SAY: text', or '# SAY:' followed by comment lines: the narration is the comment block
        lines, on = [], False
        for ln in open(os.path.join(d, "code", f"baseline_{r['final']}.py"), encoding="utf-8").read().splitlines():
            s = ln.strip()
            if s.startswith("# SAY:"):
                on = True
                s = s[6:].strip()
            elif not (on and s.startswith("#")):
                on = False
                continue
            else:
                s = s.lstrip("#").strip()
            if s:
                lines.append(s.strip('"'))
        narration = "\n".join(lines)
    a["video_complete"] = video is not None
    return a, video, narration


def main():
    run_dir, review_dir, mode, new_file = sys.argv[1:5]
    new = {re.sub(r"[^a-z0-9]+", "_", t["theorem"].lower()).strip("_")
           for t in json.load(open(new_file, encoding="utf-8"))}
    rows = []
    for d in sorted(glob.glob(os.path.join(run_dir, "*", ""))):
        slug = os.path.basename(d.rstrip("/\\"))
        if slug in ("logs",):
            continue
        a, video, narration = (pipeline_topic if mode == "pipeline" else baseline_topic)(d)
        a.update(slug=slug, group="new" if slug in new else "old", video=bool(video))
        a["video_seconds"] = video_seconds(video) if video else 0.0
        out = os.path.join(review_dir, slug)
        os.makedirs(out, exist_ok=True)
        if video and a["video_seconds"] > 0:
            make_grid(video, os.path.join(out, "grid.png"), a["video_seconds"])
            a["video_path"] = os.path.relpath(video, run_dir)
        open(os.path.join(out, "narration.txt"), "w", encoding="utf-8").write(narration)
        json.dump(a, open(os.path.join(out, "auto.json"), "w"), indent=1)
        rows.append(a)
        print(f"{slug[:50]:50s} video={a['video']} {a['video_seconds']}s", flush=True)
    keys = sorted({k for r in rows for k in r})
    with open(os.path.join(review_dir, "auto.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} topics -> {review_dir}")


if __name__ == "__main__":
    main()
