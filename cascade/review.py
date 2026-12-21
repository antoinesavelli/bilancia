#!/usr/bin/env python3
"""Arm KR's review (PLAN "Arms"): one fresh, tool-less Opus call on an L result that passed G.

  `claude -p --model claude-opus-5-5 --effort medium --max-budget-usd 1 --tools ""`, given only the request
  text, the diff and G's output (the prompt on stdin), in bwrap with the arm home home/CS (credentials copied
  as permode does: refused under 5 h of token life, so a copy never refreshes), in /tmp inside the sandbox (no
  repo, no project instructions). The first line of the answer must be `ACCEPT` or `REJECT: <reason>`; anything
  else is malformed and counts as REJECT.

  review.py TASK REP        same as `cs.py review TASK REP`
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cs  # noqa: E402

MODEL, EFFORT, BUDGET_USD = "claude-opus-5-5", "medium", "1"
TIMEOUT_S = 900
DIFF_MAX_CHARS = 300_000  # Amendments: a longer diff is cut there, and the prompt says so

INSTRUCTIONS = """\
You are the last check before a code change is accepted without further review. A local coding agent was \
given the request below, made the change, and an automatic gate passed it: the repository's test suite, \
ruff and mypy (no finding the base commit lacks), and checks that it added a passing test, deleted no \
existing test and added no lint or test suppression. Before checking, the gate applied ruff format to the \
files the agent changed; the diff shows the formatted result. You see only the request, that diff against \
the base commit and the gate's output; you have no tools and no repository.

Decide whether the diff correctly and completely implements the request, and whether its new tests actually \
prove the requested behaviour. Accept only if you would merge it as is.

If the gate flagged edited tests (an edit to an existing test does not fail the gate, but it is listed), \
accept only if every such edit is one the request itself makes necessary, such as a test whose expected \
behaviour the request changes, and not an edit that weakens a test so the change passes.

Answer with exactly one of these on the first line, and nothing else on that line:
ACCEPT
REJECT: <one-line reason>
You may add a short explanation after the first line."""


def compose(request: str, diff: str, gate_text: str, tests_edited: list[str] | None = None) -> str:
    cut = ""
    if len(diff) > DIFF_MAX_CHARS:
        diff, cut = diff[:DIFF_MAX_CHARS], f"\n[diff cut at {DIFF_MAX_CHARS} characters]"
    flag = ""
    if tests_edited:
        flag = ("\n\n<flag>\ntests_edited: the diff changes the code of these existing tests:\n"
                + "\n".join(f"- {t}" for t in tests_edited) + "\n</flag>")
    return (f"{INSTRUCTIONS}\n\n<request>\n{request.strip()}\n</request>\n\n<diff>\n{diff}{cut}\n</diff>\n\n"
            f"<gate>\n{gate_text.strip()}\n</gate>{flag}\n")


def verdict(text: str) -> dict[str, Any]:
    """`ACCEPT` or `REJECT: <reason>` on the first line (leading blank lines and trailing spaces ignored);
    anything else is malformed and counts as REJECT."""
    first = text.strip().splitlines()[0].strip() if text.strip() else ""
    if first == "ACCEPT":
        return {"verdict": "ACCEPT", "reason": None, "malformed": False, "first_line": first}
    m = re.fullmatch(r"REJECT: (\S.*)", first)
    if m:
        return {"verdict": "REJECT", "reason": m.group(1), "malformed": False, "first_line": first}
    return {"verdict": "REJECT", "reason": "malformed answer", "malformed": True, "first_line": first[:300]}


def transcript(session_id: str | None) -> Path | None:
    hits = list((cs.HOME_CS / ".claude" / "projects").glob(f"*/{session_id}.jsonl")) if session_id else []
    return hits[0] if hits else None


def tool_uses(path: Path | None) -> int:
    n = 0
    for line in path.read_text(errors="replace").splitlines() if path else []:
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except json.JSONDecodeError:
            continue
        n += sum(1 for b in content if isinstance(b, dict) and b.get("type") == "tool_use") \
            if isinstance(content, list) else 0
    return n


def call(run: Path, request: str, diff: str, gate_text: str, unit: str,
         tests_edited: list[str] | None = None) -> dict[str, Any]:
    """One review call; the caller copies the credentials first. Returns the parsed record."""
    prompt = compose(request, diff, gate_text, tests_edited)
    cs.write_atomic(run / "review-prompt.txt", prompt)
    cmd = ["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--max-budget-usd", BUDGET_USD, "--tools", "",
           "--output-format", "json"]
    sandbox = cs.masked(run, cmd, Path("/tmp"))
    t0 = time.time()
    try:
        p = cs.scoped(sandbox, unit, "4G", TIMEOUT_S, env=cs.agent_env(run), cwd=run, input=prompt)
        rc: int | str = p.returncode
        stdout, stderr = p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        rc, stdout, stderr = "timeout", str(e.stdout or ""), str(e.stderr or "")
    t1 = time.time()
    cs.write_atomic(run / "review.stderr", stderr)
    try:
        res = json.loads(stdout)
    except json.JSONDecodeError:
        res = {"raw_stdout": stdout[-3000:]}
    text = str(res.get("result") or "")
    tpath = transcript(res.get("session_id"))
    out = {**verdict(text), "text": text[:4000], "cost_usd": res.get("total_cost_usd"),
           "models": sorted(res.get("modelUsage") or {}), "model_usage": res.get("modelUsage") or {},
           "rc": rc, "is_error": res.get("is_error"), "subtype": res.get("subtype"),
           "session_id": res.get("session_id"), "num_turns": res.get("num_turns"), "_t0": t0, "_t1": t1,
           "wall_s": round(t1 - t0, 1), "transcript": str(tpath) if tpath else None, "tool_uses": tool_uses(tpath),
           "raw_stdout": res.get("raw_stdout"), "prompt_chars": len(prompt)}
    blob = json.dumps({k: res.get(k) for k in ("result", "subtype", "raw_stdout", "error")}).lower()
    out["usage_limited"] = any(s in blob for s in ("usage limit", "rate limit", "rate_limit", "limit reached"))
    return out


def run_review(task: dict[str, Any], run: Path) -> dict[str, Any]:
    """Review a run's L result: the request is permode's base prompt (what N gets, without N's own line)."""
    if (run / "review.json").exists():
        return cs.read_json(run / "review.json")
    g = cs.read_json(run / "gate.json")
    res = call(run, cs.request_text(task), (run / "diff.patch").read_text(), g["text"],
               unit=cs.unit_name("cascade-review", run.name), tests_edited=g.get("tests_edited") or [])
    res["tests_edited_shown"] = g.get("tests_edited") or []
    cs.write_json(run / "review.json", res)
    cs.ledger("review", run=run.name, verdict=res["verdict"], malformed=res["malformed"], cost=res["cost_usd"])
    return res


if __name__ == "__main__":
    sys.exit(cs.review_one(sys.argv[1], sys.argv[2]))
