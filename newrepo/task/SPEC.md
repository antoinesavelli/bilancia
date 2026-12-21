# logq: specification

`logq` is a command-line tool that reads log files (JSON lines or common log format), filters records with a
small expression language, optionally groups and aggregates them, and prints the result as a table, CSV or
JSON lines.

Conventions. MUST marks a requirement that acceptance tests check. Text in `code` and in code blocks is exact:
every character, space and line break counts. "Exits N" means the process exit status is N. Code blocks show
output lines exactly; every output line, the last one included, ends with `\n`.

## 1. Package

- The tool MUST be a Python 3.12 package named `logq` whose source lives in `src/logq/`, runnable as
  `python -m logq`. The acceptance tests run `python -m logq ARGS...` as a subprocess, with `src/` on
  `PYTHONPATH`, from a temporary working directory, and with no `LOGQ_*` environment variable set unless the
  test sets it.
- It MUST use only the Python standard library at run time (no runtime dependencies).
- The modules and names listed in section 10 MUST exist; how the rest of the code is split is free.

## 2. Command line

### 2.1 Synopsis

```
python -m logq [OPTIONS] [FILE ...]
```

| Option | Argument | Meaning | Section |
|---|---|---|---|
| `--where` | EXPR | keep only records for which EXPR is true | 5 |
| `--group-by` | FIELDS | comma-separated field paths to group by | 6.3 |
| `--agg` | AGGS | comma-separated aggregates | 6.1 |
| `--fields` | FIELDS | comma-separated field paths to output (record mode) | 7.1, 9 |
| `--sort` | COLUMN | sort output rows by this output column | 7.3 |
| `--desc` | (none) | sort descending | 7.3 |
| `--limit` | N | output at most N rows | 7.4, 9 |
| `--format` | `table`, `csv` or `json` | output format | 8, 9 |
| `--input-format` | `auto`, `jsonl` or `clf` | input format | 3.4, 9 |
| `--strict` | (none) | a malformed line is an error | 3.5, 9 |
| `--config` | PATH | config file to load | 9.3 |
| `--version` | (none) | print `logq 0.1.0` and exit 0 | 2.1 |
| `--help` | (none) | print usage and exit 0 (text not specified) | |

- `python -m logq --version` MUST print exactly `logq 0.1.0` followed by a newline on standard output and exit
  0.
- Options may appear before or after the FILE arguments. Every option that takes an argument takes it as the
  next command-line word (`--where EXPR`); the `--where=EXPR` form may also be accepted.

### 2.2 Input and output order

- FILE arguments MUST be read in the order given; records keep their order within each file. A FILE of `-`
  means standard input. With no FILE at all, standard input is read.
- logq MUST read all input before writing anything to standard output. When the run ends with an error
  (exit 2 or 3), standard output MUST be empty, even if some input was read successfully first.
- Standard output MUST be encoded as UTF-8. Every output line ends with `\n`.

### 2.3 Exit codes and messages

| Exit | When |
|---|---|
| 0 | success, including when no record matches |
| 2 | usage error: an unknown option, a missing option argument, an invalid option or setting value, a config file problem, an invalid `--where` expression, an invalid aggregate, an unknown `--sort` column |
| 3 | input error: a FILE that cannot be read, or a malformed line under strict mode |

- On exit 2 or 3, standard error MUST contain a line that starts with `logq: error: `. Where this document
  gives the exact message, that exact text MUST be one whole line of standard error.
- For usage errors this document gives no message for (an unknown option, a missing option argument), only
  the `logq: error: ` prefix and exit 2 are required; any further usage text is free.
- A FILE that cannot be opened or read (missing, a directory, no permission) MUST end the run with exit 3 and
  the message `logq: error: cannot read 'PATH'`, where PATH is the argument exactly as given.
- When several errors apply at once, which one is reported is not specified (except inside one `--where`
  expression, 5.2 and 5.4).

## 3. Input

### 3.1 Lines

- Each input (a file, or standard input) is split into lines at `\n`. A final `\n` does not start another
  line. One `\r` at the end of a line is removed, so `\r\n` line endings work.
- Lines are numbered from 1, counting every line, blank ones included.
- A line that is empty or holds only spaces and tabs is blank: it MUST be skipped silently (no record, no
  warning).
- A line that is not valid UTF-8 is malformed (3.5).

### 3.2 JSON lines

- A JSON-lines line MUST become one record if it parses as a JSON object (the rules of Python's `json.loads`);
  the record is that object, with its keys in their order in the line. Any other line (invalid JSON, or valid
  JSON that is not an object, such as `[1, 2]` or `42`) is malformed.

### 3.3 Common log format (CLF)

A CLF line has exactly this shape, with single spaces between the parts:

```
HOST IDENT USER [TIME] "REQUEST" STATUS BYTES
```

- HOST, IDENT and USER are runs of non-whitespace characters. TIME is `DD/Mon/YYYY:HH:MM:SS +HHMM`: a
  two-digit day, an English month abbreviation (`Jan` `Feb` `Mar` `Apr` `May` `Jun` `Jul` `Aug` `Sep` `Oct`
  `Nov` `Dec`, case as shown), a four-digit year, two-digit hour, minute and second, a space, and a UTC offset of
  `+` or `-` and four digits. REQUEST is any text without `"`. STATUS is exactly three ASCII digits. BYTES is
  ASCII digits or `-`.
- A CLF line MUST become a record with these keys, in this order:

| Key | Value |
|---|---|
| `host` | HOST (string) |
| `ident` | IDENT (string), or null when it is `-` |
| `user` | USER (string), or null when it is `-` |
| `time` | TIME as ISO 8601, `YYYY-MM-DDTHH:MM:SS+HH:MM` (for example `10/Oct/2000:13:55:36 -0700` becomes `2000-10-10T13:55:36-07:00`; an offset of `+0000` or `-0000` becomes `+00:00`) |
| `method`, `path`, `protocol` | the three parts of REQUEST split at single spaces (strings) |
| `status` | STATUS (integer) |
| `bytes` | BYTES (integer), or null when it is `-` |

- The line is malformed when it does not have this shape, when TIME is not a real date and time (for example
  `31/Feb/2026`, hour `24`, second `60`, year `0000`, or an offset hour of 24 or more), or when REQUEST does not split at single spaces into
  exactly three non-empty parts (so `"-"` and `"GET  /x HTTP/1.1"` with two spaces are malformed).

### 3.4 Format detection

- `--input-format` (or the `input_format` setting, section 9) is `auto` (the default), `jsonl` or `clf`.
  `jsonl` and `clf` MUST read every input in that format.
- With `auto`, the format MUST be decided separately for each input, from its first line that is not blank:
  if that line, after any leading spaces and tabs, starts with `{`, the input is JSON lines; otherwise it is
  CLF (a first non-blank line that is not valid UTF-8 also means CLF). An input with no non-blank line has no
  records.

### 3.5 Malformed lines

- By default a malformed line MUST be skipped with this warning line on standard error, and the run goes on
  (and can exit 0):
  `logq: warning: NAME:LINE: malformed line skipped`
- With strict mode on (`--strict`, or the `strict` setting, section 9), the first malformed line MUST end the
  run with exit 3 and this message:
  `logq: error: NAME:LINE: malformed line`
- NAME is the FILE argument exactly as given, or `<stdin>` for standard input. LINE is the line number (3.1).

## 4. Field paths

- A field path is one or more names joined by `.`; a name is an ASCII letter or `_` followed by any number of
  ASCII letters, digits and `_` (the regular expression `[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*`).
  Field paths appear in `--where`, `--group-by`, `--fields` and aggregates.
- A path MUST be resolved one name at a time from the record: each name selects that key of the current
  object. If a key is absent, or the current value is not an object, the field is missing. `user.name` on
  `{"user": {"name": "ana"}}` is `"ana"`; on `{"user": "ana"}` or `{}` it is missing.
- A missing field MUST behave exactly like JSON `null` everywhere (expressions, grouping, output).
- A `--fields` or `--group-by` item that is not a valid field path is an invalid value (sections 6.3 and 9.2).

## 5. Filter expressions (`--where`)

`--where EXPR` keeps the records for which EXPR is true, before any grouping, aggregation, sorting or limit.

### 5.1 Tokens

The expression MUST be split into tokens, left to right, as follows. Columns are 1-based positions in the
expression, counted in characters (Unicode code points).

- Space, tab, `\r` and `\n` separate tokens and are otherwise ignored. Tokens need no separator between them
  (`a==1` is three tokens).
- `(` and `)`.
- Operators, longest match first: `==`, `!=`, `<=`, `>=`, `!~`, `<`, `>`, `~`.
- A string: `"` or `'`, then characters up to the next unescaped quote of the same kind. Inside, a backslash
  starts an escape: `\\` (backslash), `\"`, `\'`, `\n` (newline) and `\t` (tab). Any other character after a
  backslash is an error (5.4). A string with no closing quote is an error; this includes a backslash that is the
  last character of the expression.
- A number: an optional `-`, ASCII digits, and optionally `.` followed by ASCII digits (the regular expression
  `-?[0-9]+(\.[0-9]+)?`). Without a `.` it is an integer, with one a float.
- A word: a field path (section 4, matched as long as possible). A whole word equal to `and`, `or`, `not`, `true`,
  `false` or `null` is a keyword (lowercase only); any other word is a field (so `not.x` and `user.and` are
  fields). A field whose name is exactly a
  keyword cannot be used in an expression.
- Any other character is an error (5.4); this includes a `!` or `=` that does not start an operator, a `-` not
  followed by a digit, and a `.` that does not continue a field path or a number.

### 5.2 Grammar

```
expression := or_expr
or_expr    := and_expr ( "or" and_expr )*
and_expr   := not_expr ( "and" not_expr )*
not_expr   := "not" not_expr | primary
primary    := "(" or_expr ")" | value [ OPERATOR value ]
value      := FIELD | STRING | NUMBER | "true" | "false" | "null"
```

- Precedence MUST be, from tightest to loosest: comparison, `not`, `and`, `or`. So `not a == 1` means
  `not (a == 1)`, and `a or b and c` means `a or (b and c)`. `and` and `or` group left to right.
- Comparisons do not chain: in `a < b < c` the second `<` is an error.
- A `value` with no operator after it is a truth test of that value (5.3).
- After `~` or `!~` the value MUST be a string literal: it is a regular expression in Python `re` syntax,
  compiled when the expression is compiled.
- The parser reads the tokens left to right and reports the first error it meets; the regular expression
  after `~` or `!~` is checked at the moment that string is read. So `a ~ "(" )` gives `invalid regular
  expression` at column 5, not an error for the later `)`.

### 5.3 Evaluation

Values have one of six kinds: null (also a missing field), boolean, number (integer or float; booleans are not
numbers), string, array, object.

- `A == B` MUST be true when A and B are the same kind and equal: numbers compare by numeric value (`1 == 1.0`
  is true); strings, booleans and nulls compare as such. Values of different kinds are never equal (`"200" ==
  200` and `true == 1` are false). If A or B is an array or an object, `==` is false.
- `A != B` MUST be exactly `not (A == B)`.
- `<`, `<=`, `>`, `>=` MUST compare two numbers numerically and two strings by Unicode code point
  (lexicographically). With any other pair of kinds (including null), all four are false.
- `A ~ R` MUST be true when A is a string and the regular expression R matches anywhere in it (Python
  `re.search`). If A is not a string it is false. `A !~ R` is exactly `not (A ~ R)` (so it is true for a missing
  field).
- A truth test MUST be false for null, `false`, the numbers `0` and `0.0`, the empty string, the empty array and
  the empty object, and true for every other value. (The string `"0"` is true.)
- `not`, `and` and `or` are the usual boolean operations on the results.

### 5.4 Errors

The whole expression MUST be tokenized before it is parsed, so a token error is reported even when a grammar
error comes earlier in the text. Each error has a message and a column:

| Error | Message | Column |
|---|---|---|
| a character that starts no token | `unexpected character 'C'` (C is that character) | that character |
| a string with no closing quote | `unterminated string` | the opening quote |
| a bad escape | `invalid escape '\C'` (C is the character after the backslash) | the backslash |
| a token where the grammar does not allow it | `unexpected token 'TEXT'` (TEXT is the token exactly as written, quotes included for a string) | the token's first character |
| the expression ends where the grammar needs more | `unexpected end of expression` | the expression's length plus 1 |
| after `~` or `!~`: a field, number, `true`, `false` or `null` | `regex must be a string literal` | that value |
| after `~` or `!~`: a string that is not a valid Python regular expression | `invalid regular expression` | the string's opening quote |

After `~` or `!~`, a token that is not a value at all (such as `)` or `and`) gives `unexpected token`, and the
end of the expression gives `unexpected end of expression`. An empty expression gives `unexpected end of
expression` at column 1.

- On the command line an invalid expression MUST exit 2 with the message
  `logq: error: --where: MESSAGE at column N`.
  Example: `--where 'a == == 1'` gives `logq: error: --where: unexpected token '==' at column 6`.

## 6. Aggregation

### 6.1 The aggregate list (`--agg`)

- `--agg` takes a comma-separated list. Whitespace around each item is removed (spaces, tabs and the other characters
  Python's `str.strip()` removes); each item MUST then be exactly
  one of (no spaces inside):
  - `count`
  - `count(FIELD)`, `sum(FIELD)`, `mean(FIELD)`, `min(FIELD)`, `max(FIELD)`
  - `pN(FIELD)`, where N is an integer from 1 to 100 written without leading zeros (`p50`, `p99`, `p100`)

  where FIELD is a field path (section 4).
- Any other item (including an empty one, as in `count,`) MUST exit 2 with
  `logq: error: --agg: invalid aggregate 'ITEM'`, where ITEM is the item with surrounding whitespace removed.
- Each aggregate is one output column, named by the item as written (after removing surrounding whitespace),
  for example `count` or `p95(latency_ms)`.

### 6.2 Functions

Each aggregate is computed over the records of one group. "The numeric values" are the field's values that are
numbers (integers or floats, never booleans); strings such as `"12"`, booleans, nulls, arrays and objects are
ignored.

| Aggregate | Result |
|---|---|
| `count` | the number of records |
| `count(F)` | the number of records where F is not null (and not missing) |
| `sum(F)` | the sum of the numeric values; `0` when there are none. An integer when every value is an integer, else a float |
| `mean(F)` | the arithmetic mean of the numeric values, a float; null when there are none |
| `min(F)`, `max(F)` | the smallest or largest numeric value, as it is (integer or float); null when there are none |
| `pN(F)` | the nearest-rank N-th percentile of the numeric values: sort them ascending and take the k-th (1-based), where k = ceil(N × n / 100) and n is how many there are; null when there are none |

- Each function MUST give the result in this table.

### 6.3 Grouping (`--group-by`)

- `--group-by` takes a comma-separated list of field paths; whitespace around each item is removed. An empty
  item or an invalid path MUST exit 2 with `logq: error: --group-by: invalid value 'RAW'`, RAW being the
  argument exactly as given.
- Two records MUST be in the same group when, for every group field, their values are equal by these rules:
  same kind and equal value, numbers numerically (`1` and `1.0` are equal; `true` and `1` are not), null and
  missing equal to each other, arrays and objects equal when their compact JSON texts (8.1) are equal.
- Groups MUST be output in the order of their first record in the input. A group's field values are the ones
  of its first record.
- With `--group-by` and no `--agg`, the aggregate list MUST be `count`.
- With `--agg` and no `--group-by`, all matched records form one group, and there is always exactly one output
  row, even when no record matched (`count`, `count(F)` and `sum(F)` are then `0`; `mean`, `min`, `max` and `pN`
  are null).

## 7. Rows and columns

### 7.1 Record mode

Without `--agg` and `--group-by`, each matched record is one output row, in input order.

- With the `fields` setting (`--fields`, section 9), the columns MUST be those field paths, in that order; a
  column is named by its path (for example `user.name`, with surrounding whitespace removed as in 9.2), and its
  cells are the path's values.
- Without it, the columns MUST be the top-level keys of all matched records, in order of first appearance
  (record by record, key by key), computed before sorting and limiting. Each cell is the record's value for that exact
  key (looked up directly, not as a path, so a key such as `a.b` works); a record's cell for a key it lacks is
  null.
- If there are no columns (no `fields` setting, and either no matched record or only empty objects `{}`
  matched), the output MUST be empty in every format, JSON included.

### 7.2 Aggregate mode

With `--agg` or `--group-by`, the columns MUST be the group fields (named by their paths, with
surrounding whitespace removed) followed by
the aggregates (named as in 6.1), one row per group. The `fields` setting is ignored in aggregate mode.

### 7.3 Sorting (`--sort`, `--desc`)

- `--sort COLUMN` MUST sort the output rows by that column's values. COLUMN must exactly equal the name of an
  output column; otherwise the run MUST exit 2 with `logq: error: --sort: unknown column 'COLUMN'`. The check
  is made after the input is read and the columns are known (7.1, 7.2), so in record mode without a `fields`
  setting it depends on the data; when there are no columns at all, every `--sort` value is unknown.
- Values MUST be ordered: null first, then `false`, then `true`, then numbers (numerically), then strings (by
  Unicode code point), then arrays and objects (by their compact JSON text, 8.1).
- The order is ascending; `--desc` makes it descending. In both directions, rows with equal values MUST keep
  their relative order from before the sort. Without `--sort`, `--desc` has no effect.

### 7.4 Limit

- With the `limit` setting (`--limit N`, section 9), only the first N rows MUST be output, after sorting.
  `--limit 0` outputs no rows (a table or CSV still prints its header).

## 8. Output formats

### 8.1 Cell text

In table and CSV output, each value MUST be written as:

| Value | Text |
|---|---|
| null or missing | empty |
| `true`, `false` | `true`, `false` |
| integer | its decimal digits, with `-` if negative |
| float | fixed-point with 6 decimal places, then trailing zeros removed, then a trailing `.` removed (`2.5`, `2`, `0.333333`, `175.25`); a result of `-0` is written `0`; infinities and NaN as `inf`, `-inf`, `nan` |
| string | the string itself |
| array or object | compact JSON: Python's `json.dumps(value, ensure_ascii=False, separators=(",", ":"))` |

### 8.2 Table (`--format table`, the default)

- Line 1 holds the column names, line 2 a run of `-` for each column, then one line per row.
- Each column is as wide as its longest text, the name included (width counted in characters). Columns are
  separated by exactly two spaces. Widths and the numeric test below use only the rows that are output (after
  sorting and the limit).
- A column whose values include at least one number, with every value a number or null, is numeric: its name and
  cells MUST be right-aligned (padded with spaces on the left). Every other column is left-aligned (padded on
  the right).
- Trailing spaces MUST be removed from every line.
- In a column name or cell, each newline, carriage return and tab MUST be written as the two characters `\n`,
  `\r`, `\t`, before widths are measured.
- With no rows, the output is just the two header lines (with no columns, nothing at all; 7.1).

### 8.3 CSV (`--format csv`)

- A header line of column names, then one line per row, each value written as in 8.1, every line ending with
  `\n`, in the style of Python's `csv.writer(file, lineterminator="\n")`: a field that contains `,`, `"`, `\n`
  or `\r` is enclosed in double quotes, with each `"` inside doubled; other fields are written bare; a line
  whose only field is empty is written as `""`.
- With no rows, only the header line is written.

### 8.4 JSON lines (`--format json`)

- Each row MUST be one line: a JSON object whose keys are the column names in column order, written as by
  Python's `json.dumps(row, ensure_ascii=False, separators=(",", ":"))`. Null or missing values are `null`;
  strings, numbers, booleans, arrays and objects are written as JSON values.
- A float cell MUST be rounded to 6 decimal places first (Python `round(x, 6)`); floats nested inside an array
  or object are written unchanged.
- With no rows, nothing is written.

## 9. Settings

### 9.1 Settings and sources

| Setting | Flag | Environment variable | Config key | Values | Default |
|---|---|---|---|---|---|
| format | `--format` | `LOGQ_FORMAT` | `format` | `table`, `csv`, `json` | `table` |
| input_format | `--input-format` | `LOGQ_INPUT_FORMAT` | `input_format` | `auto`, `jsonl`, `clf` | `auto` |
| fields | `--fields` | `LOGQ_FIELDS` | `fields` | a non-empty list of field paths | none (7.1) |
| limit | `--limit` | `LOGQ_LIMIT` | `limit` | an integer, 0 or more | none (no limit) |
| strict | `--strict` | `LOGQ_STRICT` | `strict` | a boolean | false |

- Each setting MUST take its value from the first source that provides it: flag, then environment variable,
  then config file, then default.
- `--strict` takes no argument and turns strict mode on; without it, the environment, config file or default
  decides.
- An environment variable set to the empty string MUST count as not set.
- `--where`, `--group-by`, `--agg`, `--sort`, `--desc` and `--config` are flags only.

### 9.2 Text values (flags and environment variables)

- format, input_format: exactly one of the listed lowercase words.
- fields: comma-separated field paths, whitespace around each removed; every item MUST be a valid field path
  (so an empty item is invalid).
- limit: one or more ASCII digits and nothing else (so `-1`, `+3`, ` 5` and `5.0` are invalid).
- strict (environment only): `1`, `true`, `yes` or `on` for true; `0`, `false`, `no` or `off` for false; in
  any letter case.
- An invalid flag value MUST exit 2 with `logq: error: FLAG: invalid value 'RAW'` (FLAG as in 9.1, such as
  `--limit`). An invalid environment value MUST exit 2 with `logq: error: NAME: invalid value 'RAW'` (NAME such
  as `LOGQ_LIMIT`). RAW is the text exactly as given.

### 9.3 Config file

- The config file path MUST be, in this order: the `--config` argument; else the `LOGQ_CONFIG` environment
  variable (if set and not empty); else `logq.toml` in the current working directory if it exists as a file;
  else there is no config file. A relative path is relative to the current working directory.
- The chosen config file that cannot be read MUST exit 2 with `logq: error: config: cannot read 'PATH'` (PATH
  exactly as given, or `logq.toml` for the default file). This includes a default `logq.toml` that exists but
  cannot be read, and `--config ''` (PATH is then empty). Only the chosen file is read: a file that `--config`
  or `LOGQ_CONFIG` passes over is neither read nor validated.
- The file is TOML. A file that is not valid TOML (or not valid UTF-8) MUST exit 2 with
  `logq: error: config: invalid TOML in 'PATH'` (PATH as given, or `logq.toml` for the default file).
- Only the five top-level keys of 9.1 are allowed. Any other key (a table such as `[logq]` included) MUST exit
  2 with `logq: error: config: unknown key 'KEY'`.
- Value types: `format` and `input_format` are strings with one of the listed values; `fields` is a non-empty
  array of strings, each a valid field path (taken as written, not trimmed); `limit` is an integer, 0 or more (a TOML
  boolean or float, such as `true` or `5.0`, is invalid);
  `strict` is a boolean (`true`/`false`, not a string). Any other value MUST exit 2 with
  `logq: error: config: invalid value for 'KEY'`.

### 9.4 Validation

- Every source that is present MUST be validated, even when a higher source overrides it: an invalid value in
  the config file or in a set environment variable is an error even if a flag gives that setting.

## 10. Python API

These names MUST exist and behave as stated. Anything else in the package is private.

- `logq.cli.main(argv: list[str] | None = None) -> int`: the command-line entry point; `argv` excludes the
  program name (None means `sys.argv[1:]`). `python -m logq` runs it and exits with its result.
- `logq.query.compile_expr(text: str) -> Callable[[dict], bool]`: compiles a `--where` expression (section 5)
  into a predicate on one record (a `dict` as read from the input). An invalid expression MUST raise
  `logq.query.QueryError`.
- `logq.query.QueryError`: a subclass of `ValueError` with attributes `message` (str, the message of 5.4) and
  `column` (int); `str(error)` MUST be `"MESSAGE at column N"`.
- `logq.parse.parse_clf_line(line: str) -> dict | None`: the record for one CLF line given without its line
  terminator (section 3.3), with its keys in the order of 3.3, or None when the line is malformed.
- `logq.aggregate.percentile(values: Sequence[int | float], n: int) -> int | float | None`: the nearest-rank
  n-th percentile of `values` (6.2), which need not be sorted; None for an empty sequence. An `n` that is not an
  integer from 1 to 100 (a Python `int`, not a `bool` or a float) MUST raise `ValueError`; `n` is checked
  before the empty case, so `percentile([], 0)` raises.
- `logq.render.format_cell(value) -> str`: the cell text of 8.1 for a value as read from JSON (None, bool, int,
  float, str, list or dict).

## 11. Worked examples

The examples use these two files in the current directory. `app.jsonl` (line 4 is empty, line 7 is not JSON):

```
{"ts": "2026-03-01T10:00:00Z", "level": "info", "service": "api", "latency_ms": 120, "user": {"id": 7, "name": "ana"}}
{"ts": "2026-03-01T10:00:01Z", "level": "error", "service": "api", "latency_ms": 950, "msg": "upstream timeout"}
{"ts": "2026-03-01T10:00:02Z", "level": "info", "service": "web", "latency_ms": 40.5}

{"ts": "2026-03-01T10:00:03Z", "level": "warn", "service": "web", "latency_ms": 310, "user": {"id": 9, "name": "bo"}}
{"ts": "2026-03-01T10:00:04Z", "level": "info", "service": "api", "latency_ms": 85}
not json
{"ts": "2026-03-01T10:00:05Z", "level": "error", "service": "worker", "msg": "disk full"}
```

`access.log`:

```
10.0.0.1 - - [01/Mar/2026:10:00:00 +0000] "GET /index.html HTTP/1.1" 200 5120
10.0.0.2 - alice [01/Mar/2026:10:00:07 +0000] "POST /api/login HTTP/1.1" 401 312
10.0.0.1 - - [01/Mar/2026:10:01:13 +0000] "GET /missing HTTP/1.1" 404 -
10.0.0.3 - bob [01/Mar/2026:10:02:45 -0500] "GET /index.html HTTP/1.1" 200 5120
10.0.0.2 - alice [01/Mar/2026:10:03:00 +0000] "GET /api/items HTTP/1.1" 500 87
```

### 11.1 Record mode, default columns

`python -m logq app.jsonl` exits 0. Standard error is
`logq: warning: app.jsonl:7: malformed line skipped`; standard output is:

```
ts                    level  service  latency_ms  user                   msg
--------------------  -----  -------  ----------  ---------------------  ----------------
2026-03-01T10:00:00Z  info   api             120  {"id":7,"name":"ana"}
2026-03-01T10:00:01Z  error  api             950                         upstream timeout
2026-03-01T10:00:02Z  info   web            40.5
2026-03-01T10:00:03Z  warn   web             310  {"id":9,"name":"bo"}
2026-03-01T10:00:04Z  info   api              85
2026-03-01T10:00:05Z  error  worker                                      disk full
```

### 11.2 A filter and chosen fields

`python -m logq app.jsonl --where 'level == "error" or latency_ms > 300' --fields ts,service,msg,user.name`
exits 0 (with the same warning) and prints:

```
ts                    service  msg               user.name
--------------------  -------  ----------------  ---------
2026-03-01T10:00:01Z  api      upstream timeout
2026-03-01T10:00:03Z  web                        bo
2026-03-01T10:00:05Z  worker   disk full
```

### 11.3 Grouping CLF records

`python -m logq access.log --group-by status --agg 'count,sum(bytes)' --sort status` exits 0 and prints:

```
status  count  sum(bytes)
------  -----  ----------
   200      2       10240
   401      1         312
   404      1           0
   500      1          87
```

### 11.4 Aggregates as CSV, sorted descending

`python -m logq app.jsonl --group-by service --agg 'count,mean(latency_ms),p90(latency_ms),max(latency_ms)' --format csv --sort count --desc`
exits 0 (with the same warning) and prints:

```
service,count,mean(latency_ms),p90(latency_ms),max(latency_ms)
api,3,385,950,950
web,2,175.25,310,310
worker,1,,,
```

### 11.5 JSON lines from CLF with a regular expression

`python -m logq access.log --where 'path ~ "^/api/"' --fields time,user,method,path,status --format json`
exits 0 and prints:

```
{"time":"2026-03-01T10:00:07+00:00","user":"alice","method":"POST","path":"/api/login","status":401}
{"time":"2026-03-01T10:03:00+00:00","user":"alice","method":"GET","path":"/api/items","status":500}
```

### 11.6 An expression error

`python -m logq app.jsonl --where 'level == "error" and ('` exits 2, prints nothing on standard output, and
prints on standard error:

```
logq: error: --where: unexpected end of expression at column 23
```

## 12. Not specified

No acceptance test depends on these; any behavior is acceptable:

- the text of `--help` and of usage errors beyond the `logq: error: ` prefix (2.3);
- which error is reported when several apply (2.3), except inside one `--where` expression (5.2, 5.4);
- output when two columns have the same name (for example `--fields a,a`, or `--group-by count --agg count`);
- the exact float result of `sum` and `mean` beyond what the 6-decimal output shows;
- JSON input that Python's `json.loads` accepts beyond standard JSON (such as `NaN`), and non-finite floats
  in JSON output;
- which of several equal numeric values `min` or `max` returns (such as `1` and `1.0`);
- a CLF offset whose minutes are 60 or more (such as `+0175`);
- an option given more than once;
- how words that start with `-` are taken as option arguments or FILEs (for example `--limit --desc`, a FILE
  named `-x`, `--`), abbreviated options, `-h`, and `=` after an option that takes no argument; a "missing option
  argument" (2.3) means the option is the last word;
- `--version` or `--help` combined with other arguments;
- a top-level JSON key that is the empty string (a column with an empty name);
- duplicate keys in one JSON object;
- a UTF-8 byte order mark;
- control characters inside an error message (such as a newline after a backslash in `--where`);
- strings that UTF-8 cannot encode (such as a lone surrogate from `"\ud800"`);
- whitespace other than ASCII spaces and tabs inside CLF lines.
