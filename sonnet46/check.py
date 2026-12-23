#!/usr/bin/env python3
"""Protocol check for arms D-I (PREREG.md): every model billed is the arm's model (bench.ARM_MODEL), and every
orchestrated run (bench.ARM_SUFFIX) made at least two Agent calls (the 2026-11-19 pilot's arm A made none, which voided its comparison). Counts Agent tool_use
blocks in the run's transcript; verifier-like calls (description mentions verify/review/check) are reported,
not required (PREREG amendment 2026-12-10)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bench import ARM_MODEL, ARM_SUFFIX  # noqa: E402

VERIFY = re.compile(r"verif|review|check", re.I)


def agent_calls(proj: Path) -> list[str]:
    out = []
    for f in proj.glob("*.jsonl"):
        for line in f.read_text(errors="replace").splitlines():
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except json.JSONDecodeError:
                continue
            for b in content if isinstance(content, list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Agent":
                    out.append((b.get("input") or {}).get("description") or "")
    return out


if not any((ROOT / "home" / a / ".claude" / "projects").exists() for a in "DEFGHI"):
    sys.exit("no transcripts under home/: this check needs the private session files and cannot run on a published clone")
bad = 0
for g in sorted((ROOT / "runs").glob("*-[D-I]-*/grade.json")):
    run = g.parent.name
    arm = run.rsplit("-", 2)[1]
    grade = json.loads(g.read_text())
    models = set(grade["model_cost"])
    proj = ROOT / "home" / arm / ".claude" / "projects" / ("-" + str(ROOT / "runs" / run / "repo").strip("/").replace("/", "-"))
    calls = agent_calls(proj)
    verifiers = sum(bool(VERIFY.search(d)) for d in calls)
    # is_error: the agent did not end its own turn (e.g. cut off by the usage limit, amendment 2026-12-11)
    ok = not grade["is_error"] and models <= {ARM_MODEL[arm]} and (arm not in ARM_SUFFIX or len(calls) >= 2)
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {run:32} agent_calls={len(calls):3} verifier_calls={verifiers:2} models={sorted(models)}")
print("protocol: PASS" if not bad else f"protocol: {bad} run(s) FAIL - exclude and re-run, do not analyze")
