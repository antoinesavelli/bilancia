# bilancia: does splitting coding work across models pay?

**In eight studies on three public repositories, splitting coding work across models (Claude subagents, local
models) did not beat one model working alone, usually Opus 5.5, in any study that finished the comparison.
Where quality tied, the split cost more paid spend and more wall time.**

Six of the eight replay real commits; one is a lookup benchmark and one builds a tool from a spec. Two more
studies, Arm C and Effort, test a rule and a setting, not a split. Of the eight, two stopped early: permode at
a two-task pilot, and cascade at a probe of the local model alone, before any comparison with Opus. The samples
are small (see Limits).

Studies run 2026-11-19 to 2026-12-21. Paths are relative to the repository root.

Companion project: [pruvera](https://github.com/antoinesavelli/pruvera).

## Why this exists

A common rule for coding agents says: let a strong model plan, hand the units to cheaper models, and have a
fresh strong context verify the result. The owner's own agent rules said this. Before any controlled run, the
owner's session logs (1,493 sessions) pointed the other way: sessions that delegated used more Opus output,
not less, and Opus verifier output outweighed the Sonnet work it checked. That is a correlation in uncontrolled
data. These studies test the rule on controlled replays.

Most results are null or negative. They are the point: each one is a setup that did not pay on this workload.

## Method

- **Tasks.** A replayed commit is a task: the agent gets the parent commit and the commit message, and the
  commit's own tests, hidden from the agent, are the grade. Commits come from the owner's public repositories
  torra, pastore and pruvera (github.com/antoinesavelli). One study builds a new tool from a written spec,
  graded by 100 hidden acceptance tests.
- **Agent.** Claude Code headless (`claude -p`), Opus 5.5 unless stated, `bypassPermissions`, effort `medium`
  (the headless default) unless stated. Arms differ by a rule file, an added owner instruction in the prompt,
  or both.
- **Pre-registration.** The four later studies (Sonnet 4.6, newrepo, permode, cascade) wrote the question,
  metrics, decision rule and stop rule before any run. Later changes are dated amendments that say whether
  results had been seen; one gap is noted under cascade. The six earlier studies fixed tasks, arms and grading
  before their runs, but had no written decision rule: read them as measurements, not tests. This repository
  was first published on 2026-12-21 as one commit, after the studies ended, so its history cannot confirm those
  dates.
- **Frozen inputs.** In newrepo, permode and cascade, prompts, tasks, hidden tests and arm rule files are
  frozen by sha256 at an owner gate; permode and cascade also freeze their harness scripts. newrepo's scripts
  were not frozen, and two were changed after its pilot (its plan records this). A directory hash is sha256
  over each file's sorted relative path, a NUL, its bytes and a NUL. A change to the local-model routing pauses
  the driver. In this public copy 19 of the 39 frozen entries match, 10 differ and 10 are not published. Of the
  differing ones, most hold placeholders for private paths or lack a file left out here (hidden tests, a lock
  file); `permode/check.py` and `permode/analyze.py` were edited after permode's freeze and after its first
  pair's results were seen (amendments 12 and 13; only 12 records a new hash, which cascade's freeze uses).
  `permode/task/M2` matches once each task's hidden tests are restored from its commit.
- **Gates.** Phases are separated by owner decisions: approve the plan; approve the freeze and the pilot;
  apply the stop rule; read the verdict.
- **Void and re-run once.** In newrepo, permode and cascade, a protocol check runs before any analysis. A run
  is void if it billed an unexpected model, made a forbidden call (subagents, or the local agent in the solo
  arm), read a masked path, errored, or hit the usage limit. A void run is moved aside with its reason and
  re-run once. A second failure is reported and excluded, never re-run without limit.
- **Isolation.** The later replay studies build each task repo with `git archive <parent>` into a fresh one-commit
  repo, so the answer is unreachable, and run the agent inside bwrap with the source repos, the agent's home
  config and `/tmp` masked.
- **Leak audit.** The earlier harness leaked (see below). Every graded transcript was scanned and each hit
  checked by hand. The numbers here are corrected; where the original figure differs, both are given.
- **Cost.** Notional dollars: the `total_cost_usd` Claude Code reports per run, at list prices. The runs used
  a subscription and were not billed per run. Opus 5.5 rates fitted from 85 runs: $20 per million output
  tokens, $8 per million cache-write tokens, $0.20 per million cache-read tokens. Local GPU time comes from the
  gateway's per-request log, attributed to a run by process ancestry. Wall time comes from driver timestamps.
- **Statistics.** Per-task means over reps. Where a rule needs an interval: a Bayesian or cluster bootstrap
  over tasks (20,000 draws). In the later studies, "helped" or "hurt" needs a gap over 7 points, the rerun noise reported
  in arXiv 2611.33893. No result is labelled "no effect".

### The leak, and what it changed

Found 2026-12-18. The task repos kept the real repo's `main` branch, so the reference commit was reachable;
nothing stopped a run from reading the real repos; and concurrent runs shared one pytest temp folder whose
names showed hidden tests. Of 141 graded replay runs, 6 used the answer, 17 looked at history but saw nothing
useful, and 118 were clean. All 6 fall on two tasks. Correcting for them removed most of the first study's
quality gap; every cost and time finding held. newrepo, permode and cascade use the clean build, masks and a
hash freeze. Sonnet 4.6 used the earlier harness without a hash freeze; the audit found no run of it that used
the answer.

## Results at a glance

| Study | Question | n | Result |
|---|---|---|---|
| Controlled A/B | Opus plus Sonnet subagents and Opus verifiers vs Opus alone | 6 tasks x 3 reps x 2 arms | 73.2% vs 75.5% hidden pass (corrected); 3.3x cost, 4.0x time |
| Arm C | A revised rule ("do the work yourself") vs no rule | 6 x 3 | 75.0% vs 75.5%; cost within 10%, time about 11% higher |
| Lookup | Delegate a lookup (local, Sonnet or Haiku) vs search yourself | 33 questions x 4 arms | 32-33 of 33 in every arm; delegation never lowered Opus spend |
| Effort | `medium` vs `high` vs `xhigh` | 4 tasks x 1 | 67.5%, 67.1%, 70.3%; cost 1.0x, 1.3x, 2.9x |
| Large | Split an 8-23 file change into Sonnet worktree units vs one context | 3 tasks x 1 | 63.9% vs 64.5% of all tests, pooled; 1.3x cost, 2.4x time |
| Devstral | Hand mechanical edits to a local 24B model vs scripted replace | 4 tasks x 3 | 11/12 vs 12/12 correct; 2.6x Opus cost, 6.1x time |
| Sonnet 4.6 | Does orchestration help an older model? | 6 x 3 | -3.7 points, no detectable difference; 1.6x cost |
| newrepo | Opus plans and checks, local agents write a new repo | 1 task; 5 C, 4 H graded runs (3 H under review) | 100% in both; 1.97x cost (2.58x on the one H run not under review), about 19x time; keep on Opus alone |
| permode | Hand only test-proven feature work to a local agent | pilot, 2 tasks x 1 | D/N cost 1.17 (1.06 without the run under review); stopped by the owner at the pilot |
| cascade | Local agent first, scripted gate, Opus only on failure | probe, 8 tasks x 1, run twice | 1 of 8 passed the gate and was correct (2 needed), and no run of the second probe passed the protocol check; ended at the probe, never compared with Opus |

## The studies

### Controlled A/B, 2026-11-19/20

- **Question.** Does the "orchestrate" rule (Sonnet subagents do the units, fresh Opus verifies each) beat
  Opus working alone?
- **Arms.** A: the rule plus one sentence asking Opus to follow it. B: the native harness.
- **Tasks and n.** 6 replayed commits (pastore 1, torra 4, pruvera 1) x 3 reps per arm. Every reference
  commit passes 100% of its hidden tests.
- **Result.** Hidden-test pass rate: A 73.2%, B 75.5% with the runs that read the answer removed (73.1% vs
  85.0% as first reported). Runs passing every hidden test: A 0/17, B 2/16. Regressions: 0 in both. Cost per
  run $3.54 vs $1.09; minutes per run 21.3 vs 5.4. Sonnet was $0.67 of A's $3.54. Cost and time cover all 18
  runs per arm; with the runs that read the answer removed they are 3.2x and 4.2x as per-task means.
- **Verdict.** No detectable difference in quality (A minus B -2.3 points, 95% Bayesian bootstrap [-8.5, +1.4],
  6 tasks) at 3.3x the cost and 4.0x the time. One task, torra-shell-syntax, carries the gap: without it A is
  0.6 points ahead.
- **Where A lost.** Interface choices made once in the plan and inherited by every unit. On torra-shell-syntax
  every clean A run kept a prefix (`bash: -c:`) that only the hidden tests reject; the task text does not
  mention it. B dropped it in 2 of 3, but solo Opus kept it in 6 of 9 runs across the A/B, Arm C and effort
  studies, so this task does not show that splitting caused the loss. On pastore-retention no clean Opus run
  got the interface right (one Sonnet 4.6 run passed 10 of 14).
- **Limits.** n = 3 per cell; no written decision rule; leaky harness, corrected after the fact. The prompt cut
  off some import names on two tasks (torra-preview, torra-read-memory), in every arm.

### Arm C: the revised rule, 2026-11-20

- **Question.** Does the revised rule ("do the work yourself; delegate reads, not decisions") cost anything
  against no rule?
- **Arms and n.** C: the revised rule, no extra sentence. Same 6 tasks x 3 reps.
- **Result.** 75.0% vs B 75.5% (corrected; 83.7% as first reported); 1/16 runs passing every hidden test;
  $1.16 and 5.9 min per run vs $1.09 and 5.4. No subagent calls.
- **Verdict.** No detectable difference from the native harness, and the revised rule removes the cost and time
  penalty. It adds no quality gain these tasks can detect.
- **Limits.** As above.

### Lookup: delegate a read? 2026-11-20

- **Question.** Does handing an exact-fact lookup to a cheaper agent lower Opus's spend?
- **Arms.** N: Opus searches itself. L: the local research agent first, then Opus confirms. S: one Sonnet
  search subagent, then confirm. H: one Haiku search subagent, then confirm.
- **Tasks and n.** 33 questions on a fixture codebase (pruvera's v2 fixture), one run per question per arm,
  graded by exact match. Not leaky: the fixture has no reference commit.
- **Result.** Exact: N 33/33, L 32/33, S 33/33, H 33/33. Opus's own spend per question: N $0.297, L $0.307,
  S $0.315, H $0.313. Median seconds: 6, 24, 12, 13. L's one miss was Opus's confirming search, not the local
  answer.
- **Verdict.** Delegation never lowered Opus's spend: Opus still reads and confirms the answer, so the
  delegate's cost and time are added, not substituted.
- **Limits.** All arms at the ceiling, so accuracy cannot separate them. Single fresh-session lookups only;
  whether delegating a sweeping read protects a long session's context is untested.

### Effort level, 2026-11-23/24

- **Question.** Does a higher effort level pay on these tasks?
- **Arms and n.** `medium`, `high`, `xhigh`, native harness. Planned 6 tasks x 3 levels x 3 reps; stopped at
  a quarter by the owner: 14 graded runs, n = 1 per cell. Averages cover the 4 tasks run at all 3 levels.
- **Result.** Hidden pass 67.5%, 67.1%, 70.3%; cost per run $0.90, $1.16, $2.63 (1.0x, 1.3x, 2.9x); minutes
  11.3 at `xhigh` vs 6.8 at `medium`. Every level failed the same interface tests.
- **Verdict.** Keep headless runs at `medium`. Thinking longer did not change a spec reading.
- **Limits.** n = 1 per cell: a gain under about 10 points is invisible. Long, ambiguous or debugging-heavy
  work is untested.

### Large changes: split or not? 2026-11-23/24

- **Question.** Does the rule's "split into units" step pay on larger changes?
- **Arms.** N: Opus alone. S: one owner sentence asking for the split (plan doc, 3-5 Sonnet units each in its
  own git worktree, one fresh Opus check of the integrated diff).
- **Tasks and n.** 3 commits: torra 7b7f10d (23 source files, about 10 areas), pastore 2225118 (11 files, 2
  new modules), pastore 9ae6e6c (8 files, 13 fixes). 1 rep per arm.
- **Result.** Pooled over all tests: hidden pass 64.5% vs 63.9%, target tests 20.6% vs 19.8%. As per-task
  means: 72.6% vs 70.7% and 45.2% vs 42.0%. 0 regressions; $13.75 vs $17.75 in total; 42 vs 98 minutes. S
  scored at or below N on every task, by 1-7 tests.
- **Verdict.** Keep one context for anything that fits, however many files or areas. S's one traceable loss
  (7 tests) was a callback signature its plan fixed, every unit inherited, and the single verifier missed.
- **Limits.** n = 1 per cell, 3 tasks. No change came near outgrowing one context, the other half of the
  rule's trigger. A prompt flaw hid the names in parenthesised imports from both arms on one task.

### Devstral: local model for mechanical edits, 2026-11-23/24

- **Question.** Does handing a repeated mechanical edit to the local model save paid tokens?
- **Arms.** S: Opus makes every edit itself. D: Opus hands each file's edit to devstral-small-2:24b as literal
  before-and-after text and checks it.
- **Tasks and n.** 4 commits, each one small edit across 5-29 files; 3 reps per arm. Graded by checks that
  pass on the reference and fail on the parent, plus the full suite.
- **Result.** Correct S 12/12, D 11/12. Opus cost per run $0.36 vs $0.94 (2.6x); minutes 1.9 vs 11.7 (6.1x); D
  also used about 4 GPU minutes per run. D was never cheaper, faster or more correct on any task.
- **Verdict.** Opus's cheapest path for a mechanical edit is one scripted replace; delegating turns one
  command into N prompts to write, wait on, read and check.
- **Limits.** D was told to make one local call per file, which sets part of its cost. Untested: hundreds of
  files, edits that cannot be scripted, long sessions.

### Sonnet 4.6: does orchestration help an older model? 2026-12-10/11 (pre-registered)

- **Question.** Published work reports the subagent gain shrinking with each model generation. Does
  orchestration help Sonnet 4.6?
- **Arms.** E: Sonnet 4.6 alone. D: Sonnet 4.6 with the orchestrate rule; every subagent also Sonnet 4.6.
- **Tasks and n.** The same 6 tasks x 3 reps. 18 E and 17 D runs valid.
- **Decision rule.** "Helped" only if the mean D-E gap is over +7 points and D >= E on at least 4 of 6
  tasks; "hurt" mirrors it; anything else is "no detectable difference at n = 6".
- **Result.** Mean D-E -3.7 points; 95% Bayesian bootstrap [-12.2, +0.4]; D >= E on 3 of 6 tasks. Cost per
  run $3.27 vs $1.99 (1.6x); minutes 15.9 vs 10.7. No run in either arm passed every hidden test.
- **Verdict.** No detectable difference at n = 6. The lean is negative, driven by one task (pastore-retention)
  and mostly by one strong solo run there (10 of 14); without that run the mean gap is -1.0. On that task three
  orchestration runs made too few subagent calls and were excluded.
- **Side pilot (one task, one run per cell, directional only).** Orchestrated minus single: Sonnet 4.6 +7
  points at 1.0x cost, Opus 4.6 -2 at 1.2x, Sonnet 5.5 0 at 3.3x.
- **Limits.** Six tasks are too few for a significance claim. (The pre-registration's estimate of about 26
  tasks used the A-B spread from before the leak correction and no longer holds.) Today's Claude Code, not the
  harness Sonnet 4.6 shipped with. D runs voided for the usage limit or for skipping orchestration were re-run,
  per the rule. Three needed a second re-run. A script once applied the decision rule to invalid data; that
  output (-13.6, "hurt") was voided. Of the results used, pastore-retention's D mean covers 2 reps.

### newrepo: a new repo from a spec, 2026-12-16/19 (pre-registered)

- **Question.** Can Opus planning and checking, with routed local agents writing the code and making the
  commits (arm H), build a small new repo as well as Opus alone (arm C), at a much lower paid cost? Writing
  whole modules is the best case left for delegation: the output is large compared with the brief.
- **Task and n.** `logq`, a log query CLI, 7 modules, from an empty repo holding only the spec; 100 hidden
  acceptance tests. 5 valid runs per arm planned.
- **Decision rule.** Route to H only if all five hold (in short; full text in `newrepo/PLAN.md`): quality
  non-inferior, with at least as many all-pass runs as C; H's median paid cost at most 0.5x C's and its
  costliest run at most C's median; no more flagged runs, and no write outside the run folder or unsafe
  command; median wall time at most 3x C's and 2 h with at most 1.5 GPU hours per run, and 5 valid runs per
  arm.
- **Result.** Every graded run of both arms passed 100/100. C: median $1.45 and 4.5 min, no GPU. H: 4 graded
  runs, median $2.85 (1.97x) and 84 min (about 19x), 1.07-1.26 GPU hours per run. H produced the study's only
  protocol failures: local agents tried to read or write outside the repo, and one run was killed by runaway
  local-agent code. Rules 2-5 failed; rule 1 failed formally because H had fewer valid all-pass runs (4 vs 5).
  Three of the 4 H runs are flagged REVIEW and were not ruled on; on the one PASS run alone the cost ratio is
  2.58x. The verdict is the same.
- **Verdict.** Keep on C. Study spend about $26 notional and 6.9 GPU hours.
- **Limits.** One task, at the ceiling, so quality cannot separate the arms. H also had to work test-first and
  ended with about 1.8 times as many tests, so 1.97x is the price of the whole H workflow, not of delegation
  alone.

### permode: one delegated mode at a time, 2026-12-18/19 (pre-registered)

- **Question.** When Opus hands only test-proven feature work (mode M2) to the routed local agent and does the
  rest itself (D), does Opus's cost per correct task fall against Opus alone (N)?
- **What was known first.** In 22 native runs, non-test source code was a median 25% of Opus output tokens, so
  removing all of it at zero overhead would cut a median of about 10% of a run's cost (about 15% at the 2.35
  characters per token measured in one newrepo run).
- **Tasks and n.** 8 frozen M2 tasks from pastore and torra, none used before; pilot = 2 tasks x 1 rep.
- **Decision rule.** Route only if D's cost per correct task is at most 0.85x N's, correctness holds, and wall
  and GPU limits hold. Stop at the pilot if D's summed cost is at least 1.25x N's, or D is 0/2 where N is 2/2.
- **Result.** Pilot: N $1.97, D $2.29 over 2 pairs, each arm 1 of 2 correct: D/N 1.17. D took 15.5-15.8 min
  per run vs 3.6-4.7. One D run is under review (a hidden test's name appeared in its transcript; the
  evidence points to coincidence); without it, D/N is 1.06 over one pair.
- **Verdict.** None under the rule. The stop rule did not fire (1.17 is under 1.25). The owner stopped M2 at
  the pilot anyway, after the results, and recorded that departure: splitting each run's cost by phase put
  57-60% of D's cost before its first handoff, so D would sit near 0.95x N even with free verification.
- **Limits.** 2 pairs. The stop is the owner's decision, not the pre-registered rule.

### cascade: local first, Opus only on failure, 2026-12-19/21 (pre-registered)

- **Question.** If the whole task goes first to the local agent, a script accepts its result only when its
  checks pass, and otherwise the task goes to Opus alone, does Opus's cost per correct task fall without
  shipping wrong code no one checked? A second arm adds one cheap tool-less Opus review before acceptance.
- **Why this design.** permode showed Opus spends most of its cost reading the repo before any handoff. A
  saving needs Opus to stay out of the task entirely.
- **The gate (G).** Six scripted checks: full suite passes, lint and type checks add no finding, at least one
  new passing test, no test removed, no new suppression, and the diff stays in the repo and changes at least
  one source file. Run on the 8 reference commits before any task run, the amended G accepts 5 of 8: a correct
  answer can still be rejected.
- **Tasks and n.** permode's 8 M2 tasks. The probe runs the local agent once per task, with no Opus spend.
- **Stop rule.** End at the probe with "local can't carry M2 tasks" if fewer than 2 of 8 attempts pass G and
  are correct; with "gate unsafe" if 2 or more pass G and are wrong.
- **Probe 1 (2026-12-20).** 0 of 8 attempts passed G; 7 of 8 changed no file at all, so they failed the "new
  test" and "scope" checks (`3_new_test`, `6_scope`). Only 3 of 8 runs were protocol-valid: 3 ended with an
  opencode error, 2 referenced a masked path. The stop rule printed "local can't carry M2 tasks (probe)". Local
  GPU: 0.613 h over the 8 final runs (0.456 h over the 3 valid ones), 0.79 h with voided attempts.
- **The confound.** Found after probe 1 and recorded in amendment 32. No Ollama model in the opencode config
  had a context `limit`, so opencode's limit was 0 and its compaction never fired. Past 65,536 tokens Ollama
  dropped the oldest messages, the task prompt first, and the model server then returned "no user query found
  in messages" (the recorded cause of the 3 opencode errors, though one of them has no model request on record)
  or the run stopped at the length limit. This was reproduced against a fake OpenAI-compatible server: no
  limit, no compaction; with the limit, compaction. Probe 1 measured a misconfigured agent, not the local
  model.
- **Probe 2.** The owner approved adding the context limit to the live config (amendment 32, made after probe
  1's result was seen, and recorded as such). Tasks, prompt, gate and stop rule are unchanged; the frozen
  hashes stand. The small model that writes session titles also differed (gpt-oss:20b in probe 1, granite4.1:8b
  in probe 2). The plan says the routing gate stops for a change of the small model; it compares only with
  earlier runs in the same folder, and probe 1's had been moved out, so probe 2 ran with this change and no
  amendment records it. Probe 2's verdict replaces probe 1's for the gate decision; both are reported.

- **Probe 2 (2026-12-21).** With compaction working, runs went further: up to 49 minutes where probe 1's
  longest was 21. Two of 8 passed G. torra-5237e6e was correct. torra-8f9ddc9 passed G and every check the
  agent could see, and failed 1 of 234 hidden tests (a blank `TORRA_OLLAMA_HOST` must fall back to the default,
  which the task text does not state): a wrong answer the gate would have shipped. Of the other 6, 5 changed no
  file and 1 failed lint. The stop rule printed "local can't carry M2 tasks (probe)" again. Local GPU: 1.89 h
  over the 8 final runs; 2.95 h with re-runs (from the unpublished ledger).
- **Probe 2's protocol check, read after the result (amendment 33).** Every run failed the protocol check,
  mostly on a false positive the fix introduced: the check counted opencode's own compaction agent as an agent
  other than the one under test. Other failures were real: a masked path read (2 runs), an opencode error (1,
  so the fix did not end them all), and scheduled pruvera jobs overlapping 1 final run and 1 voided attempt.
  torra-5237e6e, the one correct run, also used opencode's `explore` agent, which the check forbids. Under the
  plan's item 17 (a run voided twice is excluded; fewer than 8 rows reads "incomplete") this probe is
  incomplete; the frozen script counts failed runs as rows and printed the stop label. No count of the runs as
  graded reaches the 2 that the rule needs. Counting every final run as valid, 1 of 8 passed G and was correct,
  below the 2 the rule needs, and 1 passed G and was wrong, below the 2 that would have flagged the gate as
  unsafe. Counting only runs whose sole fault was the compaction flag, it is 0 of 4.
- **Verdict.** Ended at the probe: the local agent did not carry these tasks in this setup, and no
  protocol-valid run of the working setup exists to measure it with. The K and KR arms, which would have spent
  Opus, never ran. Total spend: $0.04 Opus (one review smoke test), 3.74 GPU h over both probes.

- **Limits.** The gate rejects 3 of 8 correct reference commits, which caps how often a local result can be
  accepted. One local model (qwen3.8 27B, 64k context) at one quantization, one run per task. The protocol
  check was frozen before the compaction fix and was not changed after it.

## Earlier, uncontrolled work

- **Pilot, 2026-11-19.** 2 tasks, 1 rep, 4 runs. The orchestrate arm made zero subagent calls: the rule was
  in context and not followed. No verdict.
- **Session mining, 2026-11-19.** 1,493 of the owner's sessions. Among sessions matched by size, delegating
  sessions used more Opus, not less (large tercile: median Opus output 901k tokens vs 320k for solo sessions,
  plus 443k of Sonnet). No quality measure was possible from transcripts. The data are private.

## Limits

- **One developer's repos.** Three Python repositories by one owner, with strong test suites and precise commit
  messages. They were written with Claude (the task commits carry Claude co-author lines), so the reference
  answers may suit Claude models. Other codebases may differ.
- **Small n.** 1-5 reps per cell and 1-8 tasks per study. Most results are directional; only large, consistent
  gaps (cost and time here) carry weight.
- **Prices and models date fast.** Costs are notional Opus 5.5 list prices in late 2026. A price change, a new
  model or a new local model can move every ratio.
- **Unseeded runs.** Neither Claude Code nor opencode takes a seed; reps measure run-to-run noise, and a single
  run can differ by several points.
- **Single machine.** All runs ran on one workstation, with local models served by the owner's Ollama gateway
  on a shared GPU; local wall times include queueing.
- **Leaky early harness.** Corrected by audit, not re-run. Six early studies had no written decision rule.
- **Well-specified tasks.** The hidden tests are the commit's own; many failures are interface readings that
  no arm fixed.

## What this does not show

- That orchestration never pays. Untested: work that cannot fit one context, hundreds of files, edits a
  script cannot make, long sessions where context protection matters, vague or exploratory tasks.
- That local models are useless. On tested edits whose failing test is named in the task, the routed local
  model passed 35 of 36 in pruvera's final. These studies ask whether delegating lowers the paid model's
  spend, not whether the local model can code.
- Statistical significance. No study here has the n for it.
- Anything about other agents, other harnesses or other providers.

## Rerunning the analysis

```bash
python3 reproduce.py
```

This needs Python 3.11 or later (tested on 3.11, 3.12 and 3.13) and nothing else. It reruns the published
analyses from the files here and prints the A/B, Arm C, effort, large, devstral, Sonnet 4.6 and newrepo
results, with newrepo and the permode pilot shown both with and without the runs under review. The hash-frozen
permode and cascade scripts run unchanged in a temporary copy, and their output is compared with the published
text; compare the rest with the tables above.

- **Not published.** `result.json`, `diff.patch`, transcripts, ledgers, voided runs and the lookup study's
  grades are kept privately. These numbers therefore cannot be recomputed from here: lookup, session mining,
  the price fit, the 22-run cost ceiling, the phase split, the leak classes, and any total that includes voided
  runs. `compliance.py`, the `check.py` scripts, `newrepo/analyze.py`, `ceiling.py` and `phase_split.py` cannot
  run. Run the permode and cascade `decide.py` only through `reproduce.py`: alone they fail or print an empty
  result.
- **Re-grading a reference commit** needs git, uv and network access for the packages. Clone torra, pastore and
  pruvera into one folder, copy `pastore/policy.example.yaml` to `pastore/policy.yaml` (the real one is
  private), and in your copy of `tasks.json` replace `<storage>/corsu` with that folder's path. Then the first
  command should report 20 hidden tests passed and the second 14:

  ```bash
  python3 bench.py ref torra-shell-syntax
  python3 bench.py ref pastore-retention
  ```

- **Replaying a run** also needs Claude Code, git, uv, bwrap and systemd and, for local arms, opencode and
  Ollama. Words in angle brackets such as `<repos>` and `<storage>` replace private paths: set them to your own
  clones. 11 tests in `cascade/test_gate.py` need a clone of torra under `<repos>`.
- **Lost commits.** pruvera's history was rewritten after the studies. Task commit 63012d7 appears to be
  7cbeedb in the public repository (same subject, same five hidden test files).

## Files

`NUMBERS.md` maps every number above to its source. `RESULTS.md` is the studies' original running write-up
(bilancia's own README while the studies ran); `NUMBERS.md` cites it by line.
