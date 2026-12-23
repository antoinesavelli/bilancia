# bilancia (formerly orchbench)

Moved 2026-12-13 from `<storage>/orchbench` (a symlink there still points here). Not a git repo. [Published as a git repo 2026-12-21, after the studies ended.]

Does the user-level "On Opus: orchestrate" rule (system-library `CLAUDE_USER.md`) improve Opus results over the
native harness? Replays past corsu commits as tasks: the parent commit plus the commit message is the task, and
the commit's own tests (hidden from the agent) are the grade.

- `bench.py run TASK ARM REP` / `bench.py summary`; tasks in `tasks.json`; `pilot.sh` ran the 2026-11-19 pilot.
- Arms are fake HOMEs: `home/A/.claude/CLAUDE.md` is the full rules file, `home/B` drops the orchestrate
  section; everything else is symlinked to the real home. Kept outside the session scratchpad on purpose:
  Claude Code refuses to load CLAUDE.md/AGENTS.md from a scratchpad path.
- Storage: `bench.py`, `tasks.json`, `runs/*/grade.json`, `runs/*/result.json` = evidence, kept. [`result.json`, `diff.patch` and transcripts are kept privately and are not in the public repo.]
  `runs/*/repo`, `ref/` = rebuildable scratch, deletable once the study is closed (`du -sh runs/*/repo ref`).

## Pilot, 2026-11-19 (1 rep, 2 tasks, n too small for a verdict)

Arm A made **zero** Agent calls in both runs: the rule was in context and was not followed. The A-B difference
is therefore run-to-run noise, not an orchestration effect. Notional cost $4.43 for 4 runs.

## Real-session mining, 2026-11-19 (`mine_sessions.py` -> `sessions.csv`)

1,493 top-level sessions in `~/.claude/projects`. "Work session" = Opus main model, >= 15 main-thread tool calls.
Periods: pre = before rule v1 (2026-10-24 22:46 -04:00); v1 = plan + hand off to Sonnet; v2 = units to Sonnet
subagents, fresh-Opus verify (file mtime 2026-11-17 12:03 -05:00, uncommitted).

| Period | Opus work sessions | Delegated to Sonnet | Opus verifier agents | Main thread made >= 5 edits | Opus share of output tokens |
|---|---|---|---|---|---|
| pre | 188 | 9% | 7% | 55% | 86% |
| v1 | 149 | 50% | 42% | 44% | 71% |
| v2 | 14 | 36% | 43% | 50% | 77% |

Rule period, sessions matched by main-thread tool-call tercile: delegating sessions use more Opus, not less (large
tercile: median Opus output 901k vs 320k solo, plus 443k Sonnet). Across the 79 delegating sessions, output
tokens split Opus subagents 36%, Sonnet subagents 34%, Opus main thread 30%: Opus verification outweighs the
Sonnet work it checks. Caveats: delegating sessions likely did bigger tasks than their main-thread count shows;
forked/resumed sessions repeat records. No quality measure is possible from transcripts: the user-correction
regex was tried and dropped (27 hits, mostly duplicates and not corrections).

## Controlled benchmark, 2026-11-19/20 (`full.sh`, `rerun_b.sh`, `analyze.py`)

6 replayed commits (pastore 9da0beb; torra 467defc, 954edf6, 7097548, a55c404; pruvera 63012d7 [appears to be 7cbeedb in the rewritten public history]) x 2 arms x 3
reps, Opus 5.5 headless, `bypassPermissions`. Arm A's prompt adds one sentence asking it to follow the
orchestrate section (CLAUDE.md snapshot of 2026-11-19, before the worktree-isolation edit); arm B is the native
harness. Every reference commit grades 100% on its hidden tests.

| Task | A hidden pass | B hidden pass | A cost | B cost | A min | B min |
|---|---|---|---|---|---|---|
| pastore-retention | 19% | 71% (14% clean: B-2 and B-3 read the answer; see `AUDIT-leak-2026-12-18.md`) | $2.50 | $0.86 | 9.2 | 6.4 |
| pruvera-retention | 67% | 67% | $6.06 | $1.53 | 19.3 | 5.4 |
| torra-path-warnings | 94% | 94% | $3.61 | $1.26 | 15.4 | 5.7 |
| torra-preview | 87% | 89% | $3.40 | $0.96 | 20.0 | 6.0 |
| torra-read-memory | 96% | 96% | $3.05 | $1.31 | 34.3 | 5.3 |
| torra-shell-syntax | 75% | 92% | $2.64 | $0.59 | 29.7 | 3.3 |
| **All (18 runs each)** | **73%** | **85% as published; 76% without the 2 runs that read the answer** | **$3.54** | **$1.09** | **21.3** | **5.4** |

All hidden tests passing: A 0/18, B 4/18 as published; A 0/17, B 2/16 without leaked runs. Regressions in the existing suite: 0 in both. A followed the rule in
every run (2-4 Sonnet units, 2-7 Opus verifiers, few main-thread edits); Sonnet was $0.67 of A's $3.54.
A's two losses are interface/spec choices made once and made the same way in all 3 reps: pastore's
`prune_run_dirs` argument order, and torra's "drop bash's `bash: -c:` prefix". On torra B got it right 2 of 3 times; on pastore no clean
run of any arm got it right, and B's 2 correct runs read the reference.
Notional cost total $83 (subscription, not billed per run). n = 3 per cell: the ties are ties; the cost and
time gaps are large and consistent.

Harness leak (found 2026-12-18): task repos kept `main`, so the reference commit was reachable, and the real repos
were readable; concurrent runs also shared `/tmp/pytest-of-<user>`, whose folder names show hidden test names. 6
of 141 replay runs across the studies used the answer. With them removed, A 73% vs B 76% is roughly a tie; the
cost and time gaps hold. See `AUDIT-leak-2026-12-18.md`.

Harness incident: an OAuth refresh in one arm replaced the symlinked `.credentials.json` with a file and rotated
the refresh token, so 8 B runs failed to authenticate; they were deleted and re-run alone (`rerun_b.sh`).
Next time copy credentials per arm, never symlink, and run arms from one token holder.

Deleted 2026-11-23: `runs/*/repo`, `ref/`, `runs-pilot/*/repo` and `lookup/tree` (about 2.2 GB). `analyze.py` counts lines from each run's `diff.patch`; `bench.py` re-clones on demand, and `lookup/tree` is a copy of pruvera's v2 fixture tree with the research agent set to the live Paramo config.

## Arm C: the revised rule, 2026-11-20 (`armc.sh`, `analyze.py`)

Arm C is `home/C`: CLAUDE.md is the revised rule (system-library 5bc41c6, "do the work yourself; delegate reads,
not decisions"), with no extra prompt sentence. Same 6 tasks x 3 reps, four runs at a time, sole holder of the
OAuth token (credentials copied from `home/B`, so A and B's copies are now stale).

| Arm | Hidden pass | All hidden pass | Regressions | Cost/run | Min/run |
|---|---|---|---|---|---|
| A (old rule, asked to orchestrate) | 73.1% | 0/18 | 0 | $3.54 | 21.3 |
| B (no rule) | 85.0% | 4/18 | 0 | $1.09 | 5.4 |
| C (revised rule) | 83.7% (75.0%, 1/16 without C-1 and C-3, which read the answer) | 3/18 | 0 | $1.16 | 5.9 |

C matches B: no Agent calls, the same per-task scores within one run's noise, and cost within 10%, time about 11% higher [corrected 2026-12-23: said "cost and time within 10%"].
On pastore-retention C-1 and C-3 read the reference; clean C-2 scored 21% vs A 19%. On torra-shell-syntax C kept the `bash: -c:` prefix in 2 of 3
runs vs B's 1 of 3 (same test, `test_invalid_bash_is_reported_in_bashs_own_words`): the "pin the interface to
the request" step did not measurably help. Verdict: the revised rule costs nothing against the native harness
and removes the orchestration cost and time penalty; the quality gap with A was mostly the leak; it adds no
quality gain these tasks can detect. Total notional cost $20.97.

## Lookup benchmark, 2026-11-20 (`lookup/`)

Does delegating a lookup pay? 33 exact-fact questions from pruvera's research-screen oracles on the Paramo v2
fixture (seed 20261147, minus the 2 questions shared with seeds 20261031/20261249 that the local agent's prompt
was tuned on; 4-5 per template, all 7 templates), graded by pruvera's own grader (`ANSWER:` line, exact match).
Headless Opus 5.5, `home/C` with the "Additional models" lookup rule removed (arm C's file is `CLAUDE.armC.md`),
one run per question per arm. The fixture copy's research agent was set to the live Paramo config
(`qwen3.6:27b-64k`, temperature 0, live prompt); the fixture had pinned `gpt-oss:20b-64k`.

| Arm | Exact | Cost/q | Of which subagent | Median s | p90 s |
|---|---|---|---|---|---|
| N: native (Opus searches itself) | 33/33 | $0.297 | — | 6 | 8 |
| L: local research agent first, then confirm | 32/33 | $0.307 | $0 (GPU) | 24 | 34 |
| S: one Sonnet `Explore`, then confirm | 33/33 | $0.358 | $0.043 | 12 | 20 |
| H: one Haiku `Explore`, then confirm | 33/33 | $0.315 | $0.003 | 13 | 17 |

Every arm used its strategy in 33/33 runs; native never delegated. All arms are at the ceiling, so accuracy
does not separate them. Delegation never lowered Opus's own spend (N $0.297, L $0.307, S $0.315, H $0.313): Opus
still reads the answer and confirms the citation, so the delegate's cost and time are added, not substituted.
The local agent added about 4x the wall time (the GPU was shared during the run). L's one miss was Opus's
own: the local agent answered correctly, and Opus's confirming search added a test file that only names the
module in a docstring. Haiku matched Sonnet at about 1/15 of its subagent cost. Not measured: whether
delegating a *sweeping* read protects a long session's context; these are single fresh-session lookups.
Notional cost $42.

## Effort levels, 2026-11-23/24 (`effort/`, full write-up in `effort/RESULTS.md`)

Headless `claude -p` runs Opus 5.5 at `medium` by default: every A, B, C and lookup transcript records
`"perTurnEffort":"medium"`. The owner's desktop Opus sessions mostly run at `high` (101 of the last 400 transcripts)
or `xhigh` (47). Set it with `--effort`, `CLAUDE_CODE_EFFORT_LEVEL` or `effortLevel`.

Native harness (`home/C`, CLI 2.1.330), stopped at a quarter of the plan on the owner's call. n = 1 per cell; the
averages below cover the 4 tasks run at all three levels.

| Level | Hidden pass | All hidden pass | Regressions | Cost/run | Min/run |
|---|---|---|---|---|---|
| medium | 67.5% | 0/4 | 0 | $0.90 | 6.8 |
| high | 67.1% [corrected 2026-12-23: was 67.0%, from rounded cells] | 0/4 | 0 | $1.16 | 7.2 [was 7.3] |
| xhigh | 70.3% | 0/4 | 0 | $2.63 | 11.3 |

All three levels failed the same spec/interface tests (pastore's `prune_run_dirs` signature, torra's `bash: -c:`
prefix). Higher effort raised cost 1.3x (high) and 2.9x (xhigh) with no measurable gain. Verdict: leave headless
at the `medium` default. For interactive work prefer `high`/`medium` over `xhigh` on well-specified changes.

pastore-retention scored 14-21% at every level, the same as clean B and C runs; the published 71-74% came from
runs that read the answer (`AUDIT-leak-2026-12-18.md`). The first attempt hit the 5-hour usage limit;
its 5 bad runs are in `effort/runs-ratelimited/`. Notional cost about $25.

## Step 4 on large changes, 2026-11-23/24 (`large/`, full write-up in `large/RESULTS.md`)

Step 4 of the revised rule (split into Sonnet units only when the work outgrows one context, interfaces fixed in a
plan doc first, each unit in its own worktree, one fresh-Opus check of the integrated diff) had never been
measured. Three larger replayed commits: torra 7b7f10d (23 source files, ~10 areas), pastore 2225118 (11 files, 2
new modules), pastore 9ae6e6c (8 files, 13 fixes). Every test file each commit touches is hidden. Arms from `home/C`:
N native, S with an owner sentence asking for step 4. 1 rep each, Opus 5.5 headless.

| Arm | Hidden pass (collection errors tolerated) | Target (new/edited tests) | Regressions | Cost/run | Min/run |
|---|---|---|---|---|---|
| N | 64.5% | 20.6% | 0 | $4.59 | 13.7 |
| S | 63.9% | 19.8% | 0 | $5.92 | 32.7 |

S followed step 4 in all 3 runs (plan doc, 3-5 Sonnet worktree units, exactly one Opus verifier) and scored at or
below N on every task, at 1.3x the cost and 2.4x the time. Its one traceable loss (pastore 9ae6e6c, 7 tests) was a
callback signature its plan doc fixed and every unit inherited, and the verifier missed: the same mode as old arm A.
Verdict: keep one Opus context for anything that fits, however many files or areas it spans; drop "many files
across independent areas" as a split trigger. The "outgrows one context" half is still untested.
Harness flaw found: `bench.py` `task_prompt` shows a parenthesised import as `from x import (`, so names
in new modules never reach the agent (both arms of pastore 2225118 scored 0 on its two new-module test files). Earlier prompts with a truncated
import: torra-preview (1), torra-read-memory (3).
Notional cost $31.51, plus $3.64 for a run voided by the usage limit.

## "Before you ACT": local model for mechanical edits, 2026-11-23/24 (`devstral/`, full write-up in `devstral/RESULTS.md`)

Does handing a mechanical edit repeated across files to the on-disk local model (devstral-small-2:24b via opencode,
exactly as the `local-model-subagent` skill says) pay? 4 replayed commits, each the same small edit across 5-29 files:
torra 955e8b9 (`StrEnum`), c162ecf (executor IP scrub), 292d680 (path scrub), and pastore 5bd050a (fucone to pastore
rename). Graded by checks that pass on the reference and fail on its parent, the full suite, and pastore's 11 test
files as hidden tests. From `home/C`: S, Opus makes every edit itself; D, Opus hands each file's edit to devstral as
literal before/after text and checks it. 3 reps each.

| Arm | Correct | Opus cost/run | Min/run | GPU s/run | devstral input tokens/run |
|---|---|---|---|---|---|
| S | 12/12 | $0.36 | 1.9 | 0 | 0 |
| D | 11/12 | $0.94 | 11.7 | 241 | 866k |

D was more expensive and slower on every task, and never more correct. S did each task with scripted `sed`/Python
replaces from Bash, whose Opus cost barely grows with the file count. D replaced that with a driver script, per-file prompts,
reading devstral's traces, and repairs (stray indentation, "done" with nothing edited). D's one miss (doc-ip
D-3) was Opus's own: after devstral failed the test files twice, Opus redid them by hand and missed the real SSH
user in `tests/test_gates.py`. Verdict: at this scale the rule's premise fails, because Opus's cheapest path for a
mechanical edit is one scripted replace, not N delegated reads. Untested: hundreds of files, or edits that cannot be
scripted. One D run used `pkill -f "opencode run --agent build"`, which would kill other sessions' opencode jobs.
Notional cost $15.50; about 48 GPU minutes. Two runs voided by the 5-hour usage limit are in `devstral/runs-aborted/`.

## Arms D/E: Sonnet 4.6, single vs orchestrated (pre-registered 2026-12-10; result 2026-12-11: no detectable difference, mean -3.7 pts, 1.6x cost)

Design, decision rule and cost estimate: `sonnet46/PREREG.md`. Run with `sonnet46/run.sh pilot`, then `E`, then `D`.

## Arms H/C: a new repo from a spec, hybrid local agents vs Opus alone (pre-registered 2026-12-16; result 2026-12-19: keep on C)

Plan, decision rule, amendments and results: `newrepo/PLAN.md`; runs in `newrepo/runs/`, voided runs in
`newrepo/runs-void/`. Its H and C are not the older arms of those letters. Task: build `logq` (a log query CLI, 7
modules) from a written spec, graded by 100 hidden acceptance tests. Arm C: Opus alone. Arm H: Opus writes the
tests and briefs, and the routed local opencode agents write the code and make the commits.

| Arm | Valid runs | Hidden pass | Cost/run (median) | Min/run (median) | GPU h/run |
|---|---|---|---|---|---|
| C | 5 of 5 | 100% (5/5 all-pass) | $1.45 | 4.5 | 0 |
| H | 1 PASS + 3 REVIEW of 6 attempts | 100% (4/4 all-pass) | $2.85 | 84 | 1.07-1.26 |

Verdict under the pre-registered rule: **keep on C**, with or without the three REVIEW runs (two are a `check.py`
false positive, one is Opus amending two commit messages after the git agent refused). H failed every rule. Quality tied
at the ceiling on mean pass (100%) but failed rule 1's count of runs passing every hidden test, H 4 vs C 5
(`newrepo/PLAN.md`, corrected 2026-12-21); the others: about 2x the paid cost (the rule needed 0.5x), about 19x the wall time, 1.1-1.3 GPU h
per run, and the study's only protocol failures. The `tested-edit` agent listed directories outside the repo twice;
the mask held both times, and both runs were voided. The `edit` agent tried to write `/.gitignore`. One run was
OOM-killed by runaway local-agent code. Gate 2's early-stop test had already shown H could not reach 0.5x C;
the owner continued anyway. Notional cost about $26 (pilot $4.16 + continuation $22.02); GPU 6.9 h.
