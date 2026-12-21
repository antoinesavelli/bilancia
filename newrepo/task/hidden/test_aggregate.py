"""Acceptance tests for SPEC 6 (aggregation and grouping)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import importlib

import pytest


def percentile(values, n):
    return importlib.import_module("logq.aggregate").percentile(values, n)


def test_aggregate_without_group_by_always_gives_one_row(logq, write):
    """SPEC 6.3: --agg alone gives one row even when nothing matched; count 0, sum 0, others null (SPEC 6.2)."""
    write("a.jsonl", '{"v": 1}\n')
    r = logq("a.jsonl", "--where", "v == 2", "--agg", "count,count(v),sum(v),mean(v),min(v),max(v),p50(v)",
             "--format", "json")
    assert r.code == 0
    assert r.out == '{"count":0,"count(v)":0,"sum(v)":0,"mean(v)":null,"min(v)":null,"max(v)":null,"p50(v)":null}\n'


def test_group_by_alone_counts_in_first_appearance_order(logq, write):
    """SPEC 6.3: --group-by without --agg means count; groups come in order of first appearance."""
    write("a.jsonl", '{"svc": "b"}\n{"svc": "a"}\n{"svc": "b"}\n{"svc": "c"}\n')
    r = logq("a.jsonl", "--group-by", "svc", "--format", "csv")
    assert r.code == 0
    assert r.out == "svc,count\nb,2\na,1\nc,1\n"


def test_sum_is_int_for_ints_and_float_otherwise(logq, write):
    """SPEC 6.2: sum ignores non-numbers; an integer sum stays an integer."""
    write("a.jsonl", '{"g": "x", "v": 1}\n{"g": "x", "v": 2}\n{"g": "x", "v": "3"}\n{"g": "x", "v": true}\n'
                     '{"g": "y", "v": 1}\n{"g": "y", "v": 2.5}\n{"g": "z"}\n')
    r = logq("a.jsonl", "--group-by", "g", "--agg", "sum(v)", "--format", "json")
    assert r.code == 0
    assert r.out == '{"g":"x","sum(v)":3}\n{"g":"y","sum(v)":3.5}\n{"g":"z","sum(v)":0}\n'


def test_mean_min_max_count_field_use_numeric_values(logq, write):
    """SPEC 6.2: mean is a float; min and max use only numbers; count(F) counts non-null values."""
    write("a.jsonl", '{"v": 4}\n{"v": "100"}\n{"v": true}\n{"v": null}\n{"v": 2}\n{"v": [9]}\n{"x": 1}\n')
    r = logq("a.jsonl", "--agg", "count,count(v),mean(v),min(v),max(v)", "--format", "json")
    assert r.code == 0
    assert r.out == '{"count":7,"count(v)":5,"mean(v)":3.0,"min(v)":2,"max(v)":4}\n'


def test_percentiles_on_the_command_line(logq, write):
    """SPEC 6.2: pN is the nearest-rank percentile."""
    write("a.jsonl", "".join(f'{{"lat": {v}}}\n' for v in (35, 50, 15, 40, 20)))
    r = logq("a.jsonl", "--agg", "p1(lat),p30(lat),p50(lat),p100(lat)", "--format", "csv")
    assert r.code == 0
    assert r.out == "p1(lat),p30(lat),p50(lat),p100(lat)\n15,20,35,50\n"


@pytest.mark.parametrize(
    ("values", "n", "expected"),
    [([50, 15, 40, 20, 35], 40, 20), ([1, 2, 3, 4], 26, 2)],
    ids=["unsorted", "rank-rounds-up"],
)
def test_percentile_function(values, n, expected):
    """SPEC 10: percentile(values, n) is the ceil(n * len / 100)-th smallest value (SPEC 6.2)."""
    assert percentile(values, n) == expected


def test_percentile_edge_cases():
    """SPEC 10: None for no values; ValueError for n outside 1..100."""
    assert percentile([], 50) is None
    for bad in (0, 101):
        with pytest.raises(ValueError):
            percentile([1, 2], bad)


@pytest.mark.parametrize(
    ("agg", "item"),
    [("count,avg(v)", "avg(v)"), ("p05(v)", "p05(v)"), ("count,", "")],
    ids=["unknown-function", "leading-zero", "empty-item"],
)
def test_invalid_aggregate(logq, write, agg, item):
    """SPEC 6.1: an invalid --agg item exits 2 with `--agg: invalid aggregate 'ITEM'`."""
    write("a.jsonl", '{"v": 1}\n')
    r = logq("a.jsonl", "--agg", agg)
    assert r.code == 2
    assert r.out == ""
    assert f"logq: error: --agg: invalid aggregate '{item}'" in r.err_lines


def test_aggregate_items_are_trimmed_and_name_columns(logq, write):
    """SPEC 6.1: whitespace around items is removed; each column is named by its item."""
    write("a.jsonl", '{"v": 1}\n{"v": 2}\n')
    r = logq("a.jsonl", "--agg", " count , p100(v) ", "--format", "csv")
    assert r.code == 0
    assert r.out == "count,p100(v)\n2,2\n"


def test_group_equality(logq, write):
    """SPEC 6.3: 1 and 1.0 group together, true and 1 do not, null and missing do, arrays by JSON text."""
    write("a.jsonl", '{"g": 1}\n{"g": 1.0}\n{"g": true}\n{"g": null}\n{}\n{"g": "1"}\n{"g": [1]}\n{"g": [1]}\n')
    r = logq("a.jsonl", "--group-by", "g", "--format", "json")
    assert r.code == 0
    assert r.out == (
        '{"g":1,"count":2}\n{"g":true,"count":1}\n{"g":null,"count":2}\n{"g":"1","count":1}\n'
        '{"g":[1],"count":2}\n'
    )


def test_group_by_several_fields(logq, write):
    """SPEC 6.3 and 7.2: several group fields (trimmed), group columns first, then aggregates."""
    write("a.jsonl", '{"a": "x", "b": {"c": 1}, "v": 2}\n{"a": "x", "b": {"c": 2}, "v": 3}\n'
                     '{"a": "x", "b": {"c": 1}, "v": 4}\n')
    r = logq("a.jsonl", "--group-by", " a , b.c", "--agg", "sum(v)", "--format", "csv")
    assert r.code == 0
    assert r.out == "a,b.c,sum(v)\nx,1,6\nx,2,3\n"


def test_invalid_group_by(logq, write):
    """SPEC 6.3: an empty or invalid --group-by item exits 2 with the raw argument."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--group-by", "a,,b")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: --group-by: invalid value 'a,,b'" in r.err_lines
