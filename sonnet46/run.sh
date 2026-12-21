#!/bin/bash
# Run one arm of sonnet46/PREREG.md, four runs at a time. One arm at a time: only one arm home holds the
# OAuth token while runs are live (README, arm C). Resumable: bench.py skips finished runs.
#   sonnet46/run.sh pilot ARM...   each arm in turn on torra-path-warnings rep 1, then the protocol check
#   sonnet46/run.sh ARM             the full arm, 6 tasks x 3 reps
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "$1" = pilot ]; then
  shift
  for arm in "$@"; do
    sonnet46/setup.sh $arm
    python3 bench.py run torra-path-warnings $arm 1 > runs.torra-path-warnings-$arm-1.log 2>&1
  done
  exec python3 sonnet46/check.py
fi
arm=$1
sonnet46/setup.sh "$arm"
for rep in 1 2 3; do for t in pastore-retention torra-path-warnings torra-shell-syntax torra-preview torra-read-memory pruvera-retention; do
  while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
  python3 bench.py run $t "$arm" $rep > runs.$t-$arm-$rep.log 2>&1 &
done; done
wait; echo "$(date -Is) arm $arm done"
python3 sonnet46/check.py
