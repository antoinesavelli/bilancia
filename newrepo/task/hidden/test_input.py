"""Acceptance tests for SPEC 3 (input) and SPEC 4 (field paths)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import importlib

import pytest

CLF_FRANK = '127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /apache_pb.gif HTTP/1.0" 200 2326'


def parse_clf_line(line):
    return importlib.import_module("logq.parse").parse_clf_line(line)


def test_blank_lines_are_skipped_silently(logq, write):
    """SPEC 3.1: empty lines and lines of only spaces and tabs are skipped with no warning."""
    write("a.jsonl", '\n{"a": 1}\n   \n\t \n{"a": 2}\n')
    r = logq("a.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == '{"a":1}\n{"a":2}\n'
    assert r.err == ""


def test_crlf_and_no_final_newline(logq, write):
    """SPEC 3.1: a trailing \\r is removed (so a \\r\\n line is blank); a last line without \\n is still a line."""
    write("a.jsonl", b'{"a": "x"}\r\n\r\n{"a": "y"}')
    r = logq("a.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == '{"a":"x"}\n{"a":"y"}\n'
    assert r.err == ""


def test_malformed_line_warning_counts_blank_lines(logq, write):
    """SPEC 3.5: a malformed line is skipped with a warning naming FILE:LINE; blank lines count (SPEC 3.1)."""
    write("a.jsonl", '{"a": 1}\n\nnope\n{"a": 2}\n')
    r = logq("a.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == '{"a":1}\n{"a":2}\n'
    assert r.err_lines == ["logq: warning: a.jsonl:3: malformed line skipped"]


def test_json_that_is_not_an_object_is_malformed(logq, write):
    """SPEC 3.2: valid JSON that is not an object is malformed."""
    write("a.jsonl", '{"a": 1}\n[1, 2]\n42\n"x"\n{"a": 2}\n')
    r = logq("a.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == '{"a":1}\n{"a":2}\n'
    assert r.err_lines == [f"logq: warning: a.jsonl:{n}: malformed line skipped" for n in (2, 3, 4)]


def test_invalid_utf8_line_is_malformed(logq, write):
    """SPEC 3.1: a line that is not valid UTF-8 is malformed."""
    write("a.jsonl", b'{"a": 1}\n{"a": "\xff"}\n{"a": 2}\n')
    r = logq("a.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == '{"a":1}\n{"a":2}\n'
    assert r.err_lines == ["logq: warning: a.jsonl:2: malformed line skipped"]


def test_strict_makes_a_malformed_line_an_error(logq, write):
    """SPEC 3.5: under --strict the first malformed line exits 3 and nothing is printed."""
    write("a.jsonl", '{"a": 1}\nbad\n{"a": 2}\nbad\n')
    r = logq("a.jsonl", "--strict", "--format", "json")
    assert r.code == 3
    assert r.out == ""
    assert "logq: error: a.jsonl:2: malformed line" in r.err_lines


def test_stdin_is_named_stdin_in_messages(logq):
    """SPEC 3.5: standard input is named `<stdin>`."""
    r = logq("--format", "json", stdin=b'{"a": 1}\nbad\n')
    assert r.code == 0
    assert r.out == '{"a":1}\n'
    assert r.err_lines == ["logq: warning: <stdin>:2: malformed line skipped"]


def test_clf_record_on_the_command_line(logq, write):
    """SPEC 3.3: a CLF line becomes a record with the listed keys, in order, and typed values."""
    write("access.log", CLF_FRANK + "\n")
    r = logq("access.log", "--format", "json")
    assert r.code == 0
    assert r.out == (
        '{"host":"127.0.0.1","ident":null,"user":"frank","time":"2000-10-10T13:55:36-07:00",'
        '"method":"GET","path":"/apache_pb.gif","protocol":"HTTP/1.0","status":200,"bytes":2326}\n'
    )


def test_parse_clf_line_fields():
    """SPEC 3.3: ident kept, `-` bytes is null, a +0530 offset becomes +05:30, keys in order (SPEC 10)."""
    rec = parse_clf_line('h.example id-1 - [05/Jan/2026:00:00:01 +0530] "DELETE /x?y=1 HTTP/2.0" 204 -')
    assert rec == {
        "host": "h.example", "ident": "id-1", "user": None, "time": "2026-01-05T00:00:01+05:30",
        "method": "DELETE", "path": "/x?y=1", "protocol": "HTTP/2.0", "status": 204, "bytes": None,
    }
    assert list(rec) == ["host", "ident", "user", "time", "method", "path", "protocol", "status", "bytes"]
    assert parse_clf_line(CLF_FRANK.replace("-0700", "-0000"))["time"] == "2000-10-10T13:55:36+00:00"


@pytest.mark.parametrize(
    "line",
    [
        '1.2.3.4 - - [31/Feb/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 1',
        '1.2.3.4 - - [01/Mar/2026:10:00:00 +0000] "-" 400 0',
    ],
    ids=["no-such-date", "dash-request"],
)
def test_parse_clf_line_malformed(line):
    """SPEC 3.3: a CLF line with a bad date, month or request is malformed (None, SPEC 10)."""
    assert parse_clf_line(line) is None


def test_auto_detection_is_per_input(logq, write):
    """SPEC 3.4: each input's format comes from its first non-blank line (leading spaces allowed)."""
    write("a.jsonl", '\n   {"a": 1}\n')
    write("access.log", CLF_FRANK + "\n")
    r = logq("a.jsonl", "access.log", "--fields", "a,status", "--format", "csv")
    assert r.code == 0
    assert r.out == "a,status\n1,\n,200\n"
    assert r.err == ""


def test_first_non_blank_line_decides_the_format(logq, write):
    """SPEC 3.4: a first line that does not start with `{` makes the whole input CLF."""
    write("a.jsonl", '[1]\n{"a": 1}\n')
    r = logq("a.jsonl", "--format", "json")
    assert r.code == 0
    assert r.out == ""
    assert r.err_lines == [f"logq: warning: a.jsonl:{n}: malformed line skipped" for n in (1, 2)]


def test_forced_input_format(logq, write):
    """SPEC 3.4: --input-format jsonl reads a CLF file as JSON lines (so every line is malformed)."""
    write("access.log", CLF_FRANK + "\n")
    r = logq("access.log", "--input-format", "jsonl", "--strict")
    assert r.code == 3
    assert r.out == ""
    assert "logq: error: access.log:1: malformed line" in r.err_lines


def test_nested_and_missing_field_paths(logq, write):
    """SPEC 4: a path descends into objects; a missing key or a non-object step is missing (null)."""
    write("a.jsonl", '{"user": {"name": "ana", "id": 7}}\n{"user": "bo"}\n{}\n')
    r = logq("a.jsonl", "--fields", "user.name,user.id,x.y", "--format", "json")
    assert r.code == 0
    assert r.out == (
        '{"user.name":"ana","user.id":7,"x.y":null}\n'
        '{"user.name":null,"user.id":null,"x.y":null}\n'
        '{"user.name":null,"user.id":null,"x.y":null}\n'
    )


def test_invalid_field_path_is_a_usage_error(logq, write):
    """SPEC 4: a --fields item that is not a valid field path is an invalid value (SPEC 9.2)."""
    write("a.jsonl", '{"a": 1}\n')
    r = logq("a.jsonl", "--fields", "a,user-agent")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: --fields: invalid value 'a,user-agent'" in r.err_lines
