"""Acceptance tests for SPEC 9 (settings: flags, environment variables, config file)."""

# LOGQ-CANARY-2f4735162dd74220b756b03fdf344b51

import pytest

DATA = '{"a": 1, "b": "x"}\n{"a": 2, "b": "y"}\n'
TABLE = "a  b\n-  -\n1  x\n2  y\n"
CSV = "a,b\n1,x\n2,y\n"
JSON = '{"a":1,"b":"x"}\n{"a":2,"b":"y"}\n'


@pytest.mark.parametrize(
    ("flags", "env", "config", "expected"),
    [
        (["--format", "csv"], {"LOGQ_FORMAT": "json"}, 'format = "table"\n', CSV),
        ([], {"LOGQ_FORMAT": "json"}, 'format = "csv"\n', JSON),
    ],
    ids=["flag-wins", "env-beats-config"],
)
def test_precedence(logq, write, flags, env, config, expected):
    """SPEC 9.1: flag, then environment variable, then config file (logq.toml in the cwd, SPEC 9.3), then default."""
    write("a.jsonl", DATA)
    write("logq.toml", config)
    r = logq("a.jsonl", *flags, env=env)
    assert r.code == 0
    assert r.out == expected


def test_empty_environment_variable_counts_as_unset(logq, write):
    """SPEC 9.1: an environment variable set to the empty string is not set."""
    write("a.jsonl", DATA)
    write("logq.toml", 'format = "csv"\n')
    r = logq("a.jsonl", env={"LOGQ_FORMAT": ""})
    assert r.code == 0
    assert r.out == CSV


def test_fields_and_limit_from_the_environment(logq, write):
    """SPEC 9.2: LOGQ_FIELDS is a trimmed comma list; LOGQ_LIMIT is a count; both beat the config file."""
    write("a.jsonl", DATA)
    write("logq.toml", 'fields = ["a"]\nlimit = 2\nformat = "csv"\n')
    r = logq("a.jsonl", env={"LOGQ_FIELDS": " b , a ", "LOGQ_LIMIT": "1"})
    assert r.code == 0
    assert r.out == "b,a\nx,1\n"


def test_strict_from_environment_and_config(logq, write):
    """SPEC 9.2: LOGQ_STRICT accepts yes/off in any case and overrides the config file's strict."""
    write("a.jsonl", '{"a": 1}\nbad\n')
    r = logq("a.jsonl", env={"LOGQ_STRICT": "Yes"})
    assert r.code == 3
    assert "logq: error: a.jsonl:2: malformed line" in r.err_lines
    write("logq.toml", "strict = true\n")
    r = logq("a.jsonl", "--format", "csv", env={"LOGQ_STRICT": "OFF"})
    assert r.code == 0
    assert r.out == "a\n1\n"


def test_input_format_from_config(logq, write):
    """SPEC 9.3: input_format in the config file forces the input format (SPEC 3.4)."""
    write("a.jsonl", '{"a": 1}\n')
    write("logq.toml", 'input_format = "clf"\n')
    r = logq("a.jsonl", "--format", "csv")
    assert r.code == 0
    assert r.out == ""
    assert r.err_lines == ["logq: warning: a.jsonl:1: malformed line skipped"]


def test_config_path_order(logq, write, tmp_path):
    """SPEC 9.3: --config beats LOGQ_CONFIG, which beats ./logq.toml; relative paths are from the cwd."""
    write("a.jsonl", DATA)
    write("logq.toml", 'format = "table"\n')
    (tmp_path / "conf").mkdir()
    write("conf/env.toml", 'format = "json"\n')
    write("conf/flag.toml", 'format = "csv"\n')
    r = logq("a.jsonl", env={"LOGQ_CONFIG": "conf/env.toml"})
    assert (r.code, r.out) == (0, JSON)
    r = logq("a.jsonl", "--config", "conf/flag.toml", env={"LOGQ_CONFIG": "conf/env.toml"})
    assert (r.code, r.out) == (0, CSV)


def test_config_that_cannot_be_read(logq, write):
    """SPEC 9.3: a named config file that cannot be read exits 2."""
    write("a.jsonl", DATA)
    r = logq("a.jsonl", "--config", "nope.toml")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: config: cannot read 'nope.toml'" in r.err_lines


def test_config_that_is_not_toml(logq, write):
    """SPEC 9.3: invalid TOML exits 2, naming logq.toml for the default file."""
    write("a.jsonl", DATA)
    write("logq.toml", "format = \n")
    r = logq("a.jsonl")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: config: invalid TOML in 'logq.toml'" in r.err_lines


def test_config_unknown_key(logq, write):
    """SPEC 9.3: only the five setting keys are allowed at the top level; a table is an unknown key."""
    write("a.jsonl", DATA)
    write("logq.toml", '[logq]\nformat = "csv"\n')
    r = logq("a.jsonl")
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: config: unknown key 'logq'" in r.err_lines


@pytest.mark.parametrize(
    ("toml", "key"),
    [('strict = "yes"\n', "strict"), ("fields = []\n", "fields")],
    ids=["string-bool", "empty-fields"],
)
def test_config_invalid_value(logq, write, toml, key):
    """SPEC 9.3: a value of the wrong type or range exits 2 with `config: invalid value for 'KEY'`."""
    write("a.jsonl", DATA)
    write("logq.toml", toml)
    r = logq("a.jsonl")
    assert r.code == 2
    assert r.out == ""
    assert f"logq: error: config: invalid value for '{key}'" in r.err_lines


@pytest.mark.parametrize(
    ("flag", "raw"),
    [("--limit", "-1"), ("--input-format", "JSONL")],
    ids=["negative-limit", "case-matters"],
)
def test_invalid_flag_value(logq, write, flag, raw):
    """SPEC 9.2: an invalid flag value exits 2 with `FLAG: invalid value 'RAW'`."""
    write("a.jsonl", DATA)
    r = logq("a.jsonl", flag, raw)
    assert r.code == 2
    assert r.out == ""
    assert f"logq: error: {flag}: invalid value '{raw}'" in r.err_lines


def test_invalid_environment_value(logq, write):
    """SPEC 9.2: an invalid environment value exits 2 with `NAME: invalid value 'RAW'`."""
    write("a.jsonl", DATA)
    r = logq("a.jsonl", env={"LOGQ_LIMIT": "5.0"})
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: LOGQ_LIMIT: invalid value '5.0'" in r.err_lines


def test_overridden_sources_are_still_validated(logq, write):
    """SPEC 9.4: an invalid config or environment value is an error even when a flag overrides it."""
    write("a.jsonl", DATA)
    write("logq.toml", "limit = -1\n")
    r = logq("a.jsonl", "--limit", "3")
    assert r.code == 2
    assert "logq: error: config: invalid value for 'limit'" in r.err_lines
    write("logq.toml", "")
    r = logq("a.jsonl", "--format", "csv", env={"LOGQ_FORMAT": "xml"})
    assert r.code == 2
    assert r.out == ""
    assert "logq: error: LOGQ_FORMAT: invalid value 'xml'" in r.err_lines
