#!/bin/bash
# Pilot: each task's A and B run side by side (symmetric contention), tasks one after another.
cd "$(dirname "$0")"
for t in pastore-retention torra-path-warnings; do
  for a in A B; do python3 bench.py run $t $a 1 > runs.$t-$a.log 2>&1 & done
  wait; echo "$(date -Is) done $t"
done
python3 bench.py summary
