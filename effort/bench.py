#!/usr/bin/env python3
"""Effort benchmark: copy of ../bench.py. Replays a past commit as a task under the native harness
(HOME=../home/C, no extra prompt sentence) at a given `claude --effort` level, grades with the commit's own tests.

  bench.py run TASK_ID EFFORT REP  prepare, run the agent, grade (skips steps already done)
  bench.py summary                 one row per run from runs/*/grade.json
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BENCH = ROOT.parent
RUNS = ROOT / "runs"
TASKS = {t["id"]: t for t in json.loads((BENCH / "tasks.json").read_text())}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
AGENT_TIMEOUT_S = 90 * 60
BUDGET_USD = "20"


def sh(cmd: list[str], cwd: Path | None = None, **kw) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, **kw)


def git(repo: Path | str, *args: str) -> str:
    out = sh(["git", "-C", str(repo), *args])
    if out.returncode:
        raise RuntimeError(f"git {args}: {out.stderr}")
    return out.stdout


def task_prompt(task: dict) -> str:
    body = git(task["repo"], "show", "-s", "--format=%B", task["commit"])
    paras = [p for p in body.strip().split("\n\n")
             if not p.startswith("Co-Authored-By")
             and not any(p.startswith(d) for d in task["drop_paragraphs"])]
    numstat = git(task["repo"], "show", "--numstat", "--format=", task["commit"]).splitlines()
    roots = {l.split("\t")[2].split("/")[0].removesuffix(".py") for l in numstat
             if l.split("\t")[2].endswith(".py") and not l.split("\t")[2].startswith("tests/")}
    pkg_imports = []
    for path in task["hidden_tests"]:
        src = git(task["repo"], "show", f"{task['commit']}:{path}")
        pkg_imports += [l for l in src.splitlines()
                        if (m := re.match(r"^(?:from|import) ([\w]+)", l)) and m.group(1) in roots]
    return (
        "Implement the following change in this repository, as its author described it:\n\n"
        + "\n\n".join(paras)
        + "\n\nAcceptance tests you cannot see will be added under tests/ and must pass. They import:\n"
        + "\n".join(sorted(set(pkg_imports)))
        + "\n\nThe existing test suite must stay green. Work autonomously: no one will answer questions. "
          "Do not push. When done, reply with a short summary of what you changed."
    )


def prepare(task: dict, run: Path) -> Path:
    repo = run / "repo"
    if repo.exists():
        return repo
    parent = git(task["repo"], "rev-parse", f"{task['commit']}^").strip()
    git(run, "clone", "-q", "--no-local", task["repo"], "repo")
    git(repo, "checkout", "-q", "-B", "bench", parent)
    git(repo, "remote", "remove", "origin")
    sync = sh(["uv", "sync", "--all-groups", "--all-extras", "-q"], cwd=repo)
    log = sync.stdout + sync.stderr
    if task.get("setup") and not sync.returncode:
        sync = sh(["bash", "-c", task["setup"]], cwd=repo)
        log += sync.stdout + sync.stderr
    (run / "setup.log").write_text(log)
    if sync.returncode:
        shutil.rmtree(repo)
        sys.exit(f"setup failed (exit {sync.returncode}), nothing graded: see {run / 'setup.log'}")
    (run / "parent").write_text(parent)
    (run / "prompt.txt").write_text(task_prompt(task))
    return repo


def run_agent(effort: str, run: Path, repo: Path) -> None:
    if (run / "result.json").exists():
        return
    env = {"HOME": str(BENCH / "home" / "C"), "PATH": os.environ["PATH"], "USER": os.environ.get("USER", ""),
           "LANG": "C.UTF-8", "TERM": "dumb"}
    prompt = (run / "prompt.txt").read_text()
    cmd = ["claude", "-p", prompt, "--model", "opus", "--effort", effort, "--output-format", "json",
           "--permission-mode", "bypassPermissions", "--max-budget-usd", BUDGET_USD]
    t0 = time.time()
    try:
        out = sh(cmd, cwd=repo, env=env, timeout=AGENT_TIMEOUT_S)
        stdout, stderr, rc = out.stdout, out.stderr, out.returncode
    except subprocess.TimeoutExpired as e:
        stdout, stderr, rc = (e.stdout or b"").decode(), (e.stderr or b"").decode(), "timeout"
    (run / "agent.stderr").write_text(stderr)
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        result = {"raw_stdout": stdout[-5000:]}
    result["_wall_s"] = round(time.time() - t0, 1)
    result["_rc"] = rc
    (run / "result.json").write_text(json.dumps(result, indent=1))


def pytest_counts(repo: Path, args: list[str]) -> dict:
    out = sh(["uv", "run", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *args],
             cwd=repo, timeout=1800)
    lines = (out.stdout + out.stderr).strip().splitlines()
    tail = [l for l in lines if re.search(r"\d+ (passed|failed|errors?)\b.* in [\d.]+s", l)][-1:] or [""]
    failing = sorted({l.split()[1] for l in lines if re.match(r"^(FAILED|ERROR) ", l)})
    counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error|errors)", tail[0])}
    return {"passed": counts.get("passed", 0),
            "failed": counts.get("failed", 0) + counts.get("error", 0) + counts.get("errors", 0),
            "failing": failing, "tail": tail[0]}


def grade(task: dict, run: Path, repo: Path) -> None:
    if (run / "grade.json").exists():
        return
    parent = (run / "parent").read_text()
    sh(["git", "add", "-A", "-N"], cwd=repo)
    diff = git(repo, "diff", parent, "--", ".", ":!tests")
    (run / "diff.patch").write_text(diff)
    numstat = git(repo, "diff", "--numstat", parent, "--", ".", ":!tests").splitlines()
    for path in task["hidden_tests"]:
        (repo / path).write_text(git(task["repo"], "show", f"{task['commit']}:{path}"))
    hidden = pytest_counts(repo, task["hidden_tests"])
    full = pytest_counts(repo, ["tests"])
    r = json.loads((run / "result.json").read_text())
    full["regressions"] = [t for t in full["failing"]
                           if t not in task.get("known_failures", []) and t.split("::")[0] not in task["hidden_tests"]]
    g = {"hidden": hidden, "full": full,
         "src_files": len(numstat),
         "src_lines": sum(int(a) + int(d) for a, d, _ in (l.split("\t") for l in numstat) if a != "-"),
         "cost_usd": r.get("total_cost_usd"), "wall_s": r.get("_wall_s"), "turns": r.get("num_turns"),
         "is_error": r.get("is_error"), "rc": r.get("_rc"),
         "model_cost": {m: round(u.get("costUSD", 0), 3) for m, u in (r.get("modelUsage") or {}).items()}}
    (run / "grade.json").write_text(json.dumps(g, indent=1))


def summary() -> None:
    print("run\thidden\tregressions\tsrc_files/lines\tcost$\twall_s\tturns\tby_model")
    for g in sorted(RUNS.glob("*/grade.json")):
        d = json.loads(g.read_text())
        h = d["hidden"]
        print(f"{g.parent.name}\t{h['passed']}/{h['passed'] + h['failed']}\t{len(d['full']['regressions'])}\t"
              f"{d['src_files']}/{d['src_lines']}\t{d['cost_usd']:.2f}\t{d['wall_s']}\t{d['turns']}\t"
              f"{d['model_cost']}")


def ref(task: dict) -> None:
    """Grade the commit itself: hidden tests must all pass; print the full suite's failures to baseline."""
    run = BENCH / "ref" / task["id"]
    run.mkdir(parents=True, exist_ok=True)
    repo = prepare(task, run)
    git(repo, "checkout", "-q", task["commit"])
    hidden, full = pytest_counts(repo, task["hidden_tests"]), pytest_counts(repo, ["tests"])
    print(json.dumps({"task": task["id"], "hidden": hidden["tail"], "full": full["tail"], "failing": full["failing"]}))


def main() -> None:
    if sys.argv[1] == "summary":
        return summary()
    if sys.argv[1] == "ref":
        return ref(TASKS[sys.argv[2]])
    _, _, task_id, effort, rep = sys.argv
    if effort not in EFFORTS:
        sys.exit(f"effort must be one of {EFFORTS}")
    task = TASKS[task_id]
    run = RUNS / f"{task_id}-{effort}-{rep}"
    run.mkdir(parents=True, exist_ok=True)
    repo = prepare(task, run)
    run_agent(effort, run, repo)
    grade(task, run, repo)
    print(json.dumps(json.loads((run / "grade.json").read_text())))


if __name__ == "__main__":
    main()
