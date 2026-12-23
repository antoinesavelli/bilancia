#!/usr/bin/env python3
"""Orchestration benchmark: replay a past commit as a task, run it under arm A (user CLAUDE.md with the
"On Opus: orchestrate" section) or arm B (same file without it), grade with the commit's own tests.

  bench.py run TASK_ID ARM REP     prepare, run the agent, grade (skips steps already done)
  bench.py ref TASK_ID             grade the task's own commit (all hidden tests should pass)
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
RUNS = ROOT / "runs"
TASKS = {t["id"]: t for t in json.loads((ROOT / "tasks.json").read_text())}
AGENT_TIMEOUT_S = 90 * 60
BUDGET_USD = "20"
ORCHESTRATE = ("\n\nThis is the owner asking: run this task the way the \"On Opus: orchestrate\" section of your "
               "user-level CLAUDE.md says (plan, Sonnet subagents do the units, a fresh Opus subagent verifies each, "
               "you integrate).")
# Arms D-I (sonnet46/PREREG.md), orchestrated / single per model, subagents pinned to the same model:
# D/E Sonnet 4.6, F/G Opus 4.6, H/I Sonnet 5.5.
# Every other arm runs on Opus as before.
ORCHESTRATE_SAME = ("\n\nThis is the owner asking: run this task the way the \"Orchestrate\" section of your "
                    "user-level CLAUDE.md says (plan, subagents do the units, a fresh subagent verifies each, "
                    "you integrate). This run is non-interactive: it ends the moment you end your turn, so wait "
                    "for every subagent's result before you finish.")
ARM_MODEL = {"D": "claude-sonnet-4-6", "E": "claude-sonnet-4-6", "F": "claude-opus-4-6", "G": "claude-opus-4-6",
             "H": "claude-sonnet-5-5", "I": "claude-sonnet-5-5"}
ARM_SUFFIX = {"A": ORCHESTRATE, "D": ORCHESTRATE_SAME, "F": ORCHESTRATE_SAME, "H": ORCHESTRATE_SAME}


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


def run_agent(arm: str, run: Path, repo: Path) -> None:
    if (run / "result.json").exists():
        return
    env = {"HOME": str(ROOT / "home" / arm), "PATH": os.environ["PATH"], "USER": os.environ.get("USER", ""),
           "LANG": "C.UTF-8", "TERM": "dumb"}
    if arm in ARM_MODEL:
        env["CLAUDE_CODE_SUBAGENT_MODEL"] = ARM_MODEL[arm]
    prompt = (run / "prompt.txt").read_text() + ARM_SUFFIX.get(arm, "")
    cmd = ["claude", "-p", prompt, "--model", ARM_MODEL.get(arm, "opus"), "--output-format", "json",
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
    run = ROOT / "ref" / task["id"]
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
    _, _, task_id, arm, rep = sys.argv
    task = TASKS[task_id]
    run = RUNS / f"{task_id}-{arm}-{rep}"
    run.mkdir(parents=True, exist_ok=True)
    repo = prepare(task, run)
    run_agent(arm, run, repo)
    grade(task, run, repo)
    print(json.dumps(json.loads((run / "grade.json").read_text())))


if __name__ == "__main__":
    main()
