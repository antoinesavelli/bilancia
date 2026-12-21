#!/usr/bin/env python3
"""Per task and arm: correct runs, byte-identical files, mean Opus cost, tokens, wall time, GPU and local tokens."""
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

from dbench import ok

rows = defaultdict(list)
for p in sorted((Path(__file__).parent / "runs").glob("*/grade.json")):
    task, arm, _ = p.parent.name.rsplit("-", 2)
    rows[task, arm].append(json.loads(p.read_text()))


def line(label: str, gs: list[dict]) -> str:
    opus = [next(iter(g["model_usage"].values())) for g in gs]
    m = lambda xs: st.mean(xs) if xs else 0  # noqa: E731
    return (f"| {label} | {sum(ok(g) for g in gs)}/{len(gs)} "
            f"| {sum(g['ref_match'][0] for g in gs)}/{sum(g['ref_match'][1] for g in gs)} "
            f"| ${m([g['cost_usd'] for g in gs]):.2f} | {m([o['outputTokens'] for o in opus]) / 1e3:.1f}k "
            f"| {m([o['cacheReadInputTokens'] for o in opus]) / 1e3:.0f}k | {m([g['wall_s'] for g in gs]) / 60:.1f} "
            f"| {m([g['gpu']['run_s'] for g in gs]):.0f} | {m([g['local_tokens'].get('input', 0) for g in gs]) / 1e3:.0f}k "
            f"| {m([g['local_tokens'].get('sessions', 0) for g in gs]):.1f} |")


print("| Task, arm | Correct | Byte-identical files | Opus $/run | Opus out | Opus cache read | Min/run "
      "| GPU s/run | Local in | devstral sessions |")
print("|---|---|---|---|---|---|---|---|---|---|")
for (task, arm), gs in sorted(rows.items()):
    print(line(f"{task} {arm}", gs))
for arm in "SD":
    print(line(f"**All {arm}**", [g for (_, a), gs in rows.items() if a == arm for g in gs]))
