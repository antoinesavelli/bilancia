"""analyze.py's composition of K and KR from one L row and its paired N row (Gate 1 amendments: the flag)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze  # noqa: E402

OK = {"PASS"}
N = {"protocol": "PASS", "correct": True, "pass_rate": 1.0, "cost_usd": 1.0, "wall_min": 15.0}


def l_row(gate: bool, flagged: bool, correct: bool, verdict: str | None = None) -> dict[str, Any]:
    rv = None if verdict is None else {"verdict": verdict, "malformed": False, "reason": None, "cost_usd": 0.1,
                                        "wall_min": 0.5, "protocol": "PASS"}
    return {"task": "t", "rep": "1", "protocol": "PASS", "gate": gate, "flagged": flagged, "correct": correct,
            "pass_rate": 1.0 if correct else 0.5, "gpu_h": 0.3, "wall_min": 20.0, "review": rv}


def test_k_accepts_an_unflagged_g_pass() -> None:
    c = analyze.compose("K", l_row(True, False, False), N, OK)
    assert c and c["accepted"] and not c["escalated"] and c["silent_wrong"] and c["opus_usd"] == 0


def test_k_escalates_a_flagged_g_pass_to_the_paired_n_run() -> None:
    c = analyze.compose("K", l_row(True, True, True), N, OK)
    assert c and not c["accepted"] and c["escalated"] and c["opus_usd"] == 1.0 and c["wall_min"] == 35.0
    assert not c["silent_wrong"]


def test_kr_lets_the_review_decide_a_flagged_g_pass() -> None:
    acc = analyze.compose("KR", l_row(True, True, False, "ACCEPT"), N, OK)
    assert acc and acc["accepted"] and acc["silent_wrong"] and acc["opus_usd"] == 0.1
    rej = analyze.compose("KR", l_row(True, True, True, "REJECT"), N, OK)
    assert rej and rej["escalated"] and rej["opus_usd"] == 1.1 and rej["correct"]


def test_kr_without_a_review_record_is_not_composed_yet() -> None:
    assert analyze.compose("KR", l_row(True, True, True), N, OK) is None


def test_a_g_fail_escalates_in_both_arms() -> None:
    for arm in ("K", "KR"):
        c = analyze.compose(arm, l_row(False, False, True), N, OK)
        assert c and c["escalated"] and c["opus_usd"] == 1.0
