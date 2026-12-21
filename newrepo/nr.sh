#!/bin/bash
# Driver for PLAN.md's runs. Runs itself as a transient user unit (systemd-run --user --unit=bilancia-nr, not
# enabled), so it does not restart after a reboot: resume by running the same command again.
#   nr.sh pilot          pair 1 (C-1, H-1)                  -- only after Gate 1
#   nr.sh pairs 2 5      pairs 2..5                         -- only after Gate 2
#   nr.sh rerun ARM REP  one run (a voided run's re-run)    -- only after Gate 3's protocol check
# Per pair: wait for the start conditions, copy fresh credentials, set the CPU weights (runtime only; nothing
# is killed), pause pastore's dispatcher, launch C-k and H-k together, wait for both. H-(k+1) only starts after
# H-k's agent exits. Stops on a usage-limit result (75), a routing change (76) or a failed start (77).
# Pausing the dispatcher: `pastore stop` (the owner's answer 3). Restarting it afterwards is
# `systemctl --user start pastore.service`, which pastore's AGENTS.md makes ask-first: it runs only when the owner
# has set NR_RESUME_PASTORE=1 (PLAN Amendments, 2026-12-16); otherwise the driver logs that it is left stopped.
set -uo pipefail
cd "$(dirname "$0")"
if [ -z "${NR_IN_UNIT:-}" ]; then
  exec systemd-run --user --unit=bilancia-nr --same-dir --collect -E NR_IN_UNIT=1 -E HOME="$HOME" -E PATH="$PATH" \
    -E XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-}" -E NR_RESUME_PASTORE="${NR_RESUME_PASTORE:-0}" "$PWD/nr.sh" "$@"
fi
PASTORE=<repos>/pastore
log() { echo "$(date -Is) $*" | tee -a driver.log; }
weights() {
  systemctl --user set-property --runtime other-workload.slice CPUWeight=25
  systemctl --user set-property --runtime bilancia.slice CPUWeight=400
}
OTHER_WORKLOAD_WEIGHT=$(systemctl --user show -p CPUWeight --value other-workload.slice)
restore() {
  [ -n "${WEIGHT_LOOP:-}" ] && kill "$WEIGHT_LOOP" 2>/dev/null
  case "$OTHER_WORKLOAD_WEIGHT" in ''|'[not set]') v=100 ;; *) v=$OTHER_WORKLOAD_WEIGHT ;; esac
  systemctl --user set-property --runtime other-workload.slice CPUWeight="$v"
  if [ "$NR_RESUME_PASTORE" = 1 ]; then
    systemctl --user start pastore.service && log "pastore.service started again"
  else
    log "pastore dispatcher left stopped: the owner restarts it (systemctl --user start pastore.service)"
  fi
}

pair() {
  local k=$1
  python3 nr.py recover
  python3 nr.py waitstart
  python3 nr.py creds || { log "credential copy refused"; return 77; }
  weights
  ( while sleep 300; do weights; done ) & WEIGHT_LOOP=$!
  (cd "$PASTORE" && .venv/bin/python -m pastore stop) && log "pastore stop requested"
  log "pair $k start"
  python3 nr.py run C "$k" > "runs.C-$k.log" 2>&1 & c=$!
  python3 nr.py run H "$k" > "runs.H-$k.log" 2>&1 & h=$!
  wait $c; rc_c=$?; wait $h; rc_h=$?
  kill "$WEIGHT_LOOP" 2>/dev/null; WEIGHT_LOOP=
  log "pair $k end: C rc=$rc_c H rc=$rc_h"
  for rc in $rc_c $rc_h; do [ "$rc" -ne 0 ] && return "$rc"; done
  return 0
}

trap restore EXIT
case "${1:-}" in
  pilot) pair 1 || { log "stopped (rc=$?)"; exit 1; } ;;
  pairs) for k in $(seq "$2" "$3"); do pair "$k" || { log "stopped at pair $k (rc=$?)"; exit 1; }; done ;;
  rerun)
    python3 nr.py recover; python3 nr.py waitstart; python3 nr.py creds || exit 77; weights
    [ "$2" = H ] && (cd "$PASTORE" && .venv/bin/python -m pastore stop)
    python3 nr.py run "$2" "$3" > "runs.$2-$3.log" 2>&1 || log "rerun $2-$3 rc=$?" ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
log "done"
