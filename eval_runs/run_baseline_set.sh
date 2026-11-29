#!/bin/bash
# "No library" baseline for every topic of a topics file: the model writes one Manim script per topic.
# Results go to $CL_RESULTS/<tag>/<topic_slug>/ (CL_RESULTS defaults to ./results).
# Usage: CL_MODEL=<hf id> bash eval_runs/run_baseline_set.sh <tag> <topics_file>
CL=$(cd "$(dirname "$0")/.." && pwd)
cd "$CL"; export PYTHONPATH="$CL"   # LLM server: set OPENAI_API_BASE and OPENAI_API_KEY first
TAG=$1; TOPICS=$2
M=${CL_MODEL:-Qwen/Qwen3-32B-AWQ}
OUT=${CL_RESULTS:-$CL/results}/$TAG
mkdir -p $OUT
echo "baseline model $M  code $CL  topics $TOPICS  $(date '+%F %T')" | tee -a $OUT/run_info.txt
python -c "
import json, re, sys
for t in json.load(open(sys.argv[1])):
    print(re.sub(r'[^a-z0-9]+', '_', t['theorem'].lower()).strip('_') + '\t' + t['theorem'])
" "$TOPICS" > $OUT/topic_list.txt
while IFS=$'\t' read -r slug name; do
  O=$OUT/$slug
  if [ -e "$O" ]; then echo "SKIP $O exists"; continue; fi
  mkdir -p $O
  echo "=== $name  $(date +%T)"
  python -m cinelearn.baseline --topic "$name" --topics_file "$TOPICS" --out $O --model $M > $O/run.log 2>&1 < /dev/null
  echo "=== exit $? $(date +%T)"; tail -2 $O/run.log
done < $OUT/topic_list.txt
echo "ALL DONE $(date +%T)"
