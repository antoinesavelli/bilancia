#!/usr/bin/env python3
"""Large-change benchmark for step 4 of the "On Opus" rule (split into Sonnet units only when the work
outgrows one context). Same replay as ../bench.py, whose helpers it imports; every test file the commit
touches is hidden (added, modified or deleted at grade time). Arms run from ../home/C:
N = native (no extra sentence), S = the owner asks for step 4.

  large.py ref TASK              grade parent and commit: which hidden tests the change must turn green
  large.py run TASK ARM REP      prepare, run the agent, grade (skips steps already done)
  large.py summary
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import bench  # noqa: E402

TASKS = {t["id"]: t for t in json.loads((ROOT / "tasks.json").read_text())}
RUNS, REF = ROOT / "runs", ROOT / "ref"
bench.AGENT_TIMEOUT_S = 4 * 60 * 60
bench.BUDGET_USD = "100"
NO_PEEK = ("\n\nWork only in this checkout: do not read any other clone or copy of this repository elsewhere "
           "on disk.")
STEP4 = ("\n\nThis is the owner asking: this change outgrows one context, so run it the way step 4 of the "
         "\"On Opus\" section of your user-level CLAUDE.md says: fix the shared interfaces in a plan doc "
         "first, dispatch Sonnet units that each edit in their own `isolation: \"worktree\"`, integrate, then "
         "verify once, on the integrated diff, in a fresh Opus subagent handed this original request.")


def test_changes(task: dict) -> list[tuple[str, str]]:
    out = bench.git(task["repo"], "show", "--name-status", "--format=", task["commit"])
    return [(l.split("\t")[0][0], l.split("\t")[-1]) for l in out.splitlines() if l.split("\t")[-1].startswith("tests/")]


def with_tests(task: dict) -> dict:
    """bench.task_prompt / bench.grade want hidden_tests: the commit's test modules that still exist."""
    ch = test_changes(task)
    return {**task, "hidden_tests": [p for s, p in ch if s != "D" and Path(p).name.startswith("test_")],
            "support": [p for s, p in ch if s != "D" and not Path(p).name.startswith("test_")],
            "deleted": [p for s, p in ch if s == "D"]}


def apply_tests(task: dict, repo: Path) -> None:
    for p in task["hidden_tests"] + task["support"]:
        (repo / p).write_text(bench.git(task["repo"], "show", f"{task['commit']}:{p}"))
    for p in task["deleted"]:
        (repo / p).unlink(missing_ok=True)


def passed_ids(repo: Path, tests: list[str]) -> list[str]:
    out = bench.sh(["uv", "run", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rA",
                    "--continue-on-collection-errors", *tests],
                   cwd=repo, timeout=1800)
    return sorted({l[7:].strip() for l in out.stdout.splitlines() if l.startswith("PASSED ")})


def test_defs(src: str) -> dict[str, str]:
    """name (Class::func or func) -> source dump of each test function in a module."""
    out = {}
    for node in ast.parse(src).body:
        items = [(f"{node.name}::", n) for n in node.body] if isinstance(node, ast.ClassDef) else [("", node)]
        for prefix, n in items:
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test"):
                out[prefix + n.name] = ast.dump(n)
    return out


def changed_tests(task: dict) -> list[str]:
    """Test functions the commit adds or edits: the target the change has to turn green."""
    out = []
    for path in task["hidden_tests"]:
        new = test_defs(bench.git(task["repo"], "show", f"{task['commit']}:{path}"))
        try:
            old = test_defs(bench.git(task["repo"], "show", f"{task['commit']}^:{path}"))
        except RuntimeError:
            old = {}
        out += [f"{path}::{name}" for name, body in new.items() if old.get(name) != body]
    return out


def in_target(test_id: str, target: set[str]) -> bool:
    return test_id.split("[")[0] in target


def sync(task: dict, repo: Path) -> None:
    bench.sh(["uv", "sync", "--all-groups", "--all-extras", "-q"], cwd=repo)
    if task.get("setup"):
        bench.sh(["bash", "-c", task["setup"]], cwd=repo)


def ref(task: dict) -> None:
    run = REF / task["id"]
    run.mkdir(parents=True, exist_ok=True)
    repo = bench.prepare(task, run)
    bench.sh(["git", "checkout", "-q", "-f", (run / "parent").read_text()], cwd=repo)
    bench.sh(["git", "clean", "-qfd", "tests"], cwd=repo)
    sync(task, repo)
    apply_tests(task, repo)
    at_parent = bench.pytest_counts(repo, task["hidden_tests"])
    parent_passed = passed_ids(repo, task["hidden_tests"])
    bench.sh(["git", "checkout", "-q", "-f", task["commit"]], cwd=repo)
    sync(task, repo)
    hidden, full = bench.pytest_counts(repo, task["hidden_tests"]), bench.pytest_counts(repo, ["tests"])
    changed = set(changed_tests(task))
    commit_passed = passed_ids(repo, task["hidden_tests"])
    target = sorted(t for t in commit_passed if in_target(t, changed))
    r_extra = {"turned_green": len(set(commit_passed) - set(parent_passed))}
    r = {"task": task["id"], "parent_hidden": at_parent["tail"], "target": target, "commit_passed": commit_passed,
         "commit_hidden": hidden["tail"], "commit_failing": hidden["failing"], "full": full["tail"],
         "full_failing": full["failing"], **r_extra}
    (run / "ref.json").write_text(json.dumps(r, indent=1))
    print(json.dumps({k: v for k, v in r.items() if k != "target"} | {"n_target": len(target)}))


def run(task: dict, arm: str, rep: str) -> None:
    rdir = RUNS / f"{task['id']}-{arm}-{rep}"
    rdir.mkdir(parents=True, exist_ok=True)
    repo = bench.prepare(task, rdir)
    if not (rdir / "result.json").exists():
        (rdir / "prompt.txt").write_text(bench.task_prompt(task) + NO_PEEK + (STEP4 if arm == "S" else ""))
    bench.run_agent("C", rdir, repo)
    if not (rdir / "grade.json").exists():
        for p in task["support"]:  # bench.grade writes the test modules; conftest/helpers and deletions first
            (repo / p).write_text(bench.git(task["repo"], "show", f"{task['commit']}:{p}"))
        for p in task["deleted"]:
            (repo / p).unlink(missing_ok=True)
        bench.grade(task, rdir, repo)
    g = json.loads((rdir / "grade.json").read_text())
    r = json.loads((REF / task["id"] / "ref.json").read_text())
    if "hidden_cc" not in g:  # bench.grade stops at a collection error; this counts every other module
        passed = set(passed_ids(repo, task["hidden_tests"]))
        g["hidden_cc"] = [len(passed & set(r["commit_passed"])), len(r["commit_passed"])]
        g["target_passed"], g["target_total"] = len(passed & set(r["target"])), len(r["target"])
    (rdir / "grade.json").write_text(json.dumps(g, indent=1))
    print(json.dumps(g))


def summary() -> None:
    print("run\thidden\thidden_cc\ttarget\tregressions\tsrc_files/lines\tcost$\tmin\tby_model")
    for p in sorted(RUNS.glob("*/grade.json")):
        d = json.loads(p.read_text())
        h = d["hidden"]
        print(f"{p.parent.name}\t{h['passed']}/{h['passed'] + h['failed']}\t{d['hidden_cc'][0]}/{d['hidden_cc'][1]}\t{d['target_passed']}/{d['target_total']}\t"
              f"{len(d['full']['regressions'])}\t{d['src_files']}/{d['src_lines']}\t{d['cost_usd']:.2f}\t"
              f"{d['wall_s'] / 60:.0f}\t{d['model_cost']}")
    for arm in "NS":
        ds = [json.loads(p.read_text()) for p in sorted(RUNS.glob(f"*-{arm}-*/grade.json"))]
        rates = [[(d["hidden_cc"][0], d["hidden_cc"][1]) for d in ds], [(d["target_passed"], d["target_total"]) for d in ds]]
        pooled = [sum(a for a, _ in r) / sum(b for _, b in r) for r in rates]
        means = [sum(a / b for a, b in r) / len(r) for r in rates]
        print(f"ALL {arm}: pooled hidden_cc {pooled[0]:.1%} target {pooled[1]:.1%}; per-task means {means[0]:.1%} {means[1]:.1%}; "
              f"${sum(d['cost_usd'] for d in ds):.2f} {sum(d['wall_s'] for d in ds) / 60:.0f} min")


if __name__ == "__main__":
    if sys.argv[1] == "summary":
        summary()
    elif sys.argv[1] == "ref":
        ref(with_tests(TASKS[sys.argv[2]]))
    else:
        run(with_tests(TASKS[sys.argv[2]]), sys.argv[3], sys.argv[4])
