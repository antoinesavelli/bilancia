#!/bin/bash
# Re-run the 8 arm-B runs lost to the OAuth refresh-token race (2026-11-20), two at a time.
cd "$(dirname "$0")"
for r in pastore-retention:3 pruvera-retention:2 pruvera-retention:3 torra-path-warnings:3 torra-preview:3 torra-read-memory:2 torra-read-memory:3 torra-shell-syntax:3; do
  while [ "$(jobs -rp | wc -l)" -ge 2 ]; do wait -n; done
  python3 bench.py run ${r%%:*} B ${r##*:} > runs.${r%%:*}-B-${r##*:}.log 2>&1 &
done
wait; echo "$(date -Is) rerun done"
