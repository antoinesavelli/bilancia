#!/usr/bin/env python3
"""Per-task effort levels vs the medium-effort baselines B and C (../runs): hidden-test pass rate, regressions,
notional cost, wall time, Opus/Sonnet cost split."""
import json, statistics as st
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parent
cells = defaultdict(list)


def src_lines(run: Path) -> int:
    """Changed lines outside tests/ and uv.lock, from the run's saved diff (the repo copies are deleted)."""
    if not (run / "diff.patch").exists():  # not published: use the count bench.py stored (it includes uv.lock)
        return json.loads((run / "grade.json").read_text())["src_lines"]
    n, skip = 0, False
    for line in (run / "diff.patch").read_text(errors="replace").splitlines():
        if line.startswith("diff --git "):
            skip = line.endswith(" b/uv.lock")
        elif not skip and line[:1] in "+-" and not line.startswith(("+++ ", "--- ")):
            n += 1
    return n


ARMS = ["B", "C", "medium", "high", "xhigh"]
for g in sorted([*(ROOT / "runs").glob("*/grade.json"), *(ROOT.parent / "runs").glob("*-[BC]-*/grade.json")]):
    task, arm, rep = g.parent.name.rsplit("-", 2)
    d = json.loads(g.read_text()); h = d["hidden"]
    mc = d["model_cost"]
    cells[(task, arm)].append({
        "pass": h["passed"] / max(1, h["passed"] + h["failed"]), "full_pass": h["failed"] == 0 and h["passed"] > 0,
        "regr": len(d["full"]["regressions"]), "cost": d["cost_usd"] or 0, "wall": d["wall_s"] or 0,
        "sonnet": sum(v for k, v in mc.items() if "sonnet" in k), "opus": sum(v for k, v in mc.items() if "opus" in k),
        "lines": src_lines(g.parent)})
tasks = sorted({t for t, _ in cells})
print(f"{'task':22} arm     n  hidden_pass  all_pass  regr  cost$  sonnet$  wall_min  src_lines")
tot = defaultdict(list)
for t in tasks:
    for a in ARMS:
        rs = cells.get((t, a), [])
        if not rs: continue
        tot[a] += rs
        m = lambda k: st.mean(r[k] for r in rs)
        print(f"{t:22} {a:6}  {len(rs)}  {m('pass'):9.0%}  {sum(r['full_pass'] for r in rs)}/{len(rs)}  {sum(r['regr'] for r in rs):4}  {m('cost'):5.2f}  {m('sonnet'):6.2f}  {m('wall')/60:7.1f}  {m('lines'):7.0f}")
print()
for a in ARMS:
    rs = tot[a]
    if not rs: continue
    m = lambda k: st.mean(r[k] for r in rs)
    print(f"ALL {a}: n={len(rs)} hidden_pass={m('pass'):.1%} all_pass={sum(r['full_pass'] for r in rs)}/{len(rs)} regr={sum(r['regr'] for r in rs)} "
          f"cost/run=${m('cost'):.2f} (sonnet ${m('sonnet'):.2f}) wall={m('wall')/60:.1f}min total=${sum(r['cost'] for r in rs):.2f}")
levels = ["medium", "high", "xhigh"]
common = [t for t in tasks if all((t, a) in cells for a in levels)]
print(f"\nThe {len(common)} tasks run at every level: {', '.join(common)}")
for a in levels:
    rs = [r for t in common for r in cells[(t, a)]]
    m = lambda k: st.mean(r[k] for r in rs)
    print(f"  {a}: hidden_pass={m('pass'):.1%} all_pass={sum(r['full_pass'] for r in rs)}/{len(rs)} cost/run=${m('cost'):.2f} wall={m('wall')/60:.1f}min")
