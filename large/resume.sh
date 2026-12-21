#!/usr/bin/env bash
# 2026-11-24: re-run the 3 runs voided by the 2026-11-23 usage limit, at most 2 claude -p at a time.
cd "$(dirname "$0")"
echo "$(date -Is) start pastore-fleet-S pastore-verifier-N"
python3 large.py run pastore-fleet S 1 > runs.pastore-fleet-S-1.log 2>&1 &
python3 large.py run pastore-verifier N 1 > runs.pastore-verifier-N-1.log 2>&1 &
wait
echo "$(date -Is) start pastore-verifier-S"
python3 large.py run pastore-verifier S 1 > runs.pastore-verifier-S-1.log 2>&1
echo "$(date -Is) done"
