"""Acceptance tests for SPEC 7 (rows, columns, sorting, limit)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import json

import pytest


def test_default_columns_are_keys_in_first_appearance_order(logq, write):
    """SPEC 7.1: without fields, the columns are the matched records' top-level keys in first-seen order."""
    write("a.jsonl", '{"b": 1, "a": 2}\n{"skip": true, "z": 0}\n{"c": 3, "a": 4}\n')
    r = logq("a.jsonl", "--where", "not skip", "--format", "csv")
    assert r.code == 0
    assert r.out == "b,a,c\n1,2,\n,4,3\n"


def test_fields_setting_is_ignored_in_aggregate_mode(logq, write):
    """SPEC 7.2: in aggregate mode the columns are the group fields then the aggregates."""
    write("a.jsonl", '{"a": "x", "b": 1}\n')
    r = logq("a.jsonl", "--fields", "b", "--group-by", "a", "--format", "csv")
    assert r.code == 0
    assert r.out == "a,count\nx,1\n"


def test_sort_order_across_kinds(logq, write):
    """SPEC 7.3: null, false, true, numbers, strings, then arrays and objects by JSON text."""
    values = ['"b"', "2", "null", "true", "[1]", '"a"', "1.5", "false", '{"k": 1}', "-3"]
    write("a.jsonl", "".join(f'{{"id": {i}, "v": {v}}}\n' for i, v in enumerate(values)))
    r = logq("a.jsonl", "--fields", "id,v", "--sort", "v", "--format", "json")
    assert r.code == 0
    assert [json.loads(line)["id"] for line in r.out.splitlines()] == [2, 7, 3, 9, 6, 1, 5, 0, 4, 8]


@pytest.mark.parametrize(("flags", "order"), [([], "2 4 1 3"), (["--desc"], "1 3 2 4")], ids=["asc", "desc"])
def test_sort_keeps_input_order_of_equal_values(logq, write, flags, order):
    """SPEC 7.3: equal values keep their input order, ascending and descending."""
    write("a.jsonl", '{"id": 1, "v": 2}\n{"id": 2, "v": 1}\n{"id": 3, "v": 2}\n{"id": 4, "v": 1}\n')
    r = logq("a.jsonl", "--fields", "id,v", "--sort", "v", *flags, "--format", "json")
    assert r.code == 0
    assert [json.loads(line)["id"] for line in r.out.splitlines()] == [int(i) for i in order.split()]


def test_sort_unknown_column(logq, write):
    """SPEC 7.3: --sort must name an output column."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--group-by", "a", "--sort", "a.b")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: --sort: unknown column 'a.b'" in r.err_lines


def test_limit_applies_after_sort(logq, write):
    """SPEC 7.4: the limit keeps the first N rows after sorting (here by an aggregate column, SPEC 7.3)."""
    write("a.jsonl", '{"s": "a"}\n{"s": "b"}\n{"s": "b"}\n{"s": "c"}\n{"s": "c"}\n{"s": "c"}\n')
    r = logq("a.jsonl", "--group-by", "s", "--sort", "count", "--desc", "--limit", "2", "--format", "csv")
    assert r.code == 0
    assert r.out == "s,count\nc,3\nb,2\n"


def test_limit_zero_prints_only_the_table_header(logq, write):
    """SPEC 7.4: --limit 0 outputs no rows; a table still prints its header lines (SPEC 8.2)."""
    write("a.jsonl", '{"abc": 1}\n')
    r = logq("a.jsonl", "--limit", "0")
    assert r.code == 0
    assert r.out == "abc\n---\n"
