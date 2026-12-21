#!/usr/bin/env python3
"""Harness for PLAN.md (the cascade: L, the routed local `tested-edit` agent, first; gate G; Opus only on failure).

  cs.py home                       build home/CS from copies of ../home/PM's frozen user files
  cs.py creds                      fresh credential copy into home/CS, refused under 5 h of token life
  cs.py gatecheck [TASK ...]       the reference commit (tests included) through G -> validity/gate-reference.json
  cs.py dryrun                     no agent: the first task's parent grades not correct, its reference correct
  cs.py smoke L|review             Phase 1 smoke tests (L: one tested-edit call in bwrap; review: one fixed diff)
  cs.py freeze                     sha256 of the frozen inputs -> freeze-M2.json
  cs.py routing | startcheck [--opus] | recover | spent
  cs.py run TASK REP               L: prepare, L, diff + gate, grade, check (each stage skipped once done)
  cs.py review TASK REP            KR's review of an L result that passed G (one Opus call), then check
  cs.py window LABEL JOB...        one window (run it inside a transient unit; see launch_window)
  cs.py probe                      Phase 2 driver (run it as its own unit: `cs.py start probe`)
  cs.py full                       Phase 3 driver (run it as its own unit: `cs.py start full`)
  cs.py start probe|full           start a driver as the transient unit cascade-<driver>-M2
  cs.py unfreeze                   remove the routing freeze marker (the study's end)

Copied from ../permode/pm.py (sha256 6c6204d293f157e03c103620d4c16377ca0fac427134771182c113e928c57ea4 when
copied, 2026-12-19); permode is neither imported nor changed, except that arm N runs through `../permode/pm.py
run` unchanged (PLAN "Arms") and writes its runs into ../permode/runs/. Every stage writes its own file
atomically; ledger.jsonl is append-only. Exit codes of `run` and `review`: 0 done, 75 usage limit hit (run voided;
the driver stops), 76 routing changed (stop for the owner), 77 a start condition failed.
"""

from __future__ import annotations

import hashlib
import json
import os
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
PERMODE = BIL / "permode"
HOME_PM = BIL / "home" / "PM"  # read only: the frozen arm home of permode's N, source of home/CS's copies
HOME_CS = ROOT / "home" / "CS"
RUNS, VOID = ROOT / "runs", ROOT / "runs-void"
PM_RUNS, PM_VOID = PERMODE / "runs", PERMODE / "runs-void"
LEDGER = ROOT / "ledger.jsonl"
TASKS_JSON = PERMODE / "tasks.json"
REAL_HOME = Path.home()
CORSU = Path("<repos>")
REPOS = {"pastore": CORSU / "pastore", "torra": CORSU / "torra", "pruvera": CORSU / "pruvera"}
MASKED_REPOS = [CORSU / n for n in ("pastore", "torra", "pruvera", "ascolta")]
ROUTING_YAML = Path("<system-library>/machines/workstation/model-routing.yaml")
SYNC_CHECK = Path("<system-library>/scripts/check_model_config_sync.py")
OPENCODE_JSON = REAL_HOME / ".config" / "opencode" / "opencode.json"
FREEZE_MARKER = REAL_HOME / ".local" / "state" / "model-routing" / "freeze.d" / "bilancia-cascade"
PASTORE_PY = CORSU / "pastore" / ".venv" / "bin" / "python"
GATEWAY = "http://127.0.0.1:11434"
MODE, AGENT = "M2", "tested-edit"
L_TIMEOUT_S = 3600  # PLAN "Arms" L: `timeout 3600 opencode run ...`
L_GUARD_S = L_TIMEOUT_S + 300  # the driver's own guard, should `timeout` itself hang
GRADE_TIMEOUT_S = 900
MIN_TOKEN_H = 5.0
SEED = 20261218
REPS = 3
MODES = {"M1": "edit", "M2": "tested-edit", "M3": "build", "M4": "git", "M5": "research"}
EXIT_USAGE_LIMIT, EXIT_ROUTING, EXIT_START = 75, 76, 77
CEILING_USD, CEILING_GPU_H = 70.0, 14.0  # Amendments: the estimate's top plus a margin; the driver stops above
UID = os.getuid()
SLICE_CG = Path(f"/sys/fs/cgroup/user.slice/user-{UID}.slice/user@{UID}.service/bilancia.slice")


# ---------------------------------------------------------------- small helpers (as pm.py)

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


def unit_name(*parts: str) -> str:
    return re.sub(r"[^A-Za-z0-9:_.-]", "-", "-".join(parts))[:200]


def capped(cmd: list[str], mem: str = "12G", unit: str | None = None) -> list[str]:
    """A memory-capped scope in bilancia.slice; OOMPolicy=continue, so an OOM kill takes only the process the
    kernel picks (a runaway test), not the whole scope."""
    head = ["systemd-run", "--user", "--scope", "-q", "--slice=bilancia.slice", "-p", "CPUWeight=400",
            "-p", f"MemoryMax={mem}", "-p", "MemorySwapMax=0", "-p", "OOMPolicy=continue"]
    if unit:
        head.append(f"--unit={unit}")
    return [*head, "--", *cmd]


def reset_scope(unit: str) -> None:
    """A failed scope's name is reset before it is used again."""
    sh(["systemctl", "--user", "reset-failed", f"{unit}.scope"])


def stop_scope(unit: str) -> None:
    """A finished run stops its own scope (anything it left behind goes with it), then resets the name."""
    sh(["systemctl", "--user", "stop", f"{unit}.scope"])
    reset_scope(unit)


def scoped(cmd: list[str], unit: str, mem: str, timeout: float, **kw: Any) -> subprocess.CompletedProcess[str]:
    """Run `cmd` capped in the named scope; the scope is reset before and stopped after, also on timeout."""
    reset_scope(unit)
    try:
        return sh(capped(cmd, mem, unit), timeout=timeout, **kw)
    finally:
        stop_scope(unit)


def masked(run: Path, cmd: list[str], cwd: Path) -> list[str]:
    """PLAN "Arms": bilancia/ as tmpfs with only the arm home and the run dir bound back; the source repos; the
    resolved ~/.claude and ~/.config/Claude (symlinks here, which bwrap cannot mount over); /tmp."""
    hide = [os.path.realpath(p) for p in (*MASKED_REPOS, REAL_HOME / ".claude", REAL_HOME / ".config" / "Claude")]
    return ["bwrap", "--dev-bind", "/", "/", "--tmpfs", str(BIL), "--bind", str(HOME_CS), str(HOME_CS),
            "--bind", str(run), str(run), *[a for h in hide for a in ("--tmpfs", h)], "--tmpfs", "/tmp",
            "--chdir", str(cwd), "--", *cmd]


def agent_env(run: Path) -> dict[str, str]:
    xdg = run / "xdg"
    return {
        "HOME": str(HOME_CS), "PATH": os.environ["PATH"], "USER": os.environ.get("USER", ""),
        "LANG": "C.UTF-8", "TERM": "dumb", "XDG_DATA_HOME": str(xdg / "data"),
        "XDG_STATE_HOME": str(xdg / "state"), "XDG_CACHE_HOME": str(xdg / "cache"),
        "UV_CACHE_DIR": str(REAL_HOME / ".cache" / "uv"),
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{UID}"),
        "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""),
    }


# ---------------------------------------------------------------- arm home and credentials

def build_home() -> None:
    """home/CS: copies (never symlinks) of home/PM's frozen CLAUDE.md, settings.json and skills, so L and the
    review see the user files N saw (Amendments); .config links to the real ~/.config so opencode sees the live
    routing (as home/PM)."""
    src = HOME_PM / ".claude"
    claude = HOME_CS / ".claude"
    claude.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src / "CLAUDE.md", claude / "CLAUDE.md")
    shutil.copyfile(src / "settings.json", claude / "settings.json")
    os.chmod(claude / "settings.json", 0o600)
    if (claude / "skills").exists():
        shutil.rmtree(claude / "skills")
    shutil.copytree(src / "skills", claude / "skills", symlinks=False)
    cfg = HOME_CS / ".config"
    if not cfg.is_symlink():
        cfg.symlink_to(REAL_HOME / ".config")
    links = [str(p.relative_to(HOME_CS)) for p in HOME_CS.rglob("*") if p.is_symlink()]
    pm = read_json(HOME_PM / "home.json")
    rec = {"built": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "source": str(src),
           "claude_md_sha256": sha256_file(claude / "CLAUDE.md"),
           "settings_sha256": sha256_file(claude / "settings.json"),
           "skills_sha256": sha256_tree(claude / "skills"), "symlinks": links}
    rec["same_as_home_PM"] = all(rec[k] == pm.get(k) for k in ("claude_md_sha256", "settings_sha256", "skills_sha256"))
    write_json(HOME_CS / "home.json", rec)
    print(f"home/CS ready; same as home/PM: {rec['same_as_home_PM']}; symlinks: {links}")


def token_hours_left() -> float:
    creds = json.loads((REAL_HOME / ".claude" / ".credentials.json").read_text())
    return (creds["claudeAiOauth"]["expiresAt"] / 1000 - time.time()) / 3600


def copy_creds() -> bool:
    """A copy must never need a refresh (a refresh rotates the token and logs out the owner's CLI)."""
    left = token_hours_left()
    if left < MIN_TOKEN_H:
        print(f"access token expires in {left:.1f} h (< {MIN_TOKEN_H} h): not copying")
        return False
    dst = HOME_CS / ".claude" / ".credentials.json"
    fd, tmp = tempfile.mkstemp(dir=dst.parent, prefix=".cred.")
    os.close(fd)
    shutil.copyfile(REAL_HOME / ".claude" / ".credentials.json", tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, dst)
    ledger("creds", hours_left=round(left, 2))
    print(f"credentials copied ({left:.1f} h left)")
    return True


# ---------------------------------------------------------------- tasks and task repos (as pm.py)

def is_test_path(path: str) -> bool:
    p = Path(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name.endswith("_test.py") or p.name == "conftest.py"


def numstat(repo: Path, rev: str) -> list[tuple[str, str, str]]:
    out = []
    for line in git(repo, "show", "--numstat", "--format=", rev).splitlines():
        a, d, p = line.split("\t", 2)
        out.append((a, d, p))
    return out


def load_tasks() -> list[dict[str, Any]]:
    return [t for t in read_json(TASKS_JSON) if t["mode"] == MODE]


def get_task(tid: str) -> dict[str, Any]:
    for t in load_tasks():
        if t["id"] == tid:
            return t
    sys.exit(f"no task {tid} in {TASKS_JSON}")


def task_dir(task: dict[str, Any]) -> Path:
    """permode's frozen task dir (hidden tests, base prompt): read only."""
    return PERMODE / "task" / task["mode"] / task["id"]


def archive_into(name: str, rev: str, dest: Path) -> None:
    arch = subprocess.run(["git", "-C", str(REPOS[name]), "archive", "--format=tar", rev, "--", "."],
                          capture_output=True, check=True)
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=arch.stdout, check=True)


def uv_sync(repo: Path) -> str:
    frozen = ["--frozen"] if (repo / "uv.lock").exists() else []
    p = sh(["uv", "sync", *frozen, "--offline", "--all-groups", "--all-extras", "-q"], cwd=repo, timeout=900)
    if p.returncode:
        raise RuntimeError(f"uv sync --offline: {p.stderr[-800:]}")
    return p.stdout + p.stderr


def build_repo(task: dict[str, Any], rev: str, repo: Path) -> str:
    """`git archive <rev>` into a fresh repo with one base commit and a fixed local git identity, so the
    reference commit is unreachable; uv sync from the cache. Returns the base sha."""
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


def apply_reference(task: dict[str, Any], repo: Path, tests: bool) -> list[str]:
    """Write the reference commit's changes into `repo` (its test-path files too when `tests`)."""
    src = REPOS[task["repo"]]
    done = []
    for line in git(src, "show", "--name-status", "--no-renames", "--format=", task["commit"]).splitlines():
        st, path = line.split("\t", 1)
        if is_test_path(path) and not tests:
            continue
        if st.startswith("D"):
            (repo / path).unlink(missing_ok=True)
        else:
            dst = repo / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(subprocess.run(["git", "-C", str(src), "show", f"{task['commit']}:{path}"],
                                           capture_output=True, check=True).stdout)
        done.append(path)
    return done


def overlay_hidden(task: dict[str, Any], repo: Path) -> None:
    """Restore the commit's test files over any agent edit (and delete the ones the commit deleted)."""
    src = task_dir(task) / "hidden"
    for p in task["hidden"]:
        dst = repo / p
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / p, dst)
    for p in task.get("deleted_tests", []):
        (repo / p).unlink(missing_ok=True)


def request_text(task: dict[str, Any]) -> str:
    """permode's frozen base prompt: the request N gets, before N's own line."""
    return (task_dir(task) / "base.txt").read_text()


def prompt_l(task: dict[str, Any]) -> str:
    return request_text(task) + (ROOT / "prompts" / f"{MODE}-L.txt").read_text()


# ---------------------------------------------------------------- pytest (as pm.py, plus named scopes)

def pytest_junit(repo: Path, targets: list[str], junit: Path, timeout: int = GRADE_TIMEOUT_S,
                 unit: str | None = None) -> dict[str, Any]:
    """The repo's own interpreter, memory-capped in its own scope; every collected id with its outcome."""
    junit.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "PYTHON", "VIRTUAL_ENV"))}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [str(repo / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
           "--continue-on-collection-errors", f"--junitxml={junit}", *targets]
    unit = unit or unit_name("cascade-pytest", str(os.getpid()), str(time.time_ns()))
    t0 = time.time()
    try:
        p = scoped(cmd, unit, "8G", timeout, cwd=repo, env=env)
        lines = (p.stdout + p.stderr).strip().splitlines()
        tail = lines[-1] if lines else ""
    except subprocess.TimeoutExpired:
        tail = "timeout"
    passed, failing, skipped = [], [], []
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            tid = f"{case.get('classname')}::{case.get('name')}"
            if any(child.tag in ("failure", "error") for child in case):
                failing.append(tid)
            elif any(child.tag == "skipped" for child in case):
                skipped.append(tid)
            else:
                passed.append(tid)
    return {"passed": sorted(passed), "failing": sorted(failing), "skipped": sorted(skipped), "tail": tail,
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
    return (["tests"] if (repo / "tests").is_dir() else []) + [m for m in test_modules(task)
                                                             if not m.startswith("tests/")]


# ---------------------------------------------------------------- routing and start conditions

def routing_snapshot() -> dict[str, Any]:
    oc = json.loads(OPENCODE_JSON.read_text())
    agents = {m: (oc.get("agent", {}).get(a) or {}).get("model") for m, a in MODES.items()}
    prompt = (oc.get("agent", {}).get(AGENT) or {}).get("prompt") or ""
    sync = sh([sys.executable, "-I", str(SYNC_CHECK)], timeout=120)
    return {"agents": agents, "small_model": oc.get("small_model"),
            "tested_edit_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "routing_yaml_sha256": sha256_file(ROUTING_YAML),
            "sync_check": (sync.stdout + sync.stderr).strip().splitlines()[-3:], "sync_rc": sync.returncode,
            "freeze_marker": FREEZE_MARKER.exists()}


def routed_models() -> set[str]:
    snap = routing_snapshot()
    return {v.removeprefix("ollama/") for v in [*snap["agents"].values(), snap["small_model"]] if v}


def routing_gate(run: Path) -> str | None:
    """None when L may start; else why the driver must stop for the owner: tested-edit's model or prompt, or
    the small model, changed since the first L run, or the sync check fails."""
    snap = routing_snapshot()
    write_json(run / "routing.json", snap)
    if snap["sync_rc"] != 0:
        return f"check_model_config_sync.py failed: {snap['sync_check']}"
    earlier = sorted((p for p in RUNS.glob(f"{MODE}-*-L-*/routing.json") if p.parent != run),
                     key=lambda p: p.stat().st_mtime)
    if earlier:
        first = read_json(earlier[0])
        for key in ("small_model", "tested_edit_prompt_sha256"):
            if snap[key] != first.get(key):
                return f"{key} changed since the first L run"
        if snap["agents"][MODE] != first["agents"][MODE]:
            return f"{AGENT} routing changed since the first L run: {first['agents'][MODE]} -> {snap['agents'][MODE]}"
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


def tested_edit_running() -> list[str]:
    """Another tested-edit run anywhere on the machine (`[o]pencode`, so the pattern never matches pgrep's own
    command line or a shell that runs it)."""
    p = sh(["pgrep", "-f", "[o]pencode run .*--agent tested-edit"])
    return p.stdout.split()


def start_reasons(opus: bool, gap_s: float = 60) -> list[str]:
    """PLAN "Run conditions"; an empty list means every start condition holds. Token life is a condition only
    for a window with an Opus run (N or a review)."""
    reasons = []
    others = [u for u in active_units("bilancia-*") if not u.startswith("bilancia-cascade")]
    if others:
        reasons.append(f"bilancia unit active: {others[0]}")
    pru = [u for u in active_units("pruvera-*") if not u.endswith(".timer")]
    if pru:
        reasons.append(f"pruvera unit active: {pru[0]}")
    te = tested_edit_running()
    if te:
        reasons.append(f"a tested-edit opencode run is active: pids {te[:3]}")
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
    mem = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) / 2**20  # type: ignore[union-attr]
    if mem < 16:
        reasons.append(f"MemAvailable {mem:.1f} GiB < 16")
    if opus:
        left = token_hours_left()
        if left < MIN_TOKEN_H:
            reasons.append(f"OAuth access token {left:.1f} h left < {MIN_TOKEN_H}")
    return reasons


# ---------------------------------------------------------------- L, the local attempt

def scope_pids(unit: str) -> set[int]:
    try:
        return {int(x) for x in (SLICE_CG / f"{unit}.scope" / "cgroup.procs").read_text().split()}
    except OSError:
        return set()


def parse_events(stdout: str) -> dict[str, Any]:
    """opencode's `--format json` stream: the final text part and the summed step tokens."""
    final, events, tokens = "", 0, {"input": 0, "output": 0, "reasoning": 0}
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        events += 1
        part = ev.get("part") or {}
        if ev.get("type") == "text" and part.get("text"):
            final = part["text"]
        for k in tokens:
            tokens[k] += int((part.get("tokens") or {}).get(k) or 0) if ev.get("type") == "step_finish" else 0
    return {"events": events, "final_text": final[-4000:], "tokens": tokens}


def run_l(task: dict[str, Any], run: Path, repo: Path, prompt: str | None = None) -> dict[str, Any]:
    """PLAN "Arms" L: `timeout 3600 opencode run --agent tested-edit --dir <repo> --format json "<prompt>"
    </dev/null`, in bwrap, in its own capped scope `bilancia-cascade-<run>` (it holds the GPU). The scope's pids
    are sampled while it runs, so the gateway's requests can be attributed to this run alone."""
    if (run / "result.json").exists():
        return read_json(run / "result.json")
    prompt = prompt if prompt is not None else prompt_l(task)
    write_atomic(run / "prompt.txt", prompt)
    cmd = ["timeout", str(L_TIMEOUT_S), "opencode", "run", "--agent", AGENT, "--dir", str(repo), "--format", "json",
           prompt]
    unit = unit_name("bilancia-cascade", run.name)
    reset_scope(unit)
    pids: set[int] = set()
    done = threading.Event()

    def sample() -> None:
        while not done.wait(5):
            pids.update(scope_pids(unit))

    t0 = time.time()
    proc = subprocess.Popen(capped(masked(run, cmd, repo), "12G", unit), env=agent_env(run), cwd=repo,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)
    threading.Thread(target=sample, daemon=True).start()
    write_json(run / "started.json", {"boot_id": boot_id(), "pid": proc.pid, "t0": t0, "unit": unit,
                                      "load_at_start": loadavg()})
    ledger("start", run=run.name, pid=proc.pid, unit=unit)
    try:
        stdout, stderr = proc.communicate(timeout=L_GUARD_S)
        rc: int | str = proc.returncode
    except subprocess.TimeoutExpired:
        sh(["systemctl", "--user", "stop", f"{unit}.scope"])
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        stdout, stderr = proc.communicate()
        rc = "guard-timeout"
    t1 = time.time()
    done.set()
    stop_scope(unit)
    write_atomic(run / "opencode.jsonl", stdout)
    write_atomic(run / "agent.stderr", stderr)
    result = {**parse_events(stdout), "_t0": t0, "_t1": t1, "_wall_s": round(t1 - t0, 1), "_rc": rc,
              "_timed_out": rc in (124, "guard-timeout"), "_pids": sorted(pids), "_boot_id": boot_id(),
              "_load_end": loadavg(), "total_cost_usd": 0.0}
    write_json(run / "result.json", result)
    ledger("end", run=run.name, rc=rc, wall_s=result["_wall_s"])
    return result


# ---------------------------------------------------------------- gateway accounting and grading

def gateway_requests(t0: float, t1: float) -> list[dict[str, str]]:
    out = sh(["journalctl", "--user", "-u", "pastore-gateway", "--since", f"@{int(t0)}", "--until",
              f"@{int(t1) + 1}", "-o", "cat"]).stdout
    return [dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv)
            for line in out.splitlines() if line.startswith("request ")]


def gpu_usage(t0: float, t1: float, pids: list[int] | None = None) -> dict[str, Any]:
    """The run's opencode requests from the gateway journal: those whose opencode ancestor is one of the run's
    own pids (every opencode request in the window when no pid was sampled); plus every request in the window
    for a model that is not routed (a protocol void)."""
    allreq = gateway_requests(t0, t1)
    oc = [r for r in allreq if r.get("source", "").startswith("ancestor:opencode:")]
    own = {str(p) for p in pids or []}
    reqs = [r for r in oc if r["source"].rsplit(":", 1)[1] in own] if own else oc
    by_model: dict[str, dict[str, float]] = {}
    for r in reqs:
        m = by_model.setdefault(r.get("model", "?"), {"requests": 0, "run_s": 0.0, "wait_s": 0.0})
        m["requests"] += 1
        m["run_s"] += int(r.get("run_ms", 0)) / 1000
        m["wait_s"] += int(r.get("wait_ms", 0)) / 1000
    routed = routed_models()
    ws = [r.get("model") for r in allreq if r.get("host") == "workstation"]
    return {"attributed_by": "pids" if own else "window", "requests": len(reqs),
            "run_h": round(sum(m["run_s"] for m in by_model.values()) / 3600, 3),
            "wait_h": round(sum(m["wait_s"] for m in by_model.values()) / 3600, 3),
            "by_model": by_model, "levels": sorted({r.get("level", "") for r in reqs}),
            "hosts": sorted({r.get("host", "") for r in reqs}),
            "pids": sorted({r["source"].rsplit(":", 1)[1] for r in reqs}),
            "model_changes": sum(1 for a, b in zip(ws, ws[1:], strict=False) if a != b),
            "unrouted": sorted({f"{r.get('model')} ({r.get('source')})" for r in allreq
                                if r.get("model") not in routed})[:10],
            "other_opencode_requests": len(oc) - len(reqs),
            "other_requests": sum(1 for r in allreq if not r.get("source", "").startswith("ancestor:opencode:"))}


def pruvera_overlap(t0: float, t1: float) -> list[str]:
    out = sh(["journalctl", "--user", "-u", "pruvera-*.service", "-u", "pruvera-*.scope", "--since", f"@{int(t0)}",
              "--until", f"@{int(t1) + 1}", "-o", "cat", "-q"]).stdout
    return out.strip().splitlines()[:5]


def grade_repo(task: dict[str, Any], repo: Path, out: Path, unit: str) -> dict[str, Any]:
    """permode's grader, unchanged in substance: overlay the commit's test files, run the full suite once
    (memory-capped): correct when every hidden id the reference passes passes and no test outside the hidden
    files fails that passed on the reference; a suite failure outside them is run once more alone."""
    overlay_hidden(task, repo)
    res = pytest_junit(repo, full_suite_targets(repo, task), out / "junit.xml", unit=unit)
    hidden_ids = task["ref_ids"]
    ok = sorted(set(res["passed"]) & set(hidden_ids))
    regress = [f for f in res["failing"] if not in_files(f, task["hidden"]) and f not in task["baseline_failures"]]
    flaky: list[str] = []
    if regress:
        again = pytest_junit(repo, [nodeid_of(repo, f) for f in regress], out / "junit-regressions.xml",
                             unit=unit + "-again")
        flaky = sorted(set(regress) & set(again["passed"]))
        regress = [f for f in regress if f not in flaky]
    return {"passed": len(ok), "total": len(hidden_ids), "rate": round(len(ok) / len(hidden_ids), 4),
            "all_pass": len(ok) == len(hidden_ids), "failing": sorted(set(hidden_ids) - set(ok)),
            "regressions": regress, "flaky": flaky, "correct": len(ok) == len(hidden_ids) and not regress,
            "tail": res["tail"], "seconds": res["seconds"], "load": res["load"]}


def write_diff(run: Path, repo: Path, base: str, name: str = "diff.patch") -> None:
    """The tree against the base commit (new files included). `diff-raw.patch` is L's tree before G runs;
    `diff.patch` is the tree after G's formatting: what is graded and what the review sees."""
    if (run / name).exists():
        return
    if not (run / "tree.json").exists():
        status = git(repo, "status", "--porcelain=v1", "-uall", check=False)
        log = git(repo, "log", "--format=%H%x09%an%x09%s", f"{base}..HEAD", check=False)
        write_json(run / "tree.json", {"status": status.splitlines(), "commits": log.splitlines()})
    git(repo, "add", "-A", "-N", "--", ".", ":!.venv", check=False)
    write_atomic(run / name, git(repo, "diff", "--no-renames", base, "--", ".", ":!.venv", check=False))


def stage_gate(task: dict[str, Any], run: Path, repo: Path) -> dict[str, Any]:
    if (run / "gate.json").exists():
        return read_json(run / "gate.json")
    import gate

    base = read_json(run / "prepared.json")["base"]
    write_diff(run, repo, base, "diff-raw.patch")
    (run / "diff.patch").unlink(missing_ok=True)
    g = gate.run_gate(task, repo, base, run / "gate", read_json(run / "parent.json"),
                      opencode_db=run / "xdg" / "data" / "opencode" / "opencode.db",
                      unit=unit_name("cascade-gate", run.name))
    write_diff(run, repo, base, "diff.patch")
    write_json(run / "gate.json", g)
    ledger("gate", run=run.name, passed=g["pass"], flagged=g["flagged"], formatted=len(g["format"]["files"]))
    return g


def grade(task: dict[str, Any], run: Path, repo: Path) -> dict[str, Any]:
    if (run / "grade.json").exists():
        return read_json(run / "grade.json")
    base = read_json(run / "prepared.json")["base"]
    write_diff(run, repo, base)
    gj = read_json(run / "gate.json") if (run / "gate.json").exists() else {}
    hidden, raw = grade_formatted_and_raw(task, repo, run, run / "gate", gj, unit_name("cascade-grade", run.name))
    r = read_json(run / "result.json") if (run / "result.json").exists() else {}
    tree = read_json(run / "tree.json") if (run / "tree.json").exists() else {}
    g = {"hidden": hidden, "correct": hidden["correct"], "raw_tree": raw,
         "status": tree.get("status"), "commits": tree.get("commits"),
         "cost_usd": 0.0, "wall_s": r.get("_wall_s"), "rc": r.get("_rc"), "timed_out": r.get("_timed_out"),
         "gpu": gpu_usage(r["_t0"], r["_t1"], r.get("_pids")) if "_t0" in r else None,
         "pruvera_overlap": pruvera_overlap(r["_t0"], r["_t1"]) if "_t0" in r else []}
    write_json(run / "grade.json", g)
    return g


def grade_formatted_and_raw(task: dict[str, Any], repo: Path, out: Path, gate_out: Path, g: dict[str, Any],
                            unit: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """The grade of the tree as G left it (formatted: the result), then, when G's formatting changed any file
    outside the hidden test files, the grade once more with the raw files swapped back (then restored), to
    record whether formatting changed the grade."""
    import gate

    hidden = grade_repo(task, repo, out, unit)
    files = [f for f in (g.get("format") or {}).get("files", []) if f not in task["hidden"]]
    if not files:
        return hidden, None
    was = gate.swap_in(repo, gate_out / "format-raw", files)
    try:
        (out / "raw-grade").mkdir(parents=True, exist_ok=True)
        raw = grade_repo(task, repo, out / "raw-grade", unit + "-raw")
    finally:
        for f, b in was.items():
            (repo / f).write_bytes(b)
    rec = {k: raw[k] for k in ("passed", "total", "rate", "correct", "regressions")}
    rec["files"] = files
    rec["changed_grade"] = raw["correct"] != hidden["correct"] or raw["passed"] != hidden["passed"]
    return hidden, rec


# ---------------------------------------------------------------- the parent's baseline (G's reference point)

def measure_parent(task: dict[str, Any], repo: Path, base: str, out: Path, label: str) -> dict[str, Any]:
    """The parent tree's own suite (hidden tests absent) and lint findings, measured on the freshly built repo
    itself before anything changes it, so with the very venv G will use (Amendments); the tree is then put back
    exactly at the base commit."""
    import gate

    b = gate.measure_parent(task, repo, base, out, unit=unit_name("cascade-parent", label))
    git(repo, "checkout", "-q", "--", ".", check=False)
    git(repo, "clean", "-q", "-fd", "-e", ".venv", check=False)
    b["clean_after"] = git(repo, "status", "--porcelain=v1", "-uall", check=False).strip() == ""
    b["t"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    return b


# ---------------------------------------------------------------- recovery and runs

def run_dir(tid: str, rep: str) -> Path:
    return RUNS / f"{MODE}-{tid}-L-{rep}"


def recover() -> None:
    for started in sorted(RUNS.glob("*/started.json")):
        run = started.parent
        if (run / "result.json").exists():
            continue
        s = read_json(started)
        if not (s["boot_id"] == boot_id() and Path(f"/proc/{s['pid']}").exists()):
            void(run, "interrupted")


def void(run: Path, reason: str, dest_root: Path = VOID) -> None:
    dest = dest_root / f"{run.name}-{time.strftime('%Y%m%dT%H%M%S')}"
    dest_root.mkdir(exist_ok=True)
    write_json(run / "void.json", {"reason": reason, "t": time.time()})
    shutil.move(str(run), dest)
    ledger("void", run=run.name, reason=reason, moved_to=str(dest.relative_to(BIL)))
    print(f"voided {run.name}: {reason} -> {dest}")


def void_review(run: Path, reason: str) -> None:
    """A voided review moves aside inside its run dir; the L run itself stays."""
    dest = run / "review-void" / time.strftime("%Y%m%dT%H%M%S")
    dest.mkdir(parents=True)
    for name in ("review.json", "review-prompt.txt", "review.stderr"):
        if (run / name).exists():
            shutil.move(str(run / name), dest / name)
    write_json(dest / "void.json", {"reason": reason, "t": time.time()})
    ledger("void-review", run=run.name, reason=reason)


def prepare(task: dict[str, Any], run: Path) -> Path:
    repo = run / "repo"
    if (run / "prepared.json").exists():
        return repo
    base = build_repo(task, task["parent"], repo)
    write_json(run / "parent.json", measure_parent(task, repo, base, run / "parent", run.name))
    write_json(run / "prepared.json", {"base": base, "t": time.time()})
    return repo


def check_run(run: Path) -> None:
    p = sh([sys.executable, str(ROOT / "check.py"), run.name])
    print(p.stdout + p.stderr)


def run_one(tid: str, rep: str) -> int:
    task = get_task(tid)
    rdir = run_dir(tid, rep)
    rdir.mkdir(parents=True, exist_ok=True)
    if not (rdir / "result.json").exists():
        why = routing_gate(rdir)
        if why:
            ledger("stop", run=rdir.name, reason=f"routing: {why}")
            print(f"routing changed, stopping for the owner: {why}")
            return EXIT_ROUTING
    repo = prepare(task, rdir)
    run_l(task, rdir, repo)
    stage_gate(task, rdir, repo)
    grade(task, rdir, repo)
    check_run(rdir)
    return 0


def review_one(tid: str, rep: str) -> int:
    import review

    rdir = run_dir(tid, rep)
    if not (rdir / "gate.json").exists() or not read_json(rdir / "gate.json")["pass"]:
        sys.exit(f"{rdir.name}: no G pass to review")
    if (rdir / "review.json").exists():
        return 0
    if not copy_creds():
        ledger("wait", run=rdir.name, reason="token life under 5 h")
        return EXIT_START
    res = review.run_review(get_task(tid), rdir)
    if res.get("usage_limited"):
        void_review(rdir, "usage limit")
        return EXIT_USAGE_LIMIT
    check_run(rdir)
    return 0


# ---------------------------------------------------------------- drivers (each runner its own unit or scope)

def spent() -> tuple[float, float]:
    """Notional dollars and GPU hours of this study so far: L runs, reviews, the N runs this study launched,
    voided runs and smoke tests included."""
    usd = gpu = 0.0
    for p in [*RUNS.glob("*/grade.json"), *VOID.glob("*/grade.json")]:
        gpu += (read_json(p).get("gpu") or {}).get("run_h") or 0
    for p in [*RUNS.glob("*/review.json"), *RUNS.glob("*/review-void/*/review.json")]:
        usd += read_json(p).get("cost_usd") or 0
    for line in LEDGER.read_text().splitlines() if LEDGER.exists() else []:
        rec = json.loads(line)
        if rec.get("event") == "n-end":
            usd += rec.get("cost") or 0
    for p in (ROOT / "validity").glob("smoke-*.json"):
        s = read_json(p)
        usd += (s.get("review") or {}).get("cost_usd") or 0
        gpu += (s.get("gpu") or {}).get("run_h") or 0
    return round(usd, 2), round(gpu, 3)


def set_weights() -> None:
    sh(["systemctl", "--user", "set-property", "--runtime", "<other-workload>.slice", "CPUWeight=25"])
    sh(["systemctl", "--user", "set-property", "--runtime", "bilancia.slice", "CPUWeight=400"])


def pastore(action: str) -> None:
    if action == "stop":
        p = sh([str(PASTORE_PY), "-m", "pastore", "stop"], cwd=CORSU / "pastore")
    else:  # the owner's standing approval (PLAN "Run conditions"): resume the dispatcher after each L window
        p = sh(["systemctl", "--user", "start", "pastore.service"])
    ledger(f"pastore-{action}", rc=p.returncode, out=(p.stdout + p.stderr).strip()[-300:])


def pm_run_name(tid: str, rep: str) -> str:
    return f"{MODE}-{tid}-N-{rep}"


def run_n(tid: str, rep: str) -> int:
    """Arm N exactly as permode runs it: `pm.py creds`, then `pm.py run M2 TASK N REP`, unchanged; then its
    scope is stopped and reset (pm.py leaves a finished scope behind, permode Amendment 14)."""
    log = ROOT / "logs" / f"{pm_run_name(tid, rep)}.log"
    log.parent.mkdir(exist_ok=True)
    pm = PERMODE / "pm.py"
    with log.open("a") as fh:
        c = subprocess.run([sys.executable, str(pm), "creds"], stdout=fh, stderr=subprocess.STDOUT)
        if c.returncode:
            return EXIT_START
        ledger("n-start", run=pm_run_name(tid, rep))
        rc = subprocess.run([sys.executable, str(pm), "run", MODE, tid, "N", rep], stdout=fh,
                            stderr=subprocess.STDOUT).returncode
    stop_scope(f"bilancia-permode-{pm_run_name(tid, rep)}")
    res = PM_RUNS / pm_run_name(tid, rep) / "result.json"
    ledger("n-end", run=pm_run_name(tid, rep), rc=rc,
           cost=read_json(res).get("total_cost_usd") if res.exists() else None)
    return rc


def window(label: str, jobs: list[tuple[str, str, str]]) -> int:
    """One window, inside its own transient unit: the run conditions are checked once (never waited on inside
    the unit, so it cannot deadlock with another study's gate: exit 77 and the driver waits again outside),
    fresh credentials for an Opus job, the CPU weights (runtime only), the dispatcher paused for an L run and
    resumed after it even on failure. L and N run together; reviews run after them, one at a time.
    Jobs: (L|N|R, task, rep)."""
    opus = any(kind in ("N", "R") for kind, _, _ in jobs)
    has_l = any(kind == "L" for kind, _, _ in jobs)
    reasons = start_reasons(opus=opus)
    if reasons:
        ledger("window-refused", label=label, reason="; ".join(reasons))
        return EXIT_START
    if opus and not copy_creds():
        return EXIT_START
    orig = sh(["systemctl", "--user", "show", "-p", "CPUWeight", "--value", "<other-workload>.slice"]).stdout.strip()
    set_weights()
    stop = threading.Event()

    def keep_weights() -> None:
        while not stop.wait(300):
            set_weights()

    threading.Thread(target=keep_weights, daemon=True).start()
    if has_l:
        pastore("stop")
    ledger("window-start", label=label, jobs=[list(j) for j in jobs])
    rcs: list[int] = []
    try:
        results: dict[int, int] = {}
        threads = []
        for i, (kind, tid, rep) in enumerate(jobs):
            if kind == "R":
                continue
            if kind == "L":
                log = ROOT / "logs" / f"{run_dir(tid, rep).name}.log"
                log.parent.mkdir(exist_ok=True)

                def go(i: int = i, tid: str = tid, rep: str = rep, log: Path = log) -> None:
                    with log.open("a") as fh:
                        results[i] = subprocess.run([sys.executable, str(ROOT / "cs.py"), "run", tid, rep],
                                                    stdout=fh, stderr=subprocess.STDOUT).returncode
            else:
                def go(i: int = i, tid: str = tid, rep: str = rep) -> None:  # type: ignore[misc]
                    results[i] = run_n(tid, rep)
            t = threading.Thread(target=go)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        if has_l:
            pastore("start")
            has_l = False
        for i, (kind, tid, rep) in enumerate(jobs):
            if kind != "R":
                continue
            g = run_dir(tid, rep) / "gate.json"
            if not (g.exists() and read_json(g)["pass"]):
                continue
            log = ROOT / "logs" / f"{run_dir(tid, rep).name}.log"
            with log.open("a") as fh:
                results[i] = subprocess.run([sys.executable, str(ROOT / "cs.py"), "review", tid, rep],
                                            stdout=fh, stderr=subprocess.STDOUT).returncode
        rcs = [results[i] for i in sorted(results)]
    finally:
        stop.set()
        if has_l:
            pastore("start")
        v = orig if orig and orig != "[not set]" else "100"
        sh(["systemctl", "--user", "set-property", "--runtime", "<other-workload>.slice", f"CPUWeight={v}"])
        ledger("window-end", label=label, rcs=rcs)
    for rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING, EXIT_START):
        if rc in rcs:
            return rc
    return 1 if any(rcs) else 0


def wait_until_clear(label: str, opus: bool) -> None:
    """Outside any window unit: poll the run conditions about once a minute (each check spans 60 s)."""
    last = None
    while reasons := start_reasons(opus=opus):
        msg = "; ".join(reasons)
        if msg != last:
            ledger("wait", before=label, reason=msg)
            print(f"{time.strftime('%H:%M:%S')} waiting before {label}: {msg}", flush=True)
            last = msg
        time.sleep(60)
    ledger("clear", before=label)


def launch_window(label: str, jobs: list[tuple[str, str, str]]) -> int:
    """Wait (in the driver, never inside a window) until the run conditions hold, then run the window as a
    transient unit: `bilancia-cascade-<label>` when it runs L (it holds the GPU), else `cascade-<label>`, so a
    unit that does not hold the GPU never matches another study's `bilancia-*` gate. A window refused at its
    own check (77) goes back to waiting."""
    opus = any(kind in ("N", "R") for kind, _, _ in jobs)
    prefix = "bilancia-cascade" if any(kind == "L" for kind, _, _ in jobs) else "cascade"
    unit = unit_name(prefix, label)
    while True:
        wait_until_clear(label, opus)
        rcfile = ROOT / "logs" / f"window-{label}.rc"
        rcfile.unlink(missing_ok=True)
        sh(["systemctl", "--user", "reset-failed", f"{unit}.service"])
        env = [a for k in ("HOME", "PATH", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if k in os.environ
               for a in ("-E", f"{k}={os.environ[k]}")]
        cmd = ["systemd-run", "--user", f"--unit={unit}", "--wait", "--collect", "--same-dir", "-q", *env,
               sys.executable, str(ROOT / "cs.py"), "window", label, *[":".join(j) for j in jobs]]
        sh(cmd, cwd=ROOT)
        rc = int(rcfile.read_text()) if rcfile.exists() else 1
        if rc != EXIT_START:
            return rc
        time.sleep(60)


def protocol(run: Path) -> dict[str, Any] | None:
    p = run / "protocol.json"
    return read_json(p) if p.exists() else None


def over_ceiling(label: str) -> bool:
    usd, gpu = spent()
    if usd > CEILING_USD or gpu > CEILING_GPU_H:
        ledger("stop", reason=f"ceiling before {label}: ${usd} / {gpu} GPU h")
        return True
    return False


def l_jobs_with_rerun(jobs: list[tuple[str, str]], with_review: bool) -> int:
    """L runs (one window each; with an N run of the same task and rep when asked), then one re-run of each run
    whose protocol check FAILs (void-and-rerun-once); a second failure stays, reported and excluded."""
    for tid, rep in jobs:
        if protocol(run_dir(tid, rep)):
            continue
        if over_ceiling(f"L {tid} {rep}"):
            return 1
        win: list[tuple[str, str, str]] = [("L", tid, rep)]
        if with_review:
            win.append(("R", tid, rep))
        rc = launch_window(f"L-{tid}-{rep}", win)
        if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
            ledger("stop", reason=f"L {tid} {rep} rc {rc}")
            return rc
    for tid, rep in jobs:
        run = run_dir(tid, rep)
        p = protocol(run)
        if not p or p["status"] != "FAIL" or any(VOID.glob(f"{run.name}-*")):
            continue
        if over_ceiling(f"rerun {run.name}"):
            return 1
        void(run, "protocol: " + "; ".join(p["reasons"]))
        win = [("L", tid, rep)] + ([("R", tid, rep)] if with_review else [])
        rc = launch_window(f"rerun-L-{tid}-{rep}", win)
        if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
            ledger("stop", reason=f"rerun {run.name} rc {rc}")
            return rc
    return 0


def set_freeze(why: str) -> None:
    FREEZE_MARKER.parent.mkdir(parents=True, exist_ok=True)
    if not FREEZE_MARKER.exists():
        write_atomic(FREEZE_MARKER, f"bilancia cascade (PLAN 'Run conditions'): {why}; removed at the study's end\n")
        ledger("freeze-on", why=why)


def unfreeze() -> None:
    FREEZE_MARKER.unlink(missing_ok=True)
    ledger("freeze-off")


def probe() -> int:
    """Phase 2: L on the 8 tasks x rep 1, GPU only (no review: the probe spends no Opus), void-and-rerun-once,
    then decide.py's stop rule. Sets the routing freeze marker (PLAN: from Phase 2 to the study's end) and
    removes it only when the stop rule ends the study."""
    set_freeze("Phase 2 probe started")
    ledger("probe-start")
    try:
        recover()
        rc = l_jobs_with_rerun([(t["id"], "1") for t in load_tasks()], with_review=False)
        if rc:
            return rc
        p = sh([sys.executable, str(ROOT / "decide.py"), "probe"])
        write_atomic(ROOT / "probe-M2.txt", p.stdout + p.stderr)
        print(p.stdout + p.stderr)
        if "the study ends at the probe" in p.stdout:
            unfreeze()
        return 0
    finally:
        ledger("probe-end", spent=spent())


def full() -> int:
    """Phase 3: L reps 2-3 (one window each, the paired N run of the same task and rep in the same window when
    it is missing), N for every task x rep not yet run, KR's review of every G pass (the probe's included),
    void-and-rerun-once for L, N and reviews. Removes the freeze marker at the end."""
    set_freeze("Phase 3")
    ledger("full-start")
    try:
        recover()
        tasks = [t["id"] for t in load_tasks()]
        for rep in (str(r) for r in range(1, REPS + 1)):
            for tid in tasks:
                l_done = protocol(run_dir(tid, rep)) is not None
                n_done = (PM_RUNS / pm_run_name(tid, rep) / "protocol.json").exists()
                jobs: list[tuple[str, str, str]] = []
                if not l_done:
                    jobs.append(("L", tid, rep))
                if not n_done:
                    jobs.append(("N", tid, rep))
                if not jobs:
                    continue
                jobs.append(("R", tid, rep))
                if over_ceiling(f"{tid} rep {rep}"):
                    return 1
                rc = launch_window(f"{tid}-{rep}", jobs)
                if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
                    ledger("stop", reason=f"{tid} rep {rep} rc {rc}")
                    return rc
        rc = l_jobs_with_rerun([(t, str(r)) for r in range(1, REPS + 1) for t in tasks], with_review=True)
        if rc:
            return rc
        for tid in tasks:  # N: void-and-rerun-once (moved aside into permode's runs-void, as pm.py's void does)
            for rep in (str(r) for r in range(1, REPS + 1)):
                name = pm_run_name(tid, rep)
                pj = PM_RUNS / name / "protocol.json"
                if not pj.exists() or read_json(pj)["status"] != "FAIL" or any(PM_VOID.glob(f"{name}-*")):
                    continue
                void(PM_RUNS / name, "protocol: " + "; ".join(read_json(pj)["reasons"]), PM_VOID)
                rc = launch_window(f"rerun-N-{tid}-{rep}", [("N", tid, rep)])
                if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
                    return rc
        for run in sorted(RUNS.glob(f"{MODE}-*-L-*")):  # reviews: every G pass reviewed; a FAILed one re-run once
            p = protocol(run)
            if not p or not (run / "gate.json").exists() or not read_json(run / "gate.json")["pass"]:
                continue
            tid, rep = "-".join(run.name.split("-")[1:-2]), run.name.split("-")[-1]
            if p.get("review_status") == "FAIL" and not (run / "review-void").exists():
                void_review(run, "protocol: " + "; ".join(p.get("review_reasons") or []))
            if not (run / "review.json").exists():
                rc = launch_window(f"review-{tid}-{rep}", [("R", tid, rep)])
                if rc in (EXIT_USAGE_LIMIT, EXIT_ROUTING):
                    return rc
        p = sh([sys.executable, str(ROOT / "decide.py"), "full"])
        write_atomic(ROOT / "full-M2.txt", p.stdout + p.stderr)
        print(p.stdout + p.stderr)
        return 0
    finally:
        unfreeze()
        ledger("full-end", spent=spent())


def start_driver(which: str) -> None:
    """A driver is its own transient unit, never a command tied to a Claude session. Its name is not
    `bilancia-*` or `pruvera-*`: it waits, and another study's gate waits on those names."""
    unit = f"cascade-{which}-{MODE}"
    sh(["systemctl", "--user", "reset-failed", f"{unit}.service"])
    env = [a for k in ("HOME", "PATH", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if k in os.environ
           for a in ("-E", f"{k}={os.environ[k]}")]
    log = ROOT / "logs" / f"{which}-{MODE}.log"
    log.parent.mkdir(exist_ok=True)
    p = sh(["systemd-run", "--user", f"--unit={unit}", "--collect", "--same-dir", "-q", *env,
            "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
            sys.executable, "-u", str(ROOT / "cs.py"), which], cwd=ROOT)
    print(f"{unit}: rc {p.returncode} {p.stderr.strip()}; log {log}")


# ---------------------------------------------------------------- Phase 1: dry run, gate check, smoke, freeze

def dryrun() -> None:
    """No agent, through the real prepare and grade: the parent as is grades not correct; the reference's
    non-test changes applied grade correct."""
    task = load_tasks()[0]
    out: dict[str, Any] = {"task": task["id"]}
    for name in ("empty", "reference"):
        d = ROOT / ".dryrun" / name
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        repo = prepare(task, d)
        if name == "reference":
            out["reference_files"] = apply_reference(task, repo, tests=False)
        g = grade(task, d, repo)
        out[name] = {k: g["hidden"][k] for k in ("passed", "total", "rate", "all_pass", "correct", "regressions",
                                                 "flaky")}
        print(f"dry run {name}: {g['hidden']['passed']}/{g['hidden']['total']} correct={g['correct']} "
              f"regressions={len(g['hidden']['regressions'])}", flush=True)
    out["ok"] = (not out["empty"]["correct"]) and out["reference"]["correct"]
    write_json(ROOT / "validity" / "dryrun.json", out)
    shutil.rmtree(ROOT / ".dryrun", ignore_errors=True)
    print(f"dry run: {'PASS' if out['ok'] else 'FAIL'}")


def gatecheck(tids: list[str], out_name: str = "gate-reference-v2.json") -> None:
    """Each task's reference commit (its tests included) through G on a fresh parent build, then graded (the
    formatted tree, and the raw one too when G's formatting changed a file). v1 (before the Gate 1 amendments)
    stays in validity/gate-reference.json."""
    import gate

    path = ROOT / "validity" / out_name
    rec = read_json(path) if path.exists() else {}
    for tid in tids or [t["id"] for t in load_tasks()]:
        task = get_task(tid)
        work = ROOT / ".work" / f"gatecheck-{tid}"
        try:
            base = build_repo(task, task["parent"], work / "repo")
            b = measure_parent(task, work / "repo", base, work / "parent", f"gatecheck-{tid}")
            apply_reference(task, work / "repo", tests=True)
            g = gate.run_gate(task, work / "repo", base, work / "gate", b, opencode_db=None,
                              unit=unit_name("cascade-gatecheck", tid))
            hidden, raw = grade_formatted_and_raw(task, work / "repo", work, work / "gate", g,
                                                  unit_name("cascade-gatecheck-grade", tid))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        rec[tid] = {"pass": g["pass"], "flagged": g["flagged"], "tests_edited": g["tests_edited"],
                    "format": {k: g["format"].get(k) for k in ("files", "rc", "ast_equal", "ast_differs", "raw_suite")},
                    "grade": {k: hidden[k] for k in ("passed", "total", "correct", "regressions")},
                    "grade_raw_tree": raw, "parent_failing": b["failing"], "parent_lint_rc":
                    {k: v["rc"] for k, v in b["lint"].items()}, "checks": {k: {"ok": v["ok"], "detail": v["detail"]}
                                                  for k, v in g["checks"].items()}}
        write_json(path, rec)
        print(f"{tid}: G {'PASS' if g['pass'] else 'FAIL'}{' (flag tests_edited)' if g['flagged'] else ''} "
              f"graded correct={hidden['correct']} formatted={len(g['format']['files'])}  "
              + "; ".join(f"{k} {'ok' if v['ok'] else 'FAIL: ' + str(v['detail'])[:160]}"
                          for k, v in g["checks"].items()), flush=True)


SMOKE_L_PROMPT = ("Create the file greet.py with a function greet(name) that returns 'hi ' + name. "
                  "Do not edit hello.py. Change nothing else.")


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
    probe_cmd = (f"ls -A {BIL}; echo ---; ls -A {ROOT}; echo ---; ls -A {HOME_CS} | head -3; echo ---; ls {d}; "
                 "echo ---; " + "; ".join(f"echo {p.name}: $(ls -A {p} | wc -l)" for p in MASKED_REPOS)
                 + f"; echo claude: $(ls -A {REAL_HOME}/.claude | wc -l); echo tmp: $(ls -A /tmp | wc -l)")
    pr = scoped(masked(d, ["bash", "-c", probe_cmd], repo), unit_name("cascade-smoke-mask", kind), "1G", 120,
                env=env, cwd=repo)
    rec: dict[str, Any] = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "mask_probe": pr.stdout.splitlines(),
                           "mask_rc": pr.returncode, "mask_stderr": pr.stderr[-500:]}
    if kind == "L":
        reasons = start_reasons(opus=False)
        if reasons:
            sys.exit(f"start conditions do not hold: {reasons}")
        rec["routing"] = routing_snapshot()
        r = run_l({}, d, repo, prompt=SMOKE_L_PROMPT + "\n\n" + (ROOT / "prompts" / f"{MODE}-L.txt").read_text()
                  .strip())
        time.sleep(3)
        g = gpu_usage(r["_t0"], r["_t1"], r["_pids"])
        rec["L"] = {k: r[k] for k in ("_rc", "_wall_s", "_timed_out", "_pids", "events", "tokens", "final_text")}
        rec["gpu"] = g
        rec["window_requests"] = [{k: q.get(k) for k in ("source", "model", "level", "host", "run_ms")}
                                  for q in gateway_requests(r["_t0"], r["_t1"])][:60]
        import check

        rec["opencode_sessions"] = check.opencode_session_agents(d)
        rec["opencode_models"] = check.opencode_models(d)
        rec["files"] = {str(p.relative_to(repo)): p.read_text()[:300] for p in repo.rglob("*.py")
                        if ".git" not in p.parts}
        rec["ok"] = (r["_rc"] == 0 and g["requests"] > 0 and g["levels"] == ["coding"]
                     and g["attributed_by"] == "pids" and g["hosts"] == ["workstation"])
    else:
        import review

        reasons = start_reasons(opus=True)
        if reasons:
            sys.exit(f"start conditions do not hold: {reasons}")
        if not copy_creds():
            sys.exit("no credential copy: token life under 5 h")
        (repo / "greet.py").write_text('def greet(name: str) -> str:\n    return "hi " + name\n')
        (repo / "tests").mkdir()
        (repo / "tests" / "test_greet.py").write_text(
            'from greet import greet\n\n\ndef test_greet_says_hi() -> None:\n    assert greet("bo") == "hi bo"\n')
        git(repo, "add", "-A")
        diff = git(repo, "diff", "--cached", "HEAD")
        request = ("Implement the following change in this repository, as its author described it:\n\n"
                   "Add greet(name) in greet.py, returning 'hi ' followed by the name.")
        gate_text = ("G (gate) PASS\n"
                     "PASS 1 suite: 1 passed, no failure the parent lacks\nPASS 2 lint: ruff, format, mypy clean\n"
                     "PASS 3 new test: tests/test_greet.py::test_greet_says_hi passes\n"
                     "PASS 4 tests kept: no parent test removed or edited\nPASS 5 no suppression\n"
                     "PASS 6 scope: 2 files, all inside the repo; 1 non-test source file")
        res = review.call(d, request, diff, gate_text, unit=unit_name("cascade-smoke-review"))
        rec["review"] = {k: res.get(k) for k in ("verdict", "reason", "malformed", "first_line", "cost_usd",
                                                 "models", "rc", "is_error", "session_id", "wall_s", "tool_uses",
                                                 "transcript", "num_turns")}
        rec["ok"] = (res["verdict"] == "ACCEPT" and not res["malformed"] and res["tool_uses"] == 0
                     and bool(res["models"]) and all(m.startswith("claude-opus-5-5") for m in res["models"]))
    write_json(ROOT / "validity" / f"smoke-{kind}.json", rec)
    print(json.dumps(rec, indent=1)[:4000])


def frozen_items() -> dict[str, Path]:
    items = {f"prompts/{MODE}-L.txt": ROOT / "prompts" / f"{MODE}-L.txt",
             "../permode/tasks.json": TASKS_JSON, f"../permode/task/{MODE}/": PERMODE / "task" / MODE,
             f"../permode/prompts/{MODE}-N.txt": PERMODE / "prompts" / f"{MODE}-N.txt",
             "../permode/pm.py": PERMODE / "pm.py", "../permode/check.py": PERMODE / "check.py",
             "home/CS/.claude/CLAUDE.md": HOME_CS / ".claude" / "CLAUDE.md",
             "home/CS/.claude/settings.json": HOME_CS / ".claude" / "settings.json",
             "home/CS/.claude/skills/": HOME_CS / ".claude" / "skills"}
    for name in ("cs.py", "gate.py", "test_gate.py", "review.py", "test_review.py", "test_analyze.py", "check.py",
                 "analyze.py", "decide.py"):
        items[name] = ROOT / name
    return items


def freeze() -> None:
    hashes = {k: (sha256_tree(p) if p.is_dir() else sha256_file(p)) for k, p in frozen_items().items()}
    write_json(ROOT / f"freeze-{MODE}.json", {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "sha256": hashes,
                                              "routing": routing_snapshot(),
                                              "tree_hash": "sha256 over sorted (relative path, NUL, bytes, NUL), "
                                                           "__pycache__ excluded"})
    for k, v in hashes.items():
        print(f"{v}  {k}")


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "home":
        build_home()
    elif cmd == "creds":
        return 0 if copy_creds() else EXIT_START
    elif cmd == "gatecheck":
        gatecheck(args)
    elif cmd == "dryrun":
        dryrun()
    elif cmd == "smoke":
        smoke(args[0])
    elif cmd == "freeze":
        freeze()
    elif cmd == "routing":
        print(json.dumps(routing_snapshot(), indent=1))
    elif cmd == "startcheck":
        reasons = start_reasons(opus="--opus" in args)
        print("\n".join(reasons) or "start conditions hold")
        return 1 if reasons else 0
    elif cmd == "recover":
        recover()
    elif cmd == "spent":
        print(spent())
    elif cmd == "run":
        return run_one(args[0], args[1])
    elif cmd == "review":
        return review_one(args[0], args[1])
    elif cmd == "window":
        jobs = [tuple(j.split(":", 2)) for j in args[1:]]
        rc = window(args[0], jobs)  # type: ignore[arg-type]
        write_atomic(ROOT / "logs" / f"window-{args[0]}.rc", f"{rc}\n")
        return rc
    elif cmd == "probe":
        return probe()
    elif cmd == "full":
        return full()
    elif cmd == "start":
        start_driver(args[0])
    elif cmd == "unfreeze":
        unfreeze()
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
