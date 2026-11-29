#!/bin/bash
# Run every topic of a topics file with the code in this folder.
# Results go to $CL_RESULTS/<tag>/<topic_slug>/ (CL_RESULTS defaults to ./results).
# Usage: bash eval_runs/run_set.sh <tag> <topics_file> ["Topic name" ...]
#   Give topic names to run only those. A topic whose output folder already exists is skipped.
CL=$(cd "$(dirname "$0")/.." && pwd)
cd "$CL"; export PYTHONPATH="$CL"   # LLM server: set OPENAI_API_BASE and OPENAI_API_KEY first
TAG=$1; TOPICS=$2; shift 2
M=${CL_MODEL:-Qwen/Qwen3-32B-AWQ}   # pick another model with CL_MODEL=...
OUT=${CL_RESULTS:-$CL/results}/$TAG
mkdir -p $OUT
echo "model $M  code $CL  topics $TOPICS  $(date '+%F %T')" | tee -a $OUT/run_info.txt
python - "$TOPICS" "$@" > $OUT/topic_list.txt <<'EOF'
import json, re, sys
names = sys.argv[2:]
for t in json.load(open(sys.argv[1])):
    if not names or t["theorem"] in names:
        print(re.sub(r"[^a-z0-9]+", "_", t["theorem"].lower()).strip("_") + "\t" + t["theorem"])
EOF
while IFS=$'\t' read -r slug name; do
  O=$OUT/$slug
  if [ -e "$O" ]; then echo "SKIP $O exists"; continue; fi
  mkdir -p $O
  echo "=== $name -> $O  $(date +%T)"
  python -m cinelearn.llm_video --topic "$name" --topics_file "$TOPICS" --out $O --model $M > $O/run.log 2>&1 < /dev/null
  echo "=== exit $? $(date +%T)"; tail -12 $O/run.log
done < $OUT/topic_list.txt
echo "ALL DONE $(date +%T)"
