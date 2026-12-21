"""Acceptance tests for SPEC 11 (the worked examples, exactly as written)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import pytest

APP = (
    '{"ts": "2026-03-01T10:00:00Z", "level": "info", "service": "api", "latency_ms": 120, "user": {"id": 7, "name": "ana"}}\n'
    '{"ts": "2026-03-01T10:00:01Z", "level": "error", "service": "api", "latency_ms": 950, "msg": "upstream timeout"}\n'
    '{"ts": "2026-03-01T10:00:02Z", "level": "info", "service": "web", "latency_ms": 40.5}\n'
    "\n"
    '{"ts": "2026-03-01T10:00:03Z", "level": "warn", "service": "web", "latency_ms": 310, "user": {"id": 9, "name": "bo"}}\n'
    '{"ts": "2026-03-01T10:00:04Z", "level": "info", "service": "api", "latency_ms": 85}\n'
    "not json\n"
    '{"ts": "2026-03-01T10:00:05Z", "level": "error", "service": "worker", "msg": "disk full"}\n'
)
ACCESS = (
    '10.0.0.1 - - [01/Mar/2026:10:00:00 +0000] "GET /index.html HTTP/1.1" 200 5120\n'
    '10.0.0.2 - alice [01/Mar/2026:10:00:07 +0000] "POST /api/login HTTP/1.1" 401 312\n'
    '10.0.0.1 - - [01/Mar/2026:10:01:13 +0000] "GET /missing HTTP/1.1" 404 -\n'
    '10.0.0.3 - bob [01/Mar/2026:10:02:45 -0500] "GET /index.html HTTP/1.1" 200 5120\n'
    '10.0.0.2 - alice [01/Mar/2026:10:03:00 +0000] "GET /api/items HTTP/1.1" 500 87\n'
)
WARNING = "logq: warning: app.jsonl:7: malformed line skipped"


@pytest.fixture
def files(write):
    write("app.jsonl", APP)
    write("access.log", ACCESS)


def test_example_11_1(logq, files):
    """SPEC 11.1: record mode with the default columns."""
    r = logq("app.jsonl")
    assert r.code == 0
    assert WARNING in r.err_lines
    assert r.out == (
        "ts                    level  service  latency_ms  user                   msg\n"
        "--------------------  -----  -------  ----------  ---------------------  ----------------\n"
        "2026-03-01T10:00:00Z  info   api             120  {\"id\":7,\"name\":\"ana\"}\n"
        "2026-03-01T10:00:01Z  error  api             950                         upstream timeout\n"
        "2026-03-01T10:00:02Z  info   web            40.5\n"
        "2026-03-01T10:00:03Z  warn   web             310  {\"id\":9,\"name\":\"bo\"}\n"
        "2026-03-01T10:00:04Z  info   api              85\n"
        "2026-03-01T10:00:05Z  error  worker                                      disk full\n"
    )


def test_example_11_2(logq, files):
    """SPEC 11.2: a filter and chosen fields."""
    r = logq("app.jsonl", "--where", 'level == "error" or latency_ms > 300', "--fields", "ts,service,msg,user.name")
    assert r.code == 0
    assert WARNING in r.err_lines
    assert r.out == (
        "ts                    service  msg               user.name\n"
        "--------------------  -------  ----------------  ---------\n"
        "2026-03-01T10:00:01Z  api      upstream timeout\n"
        "2026-03-01T10:00:03Z  web                        bo\n"
        "2026-03-01T10:00:05Z  worker   disk full\n"
    )


def test_example_11_3(logq, files):
    """SPEC 11.3: grouping CLF records."""
    r = logq("access.log", "--group-by", "status", "--agg", "count,sum(bytes)", "--sort", "status")
    assert r.code == 0
    assert r.out == (
        "status  count  sum(bytes)\n"
        "------  -----  ----------\n"
        "   200      2       10240\n"
        "   401      1         312\n"
        "   404      1           0\n"
        "   500      1          87\n"
    )


def test_example_11_4(logq, files):
    """SPEC 11.4: aggregates as CSV, sorted descending."""
    r = logq("app.jsonl", "--group-by", "service", "--agg", "count,mean(latency_ms),p90(latency_ms),max(latency_ms)",
             "--format", "csv", "--sort", "count", "--desc")
    assert r.code == 0
    assert WARNING in r.err_lines
    assert r.out == (
        "service,count,mean(latency_ms),p90(latency_ms),max(latency_ms)\n"
        "api,3,385,950,950\n"
        "web,2,175.25,310,310\n"
        "worker,1,,,\n"
    )


def test_example_11_5(logq, files):
    """SPEC 11.5: JSON lines from CLF with a regular expression."""
    r = logq("access.log", "--where", 'path ~ "^/api/"', "--fields", "time,user,method,path,status", "--format", "json")
    assert r.code == 0
    assert r.out == (
        '{"time":"2026-03-01T10:00:07+00:00","user":"alice","method":"POST","path":"/api/login","status":401}\n'
        '{"time":"2026-03-01T10:03:00+00:00","user":"alice","method":"GET","path":"/api/items","status":500}\n'
    )


def test_example_11_6(logq, files):
    """SPEC 11.6: an expression error."""
    r = logq("app.jsonl", "--where", 'level == "error" and (')
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: --where: unexpected end of expression at column 23" in r.err_lines
