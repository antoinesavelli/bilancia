#!/bin/bash
# Full run: 6 tasks x 3 reps; each (task, rep) runs its A and B side by side, two pairs at a time.
# Resumable: bench.py skips any run whose result/grade already exists.
cd "$(dirname "$0")"
pair() { for a in A B; do python3 bench.py run $1 $a $2 > runs.$1-$a-$2.log 2>&1 & done; wait; echo "$(date -Is) done $1 rep $2"; }
jobs_list=()
for rep in 1 2 3; do for t in pastore-retention torra-path-warnings torra-shell-syntax torra-preview torra-read-memory pruvera-retention; do jobs_list+=("$t $rep"); done; done
for j in "${jobs_list[@]}"; do
  while [ "$(jobs -rp | wc -l)" -ge 2 ]; do wait -n; done
  pair $j &
done
wait
python3 bench.py summary
