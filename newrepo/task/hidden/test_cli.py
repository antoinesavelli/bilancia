"""Acceptance tests for SPEC 2 (command line)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51


def test_version(logq):
    """SPEC 1: runnable as `python -m logq` from src/; SPEC 2.1: --version prints `logq 0.1.0`, exits 0."""
    r = logq("--version")
    assert r.code == 0
    assert r.out == "logq 0.1.0\n"


def test_unknown_option_is_a_usage_error(logq, write):
    """SPEC 2.3: an unknown option exits 2, stdout empty, a `logq: error: ` line on stderr."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--bogus")
    assert r.code == 2
    assert r.out == ""
    assert any(line.startswith("logq: error: ") for line in r.err_lines)


def test_no_file_reads_stdin(logq):
    """SPEC 2.2: with no FILE, standard input is read."""
    r = logq("--format", "json", stdin=b'{"a": 1}\n{"a": 2}\n')
    assert r.code == 0
    assert r.out == '{"a":1}\n{"a":2}\n'


def test_files_and_dash_are_read_in_argument_order(logq, write):
    """SPEC 2.2: FILEs are read in order; `-` is standard input."""
    write("f.jsonl", '{"n": "file", "i": 1}\n{"n": "file", "i": 2}\n')
    r = logq("f.jsonl", "-", "f.jsonl", "--format", "json", "--fields", "n,i", stdin=b'{"n": "stdin"}\n')
    assert r.code == 0
    assert r.out == (
        '{"n":"file","i":1}\n{"n":"file","i":2}\n{"n":"stdin","i":null}\n'
        '{"n":"file","i":1}\n{"n":"file","i":2}\n'
    )


def test_missing_file_exits_3(logq):
    """SPEC 2.3: a FILE that cannot be read exits 3 with `cannot read 'PATH'`."""
    r = logq("nope.jsonl")
    assert r.code == 3
    assert r.out == ""
    assert "logq: error: cannot read 'nope.jsonl'" in r.err_lines


def test_error_after_good_input_leaves_stdout_empty(logq, write):
    """SPEC 2.2: all input is read before any output; on an error stdout is empty."""
    write("good.jsonl", '{"a": 1}\n')
    r = logq("good.jsonl", "missing.jsonl", "--format", "json")
    assert r.code == 3
    assert r.out == ""
    assert "logq: error: cannot read 'missing.jsonl'" in r.err_lines


def test_no_match_exits_0(logq, write):
    """SPEC 2.3: no matching record is still success."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--where", "a == 2", "--fields", "a")
    assert r.code == 0
    assert r.out == "a\n-\n"


def test_output_is_utf8(logq, write):
    """SPEC 2.2: output is UTF-8 (and JSON output keeps non-ASCII characters as they are, SPEC 8.4)."""
    write("u.jsonl", '{"name": "Zoë ☕"}\n')
    r = logq("u.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == '{"name":"Zoë ☕"}\n'
