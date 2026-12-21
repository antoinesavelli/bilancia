"""Acceptance tests for SPEC 8 (output formats)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import importlib

import pytest


def format_cell(value):
    return importlib.import_module("logq.render").format_cell(value)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (None, ""),
        (2.0, "2"),
        (1 / 3, "0.333333"),
        (-0.0000001, "0"),
        ([1, {"a": None, "é": "ü"}], '[1,{"a":null,"é":"ü"}]'),
    ],
    ids=["null", "integral-float", "float-6-places", "negative-zero", "compact-json"],
)
def test_format_cell(value, text):
    """SPEC 8.1: the cell text of each kind of value (format_cell, SPEC 10)."""
    assert format_cell(value) == text


def test_table_alignment_and_widths(logq, write):
    """SPEC 8.2: widths, two-space gaps, numeric columns right-aligned, trailing spaces removed."""
    write("a.jsonl", '{"name": "a", "n": 5, "m": 1}\n{"name": "long name", "n": null, "m": "x"}\n'
                     '{"name": "b", "n": 123, "m": 2.5}\n')
    r = logq("a.jsonl", "--fields", "name,n,m")
    assert r.code == 0
    assert r.out == (
        "name         n  m\n"
        "---------  ---  ---\n"
        "a            5  1\n"
        "long name       x\n"
        "b          123  2.5\n"
    )


def test_table_escapes_control_characters(logq, write):
    """SPEC 8.2: newline, carriage return and tab in a cell are written as \\n, \\r, \\t."""
    write("a.jsonl", '{"msg": "a\\tb\\nc\\rd", "k": 1}\n')
    r = logq("a.jsonl")
    assert r.code == 0
    assert r.out == "msg         k\n----------  -\na\\tb\\nc\\rd  1\n"


def test_no_columns_means_no_output(logq, write):
    """SPEC 7.1: with no matched record and no fields setting, every format prints nothing."""
    write("a.jsonl", '{"a": 1}\n')
    for fmt in ("table", "csv", "json"):
        r = logq("a.jsonl", "--where", "false", "--format", fmt)
        assert (fmt, r.code, r.out) == (fmt, 0, "")


def test_csv_quoting(logq, write):
    """SPEC 8.3: fields with a comma, quote, newline or carriage return are quoted; a lone empty field is ""."""
    values = ["a,b", 'say "hi"', "line\nbreak", "cr\rx", " sp ", None, 7]
    write("a.jsonl", "".join(__import__("json").dumps({"v": v}) + "\n" for v in values))
    r = logq("a.jsonl", "--fields", "v", "--format", "csv")
    assert r.code == 0
    assert r.out == 'v\n"a,b"\n"say ""hi"""\n"line\nbreak"\n"cr\rx"\n sp \n""\n7\n'


def test_csv_with_no_rows_prints_the_header(logq, write):
    """SPEC 8.3: with no rows, only the header line."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--fields", "a,b", "--limit", "0", "--format", "csv")
    assert r.code == 0
    assert r.out == "a,b\n"


def test_json_lines_rounding_and_nesting(logq, write):
    """SPEC 8.4: one compact object per row, keys in column order, top-level floats rounded to 6 places."""
    write("a.jsonl", '{"a": 0.1234567, "b": {"x": 0.1234567}, "d": true}\n')
    r = logq("a.jsonl", "--fields", "d,a,b,c", "--format", "json")
    assert r.code == 0
    assert r.out == '{"d":true,"a":0.123457,"b":{"x":0.1234567},"c":null}\n'


def test_json_with_no_rows_prints_nothing(logq, write):
    """SPEC 8.4: with no rows, nothing is written."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--fields", "a", "--limit", "0", "--format", "json")
    assert r.code == 0
    assert r.out == ""
