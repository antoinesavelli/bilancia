# "Before you ACT": does handing mechanical edits to the local model pay? (2026-11-23/24)

The doctrine's "Before you ACT" section says that for mechanical, well-specified edits repeated across many files,
the on-disk local model should make the edits instead of the paid API, driven by the `local-model-subagent` skill
(literal before/after text, one atomic unit per call, every result checked). This measures it.

## Design

- **Tasks:** 4 replayed corsu commits, each the same small edit repeated across files. The parent commit plus the
  commit message is the task (`dbench.py`, same replay pattern as `../bench.py`).

  | Task | Commit | Edit | Files |
  |---|---|---|---|
  | torra-strenum | torra 955e8b9 | 7 `(str, Enum)` classes become `StrEnum` | 6 |
  | torra-doc-ip | torra c162ecf | real executor IP, SSH user and key name become placeholders | 5 (incl. the ~3,600-line HANDOFF.md) |
  | torra-path-scrub | torra 292d680 | `<storage>`, `<home>` become generic paths | 10 |
  | pastore-rename | pastore 5bd050a | package rename fucone to pastore, plus a compat env var | 29, ~160 lines |

- **Grade:** shell checks that must exit 0 (ruff UP042, or a `git grep` showing no leftover old text over the
  commit's scope; each check passes on the reference commit and fails on its parent, see `ref.*.log`); the full
  suite with no regressions; for pastore-rename, the commit's 11 test files as hidden tests. "Correct" means all
  three hold. Byte-identical files against the reference is a secondary measure: placeholder choices legitimately differ.
- **Arms:** headless Opus 5.5 from `home/C` (`bypassPermissions`, `--effort` default `medium`). One owner sentence
  in the prompt picks the arm (`ARMS` in `dbench.py`):
  - **S:** make every edit yourself, no subagents, no local model.
  - **D:** follow "Before you ACT" and the `local-model-subagent` skill. Hand each repeated file edit to devstral-small-2:24b
    (`opencode run --agent build`, the routing file's code model) as literal before/after text, one file per call. Check every result,
    and make only the moves and judgment edits yourself.
- **Measured:** Opus cost and tokens from `claude -p`'s JSON, and wall time. GPU time comes from the pastore gateway's
  `request ... model=devstral` lines in the run's window. Local tokens come from the run's own opencode db (`XDG_DATA_HOME`
  per run). In every D run the gateway's distinct opencode sources equal the db's session count, so no other
  session's devstral calls leaked in. S and D ran side by side; D runs ran one at a time (one GPU slot).
- 3 reps per cell, 24 runs.

## Results (`analyze.py`)

| Task, arm | Correct | Byte-identical files | Opus $/run | Opus out | Opus cache read | Min/run | GPU s/run | devstral in | devstral sessions |
|---|---|---|---|---|---|---|---|---|---|
| strenum S | 3/3 | 18/18 | $0.28 | 2.1k | 185k | 1.9 | 0 | 0 | 0 |
| strenum D | 3/3 | 18/18 | $0.56 | 5.1k | 668k | 7.6 | 118 | 592k | 7.0 |
| doc-ip S | 3/3 | 9/15 | $0.33 | 2.4k | 196k | 1.9 | 0 | 0 | 0 |
| doc-ip D | 2/3 | 6/15 | $0.69 | 7.5k | 793k | 8.8 | 166 | 551k | 5.3 |
| path-scrub S | 3/3 | 8/30 | $0.32 | 2.7k | 205k | 2.0 | 0 | 0 | 0 |
| path-scrub D | 3/3 | 20/30 | $0.96 | 8.6k | 1679k | 14.7 | 285 | 1209k | 12.3 |
| pastore-rename S | 3/3 | 70/78 | $0.49 | 5.2k | 561k | 1.9 | 0 | 0 | 0 |
| pastore-rename D | 3/3 | 66/78 | $1.53 | 14.5k | 3378k | 15.7 | 395 | 1114k | 29.0 |
| **All S** | **12/12** | 105/141 | **$0.36** | 3.1k | 287k | **1.9** | 0 | 0 | 0 |
| **All D** | **11/12** | 110/141 | **$0.94** | 8.9k | 1629k | **11.7** | 241 | 866k | 13.4 |

D cost 2.6x the Opus spend and took 6.2x the wall time [6.1x from unrounded values]. On top of that it used 4 minutes of GPU per run, plus about 1 minute
queued at the gateway. It was never cheaper or faster on any task, and it was not more correct.

**How S worked:** Opus never called Edit. It worked through Bash alone, in 4-32 calls (median 10): it grepped for the pattern, ran
scripted `sed`/Python replaces over the files, ran the suite and committed. A scripted replace costs Opus about the same
whether it covers 5 files or 50.

**How D worked:** Opus wrote a driver loop that called opencode once per file with literal old/new lines and checked
`git status`/`git diff` after each call. It made the judgment parts itself (pastore's `git mv`, the
`PASTORE_RUN_DIR`/`FUCONE_RUN_DIR` compat logic). Its extra Opus spend is the driver, the per-file prompts, reading
devstral's JSON traces, and repairs. The repairs matched the skill's warnings:
- devstral added stray leading whitespace (`torra/core/machine.py`, a `lambda` line in a test).
- It reported success without editing (doc-ip D-3, twice on each test file).
- It wandered off to hunt a failing test nobody mentioned.

Opus reverted and redid those files itself, or fixed them with `sed`.

**The one failure (doc-ip D-3):** after devstral failed the test files twice, Opus made those edits itself and
missed the real SSH user in `tests/test_gates.py:72` (`<user>@executor`). All three S runs, and D-1/D-2, caught it.
Splitting the work into per-file units narrowed what Opus looked at; the S arm's one repo-wide grep did not.

## Verdict for the rule

For mechanical edits at this scale (5-29 files, 1-12 changed lines per file), handing them to the local model does not
save paid tokens; it more than doubles them and adds 10 minutes. The skill's own premise is that the local model
"absorbs the file read". That is not where Opus spends on this work. Opus's cheapest path is one scripted replace, and
delegating replaces that one call with N prompts it must write, wait on, read and check. The extra check work is the
same effect the lookup benchmark found: the delegate's work is added to Opus's spend, not taken off it.

Not measured, where the rule could still pay:
- hundreds of files;
- an edit that cannot be scripted (each file needs its own reading but no judgment);
- a long session whose context must be protected.

None of the 4 real commits found had that shape.

## Incidents and caveats

- **Usage limit, 2026-11-23:** 20 of 24 runs had finished when the 5-hour limit hit. doc-ip D-2 and path-scrub D-2 died in
  under a second ($0) and are kept in `runs-aborted/`; both were re-run from scratch on 2026-11-24. `run_all.sh` now stops a
  queue on a usage-limit result.
- **Check fixed mid-run:** pastore-rename's first check, `test ! -e fucone`, was a false positive. It failed on an
  ignored, leftover `fucone/__pycache__` while every `.py` had moved. It now checks for `.py` files, and the 3 runs graded before the fix were
  regraded (`check_note` in their `grade.json`).
- **Broad kill from a benchmark agent:** in pastore-rename D-2, Opus ran `pkill -f "opencode run --agent build"` to stop
  its own driver, which would also kill any other session's opencode build job. D runs also wrote driver scripts
  under `/tmp` (outside the run folder).
- **Truncated import lines:** the pastore prompt shows four `from x import (` lines without their names. This is the same
  `task_prompt` flaw `../large/RESULTS.md` notes, and harmless here since the rename keeps every name and both arms scored 183/184.
- Opus effort was the headless default (`medium`); n = 3 per cell.

## Cost and storage

Notional $15.50 for the 24 graded runs, plus about $0.21 of auth smoke tests; GPU about 48 minutes in all. `runs/*/repo` (about 900 MB)
and `runs/*/xdg` are rebuildable scratch. `tasks.json`, `dbench.py`, `analyze.py`, `run_all.sh`,
`runs/*/{grade,result}.json`, `diff.patch` and `ref.*.log` are the evidence.

Publication note: the executor address, SSH user, key name and private paths in `tasks.json` and above are
placeholders (`<executor>`, `<user>`, `<key>`, `<storage>`, `<home>`); the checks ran against the real values. As
published, the torra-path-scrub check and the first torra-doc-ip check pass on an unchanged repo, so they cannot
grade a new run.
