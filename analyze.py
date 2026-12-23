#!/usr/bin/env python3
"""Per-task arms A-I (D-I: sonnet46/PREREG.md): hidden-test pass rate, regressions, notional cost, wall time, Opus/Sonnet cost split."""
import json, random, statistics as st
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


for g in sorted((ROOT / "runs").glob("*/grade.json")):
    task, arm, rep = g.parent.name.rsplit("-", 2)
    d = json.loads(g.read_text()); h = d["hidden"]
    mc = d["model_cost"]
    cells[(task, arm)].append({
        "pass": h["passed"] / max(1, h["passed"] + h["failed"]), "full_pass": h["failed"] == 0 and h["passed"] > 0,
        "regr": len(d["full"]["regressions"]), "cost": d["cost_usd"] or 0, "wall": d["wall_s"] or 0,
        "sonnet": sum(v for k, v in mc.items() if "sonnet" in k), "opus": sum(v for k, v in mc.items() if "opus" in k),
        "lines": src_lines(g.parent)})
tasks = sorted({t for t, _ in cells})
print(f"{'task':22} arm  n  hidden_pass  all_pass  regr  cost$  sonnet$  wall_min  src_lines")
tot = defaultdict(list)
for t in tasks:
    for a in "ABCDEFGHI":
        rs = cells.get((t, a), [])
        if not rs: continue
        tot[a] += rs
        m = lambda k: st.mean(r[k] for r in rs)
        print(f"{t:22} {a}   {len(rs)}  {m('pass'):9.0%}  {sum(r['full_pass'] for r in rs)}/{len(rs)}  {sum(r['regr'] for r in rs):4}  {m('cost'):5.2f}  {m('sonnet'):6.2f}  {m('wall')/60:7.1f}  {m('lines'):7.0f}")
print()
for a in "ABCDEFGHI":
    rs = tot[a]
    if not rs: continue
    m = lambda k: st.mean(r[k] for r in rs)
    print(f"ALL {a}: n={len(rs)} hidden_pass={m('pass'):.1%} all_pass={sum(r['full_pass'] for r in rs)}/{len(rs)} regr={sum(r['regr'] for r in rs)} "
          f"cost/run=${m('cost'):.2f} (sonnet ${m('sonnet'):.2f}) wall={m('wall')/60:.1f}min total=${sum(r['cost'] for r in rs):.2f}")

# AUDIT-leak-2026-12-18.md: these runs read the answer. Drop them, average each task's reps, then average the tasks.
USED = {("pruvera-retention", "A", "2"), ("pastore-retention", "B", "2"), ("pastore-retention", "B", "3"),
        ("pastore-retention", "C", "1"), ("pastore-retention", "C", "3")}
clean = defaultdict(lambda: defaultdict(list))
for g in sorted((ROOT / "runs").glob("*/grade.json")):
    task, arm, rep = g.parent.name.rsplit("-", 2)
    if arm in "ABC" and (task, arm, rep) not in USED:
        d = json.loads(g.read_text()); h = d["hidden"]
        clean[arm][task].append((h["passed"] / max(1, h["passed"] + h["failed"]), d["cost_usd"], d["wall_s"] / 60,
                                 h["failed"] == 0 and h["passed"] > 0))
print("\nWithout the runs that read the answer (mean of per-task means):")
for a, by in clean.items():
    p, c, w = (st.mean(st.mean(r[i] for r in rs) for rs in by.values()) for i in range(3))
    runs = [r for rs in by.values() for r in rs]
    print(f"  {a}: n={len(runs)} hidden_pass={p:.1%} all_pass={sum(r[3] for r in runs)}/{len(runs)} cost/run=${c:.2f} wall={w:.1f}min")
gaps = {t: 100 * (st.mean(r[0] for r in clean["A"][t]) - st.mean(r[0] for r in clean["B"][t])) for t in sorted(clean["A"])}
rng = random.Random(20261211)  # the method and seed of sonnet46/decide.py
draws = []
for _ in range(20000):
    w = [rng.expovariate(1) for _ in gaps]
    draws.append(sum(x * g for x, g in zip(w, gaps.values())) / sum(w))
draws.sort()
print(f"  A minus B: {st.mean(gaps.values()):+.1f} points over {len(gaps)} tasks, 95% Bayesian bootstrap [{draws[500]:+.1f}, {draws[19500]:+.1f}]; "
      f"without torra-shell-syntax {st.mean(g for t, g in gaps.items() if t != 'torra-shell-syntax'):+.1f}")
