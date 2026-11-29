"""Append one grade (the five TEA scores) to results/grades.jsonl.
A later grade for the same (run, slug) replaces the earlier one when results are summarized.

Usage: python eval_runs/add_grade.py <run> <slug> <acc> <flow> <rel> <layout> <consist> <correct_example yes|no|na> "<reason>"
"""
import json
import os
import math
import sys
import time

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", "grades.jsonl")
DIMS = ["accuracy_depth", "logical_flow", "visual_relevance", "element_layout", "visual_consistency"]

run, slug = sys.argv[1], sys.argv[2]
scores = [float(x) for x in sys.argv[3:8]]
assert all(s in (0, 0.25, 0.5, 0.75, 1) for s in scores), scores
overall = 0.0 if min(scores) == 0 else math.exp(sum(math.log(s) for s in scores) / 5)
row = {"run": run, "slug": slug, **dict(zip(DIMS, scores)), "overall": round(overall, 3),
       "correct_example": sys.argv[8], "reason": sys.argv[9], "graded": time.strftime("%Y-%m-%d %H:%M")}
with open(PATH, "a", encoding="utf-8") as f:
    f.write(json.dumps(row) + "\n")
print(f"{run}/{slug}: overall {row['overall']}")
