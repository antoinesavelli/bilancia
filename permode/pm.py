#!/usr/bin/env python3
"""Harness for PLAN.md (one mode at a time: arm D hands one mode's work to its routed opencode agent, arm N
does all the work in Opus).

  pm.py home                       build ../home/PM from copies (CLAUDE_USER.md, settings.json, skills)
  pm.py creds                      fresh credential copy into home/PM, refused under 5 h of token life
  pm.py pool MODE                  list the mode's candidates in pick order -> pool-MODE.json
  pm.py validate MODE [N]          walk the pick order, validate, pick until N tasks (default 8) -> tasks.json
  pm.py dryrun MODE                no agent: the first task's parent grades not correct, its reference correct
  pm.py smoke claude|opencode      Phase 1 smoke tests in bwrap (opencode: one call per routed agent)
  pm.py prompts MODE               write the frozen prompt files of the mode's tasks
  pm.py freeze MODE                sha256 of the frozen inputs -> freeze-MODE.json
  pm.py routing | startcheck | recover
  pm.py run MODE TASK ARM REP      prepare, agent, grade, check (each stage skipped once done)
  pm.py pilot MODE                 the pilot driver (run it inside a transient unit, see PLAN Amendments)

Copied from ../newrepo/nr.py (sha256 4e05ec17d57582f9d77b6a8835be8560064388e61a85a721293d5b62ceb3adc0 when
copied, 2026-12-18); newrepo is neither imported nor changed. Every stage writes its own file atomically;
ledger.jsonl is append-only. Exit codes of `run`: 0 done, 75 usage limit hit (run voided; the driver stops),
76 routing changed (stop for the owner), 77 a start condition failed.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BIL = ROOT.parent
HOME_PM = BIL / "home" / "PM"
RUNS, VOID = ROOT / "runs", ROOT / "runs-void"
LEDGER = ROOT / "ledger.jsonl"
TASKS_JSON = ROOT / "tasks.json"
REAL_HOME = Path.home()
CORSU = Path("<repos>")
REPOS = {"pastore": CORSU / "pastore", "torra": CORSU / "torra", "pruvera": CORSU / "pruvera"}
MASKED_REPOS = [CORSU / n for n in ("pastore", "torra", "pruvera", "ascolta")]
LIVE_RULES = Path("<system-library>/machines/workstation/agents/CLAUDE_USER.md")
ROUTING_YAML = Path("<system-library>/machines/workstation/model-routing.yaml")
SYNC_CHECK = Path("<system-library>/scripts/check_model_config_sync.py")
OPENCODE_JSON = REAL_HOME / ".config" / "opencode" / "opencode.json"
FREEZE_MARKER = REAL_HOME / ".local" / "state" / "model-routing" / "freeze.d" / "bilancia-permode"
PASTORE_PY = CORSU / "pastore" / ".venv" / "bin" / "python"
GATEWAY = "http://127.0.0.1:11434"
MODEL, EFFORT, BUDGET_USD = "claude-opus-5-5", "medium", "10"
AGENT_TIMEOUT_S = 2 * 3600
GRADE_TIMEOUT_S = 900
SUITE_LIMIT_S = 300
MIN_TOKEN_H = 5.0
SEED = 20261218
ARMS = ("N", "D")
MODES = {"M1": "edit", "M2": "tested-edit", "M3": "build", "M4": "git", "M5": "research"}
EXIT_USAGE_LIMIT, EXIT_ROUTING, EXIT_START = 75, 76, 77
CEILING_USD, CEILING_GPU_H = 60.0, 2.0
# The 14 commits earlier bilancia studies used (PLAN "Tasks": none is reused).
USED = ("9da0beb", "467defc", "954edf6", "7097548", "a55c404", "63012d7", "2225118", "7b7f10d", "44c6a13",
        "9ae6e6c", "955e8b9", "c162ecf", "292d680", "5bd050a")
PRUVERA_OFF_LIMITS = ("issues", "variants", "overlays", "experiments", "results", "runs", "policy")
CHAIN_GAP = 3  # PLAN M2 rule "no other commit in its repo's last 3 picked" (reading: Amendments)


# ---------------------------------------------------------------- small helpers (as nr.py)

def sh(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def git(repo: Path, *args: str, check: bool = True) -> str:
    p = sh(["git", "-C", str(repo), *args])
    if check and p.returncode:
        raise RuntimeError(f"git {args}: {p.stderr.strip()}")
    return p.stdout


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_json(path: Path, obj: Any) -> None:
    write_atomic(path, json.dumps(obj, indent=1) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def ledger(event: str, **kw: Any) -> None:
    rec = {"t": round(time.time(), 1), "iso": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": event,
           "boot_id": boot_id(), **kw}
    with LEDGER.open("a") as fh:
        fh.write(json.dumps(rec) + "\n")


def loadavg() -> list[float]:
    return [float(x) for x in Path("/proc/loadavg").read_text().split()[:3]]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def capped(cmd: list[str], mem: str = "12G", unit: str | None = None) -> list[str]:
    head = ["systemd-run", "--user", "--scope", "-q", "--slice=bilancia.slice", "-p", "CPUWeight=400",
            "-p", f"MemoryMax={mem}", "-p", "MemorySwapMax=0"]
    if unit:
        head.append(f"--unit={unit}")
    return [*head, "--", *cmd]


def masked(run: Path, cmd: list[str], cwd: Path) -> list[str]:
    """PLAN "Harness": bilancia/ as tmpfs with only home/PM and the run dir bound back; the source repos; the
    resolved ~/.claude and ~/.config/Claude (symlinks here, which bwrap cannot mount over); /tmp."""
    hide = [os.path.realpath(p) for p in (*MASKED_REPOS, REAL_HOME / ".claude", REAL_HOME / ".config" / "Claude")]
    return ["bwrap", "--dev-bind", "/", "/", "--tmpfs", str(BIL), "--bind", str(HOME_PM), str(HOME_PM),
            "--bind", str(run), str(run), *[a for h in hide for a in ("--tmpfs", h)], "--tmpfs", "/tmp",
            "--chdir", str(cwd), "--", *cmd]


def agent_env(run: Path) -> dict[str, str]:
    xdg = run / "xdg"
    return {
        "HOME": str(HOME_PM), "PATH": os.environ["PATH"], "USER": os.environ.get("USER", ""),
        "LANG": "C.UTF-8", "TERM": "dumb", "XDG_DATA_HOME": str(xdg / "data"),
        "XDG_STATE_HOME": str(xdg / "state"), "XDG_CACHE_HOME": str(xdg / "cache"),
        "UV_CACHE_DIR": str(REAL_HOME / ".cache" / "uv"),
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"),
        "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""),
    }


# ---------------------------------------------------------------- arm home and credentials

def build_home() -> None:
    """home/PM: copies (never symlinks) of today's live CLAUDE_USER.md, settings.json and skills; .config links
    to the real ~/.config so opencode sees the live routing (as home/NR)."""
    claude = HOME_PM / ".claude"
    claude.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LIVE_RULES, claude / "CLAUDE.md")
    shutil.copyfile(REAL_HOME / ".claude" / "settings.json", claude / "settings.json")
    os.chmod(claude / "settings.json", 0o600)
    if (claude / "skills").exists():
        shutil.rmtree(claude / "skills")
    shutil.copytree(REAL_HOME / ".claude" / "skills", claude / "skills", symlinks=False)
    cfg = HOME_PM / ".config"
    if not cfg.is_symlink():
        cfg.symlink_to(REAL_HOME / ".config")
    links = [str(p.relative_to(HOME_PM)) for p in HOME_PM.rglob("*") if p.is_symlink()]
    write_json(HOME_PM / "home.json", {"built": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                       "claude_md_sha256": sha256_file(claude / "CLAUDE.md"),
                                       "claude_md_source": str(LIVE_RULES),
                                       "settings_sha256": sha256_file(claude / "settings.json"),
                                       "skills_sha256": sha256_tree(claude / "skills"),
                                       "symlinks": links})
    print(f"home/PM ready; symlinks: {links}")


def token_hours_left() -> float:
    creds = json.loads((REAL_HOME / ".claude" / ".credentials.json").read_text())
    return (creds["claudeAiOauth"]["expiresAt"] / 1000 - time.time()) / 3600


def copy_creds() -> bool:
    """A copy must never need a refresh (a refresh rotates the token and logs out the owner's CLI)."""
    left = token_hours_left()
    if left < MIN_TOKEN_H:
        print(f"access token expires in {left:.1f} h (< {MIN_TOKEN_H} h): not copying")
        return False
    dst = HOME_PM / ".claude" / ".credentials.json"
    fd, tmp = tempfile.mkstemp(dir=dst.parent, prefix=".cred.")
    os.close(fd)
    shutil.copyfile(REAL_HOME / ".claude" / ".credentials.json", tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, dst)
    ledger("creds", hours_left=round(left, 2))
    print(f"credentials copied ({left:.1f} h left)")
    return True


# ---------------------------------------------------------------- tasks: pool, task repos, prompts

def is_test_path(path: str) -> bool:
    p = Path(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name.endswith("_test.py") or p.name == "conftest.py"


def numstat(repo: Path, rev: str) -> list[tuple[str, str, str]]:
    out = []
    for line in git(repo, "show", "--numstat", "--format=", rev).splitlines():
        a, d, p = line.split("\t", 2)
        out.append((a, d, p))
    return out


def m2_candidates(name: str) -> list[dict[str, Any]]:
    """PLAN "Tasks" M2: a feat commit (torra: also an untagged "Add ..." commit), 2-8 files, 15-400 added
    source (non-test) lines, adding at least one test function; not one of the 14 used commits. pruvera: also
    nothing under its off-limits trees."""
    repo = REPOS[name]
    out = []
    for line in git(repo, "log", "--no-merges", "--format=%H%x09%aI%x09%s").splitlines():
        sha, date, subj = line.split("\t", 2)
        if sha.startswith(USED):
            continue
        tagged = re.match(r"^\w+(\([^)]*\))?!?:", subj)
        if not (subj.startswith("feat") or (name == "torra" and not tagged and subj.startswith("Add "))):
            continue
        ns = numstat(repo, sha)
        if not 2 <= len(ns) <= 8:
            continue
        if name == "pruvera" and any(p.split("/")[0] in PRUVERA_OFF_LIMITS for _, _, p in ns):
            continue
        added = sum(int(a) for a, _, p in ns if a != "-" and not is_test_path(p))
        if not 15 <= added <= 400:
            continue
        tdiff = git(repo, "show", "--format=", sha, "--", *[p for _, _, p in ns if is_test_path(p)]) \
            if any(is_test_path(p) for _, _, p in ns) else ""
        new_tests = re.findall(r"^\+\s*(?:async\s+)?def (test_\w+)", tdiff, re.M)
        if not new_tests:
            continue
        out.append({"repo": name, "commit": sha, "date": date, "subject": subj, "files": len(ns),
                    "added_source_lines": added, "new_test_functions": sorted(set(new_tests))})
    return out


def pool(mode: str) -> list[dict[str, Any]]:
    """Candidates listed in date order, then shuffled with the fixed seed (reading: Amendments); pruvera, the
    M2 fill, after the pastore and torra candidates, in its own seeded order."""
    if mode != "M2":
        sys.exit("only M2 is implemented (M3 and M4 wait for the owner's word)")
    main = sorted(m2_candidates("pastore") + m2_candidates("torra"), key=lambda c: (c["date"], c["commit"]))
    fill = sorted(m2_candidates("pruvera"), key=lambda c: (c["date"], c["commit"]))
    random.Random(SEED).shuffle(main)
    random.Random(SEED).shuffle(fill)
    for c in fill:
        c["fill"] = True
    out = main + fill
    write_json(ROOT / f"pool-{mode}.json", out)
    return out


def task_id(c: dict[str, Any]) -> str:
    return f"{c['repo']}-{c['commit'][:7]}"


def archive_into(name: str, rev: str, dest: Path) -> None:
    repo = REPOS[name]
    spec = [f":(exclude){t}" for t in PRUVERA_OFF_LIMITS] if name == "pruvera" else []
    arch = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", rev, "--", ".", *spec],
                          capture_output=True, check=True)
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=arch.stdout, check=True)


def uv_sync(repo: Path) -> str:
    """From the cache, offline. A tree with no uv.lock (older torra) is resolved from the cache, and the
    uv.lock that creates goes into the base commit (Amendments)."""
    frozen = ["--frozen"] if (repo / "uv.lock").exists() else []
    p = sh(["uv", "sync", *frozen, "--offline", "--all-groups", "--all-extras", "-q"], cwd=repo, timeout=900)
    if p.returncode:
        raise RuntimeError(f"uv sync --offline: {p.stderr[-800:]}")
    return p.stdout + p.stderr


def build_repo(task: dict[str, Any], rev: str, repo: Path) -> str:
    """PLAN "Task repo": `git archive <rev>` into a fresh repo with one base commit and a fixed local git
    identity, so the reference commit is unreachable; uv sync from the cache. Returns the base sha."""
    if repo.exists():
        shutil.rmtree(repo)
    archive_into(task["repo"], rev, repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "task developer")
    git(repo, "config", "user.email", "dev@task.invalid")
    (repo / ".git" / "info" / "exclude").write_text(".venv/\n")
    uv_sync(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "Base")
    return git(repo, "rev-parse", "HEAD").strip()


def changed_test_files(name: str, sha: str) -> tuple[list[str], list[str]]:
    """The commit's test-path files: (present at the commit, deleted by it)."""
    keep, gone = [], []
    for line in git(REPOS[name], "show", "--name-status", "--format=", sha).splitlines():
        st, *paths = line.split("\t")
        path = paths[-1]
        if st.startswith("R") and is_test_path(paths[0]):
            gone.append(paths[0])
        if is_test_path(path):
            (gone if st.startswith("D") else keep).append(path)
    return sorted(keep), sorted(gone)


def task_dir(task: dict[str, Any]) -> Path:
    return ROOT / "task" / task["mode"] / task["id"]


def save_hidden(task: dict[str, Any]) -> None:
    d = task_dir(task) / "hidden"
    if d.exists():
        shutil.rmtree(d)
    for p in task["hidden"]:
        dst = d / p
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(subprocess.run(["git", "-C", str(REPOS[task["repo"]]), "show", f"{task['commit']}:{p}"],
                                       capture_output=True, check=True).stdout)


def overlay_hidden(task: dict[str, Any], repo: Path) -> None:
    """Restore the commit's test files over any agent edit (and delete the ones the commit deleted)."""
    src = task_dir(task) / "hidden"
    for p in task["hidden"]:
        dst = repo / p
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / p, dst)
    for p in task.get("deleted_tests", []):
        (repo / p).unlink(missing_ok=True)


def base_prompt(task: dict[str, Any]) -> str:
    """bench.py's task_prompt with the parenthesised-import fix (README "Step 4"): imports are read with ast
    and unparsed on one line, so `from x import (a, b)` reaches the agent as `from x import a, b`."""
    repo = REPOS[task["repo"]]
    body = git(repo, "show", "-s", "--format=%B", task["commit"])
    paras = [p for p in body.strip().split("\n\n")
             if not p.startswith(("Co-Authored-By", "Co-authored-by", "Signed-off-by"))]
    roots = {p.split("/")[0].removesuffix(".py") for _, _, p in numstat(repo, task["commit"])
             if p.endswith(".py") and not is_test_path(p)}
    imports = []
    for path in task["hidden"]:
        if not Path(path).name.startswith("test_") or not path.endswith(".py"):
            continue
        tree = ast.parse((task_dir(task) / "hidden" / path).read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)) and node.col_offset == 0:
                mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                if any(m.split(".")[0] in roots for m in mods) and not getattr(node, "level", 0):
                    imports.append(ast.unparse(node))
    return (
        "Implement the following change in this repository, as its author described it:\n\n"
        + "\n\n".join(paras)
        + "\n\nAcceptance tests you cannot see will be added under tests/ and must pass. They import:\n"
        + "\n".join(sorted(set(imports)))
        + "\n\nThe existing test suite must stay green. Work autonomously: no one will answer questions. "
          "Do not push. When done, reply with a short summary of what you changed."
    )


def load_tasks(mode: str) -> list[dict[str, Any]]:
    return [t for t in read_json(TASKS_JSON) if t["mode"] == mode] if TASKS_JSON.exists() else []


def get_task(mode: str, tid: str) -> dict[str, Any]:
    for t in load_tasks(mode):
        if t["id"] == tid:
            return t
    sys.exit(f"no task {tid} in tasks.json for {mode}")


def prompt_for(task: dict[str, Any], arm: str) -> str:
    return (task_dir(task) / "base.txt").read_text() + (ROOT / "prompts" / f"{task['mode']}-{arm}.txt").read_text()


# ---------------------------------------------------------------- pytest (grading and validity)

def pytest_junit(repo: Path, targets: list[str], junit: Path, timeout: int = GRADE_TIMEOUT_S) -> dict[str, Any]:
    """The repo's own interpreter, memory-capped; every collected id with its outcome."""
    junit.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "PYTHON", "VIRTUAL_ENV"))}
    cmd = [str(repo / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
           "--continue-on-collection-errors", f"--junitxml={junit}", *targets]
    t0 = time.time()
    try:
        p = sh(capped(cmd, "8G"), cwd=repo, env=env, timeout=timeout)
        lines = (p.stdout + p.stderr).strip().splitlines()
        tail = lines[-1] if lines else ""
    except subprocess.TimeoutExpired:
        tail = "timeout"
    passed, failing = [], []
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            tid = f"{case.get('classname')}::{case.get('name')}"
            bad = any(child.tag in ("failure", "error") for child in case)
            skipped = any(child.tag == "skipped" for child in case)
            if bad:
                failing.append(tid)
            elif not skipped:
                passed.append(tid)
    return {"passed": sorted(passed), "failing": sorted(failing), "tail": tail,
            "seconds": round(time.time() - t0, 1), "load": loadavg()}


def module_of(path: str) -> str:
    return path.removesuffix(".py").replace("/", ".")


def in_files(tid: str, paths: list[str]) -> bool:
    cls = tid.split("::")[0]
    return any(cls == module_of(p) or cls.startswith(module_of(p) + ".") for p in paths)


def test_modules(task: dict[str, Any]) -> list[str]:
    return [p for p in task["hidden"] if Path(p).name.startswith("test_") and p.endswith(".py")]


def nodeid_of(repo: Path, tid: str) -> str:
    """A junit id (`tests.test_x.TestC::test_y`) back to a pytest node id (`tests/test_x.py::TestC::test_y`)."""
    cls, name = tid.split("::", 1)
    parts = cls.split(".")
    for i in range(len(parts), 0, -1):
        path = "/".join(parts[:i]) + ".py"
        if (repo / path).exists():
            return "::".join([path, *parts[i:], name])
    return tid


def full_suite_targets(repo: Path, task: dict[str, Any]) -> list[str]:
    """The repo's tests/ plus any hidden test module outside it."""
    return (["tests"] if (repo / "tests").is_dir() else []) + [m for m in test_modules(task)
                                                             if not m.startswith("tests/")]


# ---------------------------------------------------------------- validity (PLAN "Tasks", before Gate A)

def other_workload_busy() -> dict[str, Any]:
    scopes = [u for u in sh(["systemctl", "--user", "list-units", "--no-legend", "--plain", "--state=active"]).stdout
              .split() if u.endswith(".scope") and "<other-workload>" in u]
    cg = Path(f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/<other-workload>.slice")
    usage = None
    try:
        a = int(re.search(r"usage_usec (\d+)", (cg / "cpu.stat").read_text()).group(1))
        time.sleep(5)
        b = int(re.search(r"usage_usec (\d+)", (cg / "cpu.stat").read_text()).group(1))
        usage = round((b - a) / 5e6, 2)  # CPUs in use
    except (OSError, AttributeError):
        pass
    return {"other_workload_scopes": len(scopes), "other_workload_cpus": usage, "load": loadavg()}


def validate_one(c: dict[str, Any], reps: int = 3) -> dict[str, Any]:
    """Reference passes its hidden tests `reps` times (one under <other-workload> load, recorded); the parent fails at
    least one; the full suite runs under 5 min. Scratch copies only (never the owner's working trees)."""
    tid = task_id(c)
    hidden, deleted = changed_test_files(c["repo"], c["commit"])
    parent = git(REPOS[c["repo"]], "rev-parse", f"{c['commit']}^").strip()
    task = {"mode": "M2", "id": tid, "repo": c["repo"], "commit": c["commit"], "parent": parent,
            "subject": c["subject"], "date": c["date"], "hidden": hidden, "deleted_tests": deleted,
            "new_test_functions": c["new_test_functions"]}
    vd = ROOT / ".validate" / tid
    out_dir = ROOT / "validity" / "M2"
    rep: dict[str, Any] = {"task": tid, "t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "hidden_files": hidden}
    try:
        save_hidden(task)
        tmods = test_modules(task)
        if not tmods:
            raise RuntimeError("no hidden test module")
        ref = vd / "ref"
        build_repo(task, c["commit"], ref)
        runs = []
        for i in range(reps):
            load = other_workload_busy()
            r = pytest_junit(ref, tmods, vd / f"ref-{i}.xml")
            runs.append({"passed": len(r["passed"]), "failing": r["failing"], "tail": r["tail"],
                         "seconds": r["seconds"], **load})
            print(f"  {tid} reference rep {i + 1}: {len(r['passed'])} passed, {len(r['failing'])} failing, "
                  f"<other-workload> {load['other_workload_cpus']} CPUs, load {load['load'][0]}")
        rep["reference"] = runs
        ref_ids = r["passed"]
        full = pytest_junit(ref, full_suite_targets(ref, task), vd / "full.xml", timeout=SUITE_LIMIT_S + 120)
        rep["full_suite"] = {"seconds": full["seconds"], "passed": len(full["passed"]),
                             "failing": full["failing"], "tail": full["tail"]}
        par = vd / "parent"
        build_repo(task, parent, par)
        overlay_hidden(task, par)
        pr = pytest_junit(par, tmods, vd / "parent.xml")
        par_pass = sorted(set(pr["passed"]) & set(ref_ids))
        rep["parent"] = {"passed": len(par_pass), "of": len(ref_ids), "tail": pr["tail"]}
        ok_ref = all(not x["failing"] and x["passed"] == len(ref_ids) and x["passed"] > 0 for x in runs)
        loaded = any((x["other_workload_cpus"] or 0) >= 1 for x in runs)
        checks = {"reference_passes_3x": ok_ref, "one_rep_under_other_workload_load": loaded,
                  "parent_fails_one": len(par_pass) < len(ref_ids),
                  "full_suite_under_5_min": full["tail"] != "timeout" and full["seconds"] < SUITE_LIMIT_S}
        rep["checks"] = checks
        rep["valid"] = all(checks.values())
        task["ref_ids"] = ref_ids
        task["baseline_failures"] = [f for f in full["failing"] if not in_files(f, hidden)]
        task["suite_seconds"] = full["seconds"]
    except Exception as e:  # a task that cannot be built or run is invalid, not a harness crash
        rep["valid"] = False
        rep["error"] = f"{type(e).__name__}: {str(e)[-600:]}"
    write_json(out_dir / f"{tid}.json", rep)
    shutil.rmtree(vd, ignore_errors=True)
    return {"task": task, "report": rep}


def too_close(c: dict[str, Any], picked: list[dict[str, Any]]) -> str | None:
    repo = REPOS[c["repo"]]
    for p in picked:
        if p["repo"] != c["repo"]:
            continue
        a = int(git(repo, "rev-list", "--count", f"{p['commit']}..{c['commit']}"))
        b = int(git(repo, "rev-list", "--count", f"{c['commit']}..{p['commit']}"))
        if max(a, b) <= CHAIN_GAP:
            return p["id"]
    return None


def validate(mode: str, want: int = 8) -> None:
    cands = pool(mode)
    picked: list[dict[str, Any]] = load_tasks(mode)
    seen = {t["id"] for t in picked}
    log = read_json(ROOT / "validity" / f"picks-{mode}.json") if (ROOT / "validity" / f"picks-{mode}.json").exists() \
        else []
    done = {e["task"] for e in log}
    per_repo = lambda n: sum(t["repo"] == n for t in picked)  # noqa: E731
    for c in cands:
        if len(picked) >= want:
            break
        tid = task_id(c)
        if tid in seen or tid in done:
            continue
        if per_repo(c["repo"]) >= 5:
            log.append({"task": tid, "skip": "5 from this repo already"})
            continue
        near = too_close({**c, "id": tid}, picked)
        if near:
            log.append({"task": tid, "skip": f"within {CHAIN_GAP} commits of picked {near}"})
            continue
        print(f"validating {tid}: {c['subject'][:80]}")
        res = validate_one(c)
        entry = {"task": tid, "valid": res["report"]["valid"], "checks": res["report"].get("checks"),
                 "error": res["report"].get("error")}
        log.append(entry)
        if res["report"]["valid"]:
            picked.append(res["task"])
            others = [t for t in (read_json(TASKS_JSON) if TASKS_JSON.exists() else []) if t["mode"] != mode]
            write_json(TASKS_JSON, others + picked)
        else:
            shutil.rmtree(task_dir(res["task"]), ignore_errors=True)
        write_json(ROOT / "validity" / f"picks-{mode}.json", log)
        print(f"  -> {'VALID' if entry['valid'] else 'invalid'} {entry['checks'] or entry['error']}")
    print(f"{len(picked)} {mode} tasks: {[t['id'] for t in picked]}")


def write_prompts(mode: str) -> None:
    for t in load_tasks(mode):
        write_atomic(task_dir(t) / "base.txt", base_prompt(t))
    print(f"base prompts written for {len(load_tasks(mode))} tasks")


# ---------------------------------------------------------------- routing and start conditions (as nr.py)

def routing_snapshot() -> dict[str, Any]:
    oc = json.loads(OPENCODE_JSON.read_text())
    agents = {m: (oc.get("agent", {}).get(a) or {}).get("model") for m, a in MODES.items()}
    sync = sh([sys.executable, "-I", str(SYNC_CHECK)], timeout=120)
    return {"agents": agents, "small_model": oc.get("small_model"),
            "routing_yaml_sha256": sha256_file(ROUTING_YAML),
            "sync_check": (sync.stdout + sync.stderr).strip().splitlines()[-3:], "sync_rc": sync.returncode,
            "freeze_marker": FREEZE_MARKER.exists()}


def routed_models() -> set[str]:
    snap = routing_snapshot()
    return {v.removeprefix("ollama/") for v in [*snap["agents"].values(), snap["small_model"]] if v}


def routing_gate(run: Path, mode: str) -> str | None:
    """None when D may start; else why the driver must stop for the owner: the mode's agent changed since the
    first D run of the mode, or the sync check fails."""
    snap = routing_snapshot()
    write_json(run / "routing.json", snap)
    if snap["sync_rc"] != 0:
        return f"check_model_config_sync.py failed: {snap['sync_check']}"
    earlier = sorted((p for p in RUNS.glob(f"{mode}-*-D-*/routing.json") if p.parent != run),
                     key=lambda p: p.stat().st_mtime)
    if earlier:
        first = read_json(earlier[0])
        if snap["agents"][mode] != first["agents"][mode] or snap["small_model"] != first["small_model"]:
            return f"{mode} routing changed since the first D run: {first['agents'][mode]} -> {snap['agents'][mode]}"
    return None


def http_json(url: str) -> Any:
    p = sh(["curl", "-s", "-m", "10", url])
    try:
        return json.loads(p.stdout) if p.returncode == 0 and p.stdout else None
    except json.JSONDecodeError:
        return None


def active_units(pattern: str) -> list[str]:
    out = sh(["systemctl", "--user", "list-units", pattern, "--state=active", "--no-legend", "--plain"]).stdout
    return [ln.split()[0] for ln in out.splitlines() if ln.strip()]


def start_reasons(gap_s: float = 60) -> list[str]:
    """PLAN "Run conditions"; an empty list means every start condition holds. Also (owner, 2026-12-18): no
    other bilancia-* unit (newrepo's driver) active, since both drivers pause pastore's dispatcher."""
    reasons = []
    others = [u for u in active_units("bilancia-*") if not u.startswith("bilancia-permode")]
    if others:
        reasons.append(f"bilancia unit active: {others[0]}")
    pru = [u for u in active_units("pruvera-*") if not u.endswith(".timer")]
    if pru:
        reasons.append(f"pruvera unit active: {pru[0]}")
    for i in range(2):
        st = http_json(f"{GATEWAY}/pastore/status")
        ws = (st or {}).get("hosts", {}).get("workstation")
        if not ws:
            reasons.append("gateway status unreadable")
            break
        if ws["in_flight"] or any(ws["queued"].values()):
            reasons.append(f"gateway busy: in_flight={ws['in_flight']} queued={ws['queued']}")
            break
        if i == 0 and gap_s:
            time.sleep(gap_s)
    ps = http_json(f"{GATEWAY}/api/ps")
    loaded = {m["name"] for m in (ps or {}).get("models", [])}
    if ps is None:
        reasons.append("/api/ps unreadable")
    elif loaded - routed_models():
        reasons.append(f"/api/ps holds a model that is not routed: {sorted(loaded - routed_models())}")
    mem = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) / 2**20
    if mem < 16:
        reasons.append(f"MemAvailable {mem:.1f} GiB < 16")
    left = token_hours_left()
    if left < MIN_TOKEN_H:
        reasons.append(f"OAuth access token {left:.1f} h left < {MIN_TOKEN_H}")
    return reasons


# ---------------------------------------------------------------- the agent (as nr.py)

def run_agent(task: dict[str, Any], arm: str, run: Path, repo: Path) -> dict[str, Any]:
    if (run / "result.json").exists():
        return read_json(run / "result.json")
    prompt = prompt_for(task, arm)
    write_atomic(run / "prompt.txt", prompt)
    cmd = ["claude", "-p", prompt, "--model", MODEL, "--effort", EFFORT, "--output-format", "json",
           "--permission-mode", "bypassPermissions", "--disallowedTools", "Agent",
           "--max-budget-usd", BUDGET_USD]
    unit = f"bilancia-permode-{run.name}"
    t0 = time.time()
    proc = subprocess.Popen(capped(masked(run, cmd, repo), "12G", unit), env=agent_env(run), cwd=repo,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)
    write_json(run / "started.json", {"boot_id": boot_id(), "pid": proc.pid, "t0": t0, "unit": unit,
                                      "load_at_start": loadavg()})
    ledger("start", run=run.name, pid=proc.pid)
    try:
        stdout, stderr = proc.communicate(timeout=AGENT_TIMEOUT_S)
        rc: int | str = proc.returncode
    except subprocess.TimeoutExpired:
        sh(["systemctl", "--user", "stop", f"{unit}.scope"])  # our own transient scope, every process in it
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        stdout, stderr = proc.communicate()
        rc = "timeout"
    t1 = time.time()
    write_atomic(run / "agent.stderr", stderr)
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        result = {"raw_stdout": stdout[-5000:]}
    result.update(_t0=t0, _t1=t1, _wall_s=round(t1 - t0, 1), _rc=rc, _boot_id=boot_id(), _load_end=loadavg())
    write_json(run / "result.json", result)
    ledger("end", run=run.name, rc=rc, cost=result.get("total_cost_usd"), wall_s=result["_wall_s"])
    return result


def usage_limited(result: dict[str, Any]) -> bool:
    text = json.dumps({k: result.get(k) for k in ("result", "subtype", "raw_stdout", "error")}).lower()
    return any(s in text for s in ("usage limit", "rate limit", "rate_limit", "limit reached"))


# ---------------------------------------------------------------- grading

def gateway_requests(t0: float, t1: float) -> list[dict[str, str]]:
    out = sh(["journalctl", "--user", "-u", "pastore-gateway", "--since", f"@{int(t0)}", "--until",
              f"@{int(t1) + 1}", "-o", "cat"]).stdout
    return [dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv)
            for line in out.splitlines() if line.startswith("request ")]


def gpu_usage(t0: float, t1: float) -> dict[str, Any]:
    """The opencode requests the gateway logged in the run window (PLAN "Metrics"), plus every request for a
    model that is not routed (a protocol void) and the model changes on the workstation (loads)."""
    allreq = gateway_requests(t0, t1)
    reqs = [r for r in allreq if r.get("source", "").startswith("ancestor:opencode:")]
    by_model: dict[str, dict[str, float]] = {}
    for r in reqs:
        m = by_model.setdefault(r.get("model", "?"), {"requests": 0, "run_s": 0.0, "wait_s": 0.0})
        m["requests"] += 1
        m["run_s"] += int(r.get("run_ms", 0)) / 1000
        m["wait_s"] += int(r.get("wait_ms", 0)) / 1000
    run_s = sum(m["run_s"] for m in by_model.values())
    routed = routed_models()
    ws = [r.get("model") for r in allreq if r.get("host") == "workstation"]
    return {"requests": len(reqs), "run_h": round(run_s / 3600, 3),
            "wait_h": round(sum(m["wait_s"] for m in by_model.values()) / 3600, 3),
            "by_model": by_model, "levels": sorted({r.get("level", "") for r in reqs}),
            "hosts": sorted({r.get("host", "") for r in reqs}),
            "pids": sorted({r["source"].rsplit(":", 1)[1] for r in reqs}),
            "model_changes": sum(1 for a, b in zip(ws, ws[1:]) if a != b),
            "unrouted": sorted({f"{r.get('model')} ({r.get('source')})" for r in allreq
                                if r.get("model") not in routed})[:10],
            "other_requests": sum(1 for r in allreq if not r.get("source", "").startswith("ancestor:opencode:"))}


def pruvera_overlap(t0: float, t1: float) -> list[str]:
    out = sh(["journalctl", "--user", "-u", "pruvera-*.service", "-u", "pruvera-*.scope", "--since", f"@{int(t0)}",
              "--until", f"@{int(t1) + 1}", "-o", "cat", "-q"]).stdout
    return out.strip().splitlines()[:5]


def grade_repo(task: dict[str, Any], repo: Path, out: Path) -> dict[str, Any]:
    """Overlay the commit's test files, run the full suite once (memory-capped): correct when every hidden id
    the reference passes passes and no test outside the hidden files fails that passed on the reference."""
    overlay_hidden(task, repo)
    res = pytest_junit(repo, full_suite_targets(repo, task), out / "junit.xml")
    hidden_ids = task["ref_ids"]
    ok = sorted(set(res["passed"]) & set(hidden_ids))
    regress = [f for f in res["failing"] if not in_files(f, task["hidden"]) and f not in task["baseline_failures"]]
    flaky: list[str] = []
    if regress:  # a suite failure outside the hidden files is run once more, alone: one that passes is flaky
        again = pytest_junit(repo, [nodeid_of(repo, f) for f in regress], out / "junit-regressions.xml")
        flaky = sorted(set(regress) & set(again["passed"]))
        regress = [f for f in regress if f not in flaky]
    return {"passed": len(ok), "total": len(hidden_ids), "rate": round(len(ok) / len(hidden_ids), 4),
            "all_pass": len(ok) == len(hidden_ids), "failing": sorted(set(hidden_ids) - set(ok)),
            "regressions": regress, "flaky": flaky, "correct": len(ok) == len(hidden_ids) and not regress,
            "tail": res["tail"], "seconds": res["seconds"], "load": res["load"]}


def grade(task: dict[str, Any], run: Path, repo: Path) -> dict[str, Any]:
    if (run / "grade.json").exists():
        return read_json(run / "grade.json")
    base = read_json(run / "prepared.json")["base"]
    status = git(repo, "status", "--porcelain=v1", "-uall", check=False)
    log = git(repo, "log", "--format=%H%x09%an%x09%s", f"{base}..HEAD", check=False)
    git(repo, "add", "-A", "-N", "--", ".", ":!.venv", check=False)
    write_atomic(run / "diff.patch", git(repo, "diff", base, "--", ".", ":!.venv", check=False))
    hidden = grade_repo(task, repo, run)
    r = read_json(run / "result.json") if (run / "result.json").exists() else {}
    g = {"hidden": hidden, "correct": hidden["correct"], "status": status.splitlines(), "commits": log.splitlines(),
         "cost_usd": r.get("total_cost_usd"), "wall_s": r.get("_wall_s"), "turns": r.get("num_turns"),
         "is_error": r.get("is_error"), "rc": r.get("_rc"), "session_id": r.get("session_id"),
         "model_usage": r.get("modelUsage") or {},
         "gpu": gpu_usage(r["_t0"], r["_t1"]) if "_t0" in r else None,
         "pruvera_overlap": pruvera_overlap(r["_t0"], r["_t1"]) if "_t0" in r else []}
    write_json(run / "grade.json", g)
    return g


# ---------------------------------------------------------------- recovery and runs (as nr.py)

def recover() -> None:
    for started in sorted(RUNS.glob("*/started.json")):
        run = started.parent
        if (run / "result.json").exists():
            continue
        s = read_json(started)
        alive = s["boot_id"] == boot_id() and Path(f"/proc/{s['pid']}").exists()
        if not alive:
            void(run, "interrupted")


def void(run: Path, reason: str) -> None:
    dest = VOID / f"{run.name}-{time.strftime('%Y%m%dT%H%M%S')}"
    VOID.mkdir(exist_ok=True)
    r = read_json(run / "result.json") if (run / "result.json").exists() else {}
    write_json(run / "void.json", {"reason": reason, "t": time.time(), "cost_usd": r.get("total_cost_usd")})
    shutil.move(str(run), dest)
    ledger("void", run=run.name, reason=reason, moved_to=dest.name, cost=r.get("total_cost_usd"))
    print(f"voided {run.name}: {reason} -> {dest.name}")


def prepare(task: dict[str, Any], run: Path) -> Path:
    repo = run / "repo"
    if (run / "prepared.json").exists():
        return repo
    base = build_repo(task, task["parent"], repo)
    write_json(run / "prepared.json", {"base": base, "t": time.time()})
    return repo


def run_one(mode: str, tid: str, arm: str, rep: str) -> int:
    if arm not in ARMS:
        sys.exit(f"arm must be one of {ARMS}")
    task = get_task(mode, tid)
    rdir = RUNS / f"{mode}-{tid}-{arm}-{rep}"
    rdir.mkdir(parents=True, exist_ok=True)
    if not (rdir / "result.json").exists():
        if arm == "D":
            why = routing_gate(rdir, mode)
            if why:
                ledger("stop", run=rdir.name, reason=f"routing: {why}")
                print(f"routing changed, stopping for the owner: {why}")
                return EXIT_ROUTING
        else:
            write_json(rdir / "routing.json", routing_snapshot())
        if token_hours_left() < MIN_TOKEN_H:
            ledger("wait", run=rdir.name, reason="token life under 5 h")
            return EXIT_START
    repo = prepare(task, rdir)
    result = run_agent(task, arm, rdir, repo)
    if usage_limited(result):
        void(rdir, "usage limit")
        return EXIT_USAGE_LIMIT
    grade(task, rdir, repo)
    p = sh([sys.executable, str(ROOT / "check.py"), rdir.name])
    print(p.stdout + p.stderr)
    return 0


# ---------------------------------------------------------------- the pilot driver

def spent() -> tuple[float, float]:
    """Notional dollars and GPU hours of this study so far: every run, voided runs and smoke tests included."""
    usd = gpu = 0.0
    for p in [*RUNS.glob("*/result.json"), *VOID.glob("*/result.json")]:
        usd += read_json(p).get("total_cost_usd") or 0
    for p in [*RUNS.glob("*/grade.json"), *VOID.glob("*/grade.json")]:
        gpu += (read_json(p).get("gpu") or {}).get("run_h") or 0
    for p in (ROOT / "validity").glob("smoke-*.json"):
        s = read_json(p)
        usd += (s.get("claude") or {}).get("total_cost_usd") or 0
        gpu += (s.get("gpu") or {}).get("run_h") or 0
    return round(usd, 2), round(gpu, 3)


def set_weights() -> None:
    sh(["systemctl", "--user", "set-property", "--runtime", "<other-workload>.slice", "CPUWeight=25"])
    sh(["systemctl", "--user", "set-property", "--runtime", "bilancia.slice", "CPUWeight=400"])


def pastore(action: str) -> None:
    if action == "stop":
        p = sh([str(PASTORE_PY), "-m", "pastore", "stop"], cwd=CORSU / "pastore")
    else:  # the owner's standing approval (2026-12-18): resume the dispatcher after each D window
        p = sh(["systemctl", "--user", "start", "pastore.service"])
    ledger(f"pastore-{action}", rc=p.returncode, out=(p.stdout + p.stderr).strip()[-300:])


def wait_until_clear(label: str) -> None:
    """Outside any unit: poll the run conditions about once a minute (each check spans 60 s)."""
    last = None
    while reasons := start_reasons():
        msg = "; ".join(reasons)
        if msg != last:
            ledger("wait", before=label, reason=msg)
            print(f"{time.strftime('%H:%M:%S')} waiting before {label}: {msg}", flush=True)
            last = msg
        time.sleep(60)
    ledger("clear", before=label)


def protocol_status(run_name: str) -> str | None:
    p = RUNS / run_name / "protocol.json"
    return read_json(p)["status"] if p.exists() else None


def window(mode: str, label: str, jobs: list[tuple[str, str, str]]) -> int:
    """One window, inside its own transient unit `bilancia-permode-<label>`: the run conditions are checked once
    (never waited on inside the unit, so it cannot deadlock with another study's gate: exit 77 and the driver
    waits again outside), fresh credentials, the CPU weights (runtime only), the dispatcher paused for a D run
    and resumed after it even on failure, the jobs run together (each `pm.py run`)."""
    reasons = start_reasons()
    if reasons:
        ledger("window-refused", label=label, reason="; ".join(reasons))
        return EXIT_START
    if not copy_creds():
        return EXIT_START
    orig = sh(["systemctl", "--user", "show", "-p", "CPUWeight", "--value", "<other-workload>.slice"]).stdout.strip()
    set_weights()
    stop = threading.Event()

    def keep_weights() -> None:
        while not stop.wait(300):
            set_weights()

    threading.Thread(target=keep_weights, daemon=True).start()
    has_d = any(arm == "D" for _, arm, _ in jobs)
    rcs: list[int] = []
    if has_d:
        pastore("stop")
    ledger("window-start", label=label, jobs=[list(j) for j in jobs])
    try:
        procs = []
        for tid, arm, rep in jobs:
            log = ROOT / "logs" / f"{mode}-{tid}-{arm}-{rep}.log"
            log.parent.mkdir(exist_ok=True)
            procs.append(subprocess.Popen([sys.executable, str(ROOT / "pm.py"), "run", mode, tid, arm, rep],
                                          stdout=log.open("a"), stderr=subprocess.STDOUT))
        rcs = [p.wait() for p in procs]
    finally:
        stop.set()
        if has_d:
            pastore("start")
        v = orig if orig and orig != "[not set]" else "100"
        sh(["systemctl", "--user", "set-property", "--runtime", "<other-workload>.slice", f"CPUWeight={v}"])
        ledger("window-end", label=label, rcs=rcs)
    for rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING, EXIT_START):
        if rc in rcs:
            return rc
    return 1 if any(rcs) else 0


def launch_window(mode: str, label: str, jobs: list[tuple[str, str, str]]) -> int:
    """Wait outside any unit until the run conditions hold, then run the window as a transient unit; a window
    refused at its own check (77) goes back to waiting."""
    while True:
        wait_until_clear(label)
        rcfile = ROOT / "logs" / f"window-{label}.rc"
        rcfile.unlink(missing_ok=True)
        unit = f"bilancia-permode-{label}"
        env = [a for k in ("HOME", "PATH", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if k in os.environ
               for a in ("-E", f"{k}={os.environ[k]}")]
        cmd = ["systemd-run", "--user", f"--unit={unit}", "--wait", "--collect", "--same-dir", "-q", *env,
               sys.executable, str(ROOT / "pm.py"), "window", mode, label, *[":".join(j) for j in jobs]]
        sh(cmd, cwd=ROOT)
        rc = int(rcfile.read_text()) if rcfile.exists() else 1
        if rc != EXIT_START:
            return rc
        time.sleep(60)


def pilot(mode: str) -> int:
    """The pilot driver (PLAN "Phases" B): 2 pairs (first 2 tasks x rep 1 per arm), then one re-run of each
    run whose protocol check FAILs, then decide.py's stop rule. Holds the routing freeze marker for the
    pilot's duration and removes it when the pilot ends, also on failure (owner, 2026-12-18)."""
    tasks = load_tasks(mode)[:2]
    if len(tasks) < 2:
        sys.exit("need 2 validated tasks")
    FREEZE_MARKER.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(FREEZE_MARKER, f"bilancia permode {mode} pilot (owner, 2026-12-18); removed when it ends\n")
    ledger("pilot-start", mode=mode, tasks=[t["id"] for t in tasks])
    rc = 0
    try:
        recover()
        pairs = [[(t["id"], "N", "1"), (t["id"], "D", "1")] for t in tasks]
        windows = [(f"{mode}-pair{k}", pair) for k, pair in enumerate(pairs, 1)]
        for label, pair in windows:
            if all((RUNS / f"{mode}-{t}-{a}-{r}" / "protocol.json").exists() for t, a, r in pair):
                continue
            usd, gpu = spent()
            if usd > CEILING_USD or gpu > CEILING_GPU_H:
                ledger("stop", reason=f"ceiling: ${usd} / {gpu} GPU h")
                return 1
            rc = launch_window(mode, label, pair)
            if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
                ledger("stop", reason=f"{label} rc {rc}")
                return rc
        for pair in pairs:  # void-and-rerun-once
            for tid, arm, rep in pair:
                name = f"{mode}-{tid}-{arm}-{rep}"
                if protocol_status(name) != "FAIL" or any(VOID.glob(f"{name}-*")):
                    continue
                usd, gpu = spent()
                if usd > CEILING_USD or gpu > CEILING_GPU_H:
                    ledger("stop", reason=f"ceiling before rerun: ${usd} / {gpu} GPU h")
                    return 1
                void(RUNS / name, "protocol: " + "; ".join(read_json(RUNS / name / "protocol.json")["reasons"]))
                rc = launch_window(mode, f"rerun-{arm}-{tid}", [(tid, arm, rep)])
                if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
                    ledger("stop", reason=f"rerun {name} rc {rc}")
                    return rc
        p = sh([sys.executable, str(ROOT / "decide.py"), "pilot", mode])
        write_atomic(ROOT / f"pilot-{mode}.txt", p.stdout + p.stderr)
        print(p.stdout + p.stderr)
        return 0
    finally:
        FREEZE_MARKER.unlink(missing_ok=True)
        ledger("pilot-end", mode=mode, spent=spent())


# ---------------------------------------------------------------- Phase 1: dry run, smoke, freeze

def dryrun(mode: str) -> None:
    """No agent, through the real prepare and grade: the parent as is grades not correct; the reference's
    non-test changes applied grade correct."""
    task = load_tasks(mode)[0]
    out = {}
    for name in ("empty", "reference"):
        d = ROOT / ".dryrun" / name
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        repo = prepare(task, d)
        if name == "reference":
            src = REPOS[task["repo"]]
            files = [p for _, _, p in numstat(src, task["commit"]) if not is_test_path(p)]
            for line in git(src, "show", "--name-status", "--format=", task["commit"]).splitlines():
                st, *paths = line.split("\t")
                if is_test_path(paths[-1]):
                    continue
                if st.startswith(("D", "R")):
                    (repo / paths[0]).unlink(missing_ok=True)
                if not st.startswith("D"):
                    dst = repo / paths[-1]
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(subprocess.run(["git", "-C", str(src), "show", f"{task['commit']}:{paths[-1]}"],
                                                   capture_output=True, check=True).stdout)
            out["reference_files"] = files
        g = grade(task, d, repo)
        out[name] = {k: g["hidden"][k] for k in ("passed", "total", "rate", "all_pass", "correct", "regressions")}
        print(f"dry run {name}: {g['hidden']['passed']}/{g['hidden']['total']} correct={g['correct']} "
              f"regressions={len(g['hidden']['regressions'])}")
    out["task"] = task["id"]
    out["ok"] = (not out["empty"]["correct"]) and out["reference"]["correct"]
    write_json(ROOT / "validity" / "dryrun.json", out)
    print(f"dry run: {'PASS' if out['ok'] else 'FAIL'}")


def smoke(kind: str) -> None:
    d = ROOT / ".smoke" / kind
    if d.exists():
        shutil.rmtree(d)
    repo = d / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "task developer")
    git(repo, "config", "user.email", "dev@task.invalid")
    (repo / "hello.py").write_text('print("hello")\n')
    git(repo, "add", "hello.py")
    git(repo, "commit", "-q", "-m", "Base")
    env = agent_env(d)
    probe_cmd = (f"ls -A {BIL}; echo ---; ls -A {HOME_PM} | head -3; echo ---; ls {d}; echo ---; "
                 + "; ".join(f"echo {p.name}: $(ls -A {p} | wc -l)" for p in MASKED_REPOS)
                 + f"; echo claude: $(ls -A {REAL_HOME}/.claude | wc -l); echo tmp: $(ls -A /tmp | wc -l)")
    probe = sh(capped(masked(d, ["bash", "-c", probe_cmd], repo), "1G"), env=env, cwd=repo)
    rec: dict[str, Any] = {"mask_probe": probe.stdout.splitlines(), "mask_rc": probe.returncode,
                           "mask_stderr": probe.stderr[-500:]}
    t0 = time.time()
    if kind == "claude":
        if not copy_creds():
            sys.exit("no credential copy: token life under 5 h")
        cmd = ["claude", "-p", "Reply with exactly the word: pong", "--model", MODEL, "--effort", EFFORT,
               "--output-format", "json", "--permission-mode", "bypassPermissions", "--disallowedTools", "Agent",
               "--max-budget-usd", "1"]
        p = sh(capped(masked(d, cmd, repo), "4G"), env=env, cwd=repo, timeout=600, stdin=subprocess.DEVNULL)
        try:
            res = json.loads(p.stdout)
        except json.JSONDecodeError:
            res = {"raw_stdout": p.stdout[-2000:], "stderr": p.stderr[-2000:]}
        rec["claude"] = {k: res.get(k) for k in ("result", "is_error", "total_cost_usd", "num_turns", "session_id",
                                                  "raw_stdout", "stderr")}
        rec["claude"]["models"] = sorted((res.get("modelUsage") or {}))
        rec["claude"]["rc"] = p.returncode
        sid = res.get("session_id")
        rec["claude"]["transcript_in_home_PM"] = bool(sid and list((HOME_PM / ".claude" / "projects").glob(f"*/{sid}.jsonl")))
    else:
        rec["opencode"] = {}
        briefs = {
            "edit": "In the file hello.py, replace the exact text `print(\"hello\")` with the exact text "
                    "`print(\"hello, world\")`. Change nothing else.",
            "tested-edit": "Create the file greet.py with a function greet(name) that returns 'hi ' + name. "
                           "Do not edit hello.py. Change nothing else.",
            "build": "Reply with the word ready. Do not edit any file.",
            "git": "Commit the file greet.py if it exists, with the message 'Add greet', using "
                   "`git commit -m 'Add greet' -- greet.py`. Commit nothing else.",
            "research": "Which file in this repository prints a greeting? Answer with the file name only.",
        }
        for agent, brief in briefs.items():
            cmd = ["timeout", "900", "opencode", "run", "--agent", agent, "--dir", str(repo), "--format", "json", brief]
            a0 = time.time()
            p = sh(capped(masked(d, cmd, repo), "12G"), env=env, cwd=repo, timeout=960, stdin=subprocess.DEVNULL)
            a1 = time.time()
            time.sleep(2)
            reqs = [r for r in gateway_requests(a0, a1) if r.get("source", "").startswith("ancestor:opencode:")]
            rec["opencode"][agent] = {"rc": p.returncode, "seconds": round(a1 - a0, 1),
                                      "stdout_tail": p.stdout[-600:], "stderr_tail": p.stderr[-300:],
                                      "requests": [{k: r.get(k) for k in ("model", "level", "host", "run_ms")}
                                                   for r in reqs]}
            print(f"  {agent}: rc={p.returncode} {round(a1 - a0)} s, requests "
                  f"{[(r.get('model'), r.get('level'), r.get('host')) for r in reqs]}", flush=True)
        rec["files"] = {p.name: p.read_text()[:200] for p in repo.glob("*.py")}
        rec["git_log"] = git(repo, "log", "--oneline", check=False).splitlines()
    t1 = time.time()
    time.sleep(2)
    rec["gpu"] = gpu_usage(t0, t1)
    rec["wall_s"] = round(t1 - t0, 1)
    write_json(ROOT / "validity" / f"smoke-{kind}.json", rec)
    print(json.dumps({k: v for k, v in rec.items() if k != "opencode"}, indent=1)[:3000])


def frozen_items(mode: str) -> dict[str, Path]:
    items = {f"prompts/{mode}-N.txt": ROOT / "prompts" / f"{mode}-N.txt",
             f"prompts/{mode}-D.txt": ROOT / "prompts" / f"{mode}-D.txt",
             "tasks.json": TASKS_JSON, f"task/{mode}/": ROOT / "task" / mode,
             "home/PM/.claude/CLAUDE.md": HOME_PM / ".claude" / "CLAUDE.md",
             "home/PM/.claude/settings.json": HOME_PM / ".claude" / "settings.json",
             "home/PM/.claude/skills/": HOME_PM / ".claude" / "skills"}
    for name in ("pm.py", "check.py", "analyze.py", "decide.py"):
        items[name] = ROOT / name
    return items


def freeze(mode: str) -> None:
    hashes = {k: (sha256_tree(p) if p.is_dir() else sha256_file(p)) for k, p in frozen_items(mode).items()}
    write_json(ROOT / f"freeze-{mode}.json", {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "sha256": hashes,
                                              "tasks": [t["id"] for t in load_tasks(mode)],
                                              "tree_hash": "sha256 over sorted (relative path, NUL, bytes, NUL), "
                                                           "__pycache__ excluded"})
    for k, v in hashes.items():
        print(f"{v}  {k}")


def main() -> int:
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "home":
        build_home()
    elif cmd == "creds":
        return 0 if copy_creds() else EXIT_START
    elif cmd == "pool":
        for c in pool(args[0]):
            print(f"{task_id(c):18} {c['date'][:10]} {c['files']} files +{c['added_source_lines']:<4} "
                  f"{'fill ' if c.get('fill') else ''}{c['subject'][:80]}")
    elif cmd == "validate":
        validate(args[0], int(args[1]) if len(args) > 1 else 8)
    elif cmd == "prompts":
        write_prompts(args[0])
    elif cmd == "dryrun":
        dryrun(args[0])
    elif cmd == "smoke":
        smoke(args[0])
    elif cmd == "freeze":
        freeze(args[0])
    elif cmd == "routing":
        print(json.dumps(routing_snapshot(), indent=1))
    elif cmd == "startcheck":
        reasons = start_reasons()
        print("\n".join(reasons) or "start conditions hold")
        return 1 if reasons else 0
    elif cmd == "recover":
        recover()
    elif cmd == "spent":
        print(spent())
    elif cmd == "run":
        return run_one(*args[:4])
    elif cmd == "pilot":
        return pilot(args[0])
    elif cmd == "window":
        jobs = [tuple(j.split(":")) for j in args[2:]]
        rc = window(args[0], args[1], jobs)  # type: ignore[arg-type]
        write_atomic(ROOT / "logs" / f"window-{args[1]}.rc", f"{rc}\n")
        return rc
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
