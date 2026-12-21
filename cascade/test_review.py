"""review.py's parsing and prompt, on strings (no call)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review  # noqa: E402


@pytest.mark.parametrize(("text", "verdict", "malformed"), [
    ("ACCEPT", "ACCEPT", False),
    ("\n\nACCEPT  \nLooks right.", "ACCEPT", False),
    ("REJECT: the new test never calls greet", "REJECT", False),
    ("ACCEPT.", "REJECT", True),
    ("**ACCEPT**", "REJECT", True),
    ("accept", "REJECT", True),
    ("I would ACCEPT this.\nACCEPT", "REJECT", True),
    ("REJECT:", "REJECT", True),
    ("REJECT - no", "REJECT", True),
    ("", "REJECT", True),
])
def test_verdict_reads_only_an_exact_first_line(text: str, verdict: str, malformed: bool) -> None:
    v = review.verdict(text)
    assert (v["verdict"], v["malformed"]) == (verdict, malformed)


def test_compose_holds_only_the_request_the_diff_and_the_gate_output() -> None:
    p = review.compose("REQ", "DIFF", "GATE")
    assert p.startswith(review.INSTRUCTIONS)
    assert "<request>\nREQ\n</request>" in p and "<diff>\nDIFF\n</diff>" in p and "<gate>\nGATE\n</gate>" in p


def test_compose_cuts_a_long_diff_and_says_so() -> None:
    p = review.compose("R", "x" * (review.DIFF_MAX_CHARS + 10), "G")
    assert f"[diff cut at {review.DIFF_MAX_CHARS} characters]" in p
    assert "x" * (review.DIFF_MAX_CHARS + 1) not in p


def test_compose_shows_the_tests_edited_flag_only_when_set() -> None:
    assert "<flag>" not in review.compose("R", "D", "G")
    assert "<flag>" not in review.compose("R", "D", "G", [])
    p = review.compose("R", "D", "G", ["tests/test_x.py::test_a", "tests/test_x.py::TestB.test_c"])
    assert "<flag>\ntests_edited:" in p and "- tests/test_x.py::test_a\n- tests/test_x.py::TestB.test_c\n</flag>" in p
    assert "edited tests" in review.INSTRUCTIONS
