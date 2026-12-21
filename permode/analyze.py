#!/usr/bin/env python3
"""Per-run metrics (PLAN "Metrics") for every run with a protocol.json. Writes analysis-<MODE>.json.

  analyze.py MODE

Copied in shape from ../newrepo/analyze.py (sha256 204997fecb63e96f15cca3c74031a652b11ceb47deb59706ee279a13797663d7
when copied, 2026-12-18); newrepo is neither imported nor changed. The ceiling (ceiling.py) is computed on each N
run's transcript, to be reported beside D's measured saving.
"""

from __future__ import annotations

import ast
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402

ROOT = check.ROOT
RUNS = check.RUNS


def local_stats(run: Path) -> dict[str, Any]:
    """Local tokens, messages and errors per opencode agent, from the run's own opencode db."""
    db = check.opencode_db(run)
    if not db.exists():
        return {}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    by: dict[str, dict[str, int]] = {}
    sessions: dict[str, str] = {}
    for sid, data in con.execute("select session_id, data from message"):
        d = json.loads(data)
        if d.get("role") != "assistant":
            continue
        agent = str(d.get("mode") or d.get("agent"))
        sessions[sid] = agent
        a = by.setdefault(agent, {"input": 0, "output": 0, "cache_read": 0, "messages": 0, "errors": 0})
        t = d.get("tokens") or {}
        a["input"] += t.get("input", 0)
        a["output"] += t.get("output", 0)
        a["cache_read"] += (t.get("cache") or {}).get("read", 0)
        a["messages"] += 1
        a["errors"] += bool(d.get("error"))
    for agent in sessions.values():
        by[agent]["sessions"] = by[agent].get("sessions", 0) + 1
    return {"by_agent": by, "sessions": con.execute("select count(*) from session").fetchone()[0]}


def opencode_call_failures(run: Path) -> int:
    """Opus's opencode calls whose Bash result was an error (non-zero exit or timeout)."""
    tpath = check.transcript(run)
    if not tpath:
        return 0
    ids = {u["id"] for u in check.tool_uses(tpath) if u["name"] == "Bash"
           and check.opencode_agents_called([str((u.get("input") or {}).get("command", ""))])}
    bad = set()
    for line in tpath.read_text(errors="replace").splitlines():
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except json.JSONDecodeError:
            continue
        for b in content if isinstance(content, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in ids \
                    and b.get("is_error"):
                bad.add(b["tool_use_id"])
    return len(bad)


def ceiling(run: Path) -> dict[str, Any] | None:
    tpath = check.transcript(run)
    if not tpath:
        return None
    p = subprocess.run([sys.executable, str(ROOT / "ceiling.py"), str(tpath)], text=True, capture_output=True)
    line = p.stdout.splitlines()[0] if p.stdout else ""
    try:
        d = ast.literal_eval(line)
    except (ValueError, SyntaxError):
        return None
    return {k: d.get(k) for k in ("m23_ceiling", "src_share_out", "src_tok", "cost", "turns")}


def analyze(run: Path) -> dict[str, Any]:
    g = json.loads((run / "grade.json").read_text())
    p = json.loads((run / "protocol.json").read_text())
    usage = {m: {k: u.get(k) for k in ("inputTokens", "outputTokens", "cacheReadInputTokens",
                                       "cacheCreationInputTokens", "costUSD")}
             for m, u in (g.get("model_usage") or {}).items()}
    tot = {k: sum((u.get(k) or 0) for u in usage.values())
           for k in ("outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")}
    gpu = dict(g.get("gpu") or {})
    if p["arm"] == "N" and not p.get("opencode_sessions"):
        # the window's gateway requests include the paired D run's (same window); N itself ran no opencode
        gpu = {"run_h": 0.0, "wait_h": 0.0, "by_model": {}, "model_changes": gpu.get("model_changes")}
    return {"run": run.name, "mode": p["mode"], "task": "-".join(run.name.split("-")[1:-2]), "arm": p["arm"],
            "rep": run.name.split("-")[-1], "protocol": p["status"], "correct": g["correct"],
            "pass_rate": g["hidden"]["rate"], "passed": g["hidden"]["passed"], "total": g["hidden"]["total"],
            "regressions": len(g["hidden"]["regressions"]), "cost_usd": g["cost_usd"],
            "wall_min": round((g["wall_s"] or 0) / 60, 1), "turns": g.get("turns"),
            "output_tokens": tot["outputTokens"], "cache_write_tokens": tot["cacheCreationInputTokens"],
            "cache_read_tokens": tot["cacheReadInputTokens"], "usage": usage,
            "gpu_h": gpu.get("run_h", 0.0), "gpu_wait_h": gpu.get("wait_h", 0.0),
            "gpu_by_model": gpu.get("by_model"), "model_changes": gpu.get("model_changes"),
            "opencode_calls": len(p.get("opencode_calls") or []), "opencode_call_failures": opencode_call_failures(run),
            "takeover_named": p.get("takeover_named"), "opencode_share": p.get("opencode_share"),
            "local": local_stats(run), "ceiling": ceiling(run) if p["arm"] == "N" else None}


def main() -> None:
    mode = sys.argv[1]
    rows = []
    for pj in sorted(RUNS.glob(f"{mode}-*/protocol.json")):
        res = analyze(pj.parent)
        rows.append(res)
        ce = (res["ceiling"] or {}).get("m23_ceiling")
        print(f"{res['run']:30} {res['protocol']:6} correct={res['correct']!s:5} pass {res['pass_rate']:6.1%} "
              f"${res['cost_usd'] or 0:5.2f} {res['wall_min']:5.1f} min GPU {res['gpu_h']:.3f} h "
              f"oc calls {res['opencode_calls']}" + (f" ceiling {ce}" if ce is not None else ""))
    out = ROOT / f"analysis-{mode}.json"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1) + "\n")
    tmp.replace(out)


if __name__ == "__main__":
    main()
