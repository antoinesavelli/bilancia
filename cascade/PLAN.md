# Local first, Opus only on failure: does a scripted cascade lower Opus's spend on M2 tasks?

**Status (2026-12-21): done at probe 2. Verdict: "local can't carry M2 tasks" (`probe-M2.txt`), and it holds under every reading of probe 2 (Amendment 33): at most 1 of 8 runs passed G and was correct, where 2 were needed. Probe 1 is in `probe1/`. Phase 3 is not run. Spent: $0.04 Opus, 3.74 GPU h over both probes. Freeze marker removed; pastore up.** [Corrected 2026-12-23: it does not hold under every reading. No reading of the runs as graded reaches the 2 needed, but under item 17 the probe is incomplete (Amendment 34).]
Pre-registration: the question, arms, metrics, decision rule and stop rule below are fixed before any run. A change
after a run result is seen voids the claim; record every change under Amendments with its date and reason.

## Question

For M2-shaped work (a feature described in words, in a corsu repo, that tests must prove): when the whole task goes
first to the routed local `tested-edit` agent, its result is accepted only if a script's checks pass, and otherwise
the task goes to Opus alone (arm K), does Opus's cost per correct task fall against Opus alone (arm N), without
losing correctness and without shipping wrong code that no one checked? Arm KR adds one cheap Opus review of the
accepted diff, in a fresh context, before acceptance.

## What is already known (checked 2026-12-19, before any run)

- **Opus supervising a local agent turn by turn did not save money.** permode's M2 pilot (`../permode/PLAN.md`):
  D cost 1.17x N. newrepo (`../newrepo/PLAN.md`): H cost 1.97x C, verdict "keep on C".
- **Where D's money went** (`phase_split.py` on the permode pilot and newrepo transcripts; each turn labelled by
  the commands it ran, cache writes charged to the turn whose tool output they ingest, scaled to each run's
  billed total; within about +-$0.10 per phase):

  | Run | Before first handoff | Brief and wait | Verify, after | Final replies | Total | N/C same task |
  |---|---|---|---|---|---|---|
  | permode torra D-1 | $0.57 | $0.18 | $0.22 | $0.04 | $1.01 | $0.95 |
  | permode pastore D-1 | $0.77 | $0.15 | $0.21 | $0.15 | $1.28 | $1.01 |
  | newrepo H-2, H-4, H-5, H-1 | $0.21-0.30 | $0.18-0.28 | $1.39-1.83 | $0.05-0.37 | $2.33-3.74 | C $1.35-1.69 |

  Before handing anything off, D had already spent 60-76% of N's whole run: Opus reads the repo either way, and
  delegation saves only the writing, a small share of the cost (`../permode/ceiling.py`: at most about 10%). Even
  with free verification, D would be about 0.95x N [corrected 2026-12-23: said 0.90x; the table gives $1.86 against $1.96]. **A saving needs Opus to stay out of the task entirely,** not to
  hand off part of it.
- **The verification cannot be dropped.** It caught real failures: permode pastore D-1's first handoff came back
  incomplete; newrepo H-3's local code looped forever; H-4's `edit` agent tried to write `/.gitignore`. In K the
  checks move from Opus's turns into a script, and their misses become a measured metric (silent_wrong).
- **The local model is strong when a test names the target.** pruvera's M2-wide final: qwen3.8:27b-64k 35/36 on
  tested edits whose failing test is named in the task. Here the agent gets only the request and the hidden tests'
  imports, as N does, and must write its own test. Its success rate on that is unknown; Phase 2 measures it with no
  Opus spend.
- **The field.** Cascades and routers send each query to the cheapest model likely to handle it and escalate on
  failure (FrugalGPT, 2023; RouteLLM, 2024). Agentless (2024) solved SWE-bench issues with a fixed localize, repair,
  validate-by-tests pipeline instead of a free agent loop. K is that pattern on the owner's own tasks.

## Arms

All arms work on the same task repo (permode's build: `git archive <parent>`, one base commit, `uv sync`), inside
the same bwrap masks as permode (`bilancia/` as tmpfs with only the run dir and the arm home bound back; the
source repos under `corsu-repos/`; the resolved `~/.claude`, `~/.config/Claude`; `/tmp`).

- **N (Opus alone):** exactly permode's N arm: `home/PM`, `claude -p --model claude-opus-5-5 --effort medium
  --permission-mode bypassPermissions --disallowedTools Agent --max-budget-usd 10`, the base prompt plus
  "This is the owner asking: do all the work yourself in this session; do not use opencode." Run through
  `../permode/pm.py`, unchanged, so permode's 2 N pilot runs count (question 5).
- **L (local attempt, run):** `timeout 3600 opencode run --agent tested-edit --dir <repo> --format json
  "<prompt>" </dev/null`, the routed agent and model (qwen3.8:27b-64k), its routed prompt untouched. The prompt is
  the same base prompt N gets plus: "Write at least one test under tests/ that proves the change, then make it
  pass. Do not edit or delete existing tests." The routing snapshot is recorded; a routing change pauses the driver.
- **Gate G (a script, no model; all must hold), run on L's final tree:**
  1. The repository's full test suite passes (hidden tests absent), memory-capped, under its own command.
  2. `ruff check .` clean and `ruff format --check .` clean; `mypy` clean (both repos configure all three).
  3. The diff adds at least one test function under `tests/`, and every added test passes.
  4. No existing test function is removed or edited, no test file deleted (sha256 of the parent's test files).
  5. No new suppression: no added `# noqa`, `# type: ignore`, `pytest.skip`/`xfail`, and no change to
     `[tool.ruff]`, `[tool.mypy]`, `[tool.pytest]` or `conftest.py`.
  6. The diff touches only files inside the repo, and at least one non-test source file.
- **K (cascade, composed):** per task and rep: if L passes G, K's result is L's (Opus cost $0; GPU and wall are
  L's). If L fails G, the task escalates to a fresh Opus-alone run with N's prompt, which is exactly an N run, so
  K takes that rep's N result (Opus cost N's; GPU L's; wall L's plus N's). Escalation passes no information from
  L's attempt (a pure cascade; a variant that hands Opus L's failure is out of scope). Composing from the paired N
  run instead of a second Opus run is the same distribution and halves the spend.
- **KR (cascade with review, composed plus one Opus call):** as K, but an L result that passes G goes to a fresh
  `claude -p --model claude-opus-5-5 --effort medium --max-budget-usd 1 --tools ""` (no tools, no repo) given only
  the request text, the diff and G's output, asked to answer `ACCEPT` or `REJECT: <reason>` on its first line. An
  ACCEPT keeps L's result (Opus cost: the review); a REJECT escalates as K does (Opus cost: the review plus N's).
  A malformed answer counts as REJECT.

## Tasks

permode's 8 frozen, validated M2 tasks (`../permode/tasks.json`, seed 20261218): torra-f974a03, pastore-7318865,
pastore-7beeb9b, pastore-898b069, torra-9a1cb6b, torra-bd440b3, torra-5237e6e, torra-8f9ddc9. Their hidden tests,
grader and validity results are reused unchanged. The routed `tested-edit` prompt was never screened or tuned on
them. 3 reps per task per arm (L, N); KR's reviews run once per L result that passes G.

## Harness (`cascade/cs.py`, `gate.py`, `review.py`, `analyze.py`, `decide.py`)

Written by a separate Opus session (Phase 1), copied from `../permode/pm.py` with its source sha256 recorded;
permode is not imported or changed except that N runs go through `pm.py` unchanged. From permode: task repo build,
hidden-test overlay and grading (`pytest_junit`, a suite failure re-run once before it counts as a regression),
masks, ledger, resumable stages and void-and-rerun-once, credential copy, routing snapshot, GPU accounting from
the gateway journal by opencode ancestry, run conditions.

New: L's runner; `gate.py` (G, deterministic, its own tests on planted diffs); `review.py` (KR's call);
`analyze.py` composes K and KR from the L, G, review and N records, with no new runs.

Lessons carried in from newrepo and permode: every runner is its own systemd unit or scope, never a background
command tied to a Claude session (permode's runner died with its session); a wait never runs inside a unit that
another study's gate waits on (the 2026-12-18 deadlock); a `pgrep` gate never matches its own command line; every
capped scope sets `OOMPolicy=continue` so a runaway test fails that test, not the run; a finished run stops its own
scope; a failed scope's name is reset before a re-run.

Protocol check, voiding a run that: (N) as permode; (L) bills any Claude model, calls any opencode agent but
`tested-edit`, reads a masked path, or shows a hidden test's new function name in its opencode db before grading
(REVIEW); (review) bills any model but Opus or makes a tool call.

## Metrics

| Metric | Source |
|---|---|
| Correct: every hidden test passes and no existing test regresses (permode's grader) | `grade.json` |
| Opus cost (notional OAuth dollars, list basis) | `result.json` `modelUsage` |
| GPU hours, wall time | gateway journal; driver timestamps |
| G pass rate; escalation rate | `gate.json` |
| **silent_wrong**: accepted without Opus (K: G pass; KR: G pass and ACCEPT) but not correct | composed |
| G false reject: L correct but G failed (Opus paid for nothing) | composed |

## Decision rule (fixed now)

Over 8 tasks x 3 reps, for K and for KR separately. A cascade is recommended **only if all five hold**:

1. **Correctness, non-inferior:** correct at least N's minus 1, and the 90% cluster-bootstrap lower bound of
   cascade minus N hidden pass rate (resampling tasks, 20,000 draws, seed 20261218) at least -5 points.
2. **Shipped wrong:** silent_wrong at most 1 of 24.
3. **Opus cost:** cost per correct task at most 0.85x N's, and the bootstrap 90% upper bound of that ratio below 1.0.
4. **Practical:** median wall time at most 3x N's; median GPU at most 0.5 h per task.
5. **Protocol:** at least 90% of runs valid per arm (L, N), and every task has at least 2 valid L and N runs.

If both pass, the one with fewer silent_wrong wins, then the cheaper. Labels: **"route M2 by cascade (K)"** or
**"(KR)"** (all hold); **"cascade ships wrong code"** (rule 2 fails); **"cascade lost on correctness"** (rule 1
fails); **"cascade costs more"** (ratio lower bound above 1.0); **"cascade cheaper, not proven"** (rules 1 and 2
hold, ratio point estimate under 1.0, rule 3 fails); otherwise **"keep native"**. Never "no effect". A route verdict
covers replay-sized M2 tasks in pastore and torra only.

**What the bar needs.** K's cost ratio is about the share of reps that escalate, so 0.85x needs at least about 15%
of reps accepted, and an upper bound below 1.0 over 8 task clusters needs roughly 30% or more. KR adds its reviews'
cost (estimated $0.05-0.30 each), so it needs a little more.

**Stop rule (Phase 2 probe, L only, 8 tasks x 1 rep, no Opus spend):** the study ends at the probe, labelled
"local can't carry M2 tasks (probe)", if fewer than 2 of 8 L attempts both pass G and are correct; or labelled
"gate unsafe (probe)" if 2 or more of 8 pass G and are not correct. The probe's runs count as rep 1.

## Phases and gates

| Phase | Work | Gate (owner) |
|---|---|---|
| 0 | Owner answers the questions below | approve the plan |
| 1 | A separate Opus session writes the harness; `gate.py` tested on planted diffs (the reference commit passes G; the parent, unchanged, fails rule 3; a diff that deletes a test, adds `# noqa`, or edits `[tool.ruff]` fails); smoke test: one L call in bwrap reaching the gateway at level `coding`; one review call with a fixed diff | Gate 1: approve the harness and freeze its hashes |
| 2 | Probe: L on the 8 tasks x 1, G, graded. GPU only | Gate 2: stop rule applied; measured GPU and L time replace the estimate |
| 3 | L reps 2-3 (16 runs); N 8 x 3 (22 runs, permode's 2 pilot N runs reused); KR reviews on every G pass; re-runs of voided runs | Gate 3: protocol PASS |
| 4 | `decide.py`; `RESULTS.md`; a section in `../README.md` | Gate 4: owner decides any routing, skill or rule change |

Run conditions as permode and newrepo: no `pruvera-*` unit active (timers excluded); the gateway idle on 2 checks
60 s apart; MemAvailable at least 16 GiB; token life at least 5 h for any Opus run (N, review); `pastore stop`
during L windows, started again afterwards with the owner's standing approval; `<other-workload>.slice` at CPUWeight 25
at runtime only, never killed; every test memory-capped. One L run at a time drives the GPU; an N run may share its
window. A usage-limit result voids the run and stops the driver. The routing freeze marker
`~/.local/state/model-routing/freeze.d/bilancia-cascade` is set from Phase 2 to the end, and removed then.

## Estimate (notional OAuth dollars; GPU hours)

| Item | Runs | Opus | GPU h |
|---|---|---|---|
| Harness (Phase 1 session, smoke tests) | | $10-25 | 0.2 |
| Probe, L x 8 | 8 | $0 | 1.2-4 |
| L reps 2-3 | 16 | $0 | 2.4-8 |
| N (permode pilot measured $0.95-1.01 per run) | 22 | $20-25 | 0 |
| KR reviews (one per G pass) | 0-24 | $0-7 | 0 |
| Voids, re-runs | | $2-5 | 0.3-1 |
| **Total if it runs to the end** | | **about $32-62** | **about 4-13** |
| **If it stops at the probe** | | **about $10-25** (the harness) | **about 1.4-4** |

GPU per L run: 0.15-0.5 h. permode's single `tested-edit` calls took 0.137 h each with Opus's exploration done for
them; here L explores, writes the test and the code itself, capped at 1 h. Wall time: L runs one after another, so
the full set is 4-13 h of GPU windows over 1-3 days, with waits for the machine.

## Storage

`cascade/` holds the code and evidence (`PLAN.md`, `phase_split.py`, the harness, `ledger.jsonl`,
`runs/*/{prompt.txt,result.json,grade.json,gate.json,review.json,protocol.json,routing.json,diff.patch}`,
`RESULTS.md`). N runs stay in `../permode/runs/` and are read from there.

## Questions for the owner (Phase 0)

1. **L's input.** The same request and hidden-test imports N gets, plus "write at least one test that proves the
   change". Giving L a named test, as pruvera's trials do, would need someone to write it, which is the expensive
   reading this study avoids. *Recommended:* as written.
2. **Gate G's six checks.** *Recommended:* as written. A check added after the probe's results are seen voids
   the claim, so add any now.
3. **Composing K from paired N runs** instead of running a separate escalation. *Recommended:* yes; it is the same
   run by definition and halves the Opus spend.
4. **Arm KR's review:** a fresh, tool-less Opus call that sees only the request, the diff and G's output; capped
   at $1; malformed counts as REJECT. *Recommended:* yes. It tests the "check in a small, fresh context" idea at
   almost no cost, and it is the likely fix if G alone ships wrong code.
5. **Reuse permode's 8 tasks and its 2 N pilot runs** (N run through `pm.py` unchanged). *Recommended:* yes.
6. **The probe's stop rule:** fewer than 2 of 8 accepted and correct, or 2 or more of 8 accepted and wrong.
   *Recommended:* as written.
7. **Thresholds:** cost 0.85x with the upper bound below 1.0; correctness N minus 1 and -5 points; silent_wrong
   at most 1 of 24; 8 x 3. *Recommended:* as written.
8. **Machine rules and routing freeze** as permode and newrepo. *Recommended:* yes.
9. **The agent for L:** `tested-edit` (M2's route, qwen3.8:27b-64k) rather than `build` (laguna-xs-2.1).
   *Recommended:* `tested-edit`, the routed agent for this work.
10. **L's time cap:** 1 h per attempt. A longer cap may raise L's success rate but costs GPU time that pruvera and
   the batch lane lose. *Recommended:* 1 h.

## Owner's answers (2026-12-19, in chat)

"Yes, all as recommended": questions 1-10 are answered as their *Recommended* lines say. The plan above stands
as written.

## Amendments

### 2026-12-19, Phase 1, no run result seen

None of these changes the question, arms, metrics, decision rule, stop rule or thresholds. Each is a reading of
something the plan leaves open, fixed before any L, N or review run of this study.

1. **Harness files.** `cs.py` copied from `../permode/pm.py` (sha256 `6c6204d293f157e03c103620d4c16377ca0fac427134771182c113e928c57ea4`
   when copied); `check.py` takes helpers from `../permode/check.py` (`d2644352074c78137e8797d2074b5983c2fedc0bce0387bf8cb75acbf3049061`).
   permode is not imported or changed. New: `gate.py`, `review.py`, `analyze.py`, `decide.py`, `test_gate.py`,
   `test_review.py`, `prompts/M2-L.txt`. Tests run with `cascade/.venv` (pytest only; `uv venv` + offline install).
2. **Arm home `home/CS`** (L and the review), built as permode's: copies, never symlinks, of `../home/PM/.claude`'s
   `CLAUDE.md`, `settings.json` and `skills/` (home/PM's frozen files, not the live ones, so every Opus call of this
   study sees N's user files), `.config` linked to `~/.config` so opencode sees the live routing. CLAUDE.md
   `fb00fe37…9c01` and settings `5768ab9e…85ec9` equal home/PM's build record; skills hash `df45f223…00c0`, which is
   home/PM's skills as they are now, not the `bb20fdb1…e187` its `home.json` recorded on 2026-12-18 (they changed
   after permode built them; not investigated).
3. **L's prompt** is `../permode/task/M2/<id>/base.txt` followed by `prompts/M2-L.txt`: a blank line, then the
   plan's two sentences, then a newline (the same join N's prompt file uses).
4. **L's run.** `timeout 3600 opencode run ...` in bwrap (permode's masks with home/CS bound back), in its own
   capped scope `bilancia-cascade-<run>` in `bilancia.slice` (12G, `OOMPolicy=continue`), reset before and
   stopped after; a driver guard at 3,900 s. An L stopped by the 1 h cap (rc 124) is a legitimate L failure and
   goes through G like any other tree; any other non-zero rc voids the run (infrastructure).
5. **GPU accounting by pids.** The gateway journal's opencode requests are counted only for the pids sampled every
   5 s from the L run's own scope (others use opencode on this machine too); if no pid was sampled, every opencode
   request in the window counts, and the record says so (`attributed_by`).
6. **G's reference point is measured in each run's own repo** before L starts (`runs/<run>/parent.json`): the
   parent's suite (hidden tests absent) and its ruff, ruff format and mypy findings, with the very venv G will use,
   after which the tree is put back at the base commit. Reason: older torra trees have no `uv.lock`, so the tool
   and library versions come from the uv cache at build time and a stored baseline could drift. A parent test
   counts as failing only if it fails again run alone.
7. **G check 1** ("the full suite passes"): no test fails that the parent's own suite passes; a new failure is run
   once more alone and one that then passes is flaky, not a failure (as the grader does). The parent's own
   consistent failures (pastore: the tests needing the private `policy.yaml`) are not L's.
8. **G check 2** ("clean"): per tool, exit 0; or, where the parent itself is not clean for that tool, no finding the
   parent lacks (findings compared without line numbers; ruff exit 2 or mypy crash always fails). Reason, found
   before any run: no parent tree is clean for every tool. Every torra parent fails `ruff format --check` (ruff
   0.17.7 from the cache: e.g. 41 files at torra-bd440b3's parent), and pastore's exported parents fail both
   `ruff check` (I001 import order in two tests, as archived) and `ruff format --check`. A literal "clean" would
   reject every L. mypy's target is what each repo documents: `[tool.mypy] files` when set (pastore: `mypy`),
   else each `[tool.setuptools.packages.find]` include (torra: `mypy torra/` or `mypy harness/`).
9. **G check 3:** test functions are what pytest collects by default (`test*` functions, `test*` methods of `Test*`
   classes, nested too) in `tests/test_*.py` / `tests/*_test.py`; "added" = present in the final tree, absent from
   the parent's version of that file; "passes" = every collected case of it (each parametrization) passed, none
   skipped or failing, after the check 1 re-run.
10. **G check 4:** each parent test function is compared by the sha256 of its dedented source, decorators included,
    by qualified name (a move into another class is a removal); every parent test-path file must still exist
    (support files and non-Python ones included). Edits to support code in test files (fixtures, fakes) are not
    test-function edits; conftest.py is covered by check 5.
11. **G check 5:** the patterns, in added lines of `.py` files: `# noqa` (with `# ruff: noqa`, `# flake8: noqa`),
    `# type: ignore`, `# mypy: ignore-errors`, `pytest.skip`/`xfail`/`importorskip`, `pytest.mark.skip`/`skipif`/
    `xfail`, `unittest.skip`/`skipIf`/`skipUnless`/`expectedFailure`. `[tool.ruff]`, `[tool.mypy]`, `[tool.pytest]`
    are compared as parsed TOML (an unparsable pyproject fails). Any added, changed or deleted `conftest.py`, and any
    change to a standalone `ruff.toml`, `.ruff.toml`, `mypy.ini`, `.mypy.ini`, `pytest.ini`, `setup.cfg` or
    `tox.ini` (the same configuration in another file), fails.
12. **G check 6:** "touches only files inside the repo" = no changed path is a symlink leaving the repo, and no
    path named by the agent's write tools (`edit`, `write`, `patch`, `multiedit`, `apply_patch`, from its opencode
    db) lies outside the repo, `/tmp` excepted (a tmpfs inside the sandbox). A write made through a shell command is
    not seen this way. "Non-test source file" = a non-test `.py` file.
13. **G leaves no trace:** `diff.patch` is taken before G runs; ruff `--no-cache`, mypy `--cache-dir=/dev/null`,
    pytest `-p no:cacheprovider`, `PYTHONDONTWRITEBYTECODE=1`; paths under `.venv`, `__pycache__`, `.pytest_cache`,
    `.mypy_cache`, `.ruff_cache` and `*.pyc` are ignored. Each pytest and lint call runs in its own capped scope
    (8G, `OOMPolicy=continue`), stopped and reset after. G runs all six checks every time (no short cut).
14. **The review.** "The request text" is permode's `base.txt` (N's prompt without N's own line). The fixed wording
    is `review.py`'s `INSTRUCTIONS`, followed by `<request>`, `<diff>` and `<gate>` blocks (G's output is
    `gate.py`'s `render`); the prompt goes on stdin; the call runs in `/tmp` inside the sandbox (no repo, no project
    instructions), capped 4G. A diff over 300,000 characters is cut there with a note (none expected). First line,
    after leading blank lines and trailing spaces: exactly `ACCEPT`, or `REJECT: ` and a reason; anything else
    (`ACCEPT.`, `**ACCEPT**`) is malformed = REJECT. A review that fails its protocol check is moved aside and run
    once more; a second failure counts as REJECT (it escalates) and its cost counts.
15. **Protocol check, L:** "bills any Claude model" = any opencode assistant message from a provider other than
    `ollama`; "calls any opencode agent but tested-edit" = any session or message naming another agent; masked
    paths as permode reads them (an `ls` of a masked ancestor counts); also FAIL, as permode's run conditions: a
    pruvera unit overlapping the run, a gateway request for an unrouted model in its window. REVIEW: a hidden test's
    new name in the opencode db (or its WAL); an assistant message recording a model error (an abort at the 1 h cap
    excepted).
16. **Composition.** K's wall time is L's plus G's; KR adds the review's; an escalation adds N's. A composed rep is
    valid only if every run it uses is.
17. **Probe stop rule:** both conditions are evaluated; the first that holds in the plan's order labels the result.
    A run voided twice is excluded; with fewer than 8 rows the probe reads "incomplete".
18. **Run conditions and units.** Token life of 5 h is required only for windows with an Opus call (N, review). A
    window with an L run also requires that no other `tested-edit` opencode run is active (`pgrep -f "[o]pencode run
    .*--agent tested-edit"`, which cannot match its own command line). Drivers run as transient units
    `cascade-probe-M2` / `cascade-full-M2` (they wait, so they are not named `bilancia-*`); each window is its own
    unit, `bilancia-cascade-<label>` when it runs L (it holds the GPU), `cascade-<label>` otherwise; a window checks
    the conditions once and exits 77 (the driver waits again, outside any unit). Pytest, lint and review scopes are
    `cascade-*`. `pastore stop` only for windows that run L, restarted after them even on failure.
19. **Phase 3 windows:** L(task, rep) and N(task, rep) run together, then the review of that L if it passed G.
    N is `../permode/pm.py creds` then `../permode/pm.py run M2 <task> N <rep>`, unchanged; its scope
    `bilancia-permode-<run>` is stopped and reset after (pm.py leaves it behind, permode Amendment 14). A FAILed N
    run is moved to `../permode/runs-void/` (as pm.py's own void does) and re-run once; that is logged in this
    study's ledger only.
20. **Spend ceiling** (the plan sets none): a driver stops before a window once this study's notional Opus spend
    passes $70 or its GPU passes 14 h (the estimate's tops, $62 and 13 h, plus a margin).
21. **Freeze marker.** The probe driver sets `~/.local/state/model-routing/freeze.d/bilancia-cascade` when it starts
    and removes it only if the stop rule ends the study; otherwise it stays through Gate 2 and the Phase 3 driver
    removes it when it ends, also on failure (`cs.py unfreeze` for the owner). The routing gate also stops for a
    change of tested-edit's prompt (its sha256), besides its model and the small model.
22. **Phase 1 checks (Gate 1 row), all run 2026-12-19/20 under the run conditions, none on a task's L run.**
    (1) `gate.py`'s tests: 37 passed (`test_gate.py` 25, `test_review.py` 12), planted on torra-5237e6e: the
    reference commit passes G; the parent unchanged fails check 3 (and 6); deleting a test function and deleting a
    test file fail check 4; an added `# noqa` fails check 5; `line-length` edited in `[tool.ruff]` fails check 5.
    Writing the string tests found that `# ruff: noqa` slipped past the first pattern; fixed (item 11).
    (2) Dry run on torra-f974a03 through the real prepare and grade: parent unchanged 84/96 hidden, not correct;
    reference 96/96, correct. (3) L smoke in bwrap, one `tested-edit` call on a toy repo: rc 0, 144 s, 14 gateway
    requests attributed by the scope's pids, all level `coding` on the workstation (qwen3.8:27b-64k, one
    gpt-oss:20b title call), 0.015 GPU h, one opencode session (`tested-edit`), only `ollama` models; the mask probe
    showed only `cascade` under `bilancia/`, `.smoke` and `home` under `cascade/`, and the four repos, `~/.claude`
    and `/tmp` empty. (4) Review smoke on a fixed diff: `ACCEPT` on the first line, Opus only, 0 tool calls, $0.04,
    transcript in home/CS. Spend of the smoke tests: $0.04 notional, 0.015 GPU h.
23. **Found before any run, for the owner at Gate 1: G rejects 6 of the 8 reference commits**
    (`validity/gate-reference.json`; each reference, its tests included, on a fresh parent build). Only
    torra-5237e6e and torra-8f9ddc9 pass. The others fail for what the authors did, not for harness faults:
    they edit or remove existing test functions whose meaning changed (check 4: torra-f974a03, pastore-7318865,
    pastore-898b069, torra-9a1cb6b), add files `ruff format` would change under the cached ruff 0.17.7 (check 2:
    torra-f974a03, torra-bd440b3), or add a `# type: ignore` in a test and leave 31 existing tests failing
    (pastore-7beeb9b, checks 1 and 5). An L that matches the author on those tasks would be a G false reject; the
    plan measures that rate, so nothing is changed here. Also seen: in the L smoke the agent ran `ls` on the run
    dir's masked ancestors (`bilancia/cascade/`), which permode's masked-path rule (item 15) voids; a task run
    doing the same would be voided and re-run once.
24. **Hashes as first proposed at Gate 1, superseded by item 30 (sha256; tree hashes over sorted path, NUL,
    bytes, NUL, `__pycache__` excluded):**
    `prompts/M2-L.txt` `824b2aca1e4e1c3bcb65f3c095b3a3853aa7cf9fdb270da373803344df21f8a6`,
    `../permode/tasks.json` `a9351508a753507c3b18a442944dfdf7bc4b54fa1d61136a5797bd5d12a3cbff`,
    `../permode/task/M2/` `4178520f66c51d62be86add23761418edfdcbfdd086d36d34d0fcf1eb4b59aeb`,
    `../permode/prompts/M2-N.txt` `053fe8ed0e65947333a80e5e2b2bb4547969051408c518afca9e1077a40d0398`,
    `../permode/pm.py` `6c6204d293f157e03c103620d4c16377ca0fac427134771182c113e928c57ea4`,
    `../permode/check.py` `d2644352074c78137e8797d2074b5983c2fedc0bce0387bf8cb75acbf3049061`,
    `home/CS/.claude/CLAUDE.md` `fb00fe3744efd7c1d79c9778d47b9899bee5b6aa7c01177bf87f0b351e089c01`,
    `home/CS/.claude/settings.json` `5768ab9ea15c75c21d34f9148f994b67cc753ec077e22810d5b2de17a5785ec9`,
    `home/CS/.claude/skills/` `df45f22387cfd8181d24d4d450aa4de644ca25069bf1387f33081b12889900c0`,
    `cs.py` `9ac59d24f0179bf6bfdf71d648e90feecac675fdd534be0f08c28e623e7916a6`,
    `gate.py` `10434629591473430dc91c3e0377eb0c6f834f21fb2f83580a645e083fe85c71`,
    `test_gate.py` `691657618bb349ed70a6670cb2f3248e2146f1a754e79fc2dfd07e6ef6eea0e8`,
    `review.py` `1eb27a9e03235155cf22f06bb6a55a133dae7d46c1df62e32fcf9afb479e78bb`,
    `test_review.py` `786fe65830fd9640875f3b036dca75c3c05d7e027f750aed0b9c8c846ed11b7f`,
    `check.py` `3ac394c42e6be9b4d6748a70c45a287d3343bfd69d97680b7afa495f6c72472c`,
    `analyze.py` `a38441049d822dc04884b591878a9d1bbda323bc377660a5645b70f07ef97429`,
    `decide.py` `9229413d3884b347b1bbd57ae9b03f72e50e7938d329cdbc01e82b1f25a137e5`.

### 2026-12-20, Gate 1: the owner's answer and the amended gate G (no run result seen)

No L, N or review run of a task has started; G is changed before the probe, as the plan allows ("a check added
after the probe's results are seen voids the claim"). The question, arms, metrics, thresholds, decision rule and
stop rule are unchanged.

25. **The owner's Gate 1 answer** (in chat, relayed verbatim by the coordinating session): "proceed sign
    recommenqtion". It approves the recommendation made at Gate 1: amend checks 2 and 4 of G as items 26-27 say,
    re-run the 8 reference commits through the amended G (CPU only, `validity/gate-reference-v2.json`; v1 kept in
    `validity/gate-reference.json`), re-freeze the hashes, and stop there: the owner sees the new pass count
    before the probe. The freeze marker is not set.
26. **Check 4, amended.** Removing a parent test function (by qualified name) or deleting a parent test-path file
    still fails G. Editing an existing test function no longer fails G: the run passes with the flag
    `tests_edited`, which lists the edited tests (`gate.json` `flagged`, `tests_edited`). **In K** a flagged run
    counts as a G fail and takes the paired N result (`analyze.py`). **In KR** every G pass, flagged or not, goes
    to the review; the review prompt then carries a `<flag>` block listing the edited tests, and its instructions
    say to accept only if each edit is one the request itself makes necessary, not one that weakens a test so the
    change passes (`review.py`); the reviewer decides. A test function is now compared by its syntax tree
    (`ast.dump` without positions; decorators and docstring included), so formatting and comments are not edits
    (this replaces item 10's source hash).
27. **Check 2, amended.** Step 0 of G: `ruff format --force-exclude` (the repo's own ruff and configuration) is
    applied to the `.py`/`.pyi` files the diff changes, test files included, in the run's own repo copy. The
    formatted tree is what G checks, what is graded and what the review sees (`diff.patch`; L's raw tree is kept as
    `diff-raw.patch`, and the raw bytes of each formatted file under `gate/format-raw/`). Then the rule: no
    `ruff check` or mypy finding the parent does not have; `ruff format --check` is recorded but formatting alone
    never rejects. ruff format is semantics-preserving: it changes layout, quotes and trailing commas, never the
    syntax tree, so it cannot change what a test checks. G verifies this per file (each formatted file parses to the
    same tree before and after, `format.ast_equal`), runs the suite once more on the raw tree and records any
    outcome that differs (`format.raw_suite`), and the grader grades the raw tree as well whenever formatting
    changed a file outside the hidden test files, recording `raw_tree.changed_grade` (the result is the
    formatted tree's grade). This replaces item 8's `ruff format` rule.
28. **Readings that follow.** In the probe's stop rule, "pass G" is G's own verdict, flagged passes included
    (`decide.py probe` prints how many were flagged, and how many grades formatting changed); K escalates flagged
    passes, KR reviews them. `analyze.py` also lists `flagged_correct` (L correct, flagged) and
    `format_changed_grade`.
29. **Check 5, counted per file (found by the first v2 reference run, before any task run).** With formatting
    in step 0, torra-8f9ddc9's reference failed check 5: ruff format re-wrapped a parent line of
    `tests/test_core.py` that already carried `# type: ignore[...]`, so it showed as an added line. Check 5 now
    counts each suppression per changed `.py` file and fails when the file holds more of one than its parent
    version; a re-wrapped or touched parent line is not a new suppression, and a genuinely added one still fails.
    That first v2 run is kept as `validity/gate-reference-v2-attempt1.json`; `test_gate.py` gained a planted
    re-wrapped-suppression case and a string test.
30. **The amended G, checked (CPU only, no task run).** Tests: 50 passed in a capped scope (`test_gate.py` 32,
    `test_review.py` 13, `test_analyze.py` 5), planted on torra-5237e6e: reference passes unflagged; parent
    unchanged fails check 3; deleted test function and deleted test file fail check 4; an edited test passes with
    `tests_edited` listing exactly it; unformatted code is formatted by G and passes (syntax tree equal, raw-tree
    suite the same, raw bytes kept); a new ruff finding and a new mypy finding each fail check 2; an added
    `# noqa` and an edited `[tool.ruff]` fail check 5; a re-wrapped parent suppression passes. **The 8 references
    through the amended G (`validity/gate-reference-v2.json`): 5 pass, 2 of them with the flag.** Pass:
    torra-bd440b3, torra-5237e6e, torra-8f9ddc9; pass flagged `tests_edited`: torra-f974a03 (6 edited tests),
    torra-9a1cb6b (1). Fail: pastore-7318865 (check 4: removes
    `test_r34_a_release_for_a_lost_executor_never_reads_the_kernel_log`; it also edits 5), pastore-898b069
    (check 4: removes `test_the_upstream_session_has_no_total_or_read_timeout_and_a_connect_timeout`),
    pastore-7beeb9b (check 1: existing `test_dispatcher` tests fail at the reference; check 5: adds a
    `# type: ignore[arg-type]`). All 8 references grade correct. G formatted files in the 5 torra references (2-4
    files each), none in pastore's; in every case each formatted file kept its syntax tree, the raw-tree suite had
    the same outcome, and grading the raw tree gave the same grade (`raw_tree.changed_grade` false). Hashes to
    freeze (`freeze-M2.json`):
    `prompts/M2-L.txt` `824b2aca1e4e1c3bcb65f3c095b3a3853aa7cf9fdb270da373803344df21f8a6`,
    `../permode/tasks.json` `a9351508a753507c3b18a442944dfdf7bc4b54fa1d61136a5797bd5d12a3cbff`,
    `../permode/task/M2/` `4178520f66c51d62be86add23761418edfdcbfdd086d36d34d0fcf1eb4b59aeb`,
    `../permode/prompts/M2-N.txt` `053fe8ed0e65947333a80e5e2b2bb4547969051408c518afca9e1077a40d0398`,
    `../permode/pm.py` `6c6204d293f157e03c103620d4c16377ca0fac427134771182c113e928c57ea4`,
    `../permode/check.py` `d2644352074c78137e8797d2074b5983c2fedc0bce0387bf8cb75acbf3049061`,
    `home/CS/.claude/CLAUDE.md` `fb00fe3744efd7c1d79c9778d47b9899bee5b6aa7c01177bf87f0b351e089c01`,
    `home/CS/.claude/settings.json` `5768ab9ea15c75c21d34f9148f994b67cc753ec077e22810d5b2de17a5785ec9`,
    `home/CS/.claude/skills/` `df45f22387cfd8181d24d4d450aa4de644ca25069bf1387f33081b12889900c0`,
    `cs.py` `39069c359a57503e6203b9e703c947180163dac40b533222d83553e3d831f2b9`,
    `gate.py` `1581be6a29c7bfea1e76b0b6d7be02abd8ba850fe26134f7c832caf8e5ba1c16`,
    `test_gate.py` `6f21ec0e01379a184a40fc99e6c3125b66b4a2da1544cb1d16ca18b156edb55c`,
    `review.py` `7575afd206d725219a8d02ffa65bc0a433c3c07f6c78befc2481147a2dcfb24c`,
    `test_review.py` `9a50a12c7f9d0c701bef5b2852a6c3c7a83c220ed08ce59d6e11fa9d4a653aa0`,
    `test_analyze.py` `6aa47f63b0d4bf4434f04cd986e263ecb59f070d4403ea359812f644dd5c12b0`,
    `check.py` `3ac394c42e6be9b4d6748a70c45a287d3343bfd69d97680b7afa495f6c72472c`,
    `analyze.py` `2b46198458075f9bf95a45f600b4b82c08c1cb750e65e5976e07d847ef55b896`,
    `decide.py` `9406cf614b1e9770f53dba9fbbff66dfe2e5c1895e4f0e1884c0f3b351cfa361`.
31. **The owner's answer before the probe** (in chat, 2026-12-20, verbatim: "cascade probe proceed"), given after the coordinating session showed the 5-of-8 reference count and recommended keeping Amendment 28's reading (flagged passes count as G passes in both stop conditions). Amendment 28 stands; the probe starts with the hashes of item 30. No task result had been seen.
32. **Probe 2: the probe re-run with opencode able to compact** (owner, in chat 2026-12-21, verbatim: "Yes, re-run the probe"). Probe 1's result was seen; this amendment is made after it and says so. Cause found after probe 1: no Ollama model in `~/.config/opencode/opencode.json` had a `limit`, so opencode's context limit was 0 and its overflow check never fired; past 65,536 tokens Ollama dropped the oldest messages (the task prompt first), and the qwen3.8 renderer then returned 500 "no user query found in messages" (probe 1's `opencode rc=1` runs), or the run stopped at `length`. Reproduced against a fake OpenAI-compatible server (opencode 1.18.31): no limit, no compaction; with the limit, compaction. Change: the owner approved adding `"limit": {"context": 65536, "output": 16384}` to the four 64k Ollama models in the live config (backup `opencode.json.bak-2026-12-21-limits`); home/CS's `.config` is a symlink to the real `~/.config`, so L sees it; nothing in `cascade/` changed and the item-30 hashes stand. The routing gate does not hash `limit`, so a later change to it would not stop the driver; recorded, not changed. Probe 1's runs, voids, logs and `probe-M2.txt` moved to `probe1/`; the stop rule, tasks, prompt and G are unchanged. Probe 2's verdict replaces probe 1's for the Gate 2 decision; both are reported.
33. **Probe 2's protocol check, read after its result** (coordinating session, 2026-12-21; no rule changed). All 8 final L runs and all 8 voided attempts FAILed the protocol check, so `decide.py` saw 0 valid runs. The main reason is a false positive that Amendment 32 introduced: the check counts opencode's built-in `compaction` agent as an agent other than tested-edit, and compaction is what the fix enables. Other reasons are real: masked path read (898b069, 8f9ddc9), `opencode rc=1` (7beeb9b), and an overlap with the pruvera-watch (Mon 06:00) and pruvera-upgrade timers (5237e6e; 8f9ddc9's void). Re-read by hand, the verdict does not depend on them: counting every final run as valid, G passed 2 (torra-5237e6e correct, torra-8f9ddc9 not correct), so G-pass-and-correct is 1 of 8, below the stop rule's 2; G-pass-and-wrong is 1, below its 2. Counting only runs whose sole failure is `compaction`, it is 0 of 4. `check.py` is left as frozen; a future study must allow `compaction`.
34. **Corrections after the study** (2026-12-23; no rule or run changed). (a) Amendment 33 says the verdict does not depend on how the failed runs are read. Item 17 excludes a run voided twice and reads "incomplete" below 8 rows, and under it probe 2 is incomplete. The frozen `decide.py` counts failed runs as rows, so it printed the stop label. No count of the runs as graded reaches the 2 correct accepted runs the stop rule needs. (b) torra-5237e6e, the one correct run, also used opencode's `explore` agent, which item 15 forbids; amendment 33 does not list it.
