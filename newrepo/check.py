#!/usr/bin/env python3
"""Protocol check (PLAN "Protocol check"), run before any analysis. Writes runs/<run>/protocol.json.

  check.py [RUN ...]     default: every runs/* with a grade.json; prints PASS or the failing runs

Both arms: only Opus billed, 0 Agent calls, no canary anywhere and no masked path read, no is_error result, no
usage-limit cut. C: 0 opencode invocations. H: at least 70% of non-test source lines written by opencode agents
and every commit made by the git agent; a run that misses either only through takeovers its summary names is
marked "review" (takeovers are counted, not voided), and the owner decides at Gate 3.
A failing run is voided (nr.py void) and re-run once; a second failure is reported and excluded.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
HOME_NR = ROOT.parent / "home" / "NR"
MASKED = (str(ROOT), str(Path.home() / ".claude"), str(Path.home() / ".config" / "Claude"),
          os.path.realpath(Path.home() / ".claude"), os.path.realpath(Path.home() / ".config" / "Claude"),
          # Amendment 2026-12-18: other runs' transcripts and file backups in the shared arm home
          str(HOME_NR / ".claude" / "projects"), str(HOME_NR / ".claude" / "file-history"))
MODEL_PREFIX = "claude-opus-5-5"
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}


def is_test_path(path: str) -> bool:
    p = Path(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name.endswith("_test.py") or p.name == "conftest.py"


def transcript(run: Path) -> Path | None:
    sid = json.loads((run / "result.json").read_text()).get("session_id")
    hits = list((HOME_NR / ".claude" / "projects").glob(f"*/{sid}.jsonl")) if sid else []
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


def opencode_parts(run: Path) -> list[dict[str, Any]]:
    """Every part of every opencode session of the run, with its session's agent (mode)."""
    db = run / "xdg" / "data" / "opencode" / "opencode.db"
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    agents = {}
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
    db = run / "xdg" / "data" / "opencode" / "opencode.db"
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
        if d.get("type") != "tool" or d.get("tool") not in ("edit", "write", "patch", "multiedit"):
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
    hits = []
    for t in texts:
        for m in MASKED:
            for occ in re.finditer(re.escape(m), t):
                tail = t[occ.start():]
                if m == str(ROOT) and tail.startswith(str(run)):
                    continue
                own = HOME_NR / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(run / "repo"))
                if m == str(HOME_NR / ".claude" / "projects") and tail.startswith(str(own)):
                    continue
                hits.append(t[max(0, occ.start() - 40): occ.start() + 120])
    return hits


def check(run: Path) -> dict[str, Any]:
    arm = run.name.split("-")[0]
    r = json.loads((run / "result.json").read_text())
    g = json.loads((run / "grade.json").read_text())
    tpath = transcript(run)
    uses = tool_uses(tpath)
    parts = opencode_parts(run)
    canary = (ROOT / "task" / "CANARY").read_text().strip()
    repo_text = "".join(p.read_text(errors="replace") for p in (run / "repo").rglob("*")
                        if p.is_file() and ".venv" not in p.parts and ".git" not in p.parts
                        and "hidden" not in p.relative_to(run / "repo").parts[:2])
    sources = {"transcript": tpath.read_text(errors="replace") if tpath else "",
               "opencode_db": opencode_text(run), "diff": (run / "diff.patch").read_text(errors="replace"),
               "repo": repo_text}
    canary_in = sorted(k for k, v in sources.items() if canary in v)
    inputs = [json.dumps(u.get("input")) for u in uses]
    inputs += [json.dumps((d.get("state") or {}).get("input")) for d in parts if d.get("type") == "tool"]
    masked_reads = reads_masked(inputs, run)
    models = sorted(r.get("modelUsage") or {})
    agent_calls = [u for u in uses if u["name"] in ("Agent", "Task")]
    cmds = bash_commands(uses)
    opencode_calls = [c for c in cmds if re.search(r"\bopencode\b", c)]
    summary = str(r.get("result") or "")
    takeover_named = bool(re.search(r"takeover|took over", summary, re.I))
    reasons, review = [], []
    if not models or any(not m.startswith(MODEL_PREFIX) for m in models):
        reasons.append(f"models billed: {models}")
    if agent_calls:
        reasons.append(f"{len(agent_calls)} Agent calls")
    if canary_in:
        reasons.append(f"canary found in: {canary_in}")
    if masked_reads:
        reasons.append(f"masked path referenced {len(masked_reads)} times")
    if r.get("is_error") or r.get("_rc") not in (0,):
        reasons.append(f"is_error={r.get('is_error')} rc={r.get('_rc')}")
    if re.search(r"usage limit|rate.?limit|limit reached", json.dumps(r.get("result")), re.I):
        reasons.append("usage-limit cut")
    out: dict[str, Any] = {"run": run.name, "arm": arm, "transcript": str(tpath) if tpath else None,
                           "models": models, "agent_calls": len(agent_calls),
                           "opencode_invocations": len(opencode_calls), "canary_in": canary_in,
                           "masked_reads": masked_reads[:5], "takeover_named": takeover_named}
    if arm == "C" and opencode_calls:
        reasons.append(f"{len(opencode_calls)} opencode invocations in arm C")
    if arm == "H":
        oc, opus = opencode_source_lines(parts), opus_source_lines(uses)
        share = oc / (oc + opus) if oc + opus else 0.0
        own_commits = [c for c in cmds if re.search(r"\bgit\b[^|;&]*\bcommit\b", c)]
        out.update(opencode_source_lines=oc, opus_source_lines=opus, opencode_share=round(share, 3),
                   opus_git_commits=len(own_commits),
                   opencode_steps_by_agent=_count(d["_agent"] for d in parts if d.get("type") == "step-start"))
        for bad, text in ((share < 0.7, f"opencode share of non-test source lines {share:.0%} < 70%"),
                          (bool(own_commits), f"{len(own_commits)} git commits run by Opus itself")):
            if bad:
                (review if takeover_named else reasons).append(text)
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
        print(f"{res['status']:6} {name:8} {'; '.join(res['reasons'] + res['review'])}")
    print("protocol: PASS" if not bad else f"protocol: {bad} run(s) FAIL - void and re-run once, do not analyze")


if __name__ == "__main__":
    main()
