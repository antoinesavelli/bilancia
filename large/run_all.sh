#!/usr/bin/env bash
# 1 rep per arm; N and S of one task run together (2 claude -p at a time).
cd "$(dirname "$0")"
for t in torra-review pastore-fleet pastore-verifier; do
  echo "$(date -Is) start $t"
  python3 large.py run "$t" N 1 > "runs.$t-N-1.log" 2>&1 &
  python3 large.py run "$t" S 1 > "runs.$t-S-1.log" 2>&1 &
  wait
  echo "$(date -Is) done $t"
done
