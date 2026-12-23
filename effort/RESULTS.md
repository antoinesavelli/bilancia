# Effort benchmark, 2026-11-23/24

Question: Claude Code runs headless Opus 5.5 at some effort level by default. Would setting a different
level in settings pay off? Native harness only, with no orchestration sentence.

## Default and mechanism

- **Headless default: `medium`.** Every transcript of orchbench arms B and C (CLI 2.1.328) records
  `"perTurnEffort":"medium"`, and so does a no-flag `claude -p` smoke run on 2.1.330.
  `../home/C/.claude/projects/*smoke*` holds both smoke transcripts.
- **Interactive desktop sessions are not at the default.** In the owner's last 400 transcripts, Opus 5.5
  desktop sessions ran at `high` 101 times, `xhigh` 47 and `medium` 2 (the level picked in the app). All
  earlier orchbench results (A, B, C, lookup) were measured at `medium`, a level the owner rarely works at.
- **How to set it:** `claude --effort <low|medium|high|xhigh|max>`, the `CLAUDE_CODE_EFFORT_LEVEL` env var, or
  `effortLevel` in settings (CLI 2.1.330 help and strings). `CLAUDE_EFFORT` is output only: Claude Code exports
  it to hooks and Bash. `bench.py run TASK EFFORT REP` passes `--effort`. Every run's transcript records a
  single `perTurnEffort` equal to the level asked for.

## Method

`bench.py` and `analyze.py` are copies of the parent ones. HOME is `../home/C`, whose `CLAUDE.md` is the
lookup-benchmark variant of the revised rule, without the "Additional models" section. Runs used CLI 2.1.330,
the same tasks and grading, and 2 runs at a time.

Planned: 6 tasks x 3 levels x 3 reps. Stopped at a quarter on the owner's call (2026-11-24): 14 graded runs.
That is rep 1 of 4 tasks at all three levels, plus `torra-read-memory` at medium and high.
`pruvera-retention` was not run.

The first attempt hit the 5-hour usage limit (429 `usage_limit_reached`) on 2026-11-23. Its 5 failed or cut-off
runs are kept in `runs-ratelimited/` and not counted.

## Results (n = 1 per cell)

| Task | medium | high | xhigh | cost medium / high / xhigh | min medium / high / xhigh |
|---|---|---|---|---|---|
| pastore-retention | 14% | 14% | 21% | $1.00 / $0.83 / $1.96 | 12.7 / 12.4 / 6.8 |
| torra-path-warnings | 93% | 93% | 95% | $1.14 / $1.73 / $3.81 | 5.4 / 6.2 / 15.4 |
| torra-preview | 88% | 86% | 90% | $0.84 / $1.19 / $2.80 | 5.1 / 6.1 / 14.9 |
| torra-shell-syntax | 75% | 75% | 75% | $0.63 / $0.89 / $1.97 | 3.8 / 4.3 / 8.1 |
| torra-read-memory | 95% | 96% | not run | $1.55 / $1.87 | 7.3 / 6.9 |

Averages over the 4 tasks run at every level:

| Level | Hidden pass | All hidden pass | Regressions | Cost/run | Min/run | Cost vs medium |
|---|---|---|---|---|---|---|
| medium | 67.5% | 0/4 | 0 | $0.90 | 6.8 | 1.0x |
| high | 67.1% [corrected 2026-12-23: was 67.0%, from rounded cells] | 0/4 | 0 | $1.16 | 7.2 [was 7.3] | 1.3x |
| xhigh | 70.3% | 0/4 | 0 | $2.63 | 11.3 | 2.9x |

There were no Agent calls in any run and no regressions in any existing suite. Notional spend was about $25:
$22.20 on graded runs and $3.12 on the rate-limited ones.

## Reading

- **Higher effort bought nothing measurable on these tasks.** Every per-task gap is 2 points or less, except
  xhigh's +7 on pastore, which is one test. Each level failed the same tests:
  - **torra-shell-syntax:** all 3 kept bash's `bash: -c:` prefix.
  - **pastore-retention:** all 3 gave `prune_run_dirs` a `(runs_dir, now, keep)` signature instead of taking the
    state, the same interface miss arm A made.

  Those are spec and interface readings, and thinking longer did not change them.
- **Cost rises steeply:** high costs 1.3x medium, xhigh 2.9x medium and 1.7x the wall time.
- **pastore-retention: no drop (corrected 2026-12-21, from `../AUDIT-leak-2026-12-18.md`).** This file first said
  the task fell from 71-74% (B, C) to 14-21% here and blamed the harness. The 71-74% came from runs that read
  the answer; clean B and C score 14% and 21%, the same range as every effort level here, so nothing drifted.
- **Limits:** n = 1 per cell, so a gain under ~10 points is invisible. Tasks are well-specified 2-6 file changes.
  Long, ambiguous or debugging-heavy work, where extra thinking is more likely to pay, is untested.

## Recommendation

Don't set a higher effort level for headless runs: the `medium` default matched `high` and `xhigh` at the
lowest cost.

For interactive sessions the evidence points the other way from current habit. `xhigh`, used in about a third of
the owner's desktop Opus sessions, cost 2.9x for no measurable gain on this task shape. Prefer `high` or `medium`
there, and keep `xhigh` for hard, open-ended problems.

A settings-level `effortLevel` would override the desktop picker for every session. With n = 1 these data don't
justify pinning it; that's the owner's call. Settings and rules were not changed.
