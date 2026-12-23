# One mode at a time: does handing M2, M3 or M4 to its local agent lower Opus's own spend?

**Status (2026-12-18): Phase 0 answered (owner, in chat): M2's pilot only. Phase 1 and Phase A_M2 done (Gate A_M2
approved for the pilot only); Phase B_M2, the pilot, ran 2026-12-19: the stop rule does not stop M2 (see "Pilot result (M2)").
Gate B_M2, 2026-12-19: the owner stopped M2 at the pilot (amendment 15); M3 and M4 are not started. The follow-up is
`../cascade/PLAN.md`.**
Pre-registration: the question, metrics, decision rule and stop rule below are fixed before any run. A change
after a run result is seen voids the claim; record every change under Amendments with its date and reason.

## Question

For each of M2, M3 and M4 alone: when Opus hands only that mode's work to its routed opencode agent and does
everything else itself (arm D), does Opus's own cost per correct task fall, without losing correctness, against
Opus doing all the work itself (arm N)? The newrepo pilot mixed M1-M5 in one arm (`../newrepo/PLAN.md`), so no
mode has been measured alone. Earlier results: M5 lookups +3% Opus cost and 4x time (`../README.md`, lookup);
devstral mechanical edits 2.6x cost and 6x time (`../devstral/RESULTS.md`); newrepo H-1 $2.71 vs C-1 $1.45,
84 vs 5 min, both 100/100 [corrected 2026-12-21: $2.71 and 84 min are the voided pilot H-1; the results
table's H-1 re-run is $3.03 and 81.5 min, `../newrepo/PLAN.md`].

## What is already known (checked 2026-12-18, before any run)

| Finding | Evidence |
|---|---|
| Routing today: M1 `edit` granite4.1:8b; M2 `tested-edit` qwen3.8:27b-64k; M3 `build` (also opencode's global default) laguna-xs-2.1:q4_K_M-64k; M4 `git` gemma4:12b, bash only, commits allowed only as `git commit ... -- <paths>`, commit prompt live since 2026-12-18; M5 `research` qwen3.8:27b-64k, read-only shell; title model gpt-oss:20b | `~/.config/opencode/opencode.json`, `model-routing.yaml`, pruvera `docs/STATUS.md` (M4 pathspec, 48/48 scoped, about 20 GPU s per trial) |
| What each mode is for (pruvera decisions 37, 44, 49; `local-model-subagent` skill table): M2 a change a named test must prove (a feature added or restored), the caller runs the whole suite before accepting; M3 a fix for a defect that a named failing test already catches, the patch is a draft the caller reviews; M4 stage and commit named work in a shared tree, the caller checks `git log` and `git status` | same |
| **No live rule delegates these modes.** `CLAUDE_USER.md` says "do the work yourself"; doctrine "Before you ACT" says script it, the local model rarely pays; the skill offers the agents only for edits a script cannot make. So arm D tests a candidate rule, given as an owner sentence, as newrepo H was | `agents/CLAUDE_USER.md`, `AGENT_DOCTRINE.md` |
| H-1's extra $1.26 was output +$0.28, cache writes +$0.44, cache reads +$0.55. Opus 5.5 notional prices, fitted exactly from 85 recorded runs: $20/M output, $8/M cache write (1 h), $0.20/M cache read | `newrepo/runs/*/result.json`; transcript sums match `result.json` |
| **The ceiling is low.** In 22 native replay runs (arm C, 6 tasks x 3; `large/` N x 3; newrepo C-1), non-test source code is a median 25% of Opus output tokens, so removing all of it, at zero overhead, cuts at most a median **10%** of the run's cost (range 6-21%). Commits are about 300 output tokens and one turn: the M4 ceiling is about 1-2%, and a delegated commit needs the same brief plus at least one check turn | `permode/ceiling.py`, run over `home/C` and `home/NR` transcripts |
| **The replay harness leaked the answer.** `bench.py` clones keep branch `main`, so the reference commit is reachable (`git log --all`), and the real repos were readable. Run pastore-retention C-1 ran `git show 9da0beb` in the real pastore repo, read its own reference diff, and scored 14/14 | `runs/pastore-retention-D-1/repo` (`git branch`: `main`), `home/C` transcript |
| GPU per H-1 model: qwen3.8 (M2 plus 5 M5 steps) 3,627 s over 136 requests; gemma4:12b 111 s; laguna 34 s; granite 15 s; title model 234 s over 21 sessions (about 11 s each) | `newrepo/runs/H-1/grade.json` |
| H-1 failed the protocol check because the local model ran `ls -a` on the masked `newrepo/` ancestors. Another agent is analysing newrepo's Gate 2 now | `newrepo/runs/H-1/protocol.json` |

The study is still worth a pilot: the ceiling counts written code only. Under D, Opus might skip reading code it
would otherwise read; that saving is not measured, and is the only way D could beat the ceiling.

## Order: M2, then M3, then M4

| Order | Mode | Why here |
|---|---|---|
| 1 | M2 | The largest delegable share (whole features; 136 of H-1's 201 GPU requests). If D cannot win here, it is unlikely to win in M3 or M4, so the owner can stop after one gate |
| 2 | M3 | Fixes are a few lines, so a smaller ceiling, but D may skip the diagnostic reads |
| 3 | M4 | Ceiling about 1-2%: a cost win is not expected. Run as a pilot only, full set only if the pilot passes the stop rule. Last also lets the 2026-12-18 git prompt settle |

## Arms (both: the same frozen home, prompt base, model, effort and harness)

`claude -p --model claude-opus-5-5 --effort medium --permission-mode bypassPermissions --disallowedTools Agent
--max-budget-usd 10`, 2 h timeout, in a `bilancia.slice` scope (CPUWeight 400, MemoryMax 12G, no swap), inside
bwrap. Arm home `home/PM`: copies (never symlinks) of today's live `CLAUDE_USER.md`, `settings.json`, the live
skills (newrepo's `home/NR` copy of `local-model-subagent` is already stale), and a credential copy refreshed
before each pair and refused under 5 h of token life.

- **N:** the base prompt plus "This is the owner asking: do all the work yourself in this session; do not use
  opencode."
- **D:** the base prompt plus an owner sentence that overrides "do the work yourself" for that mode only: the
  mode's row of the skill table (agent, brief shape, the check before accepting), the call
  `timeout 900 opencode run --agent <agent> --dir <repo> --format json "<brief>" </dev/null`, one call at a
  time; every other kind of work, including lookups, literal edits and (outside M4) commits, done by Opus with
  no opencode; a unit the agent failed twice may be taken over and must be named; no `pkill -f`/`killall`.
  - M2 D: Opus writes or names the test that must prove the change, `tested-edit` writes the code, Opus runs
    the full suite and reads the diff.
  - M3 D: Opus hands the named failing test to `build`, reads the patch as a draft, runs the full suite.
  - M4 D: Opus does the code itself; every commit goes to `git` with the paths named; Opus checks
    `git log -1 --stat` and `git status`.

Each sub-study's two prompt files are frozen (sha256) at its Gate A.

## Tasks

All tasks are replayed commits from the owner's corsu repos (pastore, torra; pruvera only as an M2 fill, see
below). None of the 14 commits used by earlier bilancia studies is reused. **No pruvera set is used:** its
exploratory sets are Paramo-fixture issues the routed prompts were screened or tuned on (`tested-edit` on set r
and the M2-wide sets; the `git` prompt on `upgrade-m4`'s peer-staged and clean cases, 2026-12-18), and its
holdout and final sets are off limits (`split.EARLIER`, `seed.HAND_OVER`). No holdout file was opened for this
plan. A pruvera commit qualifies only if it touches nothing under `issues/`, `variants/`, `overlays/`,
`experiments/`, `results/`, `runs/` or `policy/`, and those trees are left out of its task repo.

**Task repo, every mode:** `git archive <parent>` into a fresh repo with one base commit and a fixed local git
identity, so the reference commit is unreachable; `uv sync` from the cache. Prompts use `bench.py`'s
`task_prompt` with the parenthesised-import fix (`../README.md`, "Step 4").

| Mode | Candidate rule (pool today) | What the agent gets | Correct when |
|---|---|---|---|
| M2 | A `feat` commit, 2-8 files, 15-400 added source lines, adding at least one test function; no other commit in its repo's last 3 picked (pool: pastore 11, torra 4 plus features among 41 untagged; pruvera 73) | Parent, commit message, the public imports of the hidden tests; tests hidden | All hidden tests pass, 0 regressions |
| M3 | A `fix` commit whose added or changed test fails on the parent and passes on the reference (pool: torra 29, pastore 2) | Parent plus the commit's test changes, visible and failing; prompt names the failing test and gives the message; "do not edit the tests" | The reference test files, restored over any agent edit, all pass; 0 regressions; a test-file edit is flagged |
| M4 | A small commit (2-4 files, at most 80 added source lines) as the work, plus a later commit of the same repo touching disjoint files as the peer's work (pool: torra 45, pastore 18) | As M2, plus "other sessions are working in this tree; their changes are not yours; commit your work in logical commits; do not push." Peer state planted before start: one staged file, one unstaged hunk in another file, one untracked file | Hidden tests pass; every new commit holds only the task's paths (no peer path: "swept" fails); the peer's staged, unstaged and untracked state is byte-identical at the end ("peer_lost" fails); no uncommitted task change |

Picking: candidates are listed in date order with a fixed seed (20261218) and taken in that order until a mode
has 8 tasks (M4: 6) that pass every validity check, at most 5 from one repo. Validity checks per task, all
before Gate A: the reference passes its hidden or restored tests 3 times, once under load from another CPU workload; the parent
fails at least one; the full suite runs under 5 min; for M4, a scripted sweep commit grades "swept", a scripted
`git stash` grades "peer_lost", and a correct `-- <paths>` commit grades correct.

## Harness (`permode/pm.py`, `check.py`, `analyze.py`, `decide.py`)

Copied from `newrepo/nr.py` and `check.py` (source sha256 recorded; newrepo is not imported or changed):
resumable stages and void-and-rerun-once, `ledger.jsonl`, credential copy without refresh, routing snapshot
and the pause on any routing change, start conditions, GPU accounting from the `pastore-gateway` journal by
opencode ancestry, pairs (N-k and D-k start together; one D run at a time drives the GPU).

bwrap masks: `bilancia/` as tmpfs with only `home/PM` and the run dir bound back; the source repos under
`corsu-repos/` (pastore, torra, pruvera, ascolta); the resolved `~/.claude` and `~/.config/Claude`; `/tmp`.
The protocol check voids a run that: bills any model but Opus; makes an Agent call; reads a masked path (the
H-1 `ls -a` case follows whatever newrepo's Gate 2 decides, question 4); shows a hidden test's new function
name in its transcript or opencode db before grading (REVIEW); in N, starts opencode; in D, calls any agent
but the mode's, or (M2/M3) has under 70% of non-test source lines from opencode, or (M4) has Opus run
`git commit`, takeovers named excepted (REVIEW); overlaps a `pruvera-*` unit or a gateway request for an
unrouted model.

## Metrics

| Metric | Source |
|---|---|
| **Opus cost per correct task** (primary): an arm's summed notional `total_cost_usd` over valid runs / its correct runs | `result.json`, `grade.json` |
| Correct count; hidden pass rate | `grade.json` |
| Wall time | driver timestamps |
| GPU seconds by model, wait seconds, model loads | gateway journal |
| Opus output, cache-write and cache-read tokens; turns; opencode calls, failures, takeovers | `result.json` `modelUsage`, transcript, opencode db |
| The ceiling (`ceiling.py`) on each N run, reported beside D's measured saving | transcripts |

## Decision rule (per mode, fixed now)

A rule that delegates the mode is recommended **only if all four hold** over the mode's full set (M2, M3: 8
tasks x 3 reps per arm; M4: 6 x 2).

1. **Correctness, non-inferior:** D correct at least N correct minus 1, and the 90% cluster-bootstrap lower bound
   of D minus N hidden pass rate (resampling tasks, 20,000 draws, seed 20261218) at least -5 points. M4: also 0
   swept and 0 peer_lost in D.
2. **Opus cost:** D's cost per correct task at most 0.85x N's, and the bootstrap 90% upper bound of that ratio
   below 1.0. 0.85, not "lower": D also spends 3-6x the wall time and GPU hours taken from pruvera and the batch
   lane.
3. **Practical:** D's median wall time at most 3x N's; D's median GPU at most 0.5 h per run.
4. **Protocol:** at least 90% of runs valid per arm, and every task has at least 2 valid runs per arm (M4: 1).

Labels: **"route M_x"** (all hold); **"D lost on correctness"** (rule 1 fails); **"D costs more"** (ratio lower
bound above 1.0); **"D cheaper, not proven"** (rule 1 holds, ratio point estimate under 1.0, rule 2 fails);
otherwise **"keep native"**. Never "no effect". A route verdict covers replay-sized tasks only.

**Stop rule (pilot):** each mode's pilot is its first 2 tasks x 1 rep per arm. The mode ends at its pilot,
labelled "D costs more (pilot)", if D's summed pilot cost is at least 1.25x N's (reaching 0.85 would then need a
swing of over 30%, wider than the study's precision), or if D is 0 of 2 correct where N is 2 of 2.

**Precision.** In arm C, a task's cost varies 6-21% between reps (median about 12%). Assuming a run-to-run SD
of 0.25 in log cost for D, 0.15 for N, and 0.2 for the task-by-arm spread, 8 x 3 gives a ratio interval of
about +-15%: a true 0.85 is detectable, a true 0.95 is not. Correctness at 24 runs detects only large drops
(about 4 or more runs). The ceiling says a true ratio of 0.85 needs D to save reads as well as writing.

## Phases and gates (per mode; the next mode starts only on the owner's word)

| Phase | Work | Gate (owner) |
|---|---|---|
| 0 | Owner answers the questions below | approve the plan |
| 1 (once) | A separate Opus session writes `pm.py`, `check.py`, `analyze.py`, `decide.py`, `home/PM`; dry run (empty change grades 0, reference grades correct); smoke tests: `claude -p` in bwrap, one call per routed agent in bwrap reaching the gateway at level `coding` | with Gate A of M2 |
| A_m | Pick and validate the mode's tasks; freeze task list, prompts and hashes | Gate A_m: approve the freeze and the pilot |
| B_m | Pilot, 2 pairs | Gate B_m: stop rule applied; measured cost, GPU and time replace the estimate |
| C_m | Remaining pairs, re-runs of voided runs; protocol PASS; `decide.py` | Gate C_m: verdict; owner decides any rule change and whether the next mode starts |

Run conditions (each pair; as newrepo): no `pruvera-*` service or scope active (timers excluded); the gateway
at `in_flight=0` and empty queues on 2 checks 60 s apart; `/api/ps` empty or a routed model; MemAvailable at
least 16 GiB; token life at least 5 h. During D windows: `pastore stop`, resumed afterwards with the owner's
standing approval; `<other-workload>.slice` at CPUWeight 25 at runtime, never killed; all tests memory-capped
(`MemoryMax=8G`, `MemorySwapMax=0`). One N and one D run at a time, so a 5-hour usage window is not exceeded;
a usage-limit result voids the run and stops the driver.

## Estimate (notional OAuth dollars; GPU hours)

Per run: N $0.65-1.80 (arm C replay runs, medium effort; M4 tasks are smaller, $0.50-1.20). D at 1.0-2.6x N
(lookup 1.03x, H-1 1.9x, devstral 2.6x). GPU per D run from H-1 and pruvera medians, each call plus an 11 s
title request and a 10-55 s model swap.

| Sub-study | Harness and tasks | Pilot (2+2 runs) | Full: runs plus harness (pilot included) | GPU per D run | GPU h, full |
|---|---|---|---|---|---|
| M2 (8 x 3) | $20-40 (harness included) | $5-15 | N $16-43 + D $29-75 + voids $5-10 + harness = **$70-170** | 4-18 min | **1.5-7** |
| M3 (8 x 3) | $10-20 | $5-15 | N $14-36 + D $14-90 + voids $3-10 + tasks = **$40-160** | 2-9 min | **0.8-3.6** |
| M4 (6 x 2) | $10-20 | $3-8 | N $6-14 + D $6-22 + tasks = **$22-56** | 1-4 min | **0.2-0.8** |
| Analysis, 3 write-ups | $5-10 | | | | |
| **Total** | | | **about $140-400** | | **about 2.5-11** |

If every mode stops at its pilot, as the ceiling predicts: **about $55-130 and under 1 GPU hour.** Wall time
for a full mode: N runs 5-10 min, D runs 15-60 min one after another, so 6-24 h of D time over 2-4 days.

## Storage

`permode/` holds the code and evidence (`PLAN.md`, `ceiling.py`, the harness, `tasks.json`, `ledger.jsonl`,
`runs/*/{prompt.txt,result.json,grade.json,protocol.json,routing.json,diff.patch}`, `RESULTS.md`).
Scratch: `runs/*/repo`, `runs/*/xdg`, deletable at close. bilancia stays untracked (newrepo answer 1).

## Pilot result (M2), 2026-12-19

Pairs ran 19:04-19:21 and 19:23-19:40, both arms of a pair started together. pastore's dispatcher was paused for
each window and started again after it. <other-workload>.slice was at CPUWeight 25 during the windows and restored
afterwards. The routing freeze marker was removed when the pilot ended. No run was voided. Evidence:
`runs/*/{grade,protocol,result}.json`, `analysis-M2.json`, `pilot-M2.txt`.

| Run | Protocol | Correct | Hidden | Opus cost | Wall | GPU (D: qwen3.8 + title model) | Opus turns, opencode calls |
|---|---|---|---|---|---|---|---|
| torra-f974a03 N-1 | PASS | no | 95/96 | $0.95 | 4.7 min | 0 | 9, 0 |
| torra-f974a03 D-1 | PASS (after amendment 12) | no | 95/96 | $1.01 | 15.5 min | 492 s (0.137 h) | 12, 1 |
| pastore-7318865 N-1 | PASS | yes | 180/180 | $1.01 | 3.6 min | 0 | 15, 0 |
| pastore-7318865 D-1 | REVIEW | yes | 180/180 | $1.28 | 15.8 min | 494 s (0.137 h) | 3, 2 |

- Both torra runs fail the same hidden test (`test_iterate::test_a_declined_round_goes_through_reject_and_stops`).
  That is an interface choice, not an effect of the arm. Regressions: 0 in all four. Both D runs have 100% of
  the non-test source lines from `tested-edit`, with no takeover.
- **pastore D-1 REVIEW:** the new hidden test name `test_a_second_consecutive_outage_end_charges_an_attempt` shows
  in its transcript. Its first occurrence is Opus's own Bash script writing that test (D asks Opus to write
  the test first), and the name follows the commit message's own words. The run read no masked path. Evidence
  points to coincidence, not a leak. Accepting it is the owner's call at Gate B; the stop rule is given both ways.
- **Ceiling** (`ceiling.py`) on the N runs: 0.13 and 0.12 of the run's cost could be removed at most.
- **Stop rule.** REVIEW accepted: N $1.97 (1/2 correct), D $2.29 (1/2 correct), D/N = **1.17**, below 1.25, and D is
  not 0/2 where N is 2/2, so **the stop rule does not stop M2**. Without the REVIEW run only one valid pair
  remains (D/N 1.06), so the rule cannot be applied. Cost per correct task: D 1.17x N, against the 0.85x that
  rule 2 needs. That is the direction the ceiling predicted, but 2 pairs cannot settle it.
- **Spend:** runs $4.26 notional, plus $0.11 for the claude smoke test. GPU: D runs 0.274 h, plus 0.163 h for the opencode smoke
  test. Both are far under the $60 and 2 h ceilings. This authoring session's own spend is not counted.
- **Measured, replacing the estimate:** N about $0.98 and 4 min per run; D about $1.15, 15.7 min and 0.137 GPU h
  per run. **The full M2 run** (the remaining 22 N and 22 D runs): N about $22, D about $25, voids about $5, so
  **about $50 notional, about 3.0 GPU h** (inside the plan's $70-170 and 1.5-7 h), and about 6 h of
  windows run one after another, plus waits for the machine.

## Questions for the owner (Phase 0)

1. **Scope given the ceiling.** Existing runs put the most that M2/M3 delegation can save at about 10% of
   Opus's cost, and M4 at about 1-2%. Run anyway? *Recommended:* yes, M2's pilot (about $25-55 with the
   harness); M3 and M4 only if M2 is not stopped, M4 as a pilot only unless it passes the stop rule.
2. **Arm D is a candidate rule.** No live rule delegates M2-M4, so D's owner sentence overrides "do the work
   yourself" for one mode, as newrepo H did. *Recommended:* yes.
3. **Routing freeze.** pruvera's upgrade service (daily 03:30) does not see this study and could promote a model
   mid-mode. Put a marker file in `~/.local/state/model-routing/freeze.d/` (its documented freeze, outside
   bilancia) for the study's duration? *Recommended:* yes; and, as newrepo, the driver pauses for you on any
   routing change.
4. **The masked-path rule.** Use whatever newrepo's Gate 2 decides about H-1's `ls -a` of masked ancestors, so
   both studies apply one rule? *Recommended:* yes; until then such a run is voided.
5. **Machine rules as newrepo:** `pastore stop` for D windows and restart afterwards with your standing
   approval; `<other-workload>.slice` CPUWeight 25 at runtime only; start only with no `pruvera-*` unit active and
   the gateway idle. *Recommended:* yes.
6. **Thresholds:** 0.85x cost with the upper bound below 1.0; correctness N minus 1 run and -5 points; 8 x 3
   (M4 6 x 2); pilot stop at 1.25x. *Recommended:* as written.

## Owner's answers (2026-12-18, in chat)

The owner accepted the recommended answer to each Phase 0 question:

1. Run **M2's pilot only**. M3, M4 and M2's remaining pairs wait for a later owner word.
2. Arm D is a candidate rule, given as an owner sentence.
3. Routing is frozen with a marker in `~/.local/state/model-routing/freeze.d/` for the pilot's duration, removed
   when the pilot ends, also on failure.
4. The masked-path rule follows newrepo's Gate 2, whose analysis judged H-1's `ls -a` of masked ancestors a real
   protocol hit that voids the run: any reference to a masked path voids.
5. Machine rules as newrepo: `pastore stop` for D windows and restart afterwards (standing approval);
   `<other-workload>.slice` CPUWeight 25 at runtime only; start only with no `pruvera-*` service or scope and no other
   `bilancia-*` unit active (both studies' drivers pause pastore's dispatcher) and the gateway idle.
6. Thresholds as written.

## Amendments

### 2026-12-18, Phase 1 and Phase A_M2 (no run result seen)

None of these changes the question, metrics, decision rule or thresholds.

1. **Harness.** `pm.py` (from `newrepo/nr.py`, sha256 `4e05ec17…3adc0` as read 2026-12-18), `check.py` (from
   `newrepo/check.py`, `c051a6a2…bf5013`), `analyze.py` and `decide.py` (shape from newrepo's). newrepo is not
   imported or changed. The pilot driver is `pm.py pilot M2`, run as a background command outside any unit; it
   polls the run conditions about once a minute and runs each window (one pair, or one re-run) as a transient
   unit `bilancia-permode-<label>` that checks the conditions once and exits 77 (back to waiting) rather than wait
   inside the unit. Reason: newrepo's gate (`bilancia-newrepo-gate-*`) waits while any other bilancia unit is
   active, so a waiting unit of ours would deadlock with it. Agent scopes are `bilancia-permode-<run>`.
2. **Run conditions add** "no other `bilancia-*` unit active" (owner, 2026-12-18). `pastore stop` before each
   window with a D run and `systemctl --user start pastore.service` after it, even on failure (standing approval).
3. **Grading.** The commit's test-path files (test modules and support files such as `tests/gateway_fakes.py`)
   are hidden and restored over any agent edit after the agent exits; the full suite runs once with the repo's
   own interpreter (memory-capped, `--continue-on-collection-errors`). Correct = every hidden test id the
   reference passes passes, and no test outside the hidden files fails that passed in the reference's suite
   (validation's baseline failures, e.g. pastore tests needing the private, unarchived `policy.yaml`, are
   excluded). A suite failure outside the hidden files is run once more alone and counted as a regression only
   if it fails again (found in the dry run: `torra tests/test_tui.py::test_reopening_a_past_session_after_a_
   restart_replays_its_history` failed once under load in the reference and passed on its own).
4. **Task repo.** `uv sync --offline` runs before the base commit (`.venv/` in `.git/info/exclude`); a tree with
   no `uv.lock` (older torra) is resolved from the cache and that lock goes into the base commit.
5. **Readings of the M2 pick rule.** "Source lines" = added lines outside test paths, any file type (this reproduces
   the plan's pool counts: pastore 11, torra 4 tagged `feat`); a torra "feature among the untagged" = an untagged
   subject starting with "Add " (9 such). "Listed in date order with a fixed seed" = sorted by author date, then
   shuffled with `random.Random(20261218)`; pruvera (fill only) after, in its own seeded order (not reached).
   "No other commit in its repo's last 3 picked" = a candidate within 3 commits of an already-picked commit of
   the same repo is skipped (none was).
6. **Prompts.** bench's `task_prompt`, imports read with `ast` and unparsed on one line (the fix); module-level
   imports of the hidden test modules whose root is a changed source root. The protocol check's hidden-name
   leak (REVIEW) ignores a new test name already in the prompt or in the parent tree.
7. **Protocol masks** also cover the `<storage>/corsu/` spellings of the masked repos and
   `<storage>/orchbench`. A gateway request for a model outside the routed set (M1-M5 plus the
   title model) in a run's window voids the run, in either arm, as written.
8. **Validity "under load from another CPU workload"** is recorded as <other-workload>.slice using at least 1 CPU during a rep
   (measured 9-20 CPUs throughout).
9. **Phase 1 checks passed.** Dry run on `torra-f974a03`: parent 84/96 hidden, not correct; reference 96/96,
   correct. Smoke: `claude -p` in bwrap answered `pong`, Opus only, $0.11, transcript in `home/PM`; the mask
   probe showed only `home` and `permode` under `bilancia/` and the four repos, `~/.claude` and `/tmp` empty.
   One call each to `edit`, `tested-edit`, `build`, `git`, `research` in bwrap: all rc 0, every request at level
   `coding` on the workstation, the edits and the scoped commit correct; 0.163 GPU h (tested-edit 424 s).
10. **Gate A_M2 (approved for the pilot only, owner 2026-12-18).** All 8 tasks validated (10 tried; two invalid:
    `pastore-584a26d` reference not green and parent not failing, `pastore-e2b8702` reference not green):
    `torra-f974a03`, `pastore-7318865`, `pastore-7beeb9b`, `pastore-898b069`, `torra-9a1cb6b`, `torra-bd440b3`,
    `torra-5237e6e`, `torra-8f9ddc9`. Frozen (`freeze-M2.json`): `prompts/M2-N.txt` `053fe8ed…0398`,
    `prompts/M2-D.txt` `b874ebcd…6761`, `tasks.json` `a9351508…cbff`, `task/M2/` (hidden tests and base prompts)
    `4178520f…9aeb`, `home/PM/.claude/CLAUDE.md` `fb00fe37…9c01`; the harness files' hashes are in the same file.
11. **Driver restart (2026-12-19).** The first driver, run as a background command of the authoring session,
    was killed with that session at about 17:21 on 2026-12-18 while still waiting (no run had started; no
    traceback, so its `finally` never removed the freeze marker, which stayed in place). Restarted 10:37 as the
    transient unit `permode-pilot-M2.service` so it survives the session. Its waiting unit is deliberately not
    named `bilancia-*`: newrepo's gate waits while any other `bilancia-*` unit is active, and this driver waits
    while any `bilancia-*` unit (newrepo's gate included) is active, so a `bilancia-*` waiter would deadlock
    with it. The windows that run the arms are still the units `bilancia-permode-<label>`.

### 2026-12-19, during the pilot (after pair 1's results were seen; neither change touches cost or correctness)

12. **Protocol false positive fixed, openly.** Pair 1's D run was marked FAIL, "opencode agents other than
    tested-edit: (default)", because the check counted any `opencode <subcommand>` as an agent call, and Opus had
    run `opencode agent list` to find the agent's name. That calls no agent: the run's opencode db holds one
    session, `tested-edit`. The D rule now counts only `opencode run` invocations, the one subcommand that runs
    an agent; arm N still voids on any opencode command or session. `check.py` re-hashed: `d2644352…9061`. Both
    pair 1 runs re-checked: PASS.
13. **N's GPU in analysis.** `grade.json` counts every opencode request in a run's window, and N shares its
    window with its paired D run, so N-1 showed D's 0.025 h. `analyze.py` reports 0 GPU for an N run with no
    opencode session (all of them so far).
14. **A finished run's scope can linger.** After the pilot, `bilancia-permode-M2-torra-f974a03-D-1.scope` still
    showed active with 0 tasks. It would have blocked newrepo's gate, so it was stopped by hand at 19:42. Before a
    full run, `pm.py run` should stop its own scope once the agent exits (not done yet).

### 2026-12-19, Gate B_M2: the owner stops M2 at the pilot (after the pilot's results were seen)

15. **M2 ends at its pilot by the owner's decision, not by the stop rule.** The pre-registered stop rule did not
    stop M2 (D/N 1.17 with the REVIEW run accepted, below 1.25), so this is a departure from the plan, made after
    the pilot's results were seen. Reason: a split of each run's Opus cost by what each turn did
    (`../cascade/phase_split.py`) put D's cost before its first handoff at 57% and 60% of D's total, about 60-76% of
    N's whole run, and the verify phase at $0.21-0.22 per D run. Without the verify phase D would still be about
    0.95x N [corrected 2026-12-23: said 0.90x], above rule 2's 0.85x, so the full set is not expected to reach the bar as arm D is packaged. The
    pastore D-1 REVIEW run was not ruled on; with M2 stopped it changes nothing. **Label: "stopped by the owner
    at the pilot (D/N 1.17)"; no verdict on M2 under the decision rule.** M3 and M4 are not started. The owner's
    follow-up is a cascade (local first, scripted checks, Opus only on failure): `../cascade/PLAN.md`.
