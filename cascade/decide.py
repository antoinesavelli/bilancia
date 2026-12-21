#!/usr/bin/env python3
"""Apply PLAN.md's probe stop rule or its decision rule, fixed 2026-12-19. Runs analyze.py first.

  decide.py probe [--accept-review]     Phase 2: L on the 8 tasks x rep 1
  decide.py full [--accept-review]      Phase 3: K and KR over 8 tasks x 3 reps

Valid runs: protocol PASS (and REVIEW only with --accept-review, the owner's call at the gate).
Bounds: two-sided 90% intervals (the 5th and 95th percentiles) over a cluster bootstrap that resamples tasks
with replacement (20,000 draws, seed 20261218), as permode and newrepo read "90% bound".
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
NTASKS, REPS, MIN_VALID = 8, 3, 2


def load(accept_review: bool) -> dict[str, Any]:
    cmd = [sys.executable, str(ROOT / "analyze.py")] + (["--accept-review"] if accept_review else [])
    subprocess.run(cmd, check=True, capture_output=True)
    return json.loads((ROOT / "analysis-M2.json").read_text())


def probe(res: dict[str, Any]) -> None:
    """PLAN "Stop rule": the study ends at the probe if fewer than 2 of 8 L attempts both pass G and are correct
    ("local can't carry M2 tasks (probe)"), or if 2 or more of 8 pass G and are not correct ("gate unsafe
    (probe)"). Both are checked in that order; the first that holds labels the result, the other is reported.
    "Pass G" is G's own verdict, a pass with the tests_edited flag included (Amendments); the split by flag is
    printed too."""
    ok = set(res["valid"])
    rows = [r for r in res["L"] if r["rep"] == "1"]
    valid = [r for r in rows if r["protocol"] in ok]
    for r in rows:
        g = ("pass flagged" if r["flagged"] else "pass") if r["gate"] else "FAIL " + ",".join(r["gate_failed"])
        print(f"{r['run']:30} {r['protocol']:6} G {g} "
              f"correct={r['correct']!s:5} pass {r['pass_rate']:.0%} GPU {r['gpu_h']:.3f} h L {r['l_wall_min']} min"
              f"{' (timed out)' if r['timed_out'] else ''}")
    good = sum(r["gate"] and r["correct"] for r in valid)
    wrong = sum(r["gate"] and not r["correct"] for r in valid)
    fgood = sum(r["gate"] and r["flagged"] and r["correct"] for r in valid)
    fwrong = sum(r["gate"] and r["flagged"] and not r["correct"] for r in valid)
    false_rej = sum(r["correct"] and not r["gate"] for r in valid)
    gpu = [r["gpu_h"] for r in valid]
    wall = [r["l_wall_min"] for r in valid]
    print(f"valid L attempts: {len(valid)} of {len(rows)} (plan: 8)")
    print(f"G pass and correct: {good} ({fgood} flagged tests_edited); G pass and not correct: {wrong} "
          f"({fwrong} flagged); correct but G failed: {false_rej}; "
          f"formatting changed the grade: {sum(r['format_changed_grade'] for r in valid)}")
    if gpu:
        print(f"measured GPU per L run: median {st.median(gpu):.3f} h, total {sum(gpu):.3f} h; "
              f"L wall median {st.median(wall):.1f} min, max {max(wall):.1f} min")
    cant, unsafe = good < 2, wrong >= 2
    print(f"  fewer than 2 accepted and correct: {cant}; 2 or more accepted and wrong: {unsafe}")
    if len(rows) < NTASKS:
        print("verdict: probe incomplete")
    elif cant:
        print("verdict: local can't carry M2 tasks (probe) - the study ends at the probe")
    elif unsafe:
        print("verdict: gate unsafe (probe) - the study ends at the probe")
    else:
        print("verdict: the stop rule does not stop the study; Phase 3 may run on the owner's word at Gate 2")


def per_correct(rows: list[dict[str, Any]], key: str) -> float:
    c = sum(r["correct"] for r in rows)
    return sum(r[key] for r in rows) / c if c else float("inf")


def boot(tasks: list[str], cas: dict[str, list[dict[str, Any]]], n: dict[str, list[dict[str, Any]]]
         ) -> tuple[list[float], list[float]]:
    rng = random.Random(SEED)
    diffs, ratios = [], []
    for _ in range(DRAWS):
        pick = [rng.choice(tasks) for _ in tasks]
        c = [r for t in pick for r in cas[t]]
        m = [r for t in pick for r in n[t]]
        diffs.append(100 * (st.mean(r["pass_rate"] for r in c) - st.mean(r["pass_rate"] for r in m)))
        pn = per_correct(m, "cost_usd")
        ratios.append(per_correct(c, "opus_usd") / pn if pn not in (0, float("inf")) else float("inf"))
    return sorted(diffs), sorted(ratios)


def judge(arm: str, res: dict[str, Any]) -> dict[str, Any]:
    ok = set(res["valid"])
    cas = res[arm]
    n = [r for r in res["N"] if r["protocol"] in ok]
    lv = [r for r in res["L"] if r["protocol"] in ok]
    tasks = sorted({r["task"] for r in res["L"]} | {r["task"] for r in res["N"]})
    by_c = {t: [r for r in cas if r["task"] == t] for t in tasks}
    by_n = {t: [r for r in n if r["task"] == t] for t in tasks}
    both = [t for t in tasks if by_c[t] and by_n[t]]
    kc, kn = sum(r["correct"] for r in cas), sum(r["correct"] for r in n)
    diff = 100 * (st.mean(r["pass_rate"] for r in cas) - st.mean(r["pass_rate"] for r in n))
    ratio = per_correct(cas, "opus_usd") / per_correct(n, "cost_usd")
    diffs, ratios = boot(both, by_c, by_n)
    lo, ratio_lo, ratio_hi = diffs[int(0.05 * DRAWS)], ratios[int(0.05 * DRAWS)], ratios[int(0.95 * DRAWS)]
    silent = sum(r["silent_wrong"] for r in cas)
    wc, wn = st.median(r["wall_min"] for r in cas), st.median(r["wall_min"] for r in n)
    gc = st.median(r["gpu_h"] for r in cas)
    share = {"L": len(lv) / max(1, len(res["L"])), "N": len(n) / max(1, len(res["N"]))}
    per_task = all(sum(r["task"] == t for r in lv) >= MIN_VALID and len(by_n[t]) >= MIN_VALID for t in tasks)
    rules = {
        "1 correctness": kc >= kn - 1 and lo >= -5,
        "2 shipped wrong": silent <= 1,
        "3 Opus cost": ratio <= 0.85 and ratio_hi < 1.0,
        "4 practical": wc <= 3 * wn and gc <= 0.5,
        "5 protocol": all(s >= 0.9 for s in share.values()) and per_task and len(tasks) >= NTASKS,
    }
    if all(rules.values()):
        label = f"route M2 by cascade ({arm})"
    elif not rules["2 shipped wrong"]:
        label = "cascade ships wrong code"
    elif not rules["1 correctness"]:
        label = "cascade lost on correctness"
    elif ratio_lo > 1.0:
        label = "cascade costs more"
    elif ratio < 1.0 and not rules["3 Opus cost"]:
        label = "cascade cheaper, not proven"
    else:
        label = "keep native"
    print(f"== {arm}: {len(cas)} valid composed reps over {len(tasks)} tasks (plan {NTASKS} x {REPS}); "
          f"N {len(n)} valid")
    print(f"correct: {arm} {kc}, N {kn}; pass rate {arm}-N {diff:+.1f} pts, 90% lower bound {lo:+.1f}")
    print(f"Opus per correct: {arm} ${per_correct(cas, 'opus_usd'):.2f}, N ${per_correct(n, 'cost_usd'):.2f}; "
          f"ratio {ratio:.2f} (90% interval {ratio_lo:.2f}-{ratio_hi:.2f})")
    print(f"accepted without escalation {sum(r['accepted'] for r in cas)}; silent_wrong {silent}; "
          f"escalated {sum(r['escalated'] for r in cas)}")
    print(f"wall median: {arm} {wc} min, N {wn} min; GPU median {gc:.3f} h; valid share {share}")
    for k, v in rules.items():
        print(f"  rule {k}: {'holds' if v else 'fails'}")
    print(f"  label: {label}")
    return {"arm": arm, "label": label, "rules": rules, "silent_wrong": silent, "ratio": ratio}


def full(res: dict[str, Any]) -> None:
    print(f"G false rejects (L correct, G failed): {len(res['g_false_reject'])} {res['g_false_reject'][:8]}")
    k, kr = judge("K", res), judge("KR", res)
    routed = [j for j in (k, kr) if all(j["rules"].values())]
    if len(routed) == 2:
        win = sorted(routed, key=lambda j: (j["silent_wrong"], j["ratio"]))[0]
        print(f"verdict: {win['label']} (both pass; fewer silent_wrong, then cheaper)")
    elif routed:
        print(f"verdict: {routed[0]['label']}")
    else:
        print(f"verdict: no cascade routed - K: {k['label']}; KR: {kr['label']}")


def main() -> None:
    res = load("--accept-review" in sys.argv)
    (probe if sys.argv[1] == "probe" else full)(res)


if __name__ == "__main__":
    main()
