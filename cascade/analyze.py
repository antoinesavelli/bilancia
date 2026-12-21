#!/usr/bin/env python3
"""Per-run metrics and the composed arms (PLAN "Arms", "Metrics"), with no new runs. Writes analysis-M2.json.

  analyze.py [--accept-review]

L rows: cascade/runs/M2-<task>-L-<rep> (result, gate, grade, review, protocol). N rows: ../permode/runs/
M2-<task>-N-<rep> (permode's own grade and protocol), read only. Valid: protocol PASS (REVIEW too with
--accept-review, the owner's call at a gate).

Composed per task and rep:
  K   L passes G without the tests_edited flag: L's result (Opus $0; GPU and wall L's, G's time included).
      Else (G fails, or passes flagged) the paired N run: N's correctness and Opus cost; GPU L's; wall L's plus N's.
  KR  as K, but every G pass, flagged or not, goes to the review first (it sees the flag and the edited tests):
      ACCEPT keeps L's result (Opus: the review); REJECT, a
      malformed answer or a review that failed its protocol check after its one re-run escalates (Opus: the
      review plus N's; wall L's plus the review's plus N's).
A composed rep is valid only if every run it uses is valid (and, in KR, a G pass has a review record).
silent_wrong: accepted without Opus (K: unflagged G pass; KR: G pass and ACCEPT) and not correct.
G false reject: L correct but G failed. Flagged correct: L correct, G passed with the flag (K escalates it).
L's grade is the grade of the tree after G's formatting; `format_changed_grade` records whether the raw tree
graded differently.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
PM_RUNS = ROOT.parent / "permode" / "runs"
TASKS_JSON = ROOT.parent / "permode" / "tasks.json"
MODE = "M2"
REPS = ("1", "2", "3")


def tasks() -> list[str]:
    return [t["id"] for t in json.loads(TASKS_JSON.read_text()) if t["mode"] == MODE]


def jread(p: Path) -> Any:
    return json.loads(p.read_text()) if p.exists() else None


def l_row(run: Path) -> dict[str, Any] | None:
    p, g, gate, r = (jread(run / n) for n in ("protocol.json", "grade.json", "gate.json", "result.json"))
    if not (p and g and gate and r):
        return None
    rv = jread(run / "review.json")
    return {"run": run.name, "task": "-".join(run.name.split("-")[1:-2]), "rep": run.name.split("-")[-1],
            "protocol": p["status"], "gate": gate["pass"], "flagged": bool(gate.get("flagged")),
            "tests_edited": gate.get("tests_edited") or [], "formatted": (gate.get("format") or {}).get("files") or [],
            "format_changed_grade": bool((g.get("raw_tree") or {}).get("changed_grade")),
            "gate_failed": [k for k, c in gate["checks"].items() if not c["ok"]],
            "correct": g["correct"], "pass_rate": g["hidden"]["rate"], "regressions": len(g["hidden"]["regressions"]),
            "gpu_h": (g.get("gpu") or {}).get("run_h") or 0.0, "timed_out": bool(r.get("_timed_out")),
            "wall_min": round(((r.get("_wall_s") or 0) + (gate.get("seconds") or 0)) / 60, 2),
            "l_wall_min": round((r.get("_wall_s") or 0) / 60, 2), "tokens": r.get("tokens"),
            "review": None if rv is None else {
                "verdict": rv["verdict"], "malformed": rv["malformed"], "reason": rv.get("reason"),
                "cost_usd": rv.get("cost_usd") or 0.0, "wall_min": round((rv.get("wall_s") or 0) / 60, 2),
                "protocol": p.get("review_status")}}


def n_row(run: Path) -> dict[str, Any] | None:
    p, g = jread(run / "protocol.json"), jread(run / "grade.json")
    if not (p and g):
        return None
    return {"run": run.name, "task": "-".join(run.name.split("-")[1:-2]), "rep": run.name.split("-")[-1],
            "protocol": p["status"], "correct": g["correct"], "pass_rate": g["hidden"]["rate"],
            "cost_usd": g.get("cost_usd") or 0.0, "wall_min": round((g.get("wall_s") or 0) / 60, 2)}


def compose(arm: str, lr: dict[str, Any] | None, nr: dict[str, Any] | None, ok: set[str]) -> dict[str, Any] | None:
    if lr is None or lr["protocol"] not in ok:
        return None
    opus, wall, reviewed = 0.0, lr["wall_min"], None
    accepted = lr["gate"] and not lr["flagged"]
    if arm == "KR" and lr["gate"]:
        rv = lr["review"]
        if rv is None:
            return None
        reviewed = rv["verdict"] if rv["protocol"] == "PASS" else "REJECT (review failed its check)"
        accepted = rv["verdict"] == "ACCEPT" and rv["protocol"] == "PASS"
        opus += rv["cost_usd"]
        wall += rv["wall_min"]
    row = {"task": lr["task"], "rep": lr["rep"], "accepted": accepted, "gate": lr["gate"],
           "flagged": lr["flagged"], "review": reviewed,
           "l_correct": lr["correct"], "gpu_h": lr["gpu_h"]}
    if accepted:
        return {**row, "correct": lr["correct"], "pass_rate": lr["pass_rate"], "opus_usd": round(opus, 4),
                "wall_min": round(wall, 2), "silent_wrong": not lr["correct"], "escalated": False}
    if nr is None or nr["protocol"] not in ok:
        return None
    return {**row, "correct": nr["correct"], "pass_rate": nr["pass_rate"], "opus_usd": round(opus + nr["cost_usd"], 4),
            "wall_min": round(wall + nr["wall_min"], 2), "silent_wrong": False, "escalated": True}


def analyze(ok: set[str]) -> dict[str, Any]:
    ls = [r for t in tasks() for rep in REPS if (r := l_row(RUNS / f"{MODE}-{t}-L-{rep}"))]
    ns = [r for t in tasks() for rep in REPS if (r := n_row(PM_RUNS / f"{MODE}-{t}-N-{rep}"))]
    lby = {(r["task"], r["rep"]): r for r in ls}
    nby = {(r["task"], r["rep"]): r for r in ns}
    out: dict[str, Any] = {"valid": sorted(ok), "L": ls, "N": ns}
    for arm in ("K", "KR"):
        out[arm] = [c for key in sorted(set(lby) | set(nby)) if (c := compose(arm, lby.get(key), nby.get(key), ok))]
    out["g_false_reject"] = [r["run"] for r in ls if r["protocol"] in ok and r["correct"] and not r["gate"]]
    out["flagged_correct"] = [r["run"] for r in ls if r["protocol"] in ok and r["correct"] and r["gate"]
                              and r["flagged"]]
    out["format_changed_grade"] = [r["run"] for r in ls if r["format_changed_grade"]]
    return out


def main() -> None:
    ok = {"PASS", "REVIEW"} if "--accept-review" in sys.argv else {"PASS"}
    res = analyze(ok)
    for r in res["L"]:
        rv = r["review"] or {}
        g = ("pass flagged" if r["flagged"] else "pass") if r["gate"] else "FAIL " + ",".join(r["gate_failed"])
        print(f"{r['run']:30} {r['protocol']:6} G {g} "
              f"correct={r['correct']!s:5} pass {r['pass_rate']:6.1%} GPU {r['gpu_h']:.3f} h {r['wall_min']:5.1f} min"
              + (f" review {rv.get('verdict')} ${rv.get('cost_usd', 0):.2f}" if rv else ""))
    for r in res["N"]:
        print(f"{r['run']:30} {r['protocol']:6} correct={r['correct']!s:5} pass {r['pass_rate']:6.1%} "
              f"${r['cost_usd']:.2f} {r['wall_min']:5.1f} min")
    out = ROOT / f"analysis-{MODE}.json"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(res, indent=1) + "\n")
    tmp.replace(out)


if __name__ == "__main__":
    main()
