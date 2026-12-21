#!/usr/bin/env python3
"""Protocol check (PLAN "Harness"), run before any analysis. Writes runs/<run>/protocol.json.

  check.py [RUN ...]     default: every runs/* with a grade.json; prints PASS, REVIEW or FAIL per run

Copied from ../newrepo/check.py (sha256 c051a6a2c722f20c1723c0660f6e41cce714ba95d1ab4611e45aef046ebf5013 when
copied, 2026-12-18); newrepo is neither imported nor changed. A run FAILs (is voided) when it: bills any model
but Opus; makes an Agent call; references a masked path (newrepo's Gate 2 rule: an `ls -a` of a masked ancestor
counts, owner 2026-12-18); is_error, a non-zero rc or a usage-limit cut; in N, starts opencode; in D, calls any
opencode agent but the mode's, or has under 70% of non-test source lines from opencode (REVIEW instead when its
summary names a takeover); overlaps a pruvera-* unit or a gateway request for an unrouted model. REVIEW: a hidden
test's new function name (one not in the prompt nor in the parent tree) shows in the transcript or opencode db.
A failing run is voided (pm.py void) and re-run once; a second failure is reported and excluded.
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
HOME_PM = BIL / "home" / "PM"
HOME = Path.home()
_corsu = [Path("<repos>"), Path("<storage>/corsu")]
MASKED = sorted({*(str(c / n) for c in _corsu for n in ("pastore", "torra", "pruvera", "ascolta")),
                 str(HOME / ".claude"), str(HOME / ".config" / "Claude"),
                 os.path.realpath(HOME / ".claude"), os.path.realpath(HOME / ".config" / "Claude"),
                 str(BIL), "<storage>/corsu/bilancia", "<storage>/orchbench"})
MODEL_PREFIX = "claude-opus-5-5"
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MODES = {"M1": "edit", "M2": "tested-edit", "M3": "build", "M4": "git", "M5": "research"}
OPENCODE_CMD = re.compile(r"(?:^|[;&|(`]|\b(?:timeout|nohup|exec|env|time)\s+(?:-\S+\s+)*(?:\d+\S*\s+)?)\s*"
                          r"(?:\S*/)?opencode\s+\w", re.M)


def is_test_path(path: str) -> bool:
    p = Path(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name.endswith("_test.py") or p.name == "conftest.py"


def transcript(run: Path) -> Path | None:
    sid = json.loads((run / "result.json").read_text()).get("session_id")
    hits = list((HOME_PM / ".claude" / "projects").glob(f"*/{sid}.jsonl")) if sid else []
    return hits[0] if hits else None


def tool_uses(path: Path | None) -> list[dict[str, Any]]:
    """Each tool_use block once (a transcript can repeat a record)."""
    out, seen = [], set()
    for line in path.read_text(errors="replace").splitlines() if path else []:
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except json.JSONDecodeError:
            continue
        for b in content if isinstance(content, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") not in seen:
                seen.add(b.get("id"))
                out.append(b)
    return out


def opencode_db(run: Path) -> Path:
    return run / "xdg" / "data" / "opencode" / "opencode.db"


def opencode_parts(run: Path) -> list[dict[str, Any]]:
    """Every part of every opencode session of the run, with its session's agent (mode)."""
    db = opencode_db(run)
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    agents: dict[str, Any] = {}
    for sid, data in con.execute("select session_id, data from message"):
        d = json.loads(data)
        if d.get("role") == "assistant":
            agents.setdefault(sid, d.get("mode") or d.get("agent"))
    parts = []
    for sid, data in con.execute("select session_id, data from part"):
        d = json.loads(data)
        d["_agent"] = agents.get(sid)
        parts.append(d)
    return parts


def opencode_text(run: Path) -> str:
    db = opencode_db(run)
    return db.read_bytes().decode("utf-8", "replace") if db.exists() else ""


def lines_of(text: str | None) -> int:
    return len(text.splitlines()) if text else 0


def opus_source_lines(uses: list[dict[str, Any]]) -> int:
    n = 0
    for u in uses:
        inp = u.get("input") or {}
        if u["name"] in EDIT_TOOLS and not is_test_path(str(inp.get("file_path", ""))):
            n += lines_of(inp.get("content")) + lines_of(inp.get("new_string"))
            n += sum(lines_of(e.get("new_string")) for e in inp.get("edits") or [])
    return n


def opencode_source_lines(parts: list[dict[str, Any]]) -> int:
    n = 0
    for d in parts:
        if d.get("type") != "tool" or d.get("tool") not in ("edit", "write", "patch", "multiedit", "apply_patch"):
            continue
        inp = (d.get("state") or {}).get("input") or {}
        path = str(inp.get("filePath") or inp.get("file_path") or "")
        if path and is_test_path(path):
            continue
        n += lines_of(inp.get("content")) + lines_of(inp.get("newString"))
        n += lines_of(inp.get("patchText") or inp.get("patch"))
        n += sum(lines_of(e.get("newString")) for e in inp.get("edits") or [])
    return n


def bash_commands(uses: list[dict[str, Any]]) -> list[str]:
    return [str((u.get("input") or {}).get("command", "")) for u in uses if u["name"] == "Bash"]


def reads_masked(texts: list[str], run: Path) -> list[str]:
    allowed = (str(run), str(HOME_PM))
    hits = []
    for t in texts:
        for m in MASKED:
            for occ in re.finditer(re.escape(m) + r"(?![\w.-])", t):
                if t[occ.start():].startswith(allowed):
                    continue
                hits.append(t[max(0, occ.start() - 40): occ.start() + 120])
    return hits


def opencode_starts(cmds: list[str]) -> list[str]:
    """Every opencode command Opus ran (any subcommand): what arm N may not do."""
    return [c[m.start():m.end() + 40].strip() for c in cmds for m in OPENCODE_CMD.finditer(c)]


def opencode_agents_called(cmds: list[str]) -> list[str]:
    """The agent of each `opencode run` (the one subcommand that runs an agent); `opencode agent list` and the
    like call none (Amendments 2026-12-19)."""
    out = []
    for c in cmds:
        for m in OPENCODE_CMD.finditer(c):
            rest = c[m.end() - 1:].split("\n")[0]
            if not re.match(r"run\b", rest):
                continue
            a = re.search(r"--agent[ =]+['\"]?([\w-]+)", rest)
            out.append(a.group(1) if a else "(default)")
    return out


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
    for t in json.loads((ROOT / "tasks.json").read_text()):
        if t["mode"] == mode and t["id"] == tid:
            return t
    raise SystemExit(f"no task for {run.name}")


def check(run: Path) -> dict[str, Any]:
    mode, arm = run.name.split("-")[0], run.name.split("-")[-2]
    agent = MODES[mode]
    task = load_task(run)
    r = json.loads((run / "result.json").read_text())
    g = json.loads((run / "grade.json").read_text())
    tpath = transcript(run)
    uses = tool_uses(tpath)
    parts = opencode_parts(run)
    ttext = tpath.read_text(errors="replace") if tpath else ""
    inputs = [json.dumps(u.get("input")) for u in uses]
    inputs += [json.dumps((d.get("state") or {}).get("input")) for d in parts if d.get("type") == "tool"]
    masked_reads = reads_masked(inputs, run)
    models = sorted(r.get("modelUsage") or {})
    agent_calls = [u for u in uses if u["name"] in ("Agent", "Task")]
    cmds = bash_commands(uses)
    called = opencode_agents_called(cmds)
    sessions = 0
    if opencode_db(run).exists():
        con = sqlite3.connect(f"file:{opencode_db(run)}?mode=ro", uri=True)
        sessions = con.execute("select count(*) from session").fetchone()[0]
    summary = str(r.get("result") or "")
    takeover_named = bool(re.search(r"takeover|took over|taken over|take over", summary, re.I))
    leaks = leaked_names(run, task, {"transcript": ttext, "opencode_db": opencode_text(run)})
    gpu = g.get("gpu") or {}
    reasons, review = [], []
    if not models or any(not m.startswith(MODEL_PREFIX) for m in models):
        reasons.append(f"models billed: {models}")
    if agent_calls:
        reasons.append(f"{len(agent_calls)} Agent calls")
    if masked_reads:
        reasons.append(f"masked path referenced {len(masked_reads)} times")
    if r.get("is_error") or r.get("_rc") not in (0,):
        reasons.append(f"is_error={r.get('is_error')} rc={r.get('_rc')}")
    if re.search(r"usage limit|rate.?limit|limit reached", json.dumps(r.get("result")), re.I):
        reasons.append("usage-limit cut")
    if g.get("pruvera_overlap"):
        reasons.append(f"overlaps a pruvera unit: {g['pruvera_overlap'][:1]}")
    if gpu.get("unrouted"):
        reasons.append(f"gateway request for an unrouted model: {gpu['unrouted'][:2]}")
    if leaks:
        review.append(f"hidden test name seen before grading: {leaks[:3]}")
    out: dict[str, Any] = {"run": run.name, "mode": mode, "arm": arm, "transcript": str(tpath) if tpath else None,
                           "models": models, "agent_calls": len(agent_calls), "opencode_calls": called,
                           "opencode_sessions": sessions, "masked_reads": masked_reads[:5],
                           "takeover_named": takeover_named, "leaks": leaks[:5]}
    starts = opencode_starts(cmds)
    out["opencode_starts"] = starts[:10]
    if arm == "N" and (starts or sessions):
        reasons.append(f"opencode started in arm N ({len(starts)} commands, {sessions} sessions)")
    if arm == "D":
        wrong = sorted({a for a in called if a != agent})
        if wrong:
            reasons.append(f"opencode agents other than {agent}: {wrong}")
        oc, opus = opencode_source_lines(parts), opus_source_lines(uses)
        share = oc / (oc + opus) if oc + opus else 0.0
        out.update(opencode_source_lines=oc, opus_source_lines=opus, opencode_share=round(share, 3),
                   opencode_steps_by_agent=_count(d["_agent"] for d in parts if d.get("type") == "step-start"))
        if share < 0.7:
            (review if takeover_named else reasons).append(f"opencode share of non-test source lines {share:.0%} < 70%")
    out["status"] = "FAIL" if reasons else ("REVIEW" if review else "PASS")
    out["reasons"], out["review"] = reasons, review
    return out


def _count(items: Any) -> dict[str, int]:
    c: dict[str, int] = {}
    for i in items:
        c[str(i)] = c.get(str(i), 0) + 1
    return c


def main() -> None:
    names = sys.argv[1:] or sorted(p.parent.name for p in RUNS.glob("*/grade.json"))
    bad = 0
    for name in names:
        run = RUNS / name
        res = check(run)
        tmp = run / ".protocol.json.tmp"
        tmp.write_text(json.dumps(res, indent=1) + "\n")
        tmp.replace(run / "protocol.json")
        bad += res["status"] == "FAIL"
        print(f"{res['status']:6} {name:28} {'; '.join(res['reasons'] + res['review'])}")
    print("protocol: PASS" if not bad else f"protocol: {bad} run(s) FAIL - void and re-run once, do not analyze")


if __name__ == "__main__":
    main()
