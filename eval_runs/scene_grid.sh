#!/bin/bash
# One image per topic: every rendered scene as a strip of 8 frames (4x2), scenes stacked top to bottom.
#   bash eval_runs/scene_grid.sh <topic result dir> <out.png>
#   e.g. bash eval_runs/scene_grid.sh results/s100_q32/binary_search grid.png
T=$1; OUT=$2
P=$(ls $T | grep -v -E '^(llm|work|tmp|run.log|report.json)$' | head -1)
W=$(mktemp -d)
strips=()
for V in $(ls $T/$P/media/videos/*/1080p60/Scene*.mp4 | sort -V); do
  N=$(basename $V .mp4)
  D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $V)
  ffmpeg -loglevel error -y -i $V -vf "fps=8/$D,scale=480:-1,tile=4x2" -frames:v 1 $W/$N.png
  strips+=(-i $W/$N.png)
done
n=$((${#strips[@]} / 2))
if [ $n -gt 1 ]; then
  ffmpeg -loglevel error -y "${strips[@]}" -filter_complex "vstack=inputs=$n" $OUT
else
  cp $W/*.png $OUT
fi
rm -r $W
echo "$OUT: $n scenes"
