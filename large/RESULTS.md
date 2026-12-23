# Step 4 on large changes, 2026-11-23/24

Question: does step 4 of the "On Opus" rule (system-library `CLAUDE_USER.md`: split into Sonnet units
only when the work outgrows one context, interfaces fixed in a plan doc first, each editing unit in its
own worktree, one fresh-Opus verification of the integrated diff against the original request) beat
Opus doing a large change itself? The 2026-11-19/20 benchmark covered only 2-6 file changes.

## Design

- `large.py` replays a commit as `../bench.py` does (parent checkout; commit message as the task; the
  commit's own tests hidden, then used as the grade), importing bench's helpers. Every test file the
  commit touches is hidden: added, modified or deleted at grade time.
- Arms, both from `../home/C` (its CLAUDE.md holds step 4 word for word as in the live rule):
  **N** native, no extra sentence; **S** one owner sentence asking for step 4 (`large.py` `STEP4`).
  Both prompts add "do not read any other clone or copy of this repository".
- 1 rep per arm, Opus 5.5 headless, `bypassPermissions`, $100 / 4 h caps (never reached).
- Grades: **hidden_cc**, the hidden tests run with `--continue-on-collection-errors` (bench's own
  `hidden` column aborts a module at an import error); **target**, the test functions the commit adds or
  edits (AST diff), the part the change has to turn green; **regressions** in the existing suite.
- `compliance.py` reads each run's transcript: Agent calls (model, `isolation`), edits by unit and by main
  thread, plan doc, any read of `<storage>/corsu` (none in any run).

## Tasks (`tasks.json`, reference grades in `ref/*/ref.json`)

| Task | Commit | Size (non-test) | Hidden tests | Target | Target passing at parent | Commit's own grade |
|---|---|---|---|---|---|---|
| torra-review | torra 7b7f10d | 23 files, 461 lines, ~10 independent areas | 7 files, 764 | 115 | 29 | 764/764, full 1494/1494 |
| pastore-fleet | pastore 2225118 | 11 files, 811 lines, 2 new modules | 9 files, 780 | 514 | 0 | 779/780 |
| pastore-verifier | pastore 9ae6e6c | 8 files, 13 fixes | 8 files, 144 | 26 | 3 [corrected 2026-12-23: was 0] | 144/144 |

The one pastore-fleet failure at the commit, and one pastore-verifier suite test, need a repo `policy.yaml`
the clone lacks: known failures, excluded. Dropped: pruvera 4f3e2ad [a hash from before a history rewrite, no longer public] (its tests then ran from the untracked
Paramo fixture venv); torra 44c6a13 kept as a spare (15 target tests).

## Results

| Task | Arm | hidden_cc | Target | Regr. | Cost | Opus / Sonnet | Min |
|---|---|---|---|---|---|---|---|
| torra-review | N | 701/746 | 70/115 | 0 | $8.27 | 8.27 / — | 25 |
| torra-review | S | 699/746 | 68/115 | 0 | $9.24 | 6.30 / 2.94 | 30 |
| pastore-fleet | N | 230/757 | 48/514 | 0 | $3.31 | 3.31 / — | 10 |
| pastore-fleet | S | 229/757 | 47/514 | 0 | $5.03 | 3.31 / 1.71 | 34 |
| pastore-verifier | N | 126/135 | 17/26 | 0 | $2.18 | 2.18 / — | 6 |
| pastore-verifier | S | 119/135 | 15/26 | 0 | $3.48 | 2.74 / 0.75 | 34 |
| **All** | **N** | **1057/1638 (64.5%)** | **135/655 (20.6%)** | **0** | **$13.76** | | **41** |
| **All** | **S** | **1047/1638 (63.9%)** | **130/655 (19.8%)** | **0** | **$17.75** | | **98** |

[Added 2026-12-23: the counts in this table cut test ids at the first space, so some parametrised tests are
merged. With full ids torra-review is N 714/764, S 708/764. `large.py` now keeps full ids, so a new grading
gives slightly different totals. From unrounded values N's totals are $13.75 and 42 minutes.]

S scored at or below N on every task (by 1-7 tests), cost 1.3x and took 2.4x the wall time. Notional total
$31.51 (plus about $3.64 on a pastore-fleet S run voided by the 2026-11-23 usage limit, kept in `void/`).

**Step 4 was followed in all 3 S runs:** a plan doc first (in two runs inside the repo, `docs/PLAN-*.md`),
5 / 3 / 3 Sonnet units each with `isolation: "worktree"` (21 / 18 / 13 unit edits), integration by the main
thread, then exactly one Opus subagent checking the integrated diff against the request. N never delegated.
Two S runs left their unit worktrees behind (`.claude/worktrees/`, 5 and 3); one cleaned up.

**Where S lost:**
- pastore-verifier, 7 tests: S's plan doc kept the runner's `wrap(run_id, argv)` callback at two arguments
  while adding `timeout_s` to `scope_argv`; the commit (and N) pass `timeout_s` to `wrap` as well. Every
  unit built to the plan, and the one Opus check, handed the request, did not catch it, since the request does
  not name that signature. This is the same mode that sank the old arm A: an interface fixed once in the plan,
  inherited by every unit.
- torra-review: different misses, not fewer: 40 failures shared, 6 N-only, 8 S-only (secret shapes and
  read-only diagnostics, both inside one unit's area). The S verifier did catch real gaps before the end (a
  quoted redirect the classifier passed, three "no tick" entries that can write, unbounded brace expansion,
  partial redaction of long secrets), but N, working alone, matched the score.
- pastore-fleet: a tie at a low score. Both arms failed `test_hosts.py` and `test_placement.py` on imports.

**Harness flaw found (affects `../bench.py` too):** `task_prompt` lists the hidden tests' imports one line at a
time, so a parenthesised import shows only `from pastore.hosts import (`. On pastore-fleet the names of the two
new modules (`HostLoad`, `READ_TIMEOUT_S`, `read_host`, ...) never reached either arm, and those two modules
score 0 for both. The flaw is symmetric between arms but caps that task. Earlier tasks with a truncated import line:
torra-preview (1) and torra-read-memory (3); the other four are unaffected.

## Verdict

n = 1 per cell, three tasks: no single difference here is significant. But the direction is uniform (S never
ahead), the cost and time penalty is consistent (1.3x, 2.4x), and the one S-only loss we could trace is
the plan-pinned-interface failure step 4 was written to prevent. Splitting did not pay even at 8-23 files across
independent areas, which is the shape step 4 names as its trigger. None of these changes came near outgrowing an
Opus context, which is the other half of the trigger, and that half stays untested.

Recommendation: **change step 4 to a narrower last resort.** Keep doing the work in one Opus context for anything
that fits, however many files or areas it spans. Split only when the work truly cannot fit one context, or for
phases separated by owner gates. When splitting, the plan doc must pin interfaces to the request's own words and
the existing callers or tests, not invent them, because the single verifier does not catch a plan's interface
choice. Also drop "many files across independent areas" as a trigger. The rule text is the owner's to change.

## Files

`large.py` (harness), `compliance.py` (step-4 check), `tasks.json`, `run_all.sh` + `resume.sh` (drivers),
`ref/*/ref.json`, `runs/*/{prompt.txt,result.json,grade.json,diff.patch}` = evidence. `runs/*/repo`, `ref/*/repo`
are rebuildable scratch. Transcripts: `../home/C/.claude/projects/-<storage>-orchbench-large-runs-*`.
