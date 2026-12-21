"""Acceptance tests for SPEC 5 (filter expressions)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import importlib

import pytest

RECORD = {
    "status": 200, "s": "200", "lat": 12.5, "ok": True, "zero": 0, "empty": "", "name": "alice",
    "tags": ["a"], "nul": None, "neg": -3, "user": {"name": "bo", "id": 3},
    "t": 'say "hi"\n\tok\\', "t2": "it's",
}


def query():
    return importlib.import_module("logq.query")


def evaluate(expr, record=RECORD):
    return query().compile_expr(expr)(record)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("status == 200.0 and lat >= 12.5 and neg == -3 and lat > -1.5", True),
        ('s == 200 or s != "200" or ok == 1', False),
        ('missing == null and nul == null and user.name == "bo" and user.name.first == null', True),
        ('name < "bob" and not (name > 1 or name <= 1 or missing < 1 or missing >= 1)', True),
        ('name ~ "li" and not name ~ "^li" and not status ~ "200" and missing !~ "x"', True),
        ("tags == tags or not tags != tags", False),
        ('not (zero or empty or nul or missing or 0.0 or false) and tags and s and "0" and lat', True),
    ],
    ids=["numbers", "kinds-never-equal", "null-missing-paths", "ordering", "regex", "arrays", "truth-tests"],
)
def test_evaluation(expr, expected):
    """SPEC 5.3: comparisons, regex matching and truth tests."""
    assert evaluate(expr) is expected


def test_precedence_and_parentheses():
    """SPEC 5.2: not binds looser than comparison; and binds tighter than or; parentheses group."""
    assert evaluate("ok or zero and zero") is True
    assert evaluate("(ok or zero) and zero") is False
    assert evaluate("not zero == 1") is True
    assert evaluate("not not ok") is True


def test_string_literals_and_escapes():
    """SPEC 5.1: both quote kinds, and the escapes \\\\ \\" \\' \\n \\t; tokens need no separators."""
    assert evaluate(r't == "say \"hi\"\n\tok\\"') is True
    assert evaluate(r"t2 == 'it\'s'") is True
    assert evaluate("status==200") is True


@pytest.mark.parametrize(
    ("expr", "message", "column"),
    [
        ("a == 1 & b", "unexpected character '&'", 8),
        ('name == "abc', "unterminated string", 9),
        (r'name == "a\qb"', r"invalid escape '\q'", 11),
        ("a < b < c", "unexpected token '<'", 7),
        ("a ~ b", "regex must be a string literal", 5),
        ('a ~ "("', "invalid regular expression", 5),
        (') "abc', "unterminated string", 3),
    ],
    ids=[
        "bad-char", "unterminated", "bad-escape", "chained", "regex-not-string", "bad-regex", "tokenize-first",
    ],
)
def test_errors(expr, message, column):
    """SPEC 5.4: each error's message and column."""
    q = query()
    with pytest.raises(q.QueryError) as info:
        q.compile_expr(expr)
    assert (info.value.message, info.value.column) == (message, column)


def test_query_error_type_and_text():
    """SPEC 10: QueryError is a ValueError whose str is `MESSAGE at column N`."""
    q = query()
    assert issubclass(q.QueryError, ValueError)
    with pytest.raises(q.QueryError) as info:
        q.compile_expr("a == == 1")
    assert str(info.value) == "unexpected token '==' at column 6"


def test_where_error_on_the_command_line(logq, write):
    """SPEC 5.4: an invalid --where exits 2 with `--where: MESSAGE at column N`."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--where", "a == 1 and")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: --where: unexpected end of expression at column 11" in r.err_lines


def test_where_filters_records(logq, write):
    """SPEC 5: --where keeps only the records for which the expression is true, before aggregation."""
    write("a.jsonl", '{"v": 1}\n{"v": 5}\n{"v": 10}\n{"w": 7}\n')
    r = logq("a.jsonl", "--where", "v >= 5", "--agg", "count,sum(v)", "--format", "csv")
    assert r.code == 0
    assert r.out == "count,sum(v)\n2,15\n"
