#!/bin/bash
# Full run, 2026-11-23: one S queue and one D queue side by side (D serial: one GPU slot; at most 2 claude -p).
cd "$(dirname "$0")"
queue() {
  local arm=$1
  for rep in 1 2 3; do
    for t in torra-strenum torra-doc-ip torra-path-scrub pastore-rename; do
      [ -s "runs/$t-$arm-$rep/grade.json" ] && continue
      echo "$(date -Is) start $t $arm $rep"
      python3 dbench.py run "$t" "$arm" "$rep" > "runs.$t-$arm-$rep.log" 2>&1
      echo "$(date -Is) end $t $arm $rep rc=$?"
      if grep -q "hit your .*limit" "runs/$t-$arm-$rep/result.json" 2>/dev/null; then
        echo "$(date -Is) usage limit: stopping $arm queue"; grep -o '"result": "[^"]*' "runs/$t-$arm-$rep/result.json"; return
      fi
    done
  done
}
queue S & queue D & wait
echo "$(date -Is) all done"
