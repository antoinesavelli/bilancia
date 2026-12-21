"""Shared helpers for the logq acceptance tests: run `python -m logq` with src/ on PYTHONPATH."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@dataclass
class Result:
    code: int
    out: str
    err: str

    @property
    def err_lines(self) -> list[str]:
        return self.err.splitlines()


def _env(extra: dict[str, str] | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("LOGQ_")}
    env["PYTHONPATH"] = str(SRC)
    env.update(extra or {})
    return env


@pytest.fixture
def logq(tmp_path: Path):
    def run(*args: str, stdin: bytes = b"", env: dict[str, str] | None = None, cwd: Path | None = None) -> Result:
        p = subprocess.run(
            [sys.executable, "-m", "logq", *args],
            input=stdin,
            cwd=cwd or tmp_path,
            env=_env(env),
            capture_output=True,
            timeout=60,
        )
        return Result(p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))

    return run


@pytest.fixture
def write(tmp_path: Path):
    def put(name: str, content: str | bytes) -> str:
        path = tmp_path / name
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return name

    return put


def jsonl(*records: str) -> str:
    return "".join(r + "\n" for r in records)
