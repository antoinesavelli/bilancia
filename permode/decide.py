#!/usr/bin/env python3
"""Apply PLAN.md's stop rule (pilot) or decision rule (full set), fixed 2026-12-18. Runs analyze.py first.

  decide.py pilot MODE [--accept-review]     the first 2 tasks x rep 1 per arm
  decide.py full MODE [--accept-review]      the mode's full set

Valid runs: protocol PASS (and REVIEW only with --accept-review, the owner's call at the gate).
Bounds: two-sided 90% intervals (5th and 95th percentiles), as newrepo amendment 7 reads "90% bound", over a
cluster bootstrap that resamples tasks with replacement (20,000 draws, seed 20261218).
"""

from __future__ import annotations

import json
import random
import statistics as st
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DRAWS, SEED = 20000, 20261218
FULL = {"M2": (8, 3, 2), "M3": (8, 3, 2), "M4": (6, 2, 1)}  # tasks, reps per arm, min valid runs per task


def rows_for(mode: str) -> list[dict[str, Any]]:
    subprocess.run([sys.executable, str(ROOT / "analyze.py"), mode], check=True, capture_output=True)
    return json.loads((ROOT / f"analysis-{mode}.json").read_text())


def per_correct(rows: list[dict[str, Any]]) -> float:
    c = sum(r["correct"] for r in rows)
    return sum(r["cost_usd"] or 0 for r in rows) / c if c else float("inf")


def pilot(mode: str, ok: set[str]) -> None:
    tasks = [t["id"] for t in json.loads((ROOT / "tasks.json").read_text()) if t["mode"] == mode][:2]
    rows = [r for r in rows_for(mode) if r["task"] in tasks and r["rep"] == "1"]
    valid = [r for r in rows if r["protocol"] in ok]
    for r in rows:
        print(f"{r['run']:32} {r['protocol']:6} correct={r['correct']!s:5} pass {r['pass_rate']:.0%} "
              f"${r['cost_usd'] or 0:.2f} {r['wall_min']} min GPU {r['gpu_h']:.3f} h "
              f"(out {r['output_tokens']}, cw {r['cache_write_tokens']}, cr {r['cache_read_tokens']}, "
              f"turns {r['turns']}, oc calls {r['opencode_calls']})")
    both = [t for t in tasks if {r["arm"] for r in valid if r["task"] == t} == {"N", "D"}]
    n = [r for r in valid if r["arm"] == "N" and r["task"] in both]
    d = [r for r in valid if r["arm"] == "D" and r["task"] in both]
    if len(both) < 2:
        print(f"stop rule: not applicable, valid pairs only for {both} (of {tasks})")
    cn, cd = sum(r["cost_usd"] for r in n), sum(r["cost_usd"] for r in d)
    kn, kd = sum(r["correct"] for r in n), sum(r["correct"] for r in d)
    ratio = cd / cn if cn else float("inf")
    print(f"pilot over {len(both)} valid pairs: N ${cn:.2f} ({kn}/{len(n)} correct), D ${cd:.2f} "
          f"({kd}/{len(d)} correct); D/N cost {ratio:.2f}")
    stop_cost = ratio >= 1.25
    stop_correct = kd == 0 and kn == len(n) == 2
    print(f"  D summed cost >= 1.25x N: {stop_cost}; D 0/2 where N 2/2: {stop_correct}")
    if len(both) == 2 and (stop_cost or stop_correct):
        print("verdict: D costs more (pilot) - the mode ends at its pilot")
    elif len(both) == 2:
        print("verdict: the stop rule does not stop the mode; the full set may run on the owner's word")
    else:
        print("verdict: pilot incomplete")


def boot(tasks: list[str], by: dict[str, dict[str, list[dict[str, Any]]]]) -> tuple[list[float], list[float]]:
    rng = random.Random(SEED)
    diffs, ratios = [], []
    for _ in range(DRAWS):
        pick = [rng.choice(tasks) for _ in tasks]
        n = [r for t in pick for r in by[t]["N"]]
        d = [r for t in pick for r in by[t]["D"]]
        diffs.append(100 * (st.mean(r["pass_rate"] for r in d) - st.mean(r["pass_rate"] for r in n)))
        ratios.append(per_correct(d) / per_correct(n) if per_correct(n) not in (0, float("inf")) else float("inf"))
    return sorted(diffs), sorted(ratios)


def full(mode: str, ok: set[str]) -> None:
    ntasks, reps, minvalid = FULL[mode]
    rows = rows_for(mode)
    valid = [r for r in rows if r["protocol"] in ok]
    tasks = sorted({r["task"] for r in rows})
    by = {t: {a: [r for r in valid if r["task"] == t and r["arm"] == a] for a in ("N", "D")} for t in tasks}
    n = [r for r in valid if r["arm"] == "N"]
    d = [r for r in valid if r["arm"] == "D"]
    kn, kd = sum(r["correct"] for r in n), sum(r["correct"] for r in d)
    diff = 100 * (st.mean(r["pass_rate"] for r in d) - st.mean(r["pass_rate"] for r in n))
    ratio = per_correct(d) / per_correct(n)
    diffs, ratios = boot([t for t in tasks if by[t]["N"] and by[t]["D"]], by)
    lo, hi_ratio = diffs[int(0.05 * DRAWS)], ratios[int(0.95 * DRAWS)]
    lo_ratio = ratios[int(0.05 * DRAWS)]
    wn, wd = st.median(r["wall_min"] for r in n), st.median(r["wall_min"] for r in d)
    gd = st.median(r["gpu_h"] for r in d)
    share = {a: sum(r["protocol"] in ok for r in rows if r["arm"] == a) / max(1, sum(r["arm"] == a for r in rows))
             for a in ("N", "D")}
    rules = {
        "1 correctness": kd >= kn - 1 and lo >= -5,
        "2 cost": ratio <= 0.85 and hi_ratio < 1.0,
        "3 practical": wd <= 3 * wn and gd <= 0.5,
        "4 protocol": all(s >= 0.9 for s in share.values()) and len(tasks) >= ntasks
        and all(len(by[t][a]) >= minvalid for t in tasks for a in ("N", "D")),
    }
    print(f"valid runs: N {len(n)}, D {len(d)} over {len(tasks)} tasks (plan: {ntasks} x {reps})")
    print(f"correct: N {kn}, D {kd}; pass rate D-N {diff:+.1f} pts, 90% lower bound {lo:+.1f}")
    print(f"cost per correct: N ${per_correct(n):.2f}, D ${per_correct(d):.2f}; ratio {ratio:.2f} "
          f"(90% interval {lo_ratio:.2f}-{hi_ratio:.2f})")
    print(f"wall median: N {wn} min, D {wd} min; D GPU median {gd:.2f} h; valid share {share}")
    for k, v in rules.items():
        print(f"  rule {k}: {'holds' if v else 'fails'}")
    if all(rules.values()):
        label = f"route {mode}"
    elif not rules["1 correctness"]:
        label = "D lost on correctness"
    elif lo_ratio > 1.0:
        label = "D costs more"
    elif ratio < 1.0:
        label = "D cheaper, not proven"
    else:
        label = "keep native"
    print(f"verdict: {label}")


def main() -> None:
    kind, mode = sys.argv[1], sys.argv[2]
    ok = {"PASS", "REVIEW"} if "--accept-review" in sys.argv else {"PASS"}
    (pilot if kind == "pilot" else full)(mode, ok)


if __name__ == "__main__":
    main()
