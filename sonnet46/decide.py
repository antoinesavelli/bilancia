#!/usr/bin/env python3
"""Apply PREREG.md's decision rule to arms D (orchestrated) and E (single): per-task mean hidden-test pass
rate over reps, the D-E difference paired by task, and a 95% Bayesian-bootstrap interval for the mean
difference (Dirichlet weights over tasks; PREREG amendment 2026-12-11, in place of bayes_evals)."""
import json
import random
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
rates = defaultdict(list)
for g in sorted((ROOT / "runs").glob("*-[DE]-*/grade.json")):
    task, arm, _ = g.parent.name.rsplit("-", 2)
    h = json.loads(g.read_text())["hidden"]
    rates[(task, arm)].append(h["passed"] / max(1, h["passed"] + h["failed"]))

tasks = sorted({t for t, a in rates if (t, "D") in rates and (t, "E") in rates})
diffs = {t: 100 * (st.mean(rates[(t, "D")]) - st.mean(rates[(t, "E")])) for t in tasks}
for t in tasks:
    print(f"{t:22} D {st.mean(rates[(t, 'D')]):5.0%} (n={len(rates[(t, 'D')])})  "
          f"E {st.mean(rates[(t, 'E')]):5.0%} (n={len(rates[(t, 'E')])})  D-E {diffs[t]:+6.1f} pts")

d = list(diffs.values())
mean = st.mean(d)
rng = random.Random(20261211)
draws = []
for _ in range(20000):
    w = [rng.expovariate(1) for _ in d]
    draws.append(sum(wi * di for wi, di in zip(w, d)) / sum(w))
draws.sort()
lo, hi = draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws))]
wins, losses = sum(x >= 0 for x in d), sum(x <= 0 for x in d)
print(f"\nmean D-E {mean:+.1f} pts over {len(d)} tasks; 95% Bayesian bootstrap [{lo:+.1f}, {hi:+.1f}]; "
      f"P(mean > 0) = {sum(x > 0 for x in draws) / len(draws):.2f}; D>=E on {wins}/{len(d)}, D<=E on {losses}/{len(d)}")
if mean > 7 and wins >= 4:
    print("verdict: orchestration helped Sonnet 4.6 on this benchmark")
elif mean < -7 and losses >= 4:
    print("verdict: orchestration hurt Sonnet 4.6 on this benchmark")
else:
    print("verdict: no detectable difference at n = %d" % len(d))
