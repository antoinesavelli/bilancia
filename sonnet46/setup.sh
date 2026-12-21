#!/bin/bash
# Build the arm homes for sonnet46/PREREG.md: D (Sonnet 4.6 orchestrated) and E (Sonnet 4.6 single),
# laid out like home/B: the same symlinks into the real ~/.claude, their own CLAUDE.md and projects/.
# Credentials are copied, never symlinked (README, harness incident 2026-11-19). A copy must never need a
# refresh: a refresh rotates the refresh token and logs out every other copy, the owner's real CLI login
# included (PREREG, pilot 2). So refuse unless the access token outlives the run by a wide margin.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I - <<'EOF'
import json, sys, time
left = (json.load(open(f"{__import__('os').environ['HOME']}/.claude/.credentials.json"))["claudeAiOauth"]["expiresAt"] / 1000 - time.time()) / 3600
if left < 3:
    sys.exit(f"access token expires in {left:.1f} h (< 3 h): log in again first, a refresh would log out the other copies")
EOF
for arm in "$@"; do
  h=home/$arm/.claude
  mkdir -p "$h/projects" "$h/debug"
  for f in home/B/.claude/*; do
    [ -L "$f" ] && ln -sfn "$(readlink "$f")" "$h/$(basename "$f")"
  done
  cp "sonnet46/CLAUDE.$arm.md" "$h/CLAUDE.md"
  install -m 600 "$HOME/.claude/.credentials.json" "$h/.credentials.json"
  echo "home/$arm ready"
done
