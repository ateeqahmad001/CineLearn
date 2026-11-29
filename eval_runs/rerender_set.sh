#!/bin/bash
# Check and render every topic of an earlier run again with the code in this folder. No model calls.
#   bash eval_runs/rerender_set.sh <src tag> <out tag> [topic_slug ...]
CL=$(cd "$(dirname "$0")/.." && pwd)
cd "$CL"; export PYTHONPATH="$CL"
R=${CL_RESULTS:-$CL/results}
SRC=$R/$1; OUT=$R/$2; shift 2
TOPICS=${@:-$(ls $SRC)}
for t in $TOPICS; do
  [ -f $SRC/$t/report.json ] || continue
  [ -e $OUT/$t ] && { echo "SKIP $OUT/$t exists"; continue; }
  mkdir -p $OUT/$t
  echo "=== $t $(date +%T)"
  python -m cinelearn.rerender --src $SRC/$t --out $OUT/$t > $OUT/$t/run.log 2>&1 < /dev/null
  echo "=== exit $? $(date +%T)"; grep -E "^scene[0-9]+:|^done" $OUT/$t/run.log
done
echo "ALL DONE $(date +%T)"
