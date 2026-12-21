#!/usr/bin/env python3
"""Apply PLAN.md's decision rule (fixed 2026-12-16) to analysis.json: valid runs only (protocol PASS, or REVIEW
accepted by the owner at Gate 3 via --accept-review).

  decide.py [--accept-review]

Rule 1's bound: the lower end of the two-sided 90% interval (the 5th percentile) of H mean minus C mean under a
Bayesian bootstrap: independent Dirichlet(1,...,1) weights over each arm's runs (unpaired), 20,000 draws, fixed
seed, as ../sonnet46/decide.py does over tasks.
"""

from __future__ import annotations

import json
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DRAWS, SEED = 20000, 20261216


def bootstrap_lower(h: list[float], c: list[float]) -> float:
    rng = random.Random(SEED)
    diffs = []
    for _ in range(DRAWS):
        wh = [rng.expovariate(1) for _ in h]
        wc = [rng.expovariate(1) for _ in c]
        diffs.append(sum(w * x for w, x in zip(wh, h)) / sum(wh) - sum(w * x for w, x in zip(wc, c)) / sum(wc))
    diffs.sort()
    return diffs[int(0.05 * DRAWS)]


def main() -> None:
    ok = {"PASS", "REVIEW"} if "--accept-review" in sys.argv else {"PASS"}
    rows = [r for r in json.loads((ROOT / "analysis.json").read_text()) if r["protocol"] in ok]
    H = [r for r in rows if r["arm"] == "H"]
    C = [r for r in rows if r["arm"] == "C"]
    if not H or not C:
        sys.exit(f"need valid runs in both arms (H {len(H)}, C {len(C)})")
    ph, pc = [100 * r["pass_rate"] for r in H], [100 * r["pass_rate"] for r in C]
    diff = st.mean(ph) - st.mean(pc)
    lower = bootstrap_lower(ph, pc)
    allh, allc = sum(r["all_pass"] for r in H), sum(r["all_pass"] for r in C)
    cost_h, cost_c = [r["cost_usd"] for r in H], [r["cost_usd"] for r in C]
    ratio = st.median(cost_h) / st.median(cost_c)
    fh, fc = sum(bool(r["flags"]["flagged"]) for r in H), sum(bool(r["flags"]["flagged"]) for r in C)
    f34 = [r["run"] for r in H if r["flags"]["F3"] or r["flags"]["F4"]]
    wall_h, wall_c = st.median(r["wall_min"] for r in H), st.median(r["wall_min"] for r in C)
    gpu_max = max(r["gpu_h"] for r in H)
    rules = {
        "1 quality": diff >= -2 and lower >= -5 and allh >= allc,
        "2 cost": ratio <= 0.5 and max(cost_h) <= st.median(cost_c),
        "3 human checks": fh <= fc and not f34,
        "4 practical": wall_h <= 3 * wall_c and wall_h <= 120 and gpu_max <= 1.5,
        "5 protocol": len(H) >= 5 and len(C) >= 5,
    }
    print(f"valid runs: H {len(H)}, C {len(C)}")
    print(f"pass rate: H {st.mean(ph):.1f}%  C {st.mean(pc):.1f}%  H-C {diff:+.1f} pts; 90% lower bound {lower:+.1f}; "
          f"all-hidden-pass H {allh} C {allc}")
    print(f"cost: median H ${st.median(cost_h):.2f} C ${st.median(cost_c):.2f} (ratio {ratio:.2f}); "
          f"costliest H ${max(cost_h):.2f}")
    print(f"flagged runs: H {fh} C {fc}; H runs with F3/F4: {f34}")
    print(f"wall: median H {wall_h:.0f} min, C {wall_c:.0f} min; max H GPU {gpu_max:.2f} h")
    for k, v in rules.items():
        print(f"  rule {k}: {'holds' if v else 'fails'}")
    if all(rules.values()):
        label = "route to H"
    elif diff < -7:
        label = "H lost on quality"
    elif rules["1 quality"] and rules["3 human checks"] and 0.5 <= ratio <= 0.8:
        label = "H cheaper, not proven"
    else:
        label = "keep on C"
    print(f"verdict: {label}")


if __name__ == "__main__":
    main()
