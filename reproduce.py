#!/usr/bin/env python3
"""Rerun the published analyses from this repository's own files; permode and cascade are also compared with
their published output.

  python3 reproduce.py          Python 3.11 or later, no packages, no network

permode and cascade scripts are hash-frozen and read `result.json`, which is not published. They run unchanged
in a temporary copy, where the fields they need are filled in from the published `grade.json`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(cwd: Path, *args: str) -> str:
    p = subprocess.run([sys.executable, *args], cwd=cwd, text=True, capture_output=True)
    if p.returncode:
        sys.exit(f"{' '.join(args)} failed in {cwd}:\n{p.stderr}")
    return p.stdout


def fill_results(runs: Path) -> None:
    """Write the result.json fields that grade.json also holds. No session id: transcripts are not published."""
    for g in runs.glob("*/grade.json"):
        d = json.loads(g.read_text())
        (g.parent / "result.json").write_text(json.dumps(
            {"session_id": "not-published", "_wall_s": d.get("wall_s"), "_timed_out": d.get("timed_out")}))


def compare(name: str, got: str, published: Path) -> bool:
    same = got.strip() == published.read_text().strip()
    print(f"{name}: {'identical to' if same else 'DIFFERS from'} {published.relative_to(ROOT)}")
    if not same:
        print(got)
    return same


def main() -> None:
    for title, *cmd in (("A/B, Arm C and Sonnet 4.6 arms", "analyze.py"), ("Effort", "effort/analyze.py"),
                        ("Large", "large/large.py", "summary"), ("Devstral", "devstral/analyze.py"),
                        ("Sonnet 4.6 verdict", "sonnet46/decide.py"),
                        ("newrepo verdict, PASS runs only", "newrepo/decide.py"),
                        ("newrepo verdict, REVIEW runs accepted", "newrepo/decide.py", "--accept-review")):
        print(f"\n== {title}: {' '.join(cmd)}\n{run(ROOT, *cmd)}")
    print("== permode and cascade: the frozen scripts against their published output")
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        for d in ("permode", "cascade"):
            shutil.copytree(ROOT / d, Path(tmp) / d)
        permode, cascade = Path(tmp) / "permode", Path(tmp) / "cascade"
        fill_results(permode / "runs")
        ok &= compare("permode pilot", run(permode, "decide.py", "pilot", "M2"), ROOT / "permode/pilot-M2.txt")
        print(f"permode pilot, REVIEW run accepted:\n{run(permode, 'decide.py', 'pilot', 'M2', '--accept-review')}")
        fill_results(cascade / "runs")
        ok &= compare("cascade probe 2", run(cascade, "decide.py", "probe"), ROOT / "cascade/probe-M2.txt")
        shutil.rmtree(cascade / "runs")
        shutil.copytree(ROOT / "cascade/probe1/runs", cascade / "runs")
        fill_results(cascade / "runs")
        ok &= compare("cascade probe 1", run(cascade, "decide.py", "probe"), ROOT / "cascade/probe1/probe-M2.txt")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
