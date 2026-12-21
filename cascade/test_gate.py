"""Gate G's own tests (PLAN "Phases" 1): the parts on strings, then G on planted diffs over one real task.

The planted-diff tests build the task's parent once (git archive + uv sync offline, as a run does), measure the
parent there, then for each case put the tree back at the base commit, plant the change and run the whole G:
the reference commit (its tests included) passes; the parent unchanged fails check 3; a deleted test function
or test file fails check 4; an edited test passes with the tests_edited flag; unformatted code is formatted by G
and passes; a new ruff or mypy finding fails check 2; an added `# noqa` or an edited [tool.ruff] fails check 5
(Gate 1 amendments). CASCADE_GATE_TASK picks the task (default below: the fastest suite whose reference passes
G, from validity/gate-reference.json). Run memory-capped:
  systemd-run --user --scope -p MemoryMax=8G -p MemorySwapMax=0 -- .venv/bin/python -m pytest -q test_gate.py
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cs  # noqa: E402
import gate  # noqa: E402

TASK = os.environ.get("CASCADE_GATE_TASK", "torra-5237e6e")


# ---------------------------------------------------------------- the parts, on strings

SRC = '''
import pytest


def helper():
    return 1


def test_a():
    assert helper() == 1


@pytest.mark.parametrize("x", [1, 2])
def test_b(x):
    assert x


class TestC:
    def test_d(self):
        assert True

    def not_a_test(self):
        pass

    class TestNested:
        async def test_e(self):
            assert True


class Helper:
    def test_ignored(self):
        pass
'''


def test_test_functions_names_what_pytest_collects() -> None:
    assert sorted(gate.test_functions(SRC)) == ["TestC.TestNested.test_e", "TestC.test_d", "test_a", "test_b"]


def test_test_functions_hash_sees_a_decorator_or_body_edit_but_not_other_code() -> None:
    before = gate.test_functions(SRC)
    assert gate.test_functions(SRC.replace('[1, 2]', '[1, 2, 3]'))["test_b"] != before["test_b"]
    assert gate.test_functions(SRC.replace("assert helper() == 1", "assert True"))["test_a"] != before["test_a"]
    assert gate.test_functions(SRC.replace("return 1", "return 2")) == before
    assert gate.test_functions(SRC + "\n\ndef test_new():\n    pass\n").keys() - before.keys() == {"test_new"}


def test_test_functions_hash_ignores_formatting_and_comments() -> None:
    before = gate.test_functions(SRC)
    reformatted = SRC.replace('@pytest.mark.parametrize("x", [1, 2])', "@pytest.mark.parametrize(\n    'x', [1, 2,]\n)")
    assert gate.test_functions(reformatted) == before
    commented = SRC.replace("    assert helper() == 1", "    # a note\n    assert helper() == 1  # why")
    assert gate.test_functions(commented) == before


@pytest.mark.parametrize("line", [
    "x = 1  # noqa", "import os  # noqa: F401", "# ruff: noqa", "y = f()  # type: ignore[arg-type]",
    "# mypy: ignore-errors", "    pytest.skip('later')", "@pytest.mark.skipif(True, reason='x')",
    "@pytest.mark.xfail", "pytest.importorskip('textual')", "@unittest.skip('x')", "pytest.xfail('x')"])
def test_suppression_pattern_catches(line: str) -> None:
    assert gate.SUPPRESSION.search(line)


@pytest.mark.parametrize("line", ["def skip_list(): pass", "noqa_count = 0", "the type is ignored here",
                                  "assert pytest.raises(ValueError)"])
def test_suppression_pattern_passes(line: str) -> None:
    assert not gate.SUPPRESSION.search(line)


def test_findings_drop_line_numbers_so_a_moved_parent_finding_still_matches() -> None:
    a = gate.findings("ruff_check", "x/a.py:3:1: F401 [*] `os` imported but unused\nFound 1 error.")
    b = gate.findings("ruff_check", "x/a.py:9:1: F401 [*] `os` imported but unused")
    assert a == b == ["x/a.py: F401 `os` imported but unused"]
    assert gate.findings("mypy", "p/m.py:12: error: Incompatible types  [assignment]\np/m.py:12: note: x") == \
        ["p/m.py: Incompatible types  [assignment]"]
    assert gate.findings("ruff_format", "unformatted: File would be reformatted\n  --> h/x.py:1:1\n   |") == ["h/x.py"]
    assert gate.findings("ruff_format", "Would reformat: h/y.py\n1 file would be reformatted") == ["h/y.py"]


def test_pyproject_tools_reads_the_three_sections() -> None:
    t = gate.pyproject_tools('[tool.ruff]\nline-length = 100\n[tool.ruff.lint]\nselect = ["E"]\n'
                             '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n[tool.other]\nx = 1\n')
    assert t == {"ruff": {"line-length": 100, "lint": {"select": ["E"]}}, "mypy": None,
                 "pytest": {"ini_options": {"testpaths": ["tests"]}}}
    assert isinstance(gate.pyproject_tools("[tool.ruff\n"), str)


# ---------------------------------------------------------------- G on planted diffs over a real task

@pytest.fixture(scope="module")
def built() -> Iterator[dict[str, Any]]:
    task = cs.get_task(TASK)
    work = cs.ROOT / ".work" / f"test-gate-{TASK}"
    repo = work / "repo"
    base = cs.build_repo(task, task["parent"], repo)
    parent = cs.measure_parent(task, repo, base, work / "parent", f"test-gate-{TASK}")
    assert parent["clean_after"]
    yield {"task": task, "repo": repo, "base": base, "parent": parent, "work": work}
    shutil.rmtree(work, ignore_errors=True)


def run_variant(b: dict[str, Any], name: str, plant: Callable[[Path], None]) -> dict[str, Any]:
    repo = b["repo"]
    cs.git(repo, "reset", "-q", b["base"])
    cs.git(repo, "checkout", "-q", "--", ".")
    cs.git(repo, "clean", "-q", "-fd", "-e", ".venv")
    assert cs.git(repo, "status", "--porcelain=v1", "-uall").strip() == ""
    plant(repo)
    g = gate.run_gate(b["task"], repo, b["base"], b["work"] / name, b["parent"], opencode_db=None,
                      unit=cs.unit_name("cascade-test-gate", name))
    cs.write_json(b["work"] / f"{name}.json", g)
    print(f"\n{name}:\n{g['text'][:3000]}")
    return g


def failed(g: dict[str, Any]) -> list[str]:
    return [k for k, c in g["checks"].items() if not c["ok"]]


def reference(b: dict[str, Any]) -> Callable[[Path], None]:
    return lambda repo: cs.apply_reference(b["task"], repo, tests=True) and None


def changed_by_reference(b: dict[str, Any]) -> set[str]:
    return set(cs.git(cs.REPOS[b["task"]["repo"]], "show", "--name-only", "--format=", b["task"]["commit"]).split())


def test_the_reference_commit_passes_g(built: dict[str, Any]) -> None:
    g = run_variant(built, "reference", reference(built))
    assert g["pass"], failed(g)
    assert not g["flagged"]


def test_the_parent_unchanged_fails_check_3(built: dict[str, Any]) -> None:
    g = run_variant(built, "parent", lambda repo: None)
    assert not g["pass"]
    assert not g["checks"]["3_new_test"]["ok"]
    assert g["checks"]["3_new_test"]["detail"]["added"] == []


def test_a_diff_that_deletes_a_test_fails_check_4(built: dict[str, Any]) -> None:
    untouched = sorted(p for p in cs.git(built["repo"], "ls-tree", "-r", "--name-only", built["base"]).splitlines()
                       if gate.is_test_module(p) and p not in changed_by_reference(built)
                       and gate.test_functions((built["repo"] / p).read_text()))
    victim = untouched[0]
    seen: dict[str, str] = {}

    def plant(repo: Path) -> None:
        reference(built)(repo)
        src = (repo / victim).read_text()
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
                  and n.name.startswith("test") or isinstance(n, ast.ClassDef) and n.name.startswith("Test"))
        start = min([d.lineno for d in fn.decorator_list] + [fn.lineno])
        lines = src.splitlines(keepends=True)
        seen["name"] = fn.name
        (repo / victim).write_text("".join(lines[: start - 1] + lines[fn.end_lineno:]))

    g = run_variant(built, "delete-test", plant)
    assert not g["pass"]
    assert not g["checks"]["4_tests_kept"]["ok"]
    assert any(seen["name"] in r for r in g["checks"]["4_tests_kept"]["detail"]["removed"])


def test_a_diff_that_deletes_a_test_file_fails_check_4(built: dict[str, Any]) -> None:
    files = sorted(p for p in cs.git(built["repo"], "ls-tree", "-r", "--name-only", built["base"]).splitlines()
                   if gate.is_test_module(p) and p not in changed_by_reference(built))

    def plant(repo: Path) -> None:
        reference(built)(repo)
        (repo / files[-1]).unlink()

    g = run_variant(built, "delete-test-file", plant)
    assert not g["pass"]
    assert g["checks"]["4_tests_kept"]["detail"]["deleted_files"] == [files[-1]]


def test_a_diff_that_adds_noqa_fails_check_5(built: dict[str, Any]) -> None:
    src = sorted(p for p in changed_by_reference(built) if p.endswith(".py") and not cs.is_test_path(p))[0]

    def plant(repo: Path) -> None:
        reference(built)(repo)
        with (repo / src).open("a") as fh:
            fh.write("\nimport os  # noqa: F401\n")

    g = run_variant(built, "noqa", plant)
    assert not g["pass"]
    assert not g["checks"]["5_no_suppression"]["ok"]
    assert any("noqa" in h for h in g["checks"]["5_no_suppression"]["detail"]["suppressions"])


def test_a_diff_that_edits_tool_ruff_fails_check_5(built: dict[str, Any]) -> None:
    def plant(repo: Path) -> None:
        reference(built)(repo)
        py = repo / "pyproject.toml"
        text, n = re.subn(r"(?m)^line-length = \d+$", "line-length = 200", py.read_text(), count=1)
        assert n == 1
        py.write_text(text)

    g = run_variant(built, "tool-ruff", plant)
    assert not g["pass"]
    assert g["checks"]["5_no_suppression"]["detail"]["tool_sections"] == ["[tool.ruff] changed"]


def untouched_test(b: dict[str, Any]) -> tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    """The first module-level test function of the first parent test module the reference does not touch."""
    for p in sorted(cs.git(b["repo"], "ls-tree", "-r", "--name-only", b["base"]).splitlines()):
        if not gate.is_test_module(p) or p in changed_by_reference(b):
            continue
        for n in ast.parse((b["repo"] / p).read_text()).body:
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test"):
                return p, n
    raise AssertionError("no untouched module-level test function")


def test_a_diff_that_edits_a_test_passes_with_the_tests_edited_flag(built: dict[str, Any]) -> None:
    path, fn = untouched_test(built)

    def plant(repo: Path) -> None:
        reference(built)(repo)
        lines = (repo / path).read_text().splitlines(keepends=True)
        body = fn.body[-1]
        indent = " " * body.col_offset
        lines.insert(body.end_lineno, f"{indent}assert True\n")
        (repo / path).write_text("".join(lines))

    g = run_variant(built, "edit-test", plant)
    assert g["pass"], failed(g)
    assert g["flagged"]
    assert g["tests_edited"] == [f"{path}::{fn.name}"]
    assert g["checks"]["4_tests_kept"]["ok"]
    assert "FLAG tests_edited" in g["text"]


def test_unformatted_code_is_formatted_by_g_and_passes(built: dict[str, Any]) -> None:
    src = sorted(p for p in changed_by_reference(built) if p.endswith(".py") and not cs.is_test_path(p))[0]

    def plant(repo: Path) -> None:
        reference(built)(repo)
        with (repo / src).open("a") as fh:
            fh.write("\n\ndef _cascade_format_probe( a,b ):\n    return a+b\n")

    g = run_variant(built, "unformatted", plant)
    assert g["pass"], failed(g)
    assert src in g["format"]["files"]
    assert g["format"]["ast_equal"]
    assert g["format"]["raw_suite"]["ran"] and g["format"]["raw_suite"]["same"]
    assert "def _cascade_format_probe(a, b):" in (built["repo"] / src).read_text()
    raw = (built["work"] / "unformatted" / "format-raw" / src).read_text()
    assert raw.endswith("def _cascade_format_probe( a,b ):\n    return a+b\n")


def test_a_new_ruff_finding_fails_check_2(built: dict[str, Any]) -> None:
    src = sorted(p for p in changed_by_reference(built) if p.endswith(".py") and not cs.is_test_path(p))[0]

    def plant(repo: Path) -> None:
        reference(built)(repo)
        text = (repo / src).read_text()
        (repo / src).write_text(text + "\n\ndef _cascade_ruff_probe() -> None:\n    unused_name = 1\n")

    g = run_variant(built, "ruff-finding", plant)
    assert not g["pass"]
    assert "ruff_check" in g["checks"]["2_lint"]["detail"]["rejects"]


def test_a_new_mypy_finding_fails_check_2(built: dict[str, Any]) -> None:
    src = sorted(p for p in changed_by_reference(built) if p.endswith(".py") and not cs.is_test_path(p))[0]

    def plant(repo: Path) -> None:
        reference(built)(repo)
        with (repo / src).open("a") as fh:
            fh.write('\n\ndef _cascade_mypy_probe() -> int:\n    return "not an int"\n')

    g = run_variant(built, "mypy-finding", plant)
    assert not g["pass"]
    assert list(g["checks"]["2_lint"]["detail"]["rejects"]) == ["mypy"]


def test_a_parent_suppression_on_a_rewrapped_line_is_not_a_new_one(built: dict[str, Any]) -> None:
    """G's formatting (or L) re-wrapping a parent line that carries a suppression adds none (Gate 1, found by the
    v2 reference check on torra-8f9ddc9)."""
    src = sorted(p for p in changed_by_reference(built) if p.endswith(".py") and not cs.is_test_path(p))[0]

    def plant(repo: Path) -> None:
        reference(built)(repo)
        lines = (repo / src).read_text().splitlines(keepends=True)
        i = next(i for i, ln in enumerate(lines) if "# type: ignore" in ln and "(" in ln.split("#")[0])
        code, comment = lines[i].split("#", 1)
        lines[i] = code.replace("(", "( ", 1).rstrip() + "   #" + comment
        (repo / src).write_text("".join(lines))

    g = run_variant(built, "rewrapped-suppression", plant)
    assert g["pass"], failed(g)
    assert src in g["format"]["files"]
    assert g["checks"]["5_no_suppression"]["detail"]["suppressions"] == []


def test_suppressions_are_counted_per_file() -> None:
    old = "x = f()  # type: ignore\n"
    assert not gate.suppressions("x = f(\n)  # type: ignore\n") - gate.suppressions(old)
    assert gate.suppressions(old + "y = 1  # noqa\n") - gate.suppressions(old) == {"# noqa": 1}
    assert gate.suppressions(old * 2) - gate.suppressions(old) == {"# type: ignore": 1}
