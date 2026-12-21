#!/bin/bash
# Arm C (2026-11-20): the revised rule (system-library 5bc41c6), no extra prompt sentence; 6 tasks x 3 reps,
# four at a time like the A/B runs. Resumable: bench.py skips any run whose result/grade already exists.
cd "$(dirname "$0")"
for rep in 1 2 3; do for t in pastore-retention torra-path-warnings torra-shell-syntax torra-preview torra-read-memory pruvera-retention; do
  while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
  python3 bench.py run $t C $rep > runs.$t-C-$rep.log 2>&1 &
done; done
wait; echo "$(date -Is) arm C done"
