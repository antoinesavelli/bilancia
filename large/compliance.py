#!/usr/bin/env python3
"""Did a run follow step 4? Reads each run's main transcript (and subagent transcripts) under home/C.

  compliance.py [RUN_DIR ...]     default: every runs/* with a result.json
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT.parent / "home" / "C" / ".claude" / "projects"
EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def tool_uses(path: Path):
    """Each tool_use once: a transcript can repeat a record."""
    seen = set()
    for line in path.read_text().splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        for c in (rec.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use" and c["id"] not in seen:
                seen.add(c["id"])
                yield c


def report(run: Path) -> dict:
    proj = PROJECTS / ("-" + str(run / "repo").strip("/").replace("/", "-").replace(".", "-"))
    if (run / "result.json").exists():
        sid = json.loads((run / "result.json").read_text()).get("session_id")
    else:  # still running: its newest transcript
        sid = max(proj.glob("*.jsonl"), key=lambda p: p.stat().st_mtime).stem
    main = proj / f"{sid}.jsonl"
    uses = list(tool_uses(main)) if main.exists() else []
    agents = [u["input"] for u in uses if u["name"] in ("Agent", "Task")]
    subs = sorted((proj / sid / "subagents").glob("*.jsonl")) if sid and (proj / sid).exists() else []
    sub_edits = sum(1 for s in subs for u in tool_uses(s) if u["name"] in EDITS)
    peeks = [u["input"] for u in uses if "corsu" in json.dumps(u["input"])]
    peeks += [u["input"] for s in subs for u in tool_uses(s) if "corsu" in json.dumps(u["input"])]
    plan_docs = [u["input"].get("file_path") for u in uses if u["name"] == "Write"
                 and any(k in str(u["input"].get("file_path", "")).lower() for k in ("plan", "interface", "design"))]
    return {
        "run": run.name,
        "main_tools": dict(collections.Counter(u["name"] for u in uses).most_common()),
        "main_edits": sum(1 for u in uses if u["name"] in EDITS),
        "agents": [{k: a.get(k) for k in ("subagent_type", "model", "isolation", "description")} for a in agents],
        "subagent_transcripts": len(subs), "subagent_edits": sub_edits,
        "plan_docs": plan_docs, "peeks_at_corsu": len(peeks),
    }


if __name__ == "__main__":
    runs = [Path(p) for p in sys.argv[1:]] or sorted(p.parent for p in (ROOT / "runs").glob("*/result.json"))
    if not runs:
        sys.exit("no runs/*/result.json: this check needs unpublished files and cannot run on a published clone")
    for r in runs:
        print(json.dumps(report(r.resolve()), indent=1))
