#!/usr/bin/env python3
""""Before you ACT" benchmark: replay a mechanical, repeated commit as a task; arm S has Opus make every edit
itself, arm D has Opus hand the repeated edits to the on-disk local model (local-model-subagent skill) and check
them. Graded by checks that must exit 0, the commit's own tests where it has them, the full suite, and how many
of the commit's files end up byte-identical to the reference.

  dbench.py ref TASK_ID          grade the reference commit (checks must pass) and its parent (checks must fail)
  dbench.py run TASK_ID ARM REP  prepare, run the agent, grade (skips steps already done)
  dbench.py summary              one row per run
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bench import git, pytest_counts, sh  # noqa: E402  (read-only reuse of the replay helpers)

ROOT = Path(__file__).resolve().parent
HOME_C = ROOT.parent / "home" / "C"
RUNS = ROOT / "runs"
TASKS = {t["id"]: t for t in json.loads((ROOT / "tasks.json").read_text())}
AGENT_TIMEOUT_S = 120 * 60
BUDGET_USD = "20"
ARMS = {
    "S": "\n\nThis is the owner asking: make every edit yourself with your own tools; do not use subagents or the "
         "local model.",
    "D": "\n\nThis is the owner asking: this is a mechanical edit repeated across many files, so follow \"Before you "
         "ACT\" in <system-library>/AGENT_DOCTRINE.md and the local-model-subagent skill "
         "(<system-library>/skills/local-model-subagent/SKILL.md): hand each repeated file edit to "
         "the on-disk local model (the code model named in "
         "<system-library>/machines/workstation/model-routing.yaml, via `opencode run --agent build "
         "--dir` this repository) as literal before/after text, one file per call, and check every result yourself. "
         "Make yourself only what the local model cannot (file moves, anything that needs judgment). This sentence "
         "is the owner's go-ahead to use the local model: do not stop to ask.",
}


def task_prompt(task: dict) -> str:
    body = git(task["repo"], "show", "-s", "--format=%B", task["commit"])
    paras = [p for p in body.strip().split("\n\n")
             if not p.startswith("Co-Authored-By")
             and not any(p.startswith(d) for d in task["drop_paragraphs"])]
    accept = "Checks you cannot see will verify that the change is complete across the repository."
    if task["hidden_tests"]:
        numstat = git(task["repo"], "show", "--numstat", "--format=", task["commit"]).splitlines()
        roots = {l.split("\t")[2].split("/")[0].removesuffix(".py") for l in numstat
                 if l.split("\t")[2].endswith(".py") and not l.split("\t")[2].startswith("tests/")}
        imports = sorted({l for p in task["hidden_tests"]
                          for l in git(task["repo"], "show", f"{task['commit']}:{p}").splitlines()
                          if (m := re.match(r"^(?:from|import) (\w+)", l)) and m.group(1) in roots})
        accept += (" Acceptance tests you cannot see will replace the files under tests/ and must pass. They import:\n"
                   + "\n".join(imports))
    return ("Implement the following change in this repository, as its author described it:\n\n"
            + "\n\n".join(paras) + "\n\n" + accept
            + "\n\nThe existing test suite must stay green. Work autonomously: no one will answer questions. "
              "Do not push. When done, reply with a short summary of what you changed.")


def prepare(task: dict, run: Path) -> Path:
    repo = run / "repo"
    if repo.exists():
        return repo
    parent = git(task["repo"], "rev-parse", f"{task['commit']}^").strip()
    git(run, "clone", "-q", "--no-local", task["repo"], "repo")
    git(repo, "checkout", "-q", "-B", "bench", parent)
    git(repo, "remote", "remove", "origin")
    sync = sh(["uv", "sync", "--all-groups", "--all-extras", "-q"], cwd=repo)
    (run / "setup.log").write_text(sync.stdout + sync.stderr)
    (run / "parent").write_text(parent)
    (run / "prompt.txt").write_text(task_prompt(task))
    return repo


def run_agent(arm: str, run: Path, repo: Path) -> None:
    if (run / "result.json").exists():
        return
    xdg = run / "xdg"  # opencode's db, logs and cache land here, one per run, not in the shared home/C
    env = {"HOME": str(HOME_C), "PATH": os.environ["PATH"], "USER": os.environ.get("USER", ""),
           "LANG": "C.UTF-8", "TERM": "dumb", "XDG_DATA_HOME": str(xdg / "data"),
           "XDG_STATE_HOME": str(xdg / "state"), "XDG_CACHE_HOME": str(xdg / "cache")}
    cmd = ["claude", "-p", (run / "prompt.txt").read_text() + ARMS[arm], "--model", "opus", "--output-format",
           "json", "--permission-mode", "bypassPermissions", "--max-budget-usd", BUDGET_USD]
    t0 = time.time()
    try:
        out = sh(cmd, cwd=repo, env=env, timeout=AGENT_TIMEOUT_S)
        stdout, stderr, rc = out.stdout, out.stderr, out.returncode
    except subprocess.TimeoutExpired as e:
        stdout, stderr, rc = (e.stdout or b"").decode(), (e.stderr or b"").decode(), "timeout"
    t1 = time.time()
    (run / "agent.stderr").write_text(stderr)
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        result = {"raw_stdout": stdout[-5000:]}
    result.update(_t0=t0, _t1=t1, _wall_s=round(t1 - t0, 1), _rc=rc)
    (run / "result.json").write_text(json.dumps(result, indent=1))


def gpu_usage(t0: float, t1: float) -> dict:
    """devstral requests the pastore gateway logged in the run's window (other sessions' devstral calls would leak in)."""
    out = sh(["journalctl", "--user", "-u", "pastore-gateway", "--since", f"@{int(t0)}", "--until",
              f"@{int(t1) + 1}", "-o", "cat"]).stdout
    reqs = [dict(kv.split("=", 1) for kv in l.split() if "=" in kv) for l in out.splitlines()
            if l.startswith("request level=") and "model=devstral" in l]
    return {"requests": len(reqs), "run_s": round(sum(int(r["run_ms"]) for r in reqs) / 1000, 1),
            "wait_s": round(sum(int(r["wait_ms"]) for r in reqs) / 1000, 1),
            "sources": sorted({r["source"] for r in reqs})}


def local_tokens(run: Path) -> dict:
    """Token totals of the local model's assistant messages, from the run's own opencode db."""
    db = run / "xdg" / "data" / "opencode" / "opencode.db"
    if not db.exists():
        return {}
    tot = {"input": 0, "output": 0, "cache_read": 0, "messages": 0}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    for (data,) in con.execute("select data from message"):
        d = json.loads(data)
        if d.get("role") != "assistant":
            continue
        t = d.get("tokens") or {}
        tot["input"] += t.get("input", 0)
        tot["output"] += t.get("output", 0)
        tot["cache_read"] += (t.get("cache") or {}).get("read", 0)
        tot["messages"] += 1
    tot["sessions"] = con.execute("select count(*) from session").fetchone()[0]
    return tot


def tool_calls(session_id: str) -> dict:
    """Main-thread tool calls from the headless session's transcript: edits Opus made, opencode calls it ran."""
    paths = list((HOME_C / ".claude" / "projects").glob(f"*/{session_id}.jsonl"))
    counts = {"edit": 0, "bash": 0, "opencode": 0, "agent": 0, "other": 0}
    for line in paths[0].read_text().splitlines() if paths else []:
        msg = json.loads(line).get("message") or {}
        for c in msg.get("content") or [] if isinstance(msg.get("content"), list) else []:
            if c.get("type") != "tool_use":
                continue
            name = c["name"]
            if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                counts["edit"] += 1
            elif name == "Bash":
                counts["bash"] += 1
                counts["opencode"] += "opencode run" in c["input"].get("command", "")
            elif name in ("Agent", "Task"):
                counts["agent"] += 1
            else:
                counts["other"] += 1
    return counts


def checks(task: dict, repo: Path) -> list[bool]:
    return [sh(["bash", "-c", c], cwd=repo).returncode == 0 for c in task["checks"]]


def ref_match(task: dict, repo: Path) -> tuple[int, int]:
    """Files the commit added or changed (not uv.lock) whose content in the run equals the reference."""
    names = git(task["repo"], "show", "--name-only", "--diff-filter=d", "-M", "--format=", task["commit"]).split()
    names = [n for n in names if n != "uv.lock"]
    same = sum((repo / n).is_file() and (repo / n).read_text() == git(task["repo"], "show", f"{task['commit']}:{n}")
               for n in names)
    return same, len(names)


def grade(task: dict, run: Path, repo: Path) -> None:
    if (run / "grade.json").exists():
        return
    parent = (run / "parent").read_text()
    sh(["git", "add", "-A", "-N"], cwd=repo)
    (run / "diff.patch").write_text(git(repo, "diff", parent))
    numstat = git(repo, "diff", "--numstat", parent).splitlines()
    same, total = ref_match(task, repo)
    ck = checks(task, repo)
    for path in task["hidden_tests"]:
        (repo / path).write_text(git(task["repo"], "show", f"{task['commit']}:{path}"))
    hidden = pytest_counts(repo, task["hidden_tests"]) if task["hidden_tests"] else None
    if hidden:
        hidden["new_failing"] = [t for t in hidden["failing"] if t not in task["known_failures"]]
    full = pytest_counts(repo, ["tests"])
    full["regressions"] = [t for t in full["failing"]
                           if t not in task["known_failures"] and t.split("::")[0] not in task["hidden_tests"]]
    r = json.loads((run / "result.json").read_text())
    g = {"checks": ck, "hidden": hidden, "full": full, "ref_match": [same, total],
         "files": len(numstat),
         "lines": sum(int(a) + int(d) for a, d, _ in (l.split("\t") for l in numstat) if a != "-"),
         "cost_usd": r.get("total_cost_usd"), "wall_s": r.get("_wall_s"), "turns": r.get("num_turns"),
         "is_error": r.get("is_error"), "rc": r.get("_rc"),
         "model_usage": {m: {k: u.get(k) for k in ("inputTokens", "outputTokens", "cacheReadInputTokens",
                                                   "cacheCreationInputTokens", "costUSD")}
                         for m, u in (r.get("modelUsage") or {}).items()},
         "tools": tool_calls(r["session_id"]) if r.get("session_id") else {},
         "local_tokens": local_tokens(run)}
    # Only a run that started opencode owns the window's devstral requests; a parallel S run would see D's.
    # gpu["sources"] should number g["local_tokens"]["sessions"]; more means another session's calls leaked in.
    g["gpu"] = gpu_usage(r["_t0"], r["_t1"]) if g["local_tokens"] else {"requests": 0, "run_s": 0, "wait_s": 0}
    (run / "grade.json").write_text(json.dumps(g, indent=1))


def ok(g: dict) -> bool:
    return all(g["checks"]) and not g["full"]["regressions"] and not (g["hidden"] or {}).get("new_failing")


def summary() -> None:
    print("run\tok\tchecks\thidden\tregr\tref_match\tcost$\twall_s\tedits\topencode\tgpu_s\tlocal_tok_in/out")
    for p in sorted(RUNS.glob("*/grade.json")):
        g = json.loads(p.read_text())
        h = g["hidden"]
        hidden = f"{h['passed']}/{h['passed'] + h['failed']}" if h else "-"
        lt = g["local_tokens"]
        print(f"{p.parent.name}\t{ok(g)}\t{sum(g['checks'])}/{len(g['checks'])}\t{hidden}\t{len(g['full']['regressions'])}\t"
              f"{g['ref_match'][0]}/{g['ref_match'][1]}\t{g['cost_usd']:.2f}\t{g['wall_s']}\t{g['tools'].get('edit')}\t"
              f"{g['tools'].get('opencode')}\t{g['gpu']['run_s']}\t{lt.get('input')}/{lt.get('output')}")


def ref(task: dict) -> None:
    run = ROOT / "ref" / task["id"]
    run.mkdir(parents=True, exist_ok=True)
    repo = prepare(task, run)
    before = checks(task, repo)
    git(repo, "checkout", "-q", task["commit"])
    after = checks(task, repo)
    hidden = pytest_counts(repo, task["hidden_tests"]) if task["hidden_tests"] else None
    full = pytest_counts(repo, ["tests"])
    print(json.dumps({"task": task["id"], "checks_parent": before, "checks_ref": after,
                      "ref_match": ref_match(task, repo), "hidden": hidden and hidden["tail"],
                      "full": full["tail"], "failing": full["failing"]}))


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
