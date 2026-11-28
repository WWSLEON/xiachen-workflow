#!/bin/bash
# analyze each song once its Demucs stems exist (or immediately if no audio); 2 parallel workers
cd /workspace/leon/zhongxiacheng_audio
PY=/workspace/leon/melody_venv/bin/python
RANKS=$(python3 -c "import json;print(' '.join(str(x['rank']) for x in json.load(open('melody_work/fetch_status.json'))))")
todo=($RANKS)
while [ ${#todo[@]} -gt 0 ]; do
  rest=()
  for r in "${todo[@]}"; do
    f=$(printf "%03d" $r)
    if [ ! -f $f.mp3 ] || [ -f sep/htdemucs/$f/no_vocals.mp3 ]; then
      while [ $(jobs -r | wc -l) -ge 2 ]; do sleep 2; done
      $PY melody_work/analyze.py $r >> melody_work/analyze.log 2>&1 &
    else rest+=($r); fi
  done
  todo=("${rest[@]}"); [ ${#todo[@]} -gt 0 ] && sleep 20
done
wait; echo ALLDONE >> melody_work/analyze.log
