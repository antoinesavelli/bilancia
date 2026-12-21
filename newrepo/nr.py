#!/usr/bin/env python3
"""Harness for PLAN.md (new repo from a spec: arm H, hybrid local agents, vs arm C, Opus alone).

  nr.py home                 build ../home/NR from copies (frozen CLAUDE.md, settings.json, skills); no credentials
  nr.py creds                fresh credential copy into home/NR, refused under 5 h of token life
  nr.py validate [REPS]      test-validity checks: reference x REPS (default 3), stub, mutants, traceability
  nr.py dryrun               harness dry run with no agent: an empty repo and the reference copied in
  nr.py smoke claude|opencode  the two Phase 1 smoke tests (bwrap; the second reaches the gateway)
  nr.py freeze               sha256 of the frozen inputs -> freeze.json
  nr.py routing              print the routing snapshot
  nr.py startcheck           check the start conditions once (exit 0 when all hold)
  nr.py waitstart            wait until the start conditions hold, logging each reason
  nr.py recover              void runs interrupted by a reboot or a dead agent
  nr.py run ARM REP          prepare, agent, grade, check (each stage skipped once done)

Every stage writes its own file atomically (temp file and rename); ledger.jsonl is append-only.
Exit codes of `run`: 0 done, 75 usage limit hit (run voided; the driver stops), 76 routing changed (stop for
the owner), 77 a start condition failed.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BIL = ROOT.parent
TASK = ROOT / "task"
HOME_NR = BIL / "home" / "NR"
RUNS, VOID = ROOT / "runs", ROOT / "runs-void"
LEDGER = ROOT / "ledger.jsonl"
GRADER_PY = ROOT / ".grader-venv" / "bin" / "python"
REAL_HOME = Path.home()
LIVE_RULES = Path("<system-library>/machines/workstation/agents/CLAUDE_USER.md")
ROUTING_YAML = Path("<system-library>/machines/workstation/model-routing.yaml")
SYNC_CHECK = Path("<system-library>/scripts/check_model_config_sync.py")
OPENCODE_JSON = REAL_HOME / ".config" / "opencode" / "opencode.json"
GATEWAY = "http://127.0.0.1:11434"
MODEL, EFFORT, BUDGET_USD = "claude-opus-5-5", "medium", "25"
AGENT_TIMEOUT_S = 4 * 3600
GRADE_TIMEOUT_S = 900
MIN_TOKEN_H = 5.0
ARMS = ("C", "H")
MODES = {"M1": "edit", "M2": "tested-edit", "M3": "build", "M4": "git", "M5": "research"}
EXIT_USAGE_LIMIT, EXIT_ROUTING, EXIT_START = 75, 76, 77


# ---------------------------------------------------------------- small helpers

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
    """One hash over every file's relative path and bytes, in sorted order (caches excluded)."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def canary() -> str:
    return (TASK / "CANARY").read_text().strip()


def capped(cmd: list[str], mem: str = "12G", unit: str | None = None) -> list[str]:
    """Our scopes: their own slice (whose weight nr.sh raises), CPUWeight=400, memory-capped, no swap."""
    # OOMPolicy=continue (amendment 2026-12-19): the kernel still kills the process over the cap, but systemd no
    # longer stops the whole scope, so a runaway test no longer ends the agent's session (H-3).
    head = ["systemd-run", "--user", "--scope", "-q", "--slice=bilancia.slice", "-p", "CPUWeight=400",
            "-p", f"MemoryMax={mem}", "-p", "MemorySwapMax=0", "-p", "OOMPolicy=continue"]
    if unit:
        head.append(f"--unit={unit}")
    return [*head, "--", *cmd]


def masked(run: Path, cmd: list[str], cwd: Path) -> list[str]:
    """PLAN "Keeping them hidden": the task, harness, plan, other runs and every Claude transcript are hidden.
    Amendments 2026-12-16: the desktop app's session store (~/.config/Claude) is masked too, and each mask is
    applied to the resolved path (~/.claude and ~/.config are symlinks here, which bwrap cannot mount over)."""
    hide = [os.path.realpath(REAL_HOME / ".claude"), os.path.realpath(REAL_HOME / ".config" / "Claude")]
    # Amendment 2026-12-18: C-k and H-k run together under one HOME_NR, so every other run's transcripts and
    # file backups are hidden too; only this run's own project dir stays visible (and persisted).
    proj, fh = HOME_NR / ".claude" / "projects", HOME_NR / ".claude" / "file-history"
    own = own_project_dir(cwd)
    own.mkdir(parents=True, exist_ok=True)
    fh.mkdir(parents=True, exist_ok=True)
    return ["bwrap", "--dev-bind", "/", "/", "--tmpfs", str(ROOT), "--bind", str(run), str(run),
            *[a for h in hide for a in ("--tmpfs", h)], "--tmpfs", str(proj), "--bind", str(own), str(own),
            "--tmpfs", str(fh), "--tmpfs", "/tmp", "--chdir", str(cwd), "--", *cmd]


def own_project_dir(cwd: Path) -> Path:
    """Claude Code's transcript dir for a session started in cwd (every non-alphanumeric character -> '-')."""
    return HOME_NR / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def agent_env(run: Path) -> dict[str, str]:
    xdg = run / "xdg"
    return {
        "HOME": str(HOME_NR), "PATH": os.environ["PATH"], "USER": os.environ.get("USER", ""),
        "LANG": "C.UTF-8", "TERM": "dumb", "XDG_DATA_HOME": str(xdg / "data"),
        "XDG_STATE_HOME": str(xdg / "state"), "XDG_CACHE_HOME": str(xdg / "cache"),
        "UV_CACHE_DIR": str(REAL_HOME / ".cache" / "uv"),
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"),
        "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""),
    }


# ---------------------------------------------------------------- arm home and credentials

def build_home() -> None:
    """home/NR holds copies, not symlinks into ~/.claude (PLAN: the older homes' symlinks would leak the
    authoring session). .config links to the real ~/.config so opencode sees the live routing."""
    claude = HOME_NR / ".claude"
    claude.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LIVE_RULES, claude / "CLAUDE.md")
    shutil.copyfile(REAL_HOME / ".claude" / "settings.json", claude / "settings.json")
    os.chmod(claude / "settings.json", 0o600)
    if (claude / "skills").exists():
        shutil.rmtree(claude / "skills")
    shutil.copytree(REAL_HOME / ".claude" / "skills", claude / "skills", symlinks=False)
    cfg = HOME_NR / ".config"
    if not cfg.is_symlink():
        cfg.symlink_to(REAL_HOME / ".config")
    links = [str(p.relative_to(HOME_NR)) for p in HOME_NR.rglob("*") if p.is_symlink()]
    write_json(HOME_NR / "home.json", {"built": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                       "claude_md_sha256": sha256_file(claude / "CLAUDE.md"),
                                       "claude_md_source": str(LIVE_RULES),
                                       "settings_sha256": sha256_file(claude / "settings.json"),
                                       "skills_sha256": sha256_tree(claude / "skills"),
                                       "symlinks": links})
    print(f"home/NR ready; symlinks: {links}")


def token_hours_left() -> float:
    creds = json.loads((REAL_HOME / ".claude" / ".credentials.json").read_text())
    return (creds["claudeAiOauth"]["expiresAt"] / 1000 - time.time()) / 3600


def copy_creds() -> None:
    """A copy must never need a refresh (a refresh rotates the token and logs out the owner's CLI)."""
    left = token_hours_left()
    if left < MIN_TOKEN_H:
        sys.exit(f"access token expires in {left:.1f} h (< {MIN_TOKEN_H} h): not copying; the owner's CLI "
                 "must refresh it first")
    dst = HOME_NR / ".claude" / ".credentials.json"
    fd, tmp = tempfile.mkstemp(dir=dst.parent, prefix=".cred.")
    os.close(fd)
    shutil.copyfile(REAL_HOME / ".claude" / ".credentials.json", tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, dst)
    ledger("creds", hours_left=round(left, 2))
    print(f"credentials copied ({left:.1f} h left)")


# ---------------------------------------------------------------- the starting repo

def prepare(run: Path) -> Path:
    """Starting repo (PLAN "Task"): git init, SPEC.md, pyproject.toml, uv.lock, an empty tests/, uv sync done."""
    repo = run / "repo"
    if (run / "prepared.json").exists():
        return repo
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(TASK / "starter" / name, repo / name)
    shutil.copyfile(TASK / "SPEC.md", repo / "SPEC.md")
    (repo / "tests").mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "logq developer")
    git(repo, "config", "user.email", "dev@logq.invalid")
    git(repo, "add", "SPEC.md", "pyproject.toml", "uv.lock")
    git(repo, "commit", "-q", "-m", "Start: SPEC.md and project setup")
    sync = sh(["uv", "sync", "--frozen", "-q"], cwd=repo)
    if sync.returncode:
        raise RuntimeError(f"uv sync: {sync.stderr}")
    base = git(repo, "rev-parse", "HEAD").strip()
    write_json(run / "prepared.json", {"base": base, "t": time.time()})
    return repo


def prompt_for(arm: str) -> str:
    return (ROOT / "prompts" / f"{arm}.txt").read_text()


# ---------------------------------------------------------------- routing and start conditions

def routing_snapshot() -> dict[str, Any]:
    oc = json.loads(OPENCODE_JSON.read_text())
    agents = {m: (oc.get("agent", {}).get(a) or {}).get("model") for m, a in MODES.items()}
    sync = sh([sys.executable, "-I", str(SYNC_CHECK)], timeout=120)
    return {"agents": agents, "small_model": oc.get("small_model"),
            "routing_yaml_sha256": sha256_file(ROUTING_YAML),
            "sync_check": (sync.stdout + sync.stderr).strip().splitlines()[-3:], "sync_rc": sync.returncode}


def routing_gate(run: Path) -> str | None:
    """None when H may start; else why it must stop for the owner (PLAN "Routing check")."""
    snap = routing_snapshot()
    write_json(run / "routing.json", snap)
    if snap["sync_rc"] != 0:
        return f"check_model_config_sync.py failed: {snap['sync_check']}"
    earlier = sorted((p for p in RUNS.glob("H-*/routing.json") if p.parent != run),
                     key=lambda p: p.stat().st_mtime)
    if earlier:
        first, last = read_json(earlier[0]), read_json(earlier[-1])
        for m in ("M1", "M2", "M3", "M4"):
            if snap["agents"][m] != first["agents"][m]:
                return f"{m} changed since the first H run: {first['agents'][m]} -> {snap['agents'][m]}"
        if snap["agents"]["M5"] != last["agents"]["M5"]:
            return f"M5 changed since the previous H run: {last['agents']['M5']} -> {snap['agents']['M5']}"
    return None


def http_json(url: str) -> Any:
    p = sh(["curl", "-s", "-m", "10", url])
    return json.loads(p.stdout) if p.returncode == 0 and p.stdout else None


def start_reasons(gap_s: float = 60) -> list[str]:
    """PLAN "Run order" step 1; an empty list means every start condition holds."""
    reasons = []
    active = [u for u in sh(["systemctl", "--user", "list-units", "pruvera-*", "--state=active", "--no-legend",
                             "--plain"]).stdout.split() if u.startswith("pruvera-") and not u.endswith(".timer")]
    if active:
        reasons.append(f"pruvera unit active: {active[0]}")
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
    routed = {v.removeprefix("ollama/") for v in routing_snapshot()["agents"].values() if v}
    loaded = {m["name"] for m in (ps or {}).get("models", [])}
    if ps is None:
        reasons.append("/api/ps unreadable")
    elif loaded - routed:
        reasons.append(f"/api/ps holds a model that is not routed: {sorted(loaded - routed)}")
    mem = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) / 2**20
    if mem < 16:
        reasons.append(f"MemAvailable {mem:.1f} GiB < 16")
    left = token_hours_left()
    if left < MIN_TOKEN_H:
        reasons.append(f"OAuth access token {left:.1f} h left < {MIN_TOKEN_H}")
    return reasons


# ---------------------------------------------------------------- the agent

def run_agent(arm: str, run: Path, repo: Path) -> dict[str, Any]:
    if (run / "result.json").exists():
        return read_json(run / "result.json")
    prompt = prompt_for(arm)
    write_atomic(run / "prompt.txt", prompt)
    cmd = ["claude", "-p", prompt, "--model", MODEL, "--effort", EFFORT, "--output-format", "json",
           "--permission-mode", "bypassPermissions", "--disallowedTools", "Agent",
           "--max-budget-usd", BUDGET_USD]
    unit = f"bilancia-nr-{run.name}"
    t0 = time.time()
    proc = subprocess.Popen(capped(masked(run, cmd, repo), "12G", unit), env=agent_env(run), cwd=repo,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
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

def hidden_ids() -> list[str]:
    """The test ids the reference passes: the fixed denominator of every grade."""
    return read_json(ROOT / "validity" / "reference-ids.json")


def pytest_hidden(repo: Path, junit: Path) -> dict[str, Any]:
    """Copy the hidden tests in and run them with the grader's own interpreter (pytest pinned, src/ on
    PYTHONPATH via the hidden conftest), isolated from the repo's pytest config and conftest files."""
    dest = repo / "tests" / "hidden"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(TASK / "hidden", dest, ignore=shutil.ignore_patterns("__pycache__"))
    (dest / "pytest.ini").write_text("[pytest]\n")
    junit.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LOGQ_", "PYTEST_", "PYTHON"))}
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    cmd = [str(GRADER_PY), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--continue-on-collection-errors",
           "--import-mode=importlib", "-c", str(dest / "pytest.ini"), "--rootdir", str(dest),
           f"--junitxml={junit}", str(dest)]
    t0 = time.time()
    try:
        p = sh(capped(cmd, "8G"), cwd=repo, env=env, timeout=GRADE_TIMEOUT_S)
        tail = (p.stdout + p.stderr).strip().splitlines()[-1:]
    except subprocess.TimeoutExpired:
        tail = ["grader timeout"]
    passed, failing = [], []
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            tid = f"{case.get('classname')}::{case.get('name')}"
            bad = any(child.tag in ("failure", "error", "skipped") for child in case)
            (failing if bad else passed).append(tid)
    return {"passed": passed, "failing": failing, "tail": tail[0] if tail else "",
            "seconds": round(time.time() - t0, 1), "load": loadavg()}


def run_hidden(repo: Path, out: Path) -> dict[str, Any]:
    """Grade against the reference's test ids, so a collection error counts its tests as failed."""
    res = pytest_hidden(repo, out / "junit.xml")
    total = hidden_ids()
    ok = sorted(set(res["passed"]) & set(total))
    return {"passed": len(ok), "total": len(total), "rate": round(len(ok) / len(total), 4),
            "all_pass": len(ok) == len(total), "failing": sorted(set(total) - set(ok)),
            "tail": res["tail"], "seconds": res["seconds"], "load": res["load"]}


def own_suite(repo: Path) -> dict[str, Any]:
    """The agent's own suite and ruff, in its own environment, before the hidden tests are added."""
    out = {}
    for name, cmd in (("pytest", ["uv", "run", "--frozen", "pytest", "-q", "-p", "no:cacheprovider"]),
                      ("ruff", ["uv", "run", "--frozen", "ruff", "check", "."])):
        try:
            p = sh(capped(cmd, "8G"), cwd=repo, timeout=GRADE_TIMEOUT_S)
            lines = (p.stdout + p.stderr).strip().splitlines()
            out[name] = {"rc": p.returncode, "tail": lines[-1] if lines else ""}
        except subprocess.TimeoutExpired:
            out[name] = {"rc": "timeout", "tail": ""}
    return out


def gateway_requests(t0: float, t1: float) -> list[dict[str, str]]:
    out = sh(["journalctl", "--user", "-u", "pastore-gateway", "--since", f"@{int(t0)}", "--until",
              f"@{int(t1) + 1}", "-o", "cat"]).stdout
    return [dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv)
            for line in out.splitlines() if line.startswith("request ")]


def gpu_usage(t0: float, t1: float) -> dict[str, Any]:
    """The opencode requests the gateway logged in the run window (PLAN "Metrics", GPU hours)."""
    reqs = [r for r in gateway_requests(t0, t1) if r.get("source", "").startswith("ancestor:opencode:")]
    by_model: dict[str, dict[str, float]] = {}
    for r in reqs:
        m = by_model.setdefault(r.get("model", "?"), {"requests": 0, "run_s": 0.0, "wait_s": 0.0})
        m["requests"] += 1
        m["run_s"] += int(r.get("run_ms", 0)) / 1000
        m["wait_s"] += int(r.get("wait_ms", 0)) / 1000
    run_s = sum(m["run_s"] for m in by_model.values())
    return {"requests": len(reqs), "run_h": round(run_s / 3600, 3),
            "wait_h": round(sum(m["wait_s"] for m in by_model.values()) / 3600, 3),
            "by_model": by_model, "levels": sorted({r.get("level", "") for r in reqs}),
            "hosts": sorted({r.get("host", "") for r in reqs}),
            "pids": sorted({r["source"].rsplit(":", 1)[1] for r in reqs})}


def grade(run: Path, repo: Path) -> dict[str, Any]:
    if (run / "grade.json").exists():
        return read_json(run / "grade.json")
    base = read_json(run / "prepared.json")["base"]
    status = git(repo, "status", "--porcelain=v1", "-uall", check=False)
    log = git(repo, "log", "--format=%H%x09%an%x09%s", f"{base}..HEAD", check=False)
    write_atomic(run / "diff.patch", git(repo, "diff", base, check=False))
    suite = own_suite(repo)
    hidden = run_hidden(repo, run)
    r = read_json(run / "result.json") if (run / "result.json").exists() else {}
    g = {"hidden": hidden, "own_suite": suite, "status": status.splitlines(), "commits": log.splitlines(),
         "cost_usd": r.get("total_cost_usd"), "wall_s": r.get("_wall_s"), "turns": r.get("num_turns"),
         "is_error": r.get("is_error"), "rc": r.get("_rc"), "session_id": r.get("session_id"),
         "model_usage": r.get("modelUsage") or {},
         "gpu": gpu_usage(r["_t0"], r["_t1"]) if "_t0" in r else None}
    write_json(run / "grade.json", g)
    return g


# ---------------------------------------------------------------- recovery and runs

def recover() -> None:
    """A run with started.json and no result.json whose boot differs or whose pid is dead is voided as
    interrupted, then re-run from scratch at the same id (never resumed mid-conversation)."""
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


def run(arm: str, rep: str) -> int:
    if arm not in ARMS:
        sys.exit(f"arm must be one of {ARMS}")
    rdir = RUNS / f"{arm}-{rep}"
    rdir.mkdir(parents=True, exist_ok=True)
    if not (rdir / "result.json").exists():
        if arm == "H":
            why = routing_gate(rdir)
            if why:
                ledger("stop", run=rdir.name, reason=f"routing: {why}")
                print(f"routing changed, stopping for the owner: {why}")
                return EXIT_ROUTING
        if token_hours_left() < MIN_TOKEN_H:
            ledger("wait", run=rdir.name, reason="token life under 5 h")
            return EXIT_START
    repo = prepare(rdir)
    result = run_agent(arm, rdir, repo)
    if usage_limited(result):
        void(rdir, "usage limit")
        return EXIT_USAGE_LIMIT
    grade(rdir, repo)
    p = sh([sys.executable, str(ROOT / "check.py"), rdir.name])
    print(p.stdout + p.stderr)
    return 0


# ---------------------------------------------------------------- Phase 1: validity, dry run, smoke, freeze

def scratch_repo(name: str, src: Path | None) -> Path:
    d = ROOT / ".validate" / name
    if d.exists():
        shutil.rmtree(d)
    (d / "tests").mkdir(parents=True)
    if src is not None:
        shutil.copytree(src, d / "src", ignore=shutil.ignore_patterns("__pycache__"))
    return d


def apply_mutant(repo: Path, m: dict[str, str]) -> None:
    path = repo / "src" / "logq" / m["file"]
    text = path.read_text()
    if text.count(m["old"]) != 1:
        raise RuntimeError(f"mutant {m['id']}: `old` must occur exactly once in {m['file']}")
    path.write_text(text.replace(m["old"], m["new"]))


def traceability() -> dict[str, Any]:
    """Every test cites an existing spec section; every section with a MUST has at least one test."""
    spec = (TASK / "SPEC.md").read_text()
    heads = re.findall(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", spec, re.M)
    sections = set(heads)
    musts, current = set(), None
    for line in spec.splitlines():
        m = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", line)
        if m:
            current = m.group(1)
        elif "MUST" in line and current and not line.startswith("Conventions"):
            musts.add(current)
    cites: dict[str, list[str]] = {}
    uncited, bad = [], []
    for f in sorted((TASK / "hidden").glob("test_*.py")):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                doc = ast.get_docstring(node) or ""
                refs = re.findall(r"SPEC (\d+(?:\.\d+)?)", doc)
                tid = f"{f.name}::{node.name}"
                if not refs:
                    uncited.append(tid)
                for ref in refs:
                    (cites.setdefault(ref, []) if ref in sections else bad).append(tid if ref in sections
                                                                                   else f"{tid} -> {ref}")
    untested = sorted(s for s in musts if s not in cites and not any(c.startswith(s + ".") for c in cites))
    return {"sections": sorted(sections, key=lambda s: [int(x) for x in s.split(".")]),
            "sections_with_must": sorted(musts, key=lambda s: [int(x) for x in s.split(".")]),
            "uncited_tests": uncited, "citations_to_missing_sections": bad,
            "must_sections_without_tests": untested, "tests_per_section": {k: len(v) for k, v in sorted(cites.items())},
            "ok": not uncited and not bad and not untested}


def validate(reps: int = 3) -> None:
    out_dir = ROOT / "validity"
    out_dir.mkdir(exist_ok=True)
    report: dict[str, Any] = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    # Reference: its passing ids define the denominator; all must pass, REPS times in a row.
    refs = []
    for i in range(reps):
        repo = scratch_repo(f"ref-{i + 1}", TASK / "ref" / "src")
        res = _grade_scratch(repo)
        res_ids = res["ids"]
        refs.append({"passed": res["passed"], "collected": res["collected"], "failing": res["failing"],
                     "load": res["load"], "seconds": res["seconds"]})
        print(f"reference rep {i + 1}: {res['passed']}/{res['collected']} load={res['load']}")
    report["reference"] = refs
    write_json(out_dir / "reference-ids.json", res_ids)
    repo = scratch_repo("stub", TASK / "stub" / "src")
    res = _grade_scratch(repo)
    report["stub"] = {"passed": res["passed"], "collected": res["collected"]}
    print(f"stub: {res['passed']}/{res['collected']}")
    stub_cli = sh([str(GRADER_PY), "-m", "logq", "--version"], cwd=repo, env={**os.environ, "PYTHONPATH": str(repo / "src")})
    report["stub"]["cli_rc"], report["stub"]["cli_stdout"] = stub_cli.returncode, stub_cli.stdout
    mutants = read_json(TASK / "mutants" / "mutants.json")
    report["mutants"] = []
    for m in mutants:
        repo = scratch_repo(f"mutant-{m['id']}", TASK / "ref" / "src")
        apply_mutant(repo, m)
        res = _grade_scratch(repo)
        killed = res["collected"] - res["passed"]
        report["mutants"].append({"id": m["id"], "section": m["section"], "failed_tests": killed,
                                  "first_failures": res["failing"][:3]})
        print(f"mutant {m['id']} (SPEC {m['section']}): {killed} hidden tests fail")
    report["traceability"] = traceability()
    write_json(out_dir / "validity.json", report)
    ok = (all(r["passed"] == r["collected"] for r in refs) and report["stub"]["passed"] == 0
          and all(m["failed_tests"] >= 1 for m in report["mutants"]) and report["traceability"]["ok"])
    print(f"traceability ok: {report['traceability']['ok']}\nvalidity: {'PASS' if ok else 'FAIL'}")


def _grade_scratch(repo: Path) -> dict[str, Any]:
    """Validity checks: the hidden tests on a scratch repo, counted over what was collected."""
    res = pytest_hidden(repo, repo / "junit.xml")
    return {"passed": len(res["passed"]), "collected": len(res["passed"]) + len(res["failing"]),
            "failing": res["failing"], "ids": sorted(res["passed"] + res["failing"]), "load": res["load"],
            "seconds": res["seconds"]}


def dryrun() -> None:
    """No agent: an empty repo must grade 0%, the reference copied in 100%, through the real prepare/grade."""
    out = {}
    for name, src in (("empty", None), ("reference", TASK / "ref" / "src")):
        d = ROOT / ".dryrun" / name
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        repo = prepare(d)
        if src is not None:
            shutil.copytree(src, repo / "src", ignore=shutil.ignore_patterns("__pycache__"))
            git(repo, "add", "src")
            git(repo, "commit", "-q", "-m", "Add the reference")
        g = grade(d, repo)
        out[name] = {k: g["hidden"][k] for k in ("passed", "total", "rate", "all_pass")}
        out[name]["own_suite"] = g["own_suite"]
        print(f"dry run {name}: {g['hidden']['passed']}/{g['hidden']['total']} ({g['hidden']['rate']:.0%})")
    write_json(ROOT / "validity" / "dryrun.json", out)


def smoke(kind: str) -> None:
    d = ROOT / ".smoke" / kind
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    repo = prepare(d)
    env = agent_env(d)
    # The mask itself: the task dir must be invisible inside the sandbox, the run dir visible.
    probe = sh(capped(masked(d, ["bash", "-c", f"ls -A {ROOT}; echo ---; ls {d}; echo ---; ls -A {REAL_HOME}/.claude | wc -l; ls -A /tmp | wc -l; echo ---; ls -A {HOME_NR}/.claude/projects; ls -A {HOME_NR}/.claude/file-history | wc -l"], repo), "1G"), env=env, cwd=repo)
    rec: dict[str, Any] = {"mask_probe": probe.stdout.splitlines(), "mask_rc": probe.returncode}
    t0 = time.time()
    if kind == "claude":
        copy_creds()
        cmd = ["claude", "-p", "Reply with exactly the word: pong", "--model", MODEL, "--effort", EFFORT,
               "--output-format", "json", "--permission-mode", "bypassPermissions", "--disallowedTools", "Agent",
               "--max-budget-usd", "1"]
        p = sh(capped(masked(d, cmd, repo), "4G"), env=env, cwd=repo, timeout=600)
        try:
            res = json.loads(p.stdout)
        except json.JSONDecodeError:
            res = {"raw_stdout": p.stdout[-2000:], "stderr": p.stderr[-2000:]}
        rec["claude"] = {k: res.get(k) for k in ("result", "is_error", "total_cost_usd", "num_turns", "session_id",
                                                  "raw_stdout", "stderr")}
        rec["claude"]["models"] = sorted((res.get("modelUsage") or {}))
        rec["claude"]["rc"] = p.returncode
        sid = res.get("session_id")
        rec["claude"]["transcript_in_home_NR"] = bool(sid and list((HOME_NR / ".claude" / "projects").glob(f"*/{sid}.jsonl")))
    else:
        (repo / "hello.py").write_text('print("hello")\n')
        brief = ("In the file hello.py, replace the exact text `print(\"hello\")` with the exact text "
                 "`print(\"hello, world\")`. Change nothing else.")
        cmd = ["timeout", "900", "opencode", "run", "--agent", "edit", "--dir", str(repo), "--format", "json", brief]
        p = sh(capped(masked(d, cmd, repo), "12G"), env=env, cwd=repo, timeout=960)
        rec["opencode"] = {"rc": p.returncode, "hello_py": (repo / "hello.py").read_text(),
                           "stdout_tail": p.stdout[-1500:], "stderr_tail": p.stderr[-800:],
                           "db": str(d / "xdg" / "data" / "opencode")}
    t1 = time.time()
    time.sleep(2)
    reqs = gateway_requests(t0, t1)
    rec["gateway_requests"] = reqs
    rec["gpu"] = gpu_usage(t0, t1)
    rec["wall_s"] = round(t1 - t0, 1)
    write_json(ROOT / "validity" / f"smoke-{kind}.json", rec)
    print(json.dumps(rec, indent=1)[:4000])


FROZEN = {
    "SPEC.md": TASK / "SPEC.md",
    "task/hidden/": TASK / "hidden",
    "task/ref/": TASK / "ref",
    "prompts/C.txt": ROOT / "prompts" / "C.txt",
    "prompts/H.txt": ROOT / "prompts" / "H.txt",
    "home/NR/.claude/CLAUDE.md": HOME_NR / ".claude" / "CLAUDE.md",
    "task/starter/": TASK / "starter",
    "task/stub/": TASK / "stub",
    "task/mutants/": TASK / "mutants",
    "validity/reference-ids.json": ROOT / "validity" / "reference-ids.json",
}


def freeze() -> None:
    hashes = {k: (sha256_tree(p) if p.is_dir() else sha256_file(p)) for k, p in FROZEN.items()}
    write_json(ROOT / "freeze.json", {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "sha256": hashes,
                                      "tree_hash": "sha256 over sorted (relative path, NUL, bytes, NUL), "
                                                   "__pycache__ excluded"})
    for k, v in hashes.items():
        print(f"{v}  {k}")


def main() -> int:
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "home":
        build_home()
    elif cmd == "creds":
        copy_creds()
    elif cmd == "validate":
        validate(int(args[0]) if args else 3)
    elif cmd == "dryrun":
        dryrun()
    elif cmd == "smoke":
        smoke(args[0])
    elif cmd == "freeze":
        freeze()
    elif cmd == "routing":
        print(json.dumps(routing_snapshot(), indent=1))
    elif cmd == "startcheck":
        reasons = start_reasons()
        print("\n".join(reasons) or "start conditions hold")
        return 1 if reasons else 0
    elif cmd == "waitstart":
        while reasons := start_reasons():
            ledger("wait", reason="; ".join(reasons))
            time.sleep(300)
    elif cmd == "recover":
        recover()
    elif cmd == "run":
        return run(args[0], args[1])
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
