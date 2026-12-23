# Sonnet 4.6: does orchestration help an older model? (pre-registration, 2026-12-10)

Written before any D/E run. Changing the hypothesis, metric or decision rule after seeing results voids
the claim; record any change below with its date and reason.

## Question

The 2026-11-19/20 benchmark (README) found orchestration lost on Opus 5.5: 73% hidden-test pass vs 85%
single, at 3.2x cost. [Corrected 2026-12-21: the leak audit (`../AUDIT-leak-2026-12-18.md`) puts it at
73.2% vs 75.5%, a rough tie, once runs that read the answer are removed; the 3.2x cost stands. This
pre-registration was written with the pre-audit figure and is otherwise unchanged.] Published work (arXiv 2611.33893) reports the subagent gain shrinking with each
model generation. Does orchestration help Sonnet 4.6, an older model, on the same tasks?

## Design

- Tasks, reps, grading: the same 6 replayed commits x 3 reps, hidden tests, as arms A/B/C.
- Arm **E** (single): Sonnet 4.6 (`claude-sonnet-4-6`), `CLAUDE.E.md` = arm B's file with the subagent
  sentence corrected.
- Arm **D** (orchestrated): Sonnet 4.6, `CLAUDE.D.md` = E plus arm A's orchestrate section with every
  model the same (subagents and verifiers inherit Sonnet 4.6), plus the one-sentence owner request A had.
- Subagents pinned with `CLAUDE_CODE_SUBAGENT_MODEL=claude-sonnet-4-6` (bench.py `ARM_MODEL`).
- One arm at a time (E, then D), four runs at a time; credentials copied fresh per arm (`setup.sh`).
- Harness: today's Claude Code, not the one Sonnet 4.6 originally shipped with. Every claim says so.

## Protocol check (`check.py`, before any analysis)

Every run billed only `claude-sonnet-4-6`, and every D run made >= 2 Agent calls. A failing run is
excluded and re-run, never analyzed. Pilot first (`run.sh pilot`: one task, both arms); stop if it fails.

## Primary metric and analysis

Hidden-test pass rate per run; per task, the mean over 3 reps; the D minus E difference per task (paired
by task, n = 6). Report the mean difference, every per-task difference, and a paired Bayesian interval
(`bayes_evals`, Bowyer et al. arXiv 2503.01747), not a CLT interval: n is far below where CLT holds.
Secondary: all-hidden-pass count, regressions, cost per run, wall time.

## Decision rule (fixed now)

- **"Orchestration helped Sonnet 4.6 on this benchmark"** only if the mean D-E difference is > +7 points
  (the rerun noise reported in 2611.33893) **and** D >= E on at least 4 of 6 tasks.
- **"Orchestration hurt"** if the mean difference is < -7 points and D <= E on at least 4 of 6 tasks.
- Anything else: **"no detectable difference at n = 6"**. Never "no effect".
- Either way, n = 6 tasks is directional; a significance claim needs ~26 tasks (estimate from the A-B
  per-task spread, sd 20.8 points). [Correction 2026-12-23: that spread predates the leak correction; the corrected sd is 7.4 points, so the 26 no longer holds.]

## Cost and time estimate (pilot replaces these with measured numbers)

Opus 5.5 runs cost $1.09 single / $3.54 orchestrated. Sonnet 4.6 is cheaper per token but may take more
turns: estimate $0.30-1.00 per E run and $1-3 per D run, so **about $25-70 notional for 36 runs**,
under the subscription. Wall time: E about 1 hour, D about 2-3 hours at four runs at a time.
Per-run cap stays $20 (`BUDGET_USD`). Pilot: 2 runs, about $1-4.

## Pilot, 2026-12-10 (torra-path-warnings rep 1; n = 1 per arm, no verdict)

| Arm | Hidden pass | Regressions | Cost | Wall | Turns | Agent calls |
|---|---|---|---|---|---|---|
| E single | 33/42 (79%) | 1 | $3.92 | 19.7 min | 83 | 0 |
| D orchestrated | 35/42 (83%) | 0 | $3.77 | 23.4 min | 44 | 3 units, 0 verifiers |
| (B, Opus 5.5, same task rep 1) | 39/42 (93%) | 0 | $1.20 | 6.2 min | 27 | |

Protocol: PASS (both runs billed only `claude-sonnet-4-6`). Measured cost replaces the estimate: about
**$3.85 per run, so about $130 more for the remaining 34 runs**, and about 20-25 min per run.

## Amendments (before the full run)

- 2026-12-10, `check.py`: the first version counted the text `"name":"Agent"` in transcripts, which
  overcounts (it reported 6 and 3 calls for runs that made 3 and 0). It now counts Agent `tool_use`
  blocks and reports verifier-like calls separately. The >= 2 rule is unchanged.
- 2026-12-10, open: D dispatched units but skipped the per-unit verifier the rule asks for. Owner to
  decide before the full run whether D is analyzed as the model followed the rule (verifier use reported)
  or runs without a verifier are excluded and re-run.
- 2026-12-11, before any full-run result: the owner chose the full run for Sonnet 4.6 only (D/E). D runs
  count as the model followed the rule; verifier calls are reported (`check.py`), not required. The
  paired interval is a Bayesian bootstrap over tasks (`decide.py`, Dirichlet weights, 20,000 draws)
  instead of `bayes_evals`, which is not installed; the decision rule is unchanged and `decide.py`
  applies it as written above. D's pilot run (rep 1 of torra-path-warnings, with the wait sentence)
  and E's pilot run count as rep 1 of that task.
- 2026-12-11, after the first D pass and before any analysis: 9 of 18 D runs failed the protocol check.
  Seven (rep 3 of every task, and pruvera-retention rep 2) hit the subscription's 5-hour limit and billed
  nothing. Two, pastore-retention reps 1 and 2, finished but made 0 and 1 Agent calls: Sonnet 4.6 chose to
  do that task itself. As the rule says, all 9 are excluded (moved to `runs-void/`, with their transcripts)
  and re-run once. The decision rule is unchanged. A pastore-retention run that skips orchestration again
  is reported here, not re-run without limit.
- 2026-12-11, before running `decide.py`, though per-run scores had been seen in `bench.py summary`: three
  more D runs (reps 2 of torra-path-warnings, torra-preview, torra-read-memory) had also been cut off by
  the usage limit mid-run. They billed tokens, so the model check passed them. `check.py` now also
  rejects any run whose agent errored (`is_error`), and these three are voided and re-run like the rest.
  No E run errored. pastore-retention D rep 3's re-run again made 0 Agent calls: per the amendment
  above it is reported, not re-run, and excluded, so that task's D mean is over 2 reps.
- 2026-12-11, process note: the first re-run of those three was cut off by the usage limit again
  (`runs-void/*-D-2-limit2`). A follow-up script then ran `decide.py` on data that failed the protocol
  check, against the rule above; its output (mean -13.6, "hurt") is void and is not the result. The
  three were re-run a third time after the limit reset and the pruvera M2 final ended.

## Pilot 2, 2026-12-10: Opus 4.6 (F/G) and Sonnet 5.5 (H/I), same task, rep 1

Owner extended the pilot to two more models; arms F/H orchestrated, G/I single, same rules as D/E.

| Arm | Hidden pass | Cost | Wall | Turns | Agent calls | Valid |
|---|---|---|---|---|---|---|
| G Opus 4.6 single | 21/42 (50%) | $5.15 | 11.3 min | 86 | 0 | yes |
| F Opus 4.6 orchestrated | (0/1: tests could not import) | $4.68 | 6.3 min | | 9 | **no**: ended its turn with "Unit 1 still running its tests. Waiting." In headless `-p` mode the run stops there, so a background subagent's work was cut off. Harness artifact, not a quality result. |
| I Sonnet 5.5 single | 40/42 (95%) | $0.37 | 5.7 min | 13 | 0 | yes |
| H Sonnet 5.5 orchestrated | none | $0 | 0.5 s | | 0 | **no**: "OAuth session expired and could not be refreshed" |

**Harness incident (H):** each arm home gets a copy of the real `~/.claude/.credentials.json`. Running arms
in turn, each one refreshed the OAuth token and rotated the refresh token, invalidating every other copy,
**including the owner's real CLI login** (verified: `claude -p` from the real home now fails to
authenticate). Copying credentials per arm is not enough; the README's 2026-11-19 lesson was incomplete.

Fixes needed before any re-run (owner's call):
1. Auth: owner logs in again; then either use an API key for the benchmark (no OAuth rotation, billed per
   token) or chain the token (each arm copies from the last arm that refreshed, never from the real home,
   and the real home is re-logged-in afterwards).
2. Headless early exit: tell orchestrated arms to wait for every subagent's result before finishing, and
   re-run D with the same sentence so D, F and H stay comparable.

## Pilot 3, 2026-12-10: orchestrated arms re-run with both fixes

Fixes applied: the owner logged the CLI in again (access token 8.0 h, so no copy needed a refresh;
`setup.sh` now refuses under 3 h), and the orchestrated suffix now says the run ends when the turn ends,
so wait for every subagent. The superseded D, F and H pilot runs are kept in `runs-void/`. Protocol PASS
on all six arms; the owner's real CLI login still authenticated afterwards.

Same task (torra-path-warnings), rep 1. One run per cell: directional only, rerun noise is about 7 points.

| Model | Orchestrated | Single | Difference | Cost orch / single | Agent calls (verifier) |
|---|---|---|---|---|---|
| Sonnet 4.6 | 36/42 (86%) | 33/42 (79%), 1 regression | +7 pts | $3.90 / $3.92 (1.0x) | 3 (1) |
| Opus 4.6 | 20/42 (48%) | 21/42 (50%) | -2 pts | $6.14 / $5.15 (1.2x) | 8 (4) |
| Sonnet 5.5 | 40/42 (95%) | 40/42 (95%) | 0 | $1.23 / $0.37 (3.3x) | 6 (2) |
| Opus 5.5 (arms A/B, 3-rep mean) | 94% | 94% | 0 | $3.61 / $1.26 (2.9x) | |

Reading: the oldest model gained at no extra cost; the newer ones gained nothing and paid 1.2-3.3x. That
matches the hypothesis, but one task and one rep cannot separate +7 points from noise.

## Results (2026-12-11)

Protocol: PASS (18 E runs, 17 D runs; pastore-retention D rep 3 excluded as above). `decide.py`:

| Task | D orchestrated | E single | D-E |
|---|---|---|---|
| pastore-retention | 14% (n=2) | 38% | -23.8 pts |
| pruvera-retention | 64% | 64% | +0.2 |
| torra-path-warnings | 80% | 78% | +2.4 |
| torra-preview | 83% | 84% | -1.1 |
| torra-read-memory | 94% | 94% | -0.2 |
| torra-shell-syntax | 75% | 75% | 0.0 |

Mean D-E **-3.7 points**; 95% Bayesian bootstrap **[-12.2, +0.4]**; P(mean > 0) = 0.06; D >= E on 3/6,
D <= E on 4/6. **Verdict: no detectable difference at n = 6.** Orchestration did not help Sonnet 4.6 on
this benchmark; the direction leans negative, driven by one task (pastore-retention), where Sonnet 4.6
also twice declined to orchestrate.

Secondary: mean cost $3.27 (D) vs $1.99 (E) per run, 1.6x; mean wall 15.9 vs 10.7 min; regressions 4 vs
3; no run in either arm passed every hidden test. Harness: today's Claude Code, not the one Sonnet 4.6
shipped with.

Reading with arms A/B (Opus 5.5, orchestration -12 points at 3.2x cost [pre-audit; -2.3 points after the 2026-12-18 leak audit]) and pilot 3 (one run each:
Opus 4.6 -2, Sonnet 5.5 0): no model tested gained from orchestration. The hypothesis that it helped
older models is not supported here; n = 6 cannot rule out a small effect either way (~26 tasks needed) [correction 2026-12-23: that estimate no longer holds, see the decision rule].
