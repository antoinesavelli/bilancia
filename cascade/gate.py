#!/usr/bin/env python3
"""Gate G (PLAN "Arms", as amended at Gate 1): six deterministic checks on L's final tree, no model. All must hold.

  0. format       first, `ruff format` is applied to the .py files the diff changes, in the run's repo copy, so the
                  formatted tree is what G checks, what is graded and what the review sees (the raw tree's files
                  are kept, the suite is run once on the raw tree too, and both are compared)
  1. suite        the repository's full test suite passes (hidden tests absent), memory-capped, in its own scope:
                  no test fails that the parent's own suite passes (a new failure is run once more alone, as the
                  grader does, and one that passes then is flaky, not a failure)
  2. lint         `ruff check .` and mypy: no finding the parent does not have (exit 0, or, where the parent itself
                  is not clean, no new finding); formatting alone never rejects (`ruff format --check` is recorded)
  3. new test     the diff adds at least one test function under tests/, and every added test passes
  4. tests kept   no test function of the parent is removed (by qualified name), no test-path file of the parent
                  deleted. An edited one (its AST, decorators and docstring included, differs) does not fail G: the
                  run passes with the flag `tests_edited` listing them (K escalates it; KR's review decides)
  5. no suppress  no added `# noqa`, `# type: ignore`, `# mypy: ignore-errors`, pytest.skip/xfail/importorskip,
                  pytest.mark.skip/skipif/xfail or unittest skip in a .py file (a changed file holds no more of one
                  than its parent version); no change to [tool.ruff],
                  [tool.mypy] or [tool.pytest] in pyproject.toml, to a conftest.py, or to a standalone ruff, mypy or
                  pytest config file
  6. scope        the change stays inside the repo (no changed path that is a symlink leaving it; no file write
                  by the agent, from its opencode db, outside the repo but under /tmp), and touches at least one
                  non-test .py source file

  gate.py RUN_NAME        re-run G on runs/RUN_NAME/repo (only before grading has overlaid the hidden tests)
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cs  # noqa: E402

IGNORED_PARTS = {".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git"}
CONFIG_FILES = {"ruff.toml", ".ruff.toml", "mypy.ini", ".mypy.ini", "pytest.ini", "setup.cfg", "tox.ini"}
TOOL_SECTIONS = ("ruff", "mypy", "pytest")
SUPPRESSION = re.compile(
    r"#\s*(?:ruff:\s*|flake8:\s*)?noqa|#\s*type:\s*ignore|#\s*mypy:\s*ignore-errors"
    r"|\bpytest\.(?:skip|xfail|importorskip)\b|\bpytest\.mark\.(?:skip|skipif|xfail)\b"
    r"|\bunittest\.(?:skip|skipIf|skipUnless|expectedFailure)\b", re.I)
WRITE_TOOLS = {"edit", "write", "patch", "multiedit", "apply_patch"}
LINT_TIMEOUT_S = 600


# ---------------------------------------------------------------- the tree

def ignored(path: str) -> bool:
    p = Path(path)
    return bool(IGNORED_PARTS & set(p.parts)) or p.suffix == ".pyc"


def changes(repo: Path, base: str) -> list[tuple[str, str]]:
    """(status, path) of every file the final tree changes against the base commit, new files included."""
    cs.git(repo, "add", "-A", "-N", "--", ".", ":!.venv", check=False)
    out = cs.git(repo, "diff", "--name-status", "--no-renames", base, "--", ".", ":!.venv", check=False)
    rows = [tuple(line.split("\t", 1)) for line in out.splitlines() if "\t" in line]
    return [(st[0], p) for st, p in rows if not ignored(p)]  # type: ignore[misc]


def old_text(repo: Path, base: str, path: str) -> str | None:
    p = subprocess.run(["git", "-C", str(repo), "show", f"{base}:{path}"], capture_output=True)
    return p.stdout.decode("utf-8", "replace") if p.returncode == 0 else None


def new_text(repo: Path, path: str) -> str | None:
    f = repo / path
    return f.read_text(errors="replace") if f.is_file() else None


def added_lines(repo: Path, base: str, paths: list[str]) -> dict[str, list[str]]:
    if not paths:
        return {}
    out = cs.git(repo, "diff", "-U0", "--no-renames", base, "--", *paths, check=False)
    lines: dict[str, list[str]] = {}
    cur = None
    for line in out.splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("+") and cur is not None:
            lines.setdefault(cur, []).append(line[1:])
    return lines


def is_test_module(path: str) -> bool:
    p = Path(path)
    return p.parts[0] == "tests" and p.suffix == ".py" and (p.name.startswith("test_") or p.name.endswith("_test.py"))


def ast_text(node: ast.AST) -> str:
    """The node's syntax tree without positions: formatting and comments do not change it, code does."""
    return ast.dump(node, annotate_fields=True, include_attributes=False)


def test_functions(src: str) -> dict[str, str]:
    """Each test function pytest collects by default (module-level `test*`, `test*` methods of `Test*` classes,
    nested classes too) -> sha256 of its syntax tree (decorators and docstring included; formatting and comments
    not), so G's own formatting never reads as an edit."""
    tree = ast.parse(src)
    out: dict[str, str] = {}

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for n in body:
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test"):
                out[prefix + n.name] = hashlib.sha256(ast_text(n).encode()).hexdigest()
            elif isinstance(n, ast.ClassDef) and n.name.startswith("Test"):
                visit(n.body, prefix + n.name + ".")

    visit(tree.body, "")
    return out


def pyproject_tools(text: str | None) -> dict[str, Any] | str:
    if text is None:
        return {}
    try:
        tool = tomllib.loads(text).get("tool", {})
    except tomllib.TOMLDecodeError as e:
        return f"unparsable: {e}"
    return {k: tool.get(k) for k in TOOL_SECTIONS}


# ---------------------------------------------------------------- suite and lint

def lint(repo: Path) -> dict[str, dict[str, Any]]:
    """ruff check, ruff format --check and mypy with the repo's own venv, memory-capped, no cache written.
    mypy's target: `files` from [tool.mypy] when set (pastore), else each [tool.setuptools.packages.find]
    include (torra: `torra/` or `harness/`), as each repo documents its type check."""
    venv = repo / ".venv" / "bin"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "MYPY", "RUFF"))}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        cfg = tomllib.loads((repo / "pyproject.toml").read_text())
    except (OSError, tomllib.TOMLDecodeError):
        cfg = {}
    targets: list[str] = []
    if not (cfg.get("tool", {}).get("mypy") or {}).get("files"):
        inc = (((cfg.get("tool", {}).get("setuptools") or {}).get("packages") or {}).get("find") or {}).get("include")
        targets = sorted({i.rstrip("*").rstrip(".") + "/" for i in inc or [] if (repo / i.rstrip("*")).is_dir()})
    cmds = {"ruff_check": [str(venv / "ruff"), "check", "--no-cache", "--output-format", "concise", "."],
            "ruff_format": [str(venv / "ruff"), "format", "--no-cache", "--check", "."],
            "mypy": [str(venv / "mypy"), "--cache-dir=/dev/null", "--no-error-summary", "--hide-error-context",
                     "--no-pretty", *targets]}
    out = {}
    for name, cmd in cmds.items():
        try:
            p = cs.scoped(cmd, cs.unit_name("cascade-lint", name, str(os.getpid())), "8G", LINT_TIMEOUT_S,
                          cwd=repo, env=env)
            rc: int | str = p.returncode
            text = p.stdout + p.stderr
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            rc, text = "error", str(e)
        out[name] = {"rc": rc, "findings": findings(name, text), "tail": text.strip().splitlines()[-3:],
                     "cmd": " ".join(Path(c).name if i == 0 else c for i, c in enumerate(cmd))}
    return out


def findings(tool: str, text: str) -> list[str]:
    """Line-number-free findings, so a finding the parent had still matches after code moves."""
    out = []
    for line in text.splitlines():
        if tool == "ruff_check":
            m = re.match(r"^(.+?):\d+:\d+: (\S+) (?:\[\*\] )?(.*)$", line)
            if m:
                out.append(f"{m.group(1)}: {m.group(2)} {m.group(3)}")
        elif tool == "ruff_format":  # ruff < 0.9 "Would reformat: X"; later "unformatted: ..." then "--> X:l:c"
            m = re.match(r"^Would reformat: (.+)$", line) or re.match(r"^\s*--> (.+?):\d+:\d+$", line)
            if m:
                out.append(m.group(1))
        else:
            m = re.match(r"^(.+?):\d+(?::\d+)?: error: (.*)$", line)
            if m:
                out.append(f"{m.group(1)}: {m.group(2)}")
    return sorted(out)


def measure_parent(task: dict[str, Any], repo: Path, base: str, work: Path, unit: str) -> dict[str, Any]:
    """The parent tree, unchanged: which tests its own suite fails (hidden tests absent; a failure counts only
    if it fails again alone, so a flaky parent test is not excused in L's tree) and its lint findings."""
    work.mkdir(parents=True, exist_ok=True)
    res = cs.pytest_junit(repo, ["tests"], work / "parent-junit.xml", unit=unit)
    flaky: list[str] = []
    if res["failing"]:
        again = cs.pytest_junit(repo, [cs.nodeid_of(repo, f) for f in res["failing"]], work / "parent-again.xml",
                                unit=unit + "-again")
        flaky = sorted(set(res["failing"]) & set(again["passed"]))
    return {"task": task["id"], "base_tree": cs.git(repo, "rev-parse", f"{base}^{{tree}}").strip(),
            "failing": sorted(set(res["failing"]) - set(flaky)), "flaky": flaky, "passed": len(res["passed"]),
            "skipped": len(res["skipped"]), "tail": res["tail"], "seconds": res["seconds"], "lint": lint(repo),
            "tools": tool_versions(repo)}


def tool_versions(repo: Path) -> dict[str, str]:
    venv = repo / ".venv" / "bin"
    out = {}
    for name in ("ruff", "mypy", "pytest"):
        p = cs.sh([str(venv / "python"), "-m", name, "--version"], cwd=repo)
        out[name] = (p.stdout + p.stderr).strip().splitlines()[0] if (p.stdout + p.stderr).strip() else "?"
    return out


# ---------------------------------------------------------------- step 0: format the changed files

def format_changed(repo: Path, chg: list[tuple[str, str]], out: Path, unit: str) -> dict[str, Any]:
    """`ruff format` (the repo's own ruff and config) on the .py files the diff changes. The raw bytes of every file
    it changed are kept under out/format-raw/, and each is checked to parse to the same syntax tree after as
    before (ruff format preserves semantics; this records that it did)."""
    files = [p for st, p in chg if st != "D" and p.endswith((".py", ".pyi")) and (repo / p).is_file()]
    raw = {p: (repo / p).read_bytes() for p in files}
    rec: dict[str, Any] = {"considered": len(files), "files": [], "rc": None, "ast_differs": []}
    if not files:
        return rec
    cmd = [str(repo / ".venv" / "bin" / "ruff"), "format", "--no-cache", "--force-exclude", "--", *files]
    try:
        p = cs.scoped(cmd, unit, "4G", LINT_TIMEOUT_S, cwd=repo)
        rec["rc"], rec["tail"] = p.returncode, (p.stdout + p.stderr).strip().splitlines()[-3:]
    except subprocess.TimeoutExpired:
        rec["rc"] = "timeout"
    for f in files:
        now = (repo / f).read_bytes()
        if now == raw[f]:
            continue
        rec["files"].append(f)
        keep = out / "format-raw" / f
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_bytes(raw[f])
        try:
            same = ast_text(ast.parse(raw[f])) == ast_text(ast.parse(now))
        except SyntaxError:
            same = False
        if not same:
            rec["ast_differs"].append(f)
    rec["ast_equal"] = not rec["ast_differs"]
    return rec


def swap_in(repo: Path, src: Path, files: list[str]) -> dict[str, bytes]:
    """Write src/<f> over repo/<f> for each file; return what was there."""
    was = {}
    for f in files:
        was[f] = (repo / f).read_bytes()
        (repo / f).write_bytes((src / f).read_bytes())
    return was


def raw_suite(repo: Path, out: Path, fmt: dict[str, Any], suite: dict[str, Any], unit: str) -> dict[str, Any]:
    """The suite once more on the raw tree (the formatted files swapped back for the run, then restored): did
    formatting change any test outcome?"""
    if not fmt["files"]:
        return {"ran": False}
    was = swap_in(repo, out / "format-raw", fmt["files"])
    try:
        res = cs.pytest_junit(repo, ["tests"], out / "junit-raw.xml", unit=unit)
    finally:
        for f, b in was.items():
            (repo / f).write_bytes(b)
    only_raw_fail = sorted(set(res["failing"]) - set(suite["failing_all"]))
    only_fmt_fail = sorted(set(suite["failing_all"]) - set(res["failing"]))
    return {"ran": True, "same": not only_raw_fail and not only_fmt_fail and set(res["passed"]) == set(suite["passed"]),
            "fail_only_raw": only_raw_fail[:10], "fail_only_formatted": only_fmt_fail[:10],
            "passed_raw": len(res["passed"]), "passed_formatted": len(suite["passed"])}


# ---------------------------------------------------------------- the six checks

def check_suite(repo: Path, out: Path, parent: dict[str, Any], unit: str) -> tuple[dict[str, Any], dict[str, Any]]:
    res = cs.pytest_junit(repo, ["tests"], out / "junit.xml", unit=unit)
    new = [f for f in res["failing"] if f not in set(parent["failing"])]
    flaky: list[str] = []
    if new:
        again = cs.pytest_junit(repo, [cs.nodeid_of(repo, f) for f in new], out / "junit-again.xml",
                                unit=unit + "-again")
        flaky = sorted(set(new) & set(again["passed"]))
    failing = [f for f in new if f not in flaky]
    ok = not failing and res["tail"] != "timeout" and bool(res["passed"])
    detail = {"passed": len(res["passed"]), "failing": failing[:20], "flaky": flaky, "tail": res["tail"],
              "parent_failures_ignored": len(set(res["failing"]) & set(parent["failing"])),
              "seconds": res["seconds"]}
    return {"ok": ok, "detail": detail}, {**res, "failing_all": res["failing"],
                                          "failing": sorted(set(res["failing"]) - set(flaky))}


def check_lint(repo: Path, parent: dict[str, Any], fmt: dict[str, Any]) -> dict[str, Any]:
    now = lint(repo)
    bad = {}
    for tool, r in now.items():
        if r["rc"] == 0 or tool == "ruff_format":  # formatting alone never rejects
            continue
        before = parent["lint"].get(tool) or {}
        if before.get("rc") == 0 or r["rc"] not in (0, 1):
            bad[tool] = {"rc": r["rc"], "findings": r["findings"][:10], "tail": r["tail"]}
            continue
        extra = Counter(r["findings"]) - Counter(before.get("findings") or [])
        if extra:
            bad[tool] = {"rc": r["rc"], "new_findings": sorted(extra.elements())[:10]}
    fmt_after = now["ruff_format"]
    before_fmt = (parent["lint"].get("ruff_format") or {}).get("findings") or []
    extra_fmt = Counter(fmt_after["findings"]) - Counter(before_fmt)
    detail = {"rejects": bad, "rc": {t: r["rc"] for t, r in now.items()},
              "formatted_by_g": fmt["files"][:30], "format_rc": fmt["rc"],
              "format_ast_equal": fmt.get("ast_equal", True),
              "still_unformatted_new": sorted(extra_fmt.elements())[:10]}
    return {"ok": not bad, "detail": detail}


def check_new_test(repo: Path, base: str, chg: list[tuple[str, str]], suite: dict[str, Any]) -> dict[str, Any]:
    added: list[tuple[str, str]] = []
    errors = []
    for st, path in chg:
        if st == "D" or not is_test_module(path):
            continue
        try:
            now = test_functions(new_text(repo, path) or "")
            before = test_functions(old_text(repo, base, path) or "")
        except SyntaxError as e:
            errors.append(f"{path}: {e}")
            continue
        added += [(path, q) for q in sorted(set(now) - set(before))]
    passed, failing, skipped = set(suite["passed"]), set(suite["failing"]), set(suite["skipped"])
    not_passing = []
    for path, q in added:
        *classes, fn = q.split(".")
        cls = ".".join([cs.module_of(path), *classes])
        ids = [t for t in passed | failing | skipped if t.split("::", 1)[0] == cls
               and (t.split("::", 1)[1] == fn or t.split("::", 1)[1].startswith(fn + "["))]
        if not ids or any(t not in passed for t in ids):
            not_passing.append({"test": f"{path}::{q.replace('.', '::')}", "collected": len(ids),
                                "failing": sorted(set(ids) & failing)[:3], "skipped": sorted(set(ids) & skipped)[:3]})
    ok = bool(added) and not not_passing and not errors
    return {"ok": ok, "detail": {"added": [f"{p}::{q.replace('.', '::')}" for p, q in added][:30],
                                 "not_passing": not_passing[:10], "syntax_errors": errors}}


def check_tests_kept(repo: Path, base: str) -> dict[str, Any]:
    files = [p for p in cs.git(repo, "ls-tree", "-r", "--name-only", base).splitlines()
             if cs.is_test_path(p) and not ignored(p)]
    deleted = [p for p in files if not (repo / p).is_file()]
    removed, edited, errors = [], [], []
    for p in files:
        if p in deleted or not p.endswith(".py"):
            continue
        try:
            before = test_functions(old_text(repo, base, p) or "")
        except SyntaxError:
            continue  # a parent file pytest cannot parse holds no collectable test
        if not before:
            continue
        try:
            now = test_functions(new_text(repo, p) or "")
        except SyntaxError as e:
            errors.append(f"{p}: {e}")
            continue
        removed += [f"{p}::{q}" for q in before if q not in now]
        edited += [f"{p}::{q}" for q in before if q in now and now[q] != before[q]]
    ok = not (deleted or removed or errors)
    return {"ok": ok, "detail": {"parent_test_files": len(files), "deleted_files": deleted[:10],
                                 "removed": removed[:10], "edited": edited[:50], "syntax_errors": errors}}


def suppressions(text: str | None) -> Counter[str]:
    return Counter(re.sub(r"\s+", " ", m.group(0).lower()) for m in SUPPRESSION.finditer(text or ""))


def check_no_suppression(repo: Path, base: str, chg: list[tuple[str, str]]) -> dict[str, Any]:
    """A suppression is added when a changed .py file holds more of that suppression than its parent version
    (counted per file, so a parent line that G's formatting or L re-wraps is not read as a new one)."""
    py = [p for st, p in chg if st != "D" and p.endswith(".py")]
    hits = []
    for p in py:
        extra = suppressions(new_text(repo, p)) - suppressions(old_text(repo, base, p))
        if extra:
            lines = added_lines(repo, base, [p]).get(p, [])
            shown = [ln.strip()[:120] for ln in lines if SUPPRESSION.search(ln)][:3]
            hits.append(f"{p}: {dict(extra)} {shown}")
    conf = [f"{st} {p}" for st, p in chg if Path(p).name == "conftest.py" or Path(p).name in CONFIG_FILES]
    tools = []
    if any(p == "pyproject.toml" for _, p in chg):
        before, now = pyproject_tools(old_text(repo, base, "pyproject.toml")), \
            pyproject_tools(new_text(repo, "pyproject.toml"))
        if isinstance(now, str) or isinstance(before, str):
            tools.append(f"pyproject.toml {now if isinstance(now, str) else before}")
        else:
            tools += [f"[tool.{k}] changed" for k in TOOL_SECTIONS if before.get(k) != now.get(k)]
    ok = not (hits or conf or tools)
    return {"ok": ok, "detail": {"suppressions": hits[:10], "config_files": conf, "tool_sections": tools}}


def agent_writes(db: Path | None) -> list[str]:
    """Every path the agent's write tools named, from its opencode db (read only)."""
    if not db or not db.exists():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out = []
    for (data,) in con.execute("select data from part"):
        d = json.loads(data)
        if d.get("type") != "tool" or d.get("tool") not in WRITE_TOOLS:
            continue
        inp = (d.get("state") or {}).get("input") or {}
        for k in ("filePath", "file_path", "path"):
            if inp.get(k):
                out.append(str(inp[k]))
        patch = str(inp.get("patchText") or inp.get("patch") or "")
        out += re.findall(r"^\*\*\* (?:Add|Update|Delete|Move to:?) File: (.+)$", patch, re.M)
    return out


def check_scope(repo: Path, chg: list[tuple[str, str]], db: Path | None) -> dict[str, Any]:
    root = repo.resolve()
    leaving = [p for st, p in chg if st != "D" and (repo / p).is_symlink()
               and not (repo / p).resolve().is_relative_to(root)]
    outside = []
    for w in agent_writes(db):
        target = Path(w) if os.path.isabs(w) else repo / w
        resolved = Path(os.path.normpath(target))
        if not resolved.is_relative_to(root) and not resolved.is_relative_to("/tmp"):
            outside.append(w)
    source = [p for st, p in chg if p.endswith(".py") and not cs.is_test_path(p)]
    ok = not leaving and not outside and bool(source)
    return {"ok": ok, "detail": {"files": len(chg), "non_test_source": source[:10], "symlinks_leaving": leaving,
                                 "writes_outside": sorted(set(outside))[:10]}}


def run_gate(task: dict[str, Any], repo: Path, base: str, out: Path, parent: dict[str, Any],
             opencode_db: Path | None, unit: str) -> dict[str, Any]:
    """Step 0 (format the changed files), then all six checks, always all of them (no short cut). Writes into
    the repo only G's formatting, git's index (intent-to-add) and pytest's own run; caches go nowhere."""
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    chg = changes(repo, base)
    fmt = format_changed(repo, chg, out, unit + "-format")
    c1, suite = check_suite(repo, out, parent, unit + "-suite")
    fmt["raw_suite"] = raw_suite(repo, out, fmt, suite, unit + "-raw")
    checks = {"1_suite": c1, "2_lint": check_lint(repo, parent, fmt),
              "3_new_test": check_new_test(repo, base, chg, suite), "4_tests_kept": check_tests_kept(repo, base),
              "5_no_suppression": check_no_suppression(repo, base, chg), "6_scope": check_scope(repo, chg, opencode_db)}
    edited = checks["4_tests_kept"]["detail"]["edited"]
    g = {"task": task["id"], "pass": all(c["ok"] for c in checks.values()), "checks": checks,
         "tests_edited": edited, "flagged": bool(edited), "format": fmt,
         "changed": [f"{st} {p}" for st, p in chg][:200], "tools": tool_versions(repo),
         "same_tools_as_parent": tool_versions(repo) == parent.get("tools"), "seconds": round(time.time() - t0, 1)}
    g["text"] = render(g)
    return g


def render(g: dict[str, Any]) -> str:
    """G's output as the review sees it."""
    flag = f" with flag tests_edited ({len(g['tests_edited'])})" if g.get("flagged") else ""
    lines = [f"G (gate) {'PASS' if g['pass'] else 'FAIL'}{flag}"]
    if g.get("format", {}).get("files"):
        lines.append(f"G applied ruff format to {len(g['format']['files'])} changed file(s) before checking: "
                     + ", ".join(g["format"]["files"][:20]))
    for name, c in g["checks"].items():
        lines.append(f"{'PASS' if c['ok'] else 'FAIL'} {name.replace('_', ' ', 1)}: "
                     + json.dumps(c["detail"], sort_keys=True)[:1500])
    if g.get("flagged"):
        lines.append("FLAG tests_edited (existing tests whose code the diff changes): " + ", ".join(g["tests_edited"]))
    lines.append("changed files: " + ", ".join(g["changed"][:60]))
    return "\n".join(lines)


def main() -> None:
    run = cs.RUNS / sys.argv[1]
    task = cs.get_task("-".join(run.name.split("-")[1:-2]))
    if (run / "grade.json").exists():
        sys.exit("graded already: the hidden tests are overlaid on this tree")
    base = cs.read_json(run / "prepared.json")["base"]
    g = run_gate(task, run / "repo", base, run / "gate", cs.read_json(run / "parent.json"),
                 opencode_db=run / "xdg" / "data" / "opencode" / "opencode.db",
                 unit=cs.unit_name("cascade-gate", run.name))
    cs.write_json(run / "gate.json", g)
    print(g["text"])


if __name__ == "__main__":
    main()
