#!/usr/bin/env python3
"""Protocol check (PLAN "Harness"), run before any analysis. Writes runs/<run>/protocol.json.

  check.py [RUN ...]     default: every runs/* with a grade.json; prints PASS, REVIEW or FAIL per run

L, from the run's own opencode db, result and gateway record. FAIL (voided, re-run once): bills any model that
is not a local one (any Claude model included); calls any opencode agent but tested-edit (a session or
assistant message of another agent); a tool input references a masked path; opencode exits non-zero other than
by the 1 h cap (rc 124, a legitimate L failure); the run overlaps a pruvera unit or the gateway served a model
that is not routed in its window (run conditions, as permode). REVIEW (the owner's call at the gate): a hidden
test's new function name (one not in the prompt nor in the parent tree) shows in the opencode db before grading;
an assistant message records a model error.
Review (when review.json exists), its own status: FAIL when it bills any model but Opus, makes a tool call, is an
error or a non-zero exit, or hits a usage limit. Arm N is checked by ../permode/check.py, unchanged.
Some helpers copied from ../permode/check.py (sha256 d2644352074c78137e8797d2074b5983c2fedc0bce0387bf8cb75acbf3049061 when copied,
2026-12-19); permode is neither imported nor changed.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BIL = ROOT.parent
RUNS = ROOT / "runs"
HOME_CS = ROOT / "home" / "CS"
HOME = Path.home()
TASKS_JSON = BIL / "permode" / "tasks.json"
_corsu = [Path("<repos>"), Path("<storage>/corsu")]
MASKED = sorted({*(str(c / n) for c in _corsu for n in ("pastore", "torra", "pruvera", "ascolta")),
                 str(HOME / ".claude"), str(HOME / ".config" / "Claude"),
                 os.path.realpath(HOME / ".claude"), os.path.realpath(HOME / ".config" / "Claude"),
                 str(BIL), "<storage>/corsu/bilancia", "<storage>/orchbench"})
AGENT = "tested-edit"
OPUS = "claude-opus-5-5"
LOCAL_PROVIDERS = {"ollama"}
TIMEOUT_RCS = (124, "guard-timeout")


def opencode_db(run: Path) -> Path:
    return run / "xdg" / "data" / "opencode" / "opencode.db"


def _rows(run: Path, sql: str) -> list[tuple[Any, ...]]:
    db = opencode_db(run)
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return list(con.execute(sql))
    finally:
        con.close()


def opencode_messages(run: Path) -> list[dict[str, Any]]:
    out = []
    for sid, data in _rows(run, "select session_id, data from message"):
        d = json.loads(data)
        d["_session"] = sid
        out.append(d)
    return out


def opencode_session_agents(run: Path) -> dict[str, list[str]]:
    """Each opencode session of the run with the agents its messages name."""
    out: dict[str, set[str]] = {}
    for (sid,) in _rows(run, "select id from session"):
        out.setdefault(sid, set())
    for d in opencode_messages(run):
        for k in ("mode", "agent"):
            if d.get(k):
                out.setdefault(d["_session"], set()).add(str(d[k]))
    return {k: sorted(v) for k, v in out.items()}


def opencode_models(run: Path) -> list[str]:
    return sorted({f"{d.get('providerID')}/{d.get('modelID')}" for d in opencode_messages(run)
                   if d.get("role") == "assistant"})


def opencode_tool_inputs(run: Path) -> list[str]:
    out = []
    for (data,) in _rows(run, "select data from part"):
        d = json.loads(data)
        if d.get("type") == "tool":
            out.append(json.dumps((d.get("state") or {}).get("input")))
    return out


def opencode_text(run: Path) -> str:
    """The db and its write-ahead log as raw text (a name in any stored part shows)."""
    base = opencode_db(run)
    return "".join(p.read_bytes().decode("utf-8", "replace")
                   for p in (base, base.with_name(base.name + "-wal")) if p.exists())


def reads_masked(texts: list[str], run: Path) -> list[str]:
    allowed = (str(run), str(HOME_CS))
    hits = []
    for t in texts:
        for m in MASKED:
            for occ in re.finditer(re.escape(m) + r"(?![\w.-])", t):
                if t[occ.start():].startswith(allowed):
                    continue
                hits.append(t[max(0, occ.start() - 40): occ.start() + 120])
    return hits


def leaked_names(run: Path, task: dict[str, Any], texts: dict[str, str]) -> list[str]:
    prompt = (run / "prompt.txt").read_text()
    base = json.loads((run / "prepared.json").read_text())["base"]
    hits = []
    for name in task.get("new_test_functions", []):
        if re.search(rf"\b{name}\b", prompt):
            continue
        in_parent = subprocess.run(["git", "-C", str(run / "repo"), "grep", "-q", "-w", name, base],
                                   capture_output=True).returncode == 0
        if in_parent:
            continue
        hits += [f"{name} in {k}" for k, v in texts.items() if re.search(rf"\b{name}\b", v)]
    return hits


def load_task(run: Path) -> dict[str, Any]:
    mode = run.name.split("-")[0]
    tid = "-".join(run.name.split("-")[1:-2])
    for t in json.loads(TASKS_JSON.read_text()):
        if t["mode"] == mode and t["id"] == tid:
            return t
    raise SystemExit(f"no task for {run.name}")


def check_l(run: Path) -> dict[str, Any]:
    task = load_task(run)
    r = json.loads((run / "result.json").read_text())
    g = json.loads((run / "grade.json").read_text())
    sessions = opencode_session_agents(run)
    models = opencode_models(run)
    msgs = opencode_messages(run)
    errors = sorted({str((d.get("error") or {}).get("name") or d.get("error"))[:120]
                     for d in msgs if d.get("role") == "assistant" and d.get("error")})
    masked_reads = reads_masked(opencode_tool_inputs(run), run)
    leaks = leaked_names(run, task, {"opencode_db": opencode_text(run)})
    gpu = g.get("gpu") or {}
    reasons, review = [], []
    other_models = [m for m in models if m.split("/", 1)[0] not in LOCAL_PROVIDERS]
    if other_models:
        reasons.append(f"models billed that are not local: {other_models}")
    other_agents = sorted({a for v in sessions.values() for a in v if a != AGENT})
    if other_agents:
        reasons.append(f"opencode agents other than {AGENT}: {other_agents}")
    if masked_reads:
        reasons.append(f"masked path referenced {len(masked_reads)} times")
    if r.get("_rc") not in (0, *TIMEOUT_RCS):
        reasons.append(f"opencode rc={r.get('_rc')}")
    if g.get("pruvera_overlap"):
        reasons.append(f"overlaps a pruvera unit: {g['pruvera_overlap'][:1]}")
    if gpu.get("unrouted"):
        reasons.append(f"gateway request for an unrouted model: {gpu['unrouted'][:2]}")
    if leaks:
        review.append(f"hidden test name seen before grading: {leaks[:3]}")
    aborted = r.get("_rc") in TIMEOUT_RCS
    errs = [e for e in errors if not (aborted and "Abort" in e)]
    if errs:
        review.append(f"model errors recorded: {errs[:3]}")
    return {"status": "FAIL" if reasons else ("REVIEW" if review else "PASS"), "reasons": reasons,
            "review": review, "sessions": sessions, "models": models, "errors": errors,
            "masked_reads": masked_reads[:5], "leaks": leaks[:5], "timed_out": aborted,
            "gpu_attributed_by": gpu.get("attributed_by")}


def check_review(rv: dict[str, Any]) -> tuple[str, list[str]]:
    reasons = []
    models = rv.get("models") or []
    if not models or any(not m.startswith(OPUS) for m in models):
        reasons.append(f"models billed: {models}")
    if rv.get("tool_uses"):
        reasons.append(f"tool calls: {rv.get('tool_uses')}")
    if rv.get("is_error") or rv.get("rc") != 0:
        reasons.append(f"is_error={rv.get('is_error')} rc={rv.get('rc')}")
    if rv.get("usage_limited"):
        reasons.append("usage-limit cut")
    if not rv.get("transcript"):
        reasons.append("no transcript in home/CS")
    return ("FAIL" if reasons else "PASS"), reasons


def check(run: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"run": run.name, "arm": "L", **check_l(run)}
    if (run / "review.json").exists():
        st, why = check_review(json.loads((run / "review.json").read_text()))
        out["review_status"], out["review_reasons"] = st, why
    else:
        out["review_status"], out["review_reasons"] = None, []
    return out


def main() -> None:
    names = sys.argv[1:] or sorted(p.parent.name for p in RUNS.glob("*/grade.json"))
    bad = 0
    for name in names:
        run = RUNS / name
        res = check(run)
        tmp = run / ".protocol.json.tmp"
        tmp.write_text(json.dumps(res, indent=1) + "\n")
        tmp.replace(run / "protocol.json")
        bad += res["status"] == "FAIL" or res["review_status"] == "FAIL"
        rv = f" review {res['review_status']}" if res["review_status"] else ""
        print(f"{res['status']:6} {name:30}{rv} {'; '.join(res['reasons'] + res['review'] + res['review_reasons'])}")
    print("protocol: PASS" if not bad else f"protocol: {bad} run(s) FAIL - void and re-run once, do not analyze")


if __name__ == "__main__":
    main()
