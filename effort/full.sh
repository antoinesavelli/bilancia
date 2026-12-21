#!/bin/bash
# Full effort run: 6 tasks x medium/high/xhigh x 3 reps, 2 at a time; bench.py skips runs already graded.
cd "$(dirname "$0")"
for rep in 1 2 3; do
  for task in $(python3 -c "import json;print(' '.join(t['id'] for t in json.load(open('../tasks.json'))))"); do
    for effort in medium high xhigh; do echo "$task $effort $rep"; done
  done
done | xargs -P2 -L1 sh -c 'python3 bench.py run "$0" "$1" "$2" > "logs/$0-$1-$2.log" 2>&1; echo "done $0 $1 $2 rc=$?"'
