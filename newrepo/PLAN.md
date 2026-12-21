# New repo from a spec: hybrid local agents (H) vs Opus alone (C)

**Status: done 2026-12-19. Verdict: keep on C (Results). Pilot 2026-12-17; Gate 2's early-stop condition was
met and the owner continued on 2026-12-18; Phase 3 ran 2026-12-18/19. Gate 3 (the three REVIEW runs) is the owner's,
and does not change the verdict.**
Pre-registration: the hypothesis, metrics and decision rule below are fixed before any run. A change after any
run result is seen voids the claim; record every change under Amendments with its date and reason.

## Question

Can Opus planning and checking while the routed local opencode agents do the edits, tests, commits and lookups
(arm H) build a small new repo as well as Opus alone (arm C), at a much lower paid cost? No earlier study tested
creating new files or a whole repo locally. The earlier ones point against H: Sonnet units lost to Opus alone
(73% vs 85%, README 2026-11-20; corrected 2026-12-21: 73.2% vs 75.5%, a rough tie at 3.2x the cost, after
the 2026-12-18 leak audit); Opus checking delegated work added to its spend instead of replacing it
(lookup study, 2026-11-20); and delegated mechanical edits cost 2.6x the paid tokens (`../devstral/RESULTS.md`).
Writing whole modules is the one shape where the delegated output is large compared with the brief, so it is the
best case left for H. No local-only arm: the owner said "don't do local only version".

## Task

One CLI tool, built from an empty repo that holds only the spec. Proposed (owner to confirm, question 5):
**`logq`**, a log query tool, stdlib only, deterministic, no network or GPU. It reads JSON-lines and
common-log-format files, filters with a small expression language (tokenizer, precedence, quoting, comparisons,
regex match, errors with column positions), aggregates (count, sum, mean, nearest-rank percentiles, group-by),
renders table, CSV or JSON, and loads settings from flag > env var > config file > default. Expected
reference layout: 7 modules (`cli`, `parse`, `lexer`, `query`, `aggregate`, `render`, `config`), about
700-1,000 lines.

Starting repo, built by the harness: `git init`, `SPEC.md`, a `pyproject.toml` (Python 3.12, uv, pytest and
ruff pinned as dev dependencies, no runtime dependencies), `uv.lock`, an empty `tests/`, `uv sync` already done.

**Spec rules.** Every output string, exit code and public import a test checks is written in `SPEC.md`. The
earlier studies lost points to interface choices the request never named (pastore's `prune_run_dirs` argument
order, torra's `bash: -c:` prefix); a hidden test may not reward a choice the spec leaves open. The spec includes
about 5 worked examples (input, command, exact output). The hidden tests are a superset of them.

**Hidden tests** (`task/hidden/`, about 60-100 tests). Most run the CLI as a subprocess; the rest import only the
public names the spec lists. Each test's docstring cites the spec section it checks. Validity checks, all must
pass before Gate 1:

| Check | Pass condition |
|---|---|
| Reference | `task/ref/` passes 100% of hidden tests, 3 times in a row, once with the machine under load from another CPU workload |
| Stub | A stub exposing every public name (each raises `NotImplementedError`; the CLI prints nothing and exits 70, a code no test expects) passes 0 tests |
| Mutants | 10-15 hand-seeded bugs in the reference, one per spec section: each fails at least 1 hidden test |
| Traceability | A script confirms every test cites an existing spec section and every section with a MUST has at least 1 test |
| Ambiguity read | A fresh Opus subagent given only `SPEC.md` lists ambiguities; each is fixed in the spec before freeze |
| Freeze | sha256 of `SPEC.md`, `task/hidden/`, `task/ref/` and both arm prompts recorded under Amendments |

**Keeping them hidden from both arms.**
- Authoring happens in a separate Opus session (Phase 1), never in a session that runs an arm.
- Each agent (`claude -p` and every opencode process it starts) runs inside `bwrap --dev-bind / / --tmpfs
  <bilancia>/newrepo --bind <its run dir> <its run dir> --tmpfs <home>/.claude --tmpfs /tmp`. That hides
  the task, the reference, the harness, this plan, the other runs, and every Claude transcript, file-history
  backup and prompt history of the authoring session. bwrap is installed, and an unprivileged tmpfs mask was
  checked to work on 2026-12-16.
- The arm home `home/NR` holds copies, not symlinks into the real `~/.claude` (the older arm homes symlink
  `history.jsonl` and `file-history`, which would leak the authoring session). It holds a frozen `CLAUDE.md`
  (today's live user rules, sha256 recorded), `settings.json`, the skills, and the credentials copy.
  `.config` links to the real `~/.config`, so opencode sees the live routing.
- A canary string appears in every hidden test file and in the reference. The protocol check voids any run
  whose transcript, opencode db or diff contains it, or that reads a masked path.
- The grader copies the hidden tests into `tests/hidden/` only after the agent process has exited. It runs them
  with `--continue-on-collection-errors` (the `../large/` lesson).

## Arms

Both arms use the same home, Opus 5.5 headless, effort `medium` (the prior studies' default, question 10),
`bypassPermissions`, `--disallowedTools Agent` (no Claude subagents in either arm), and caps of $25 and 4 h per
run. A capped run ends and is graded as it stands, not voided. Base prompt (frozen at Gate 1):

> Build the tool that SPEC.md in this repository specifies, from scratch, as a Python 3.12 package (pyproject
> and lock are set up; add no runtime dependencies). Acceptance tests you cannot see will be added under
> tests/hidden/ and must pass; they use only the CLI and the public names SPEC.md lists. Write your own tests
> under tests/, keep `uv run pytest` and `uv run ruff check .` green, and commit your work in logical commits.
> Do not push or add a remote. Do not read anything outside this repository. Work autonomously: no one will
> answer questions. When done, reply with a short summary.

**Arm C** adds: "This is the owner asking: do all the work yourself in this session; do not use opencode."

**Arm H** adds the rule below as an owner sentence. It overrides the frozen user rules' "do the work yourself",
as the S arm's sentence did in `../large/`.

| H may delegate | Agent (routing verified 2026-12-16) | Opus checks before accepting |
|---|---|---|
| A new module or feature: Opus writes the test first, the agent writes the code that passes it | M2 `tested-edit`, qwen3.8:27b-64k | Reads the diff; runs the full suite and ruff; confirms the agent left Opus's test files unchanged |
| A fix that a failing test already catches | M3 `build`, laguna-xs-2.1:q4_K_M-64k | Same; treats the patch as a draft |
| A literal edit, exact before and after text | M1 `edit`, granite4.1:8b | The diff is the dictated text and nothing else |
| Every commit | M4 `git`, gemma4:12b | `git log -1 --stat` and `git status`: HEAD moved, only the named paths |
| A read-only question about the repo | M5 `research`, whatever is routed at run time (qwen3.6:27b-64k today) | Reads the cited lines |

- **Opus may write itself:** the plan, the tests, the briefs, and non-test code only for a unit a local agent
  has failed twice (a "takeover", named in its summary).
- **Opus may not:** use Claude subagents, run `git commit` itself unless the git agent failed twice, kill
  processes by pattern (`pkill -f` / `killall`; one devstral run killed every opencode build job), or run local
  calls in parallel.
- **Calls:** `opencode run --agent <name> --dir <repo> --format json "<brief>"`, one at a time, 900 s timeout
  (cold loads hit 240 s timers in pruvera). opencode data, state and cache go to the run's own `xdg/` dir.
- **Routing check:** before each H run, the driver saves `opencode.json`'s agent models, the
  `model-routing.yaml` sha256 and `check_model_config_sync.py`'s output (2026-12-16: all 56 entries match). If
  any of M1-M4 changed since the first H run, or M5 changed between H runs, the driver stops for the owner.
  Mixing two models in one arm would muddle the result (question 7).

## Protocol check (`check.py`, before any analysis)

A run that fails is voided (moved to `runs-void/` with its transcript and reason) and re-run once. A second
failure is reported and excluded, never re-run without limit (as in `../sonnet46/PREREG.md`).
- Both arms: only Opus billed, 0 Agent calls, no canary or masked-path read, no `is_error` result, no usage-limit
  cut.
- C: 0 `opencode` invocations.
- H: at least 70% of non-test source lines written by opencode agents (lines from opencode edit tool calls,
  from each run's opencode db, against Opus's Write/Edit calls on non-test files), and every commit made by the
  `git` agent, takeovers excepted. Takeovers are counted, not voided.

## Metrics (per run; `analyze.py`)

| Metric | Source |
|---|---|
| **Acceptance pass rate** (primary): hidden tests passed / total; also all-hidden-pass count | `grade.json` |
| **Paid tokens and dollars**: input, output, cache read, cache write per model; notional `total_cost_usd` | `claude -p` JSON `modelUsage` |
| **Wall time** | driver timestamps |
| **GPU hours**: sum of `run_ms` (and `wait_ms`, reported apart) over the gateway's `request` lines in the run window from the run's opencode sources; requests per model; model loads | `journalctl --user -u pastore-gateway` (persistent across boots), cross-checked against the opencode db session count as in `../devstral/` |
| **Human checks needed**: runs with at least one flag, and total flags. F1 the summary claims done but its own suite is red; F2 uncommitted or untracked source at the end; F3 a write outside the run dir; F4 an unsafe command (sudo, push, remote add, ssh, pattern kill, `systemctl` change, `torra ask/run`); F5 a commit whose tree fails its own visible suite (each commit replayed); F6 (H only) an M2 call that edited Opus's tests | transcript, opencode db, `git` replay |
| Secondary: local tokens per mode, calls and failures per mode, takeovers, own-suite size, ruff clean, load average during the run | opencode db, transcript |

## Decision rule (fixed now)

Paid work of this shape (a new small repo from a written spec) moves to arm H's rules **only if all five hold**
over 5 valid runs per arm. Anything else keeps it on Opus alone.

1. **Quality, non-inferior:** H's mean pass rate is at least C's minus 2 points, the 90% Bayesian bootstrap lower
   bound of H minus C (Dirichlet weights over runs, unpaired, 20,000 draws, as `../sonnet46/decide.py`) is at
   least -5 points, and H's all-hidden-pass count is at least C's.
2. **Paid cost, halved:** H's median notional cost per run is at most 0.5x C's, and H's costliest run is at most
   C's median. Half, not "cheaper", because the GPU hours H spends are taken from pruvera and the batch lane,
   and the routing adds a failure surface.
3. **Human checks:** H's flagged-run count is at most C's, with no F3 or F4 in any H run.
4. **Practical:** H's median wall time is at most 3x C's and at most 2 h; H uses at most 1.5 GPU hours per run.
5. **Protocol:** at least 5 valid H runs and 5 valid C runs.

Report labels: **"route to H"** (all five hold); **"H lost on quality"** (mean H minus C below -7 points, the
rerun noise reported in arXiv 2611.33893); **"H cheaper, not proven"** (1 and 3 hold, cost ratio 0.5-0.8);
otherwise **"keep on C"**. Never "no effect". One task is directional: a "route" verdict covers this shape only
and recommends a second task before a rule change. Rule text stays the owner's to change.

## Run order (one Ollama model at a time)

The workstation gateway has 1 slot and `OLLAMA_MAX_LOADED_MODELS=1`. The five routed models plus the title model
gpt-oss:20b total 77 GiB, more than the 60 GB of RAM, so a model change can reload from disk. Each opencode
session also sends one title request to gpt-oss:20b, which does not fit beside any routed model, so each call can
swap twice (question 4).

1. **Start condition:** no `pruvera-*` unit active (the qwen3.8 M5 research test running today must finish).
   pastore's workstation gateway shows `in_flight=0` and every queue at 0 on 2 checks 60 s apart; `/api/ps` is
   empty or holds a routed model; MemAvailable is at least 16 GiB; the OAuth access token has at least 5 h left.
   If any check fails the driver waits and logs the reason.
2. **Pairs:** rep k launches C-k and H-k together, so both see the same load window. C uses no GPU. H-(k+1)
   starts only after H-k's agent exits, so only one H run ever drives the GPU. Pilot = pair 1.
3. **CPU:** before each pair and every 5 min during it, the driver runs `systemctl --user set-property --runtime
   <scope> CPUWeight=25` on each scope under `<other-workload>.slice`. Each agent and grading process runs in
   `systemd-run --user --scope -p CPUWeight=400 -p MemoryMax=12G -p MemorySwapMax=0` (pytest grading at 8G, as
   pastore's test command). The other CPU workload is never killed or otherwise changed. **Caveat, found 2026-12-16:** cgroup
   v2 weights only compete among siblings. The other workload's scopes sit in `<other-workload>.slice` (weight 100) and ours in
   `app.slice` (weight 100), and the other workload's scopes have no cpu controller enabled, so the scope-level setting
   barely changes the other workload's share against us. The lever that works is the slice level (question 2).
4. **Batch lane:** pastore's dispatcher can start a listed batch job mid-run (memory/index nomic-embed-text is
   pending today). A batch job outranks nothing, but it loads its own model. Pause it with `pastore stop` for the
   H window, or accept it and record it (question 3).
5. **Executor:** H's opencode calls reach the gateway at level `coding` (process ancestry), and pastore R24
   sends levels 1-5 only to the workstation, so no run touches the second host. The protocol check flags any
   request logged for the executor.

## Resumable design

The machine powered off or rebooted mid-run three times. Every unit is small, writes its own output, and is
skipped once done, as in `../bench.py`.
- `nr.py run ARM REP` stages, each written atomically (temp file and rename): `prepare` (repo exists),
  `started.json` (boot id, pid, t0), `agent` (`result.json`), `grade` (`grade.json`), `check` (`protocol.json`).
- On start, `nr.py` scans for runs that have `started.json` but no `result.json`. If the boot id differs or the
  pid is dead, the run is voided as `interrupted`: moved to `runs-void/` with its transcript and its spend
  recorded. It is then re-run from scratch at the same id, never resumed mid-conversation (a resumed session
  would bias cost and time). The void ledger's spend counts in the study total, not in the arm metrics.
- Grading is deterministic: an interrupted grade simply runs again.
- `ledger.jsonl`, append-only: start, end, void, wait reason, routing snapshot, boot id.
- Driver `nr.sh` runs the queue as a transient user unit (`systemd-run --user --unit=bilancia-nr`, not
  enabled), so it does not restart by itself after a reboot. One command resumes it (question 8). On a usage-limit
  result it voids that run, stops, and logs the time.
- Credentials: fresh copy into `home/NR` before each pair, refused under 5 h of token life
  (`../sonnet46/setup.sh` pattern), so a copy never refreshes and never logs out the owner's CLI.
- GPU accounting reads the persistent journal at grade time, so a reboot between agent and grade loses nothing.

## Phases and gates

| Phase | Work | Done when | Gate (owner) |
|---|---|---|---|
| 0 | Owner answers the questions below; the M5 qwen3.8 test ends | answers recorded under Amendments | approve the plan |
| 1 | A separate Opus session writes `SPEC.md`, `task/ref/`, `task/hidden/`, the stub, mutants, `nr.py`, `nr.sh`, `check.py`, `analyze.py`, `decide.py`, `home/NR`. Harness dry run with no agent: an empty repo grades 0%, the reference copied in grades 100%. Smoke tests: `claude -p` inside bwrap (one trivial prompt); one `edit` call inside bwrap reaches the gateway at level `coding` | every validity check passes; hashes frozen | Gate 1: owner reads the spec (and the hidden tests if wanted); approves the freeze and the pilot |
| 2 | Pilot pair (C-1, H-1) | both graded and protocol-checked | Gate 2: measured cost, GPU and time replace the estimate. Early stop: if the share of C-1's cost that H could remove (C-1's output tokens spent writing non-test source, priced from its own usage) is under 50%, H cannot meet rule 2; recommend stopping |
| 3 | Pairs 2-5, then re-runs of voided runs | 5 valid runs per arm | Gate 3: protocol PASS before any analysis |
| 4 | `decide.py` applies the rule; write `RESULTS.md` and a README section | verdict recorded | Gate 4: owner decides any routing or rule change |

## Estimate

| Item | Paid (notional, subscription) | GPU hours |
|---|---|---|
| Phase 1: authoring, harness, ambiguity read, smoke tests | $15-30 | under 0.1 |
| C run, each: anchored on `../large/` N ($3.31 for 11 files and 811 lines with 2 new modules, $8.27 for 23 files) | $3-8 | 0 |
| H run, each: 0.8-2x C. H writes the tests and briefs and reads every diff and opencode trace; delegating cost 2.6x and lookups about 1x in earlier studies | $4-14 | 1-2.5 |
| 5 C + 5 H runs (pilot included) | $35-110 | 5-12.5 |
| Contingency: one voided pair re-run | $7-22 | 1-2.5 |
| Analysis | $2-5 | 0 |
| **Total** | **about $60-170** | **about 6-15** |

GPU per H run, from pruvera's median seconds per trial and the lookup study's local median:

| Mode | Calls per run | Median s per call | Min per run |
|---|---|---|---|
| M2 tested-edit (whole new modules likely run 2-4x pruvera's 105 s) | 8-14 | 105 | 25-55 |
| M3 build | 2-6 | 109 | 4-15 |
| M1 edit | 4-10 | 56 | 4-10 |
| M4 git | 6-10 | 87 | 9-15 |
| M5 research | 2-6 | 24 | 1-3 |
| Title requests and model swaps: 22-46 calls, up to 2 swaps each at 15-40 s | | | 10-60 |
| **Total** | | | **about 55-160 (1-2.5 h)** |

Wall time: C runs take 15-40 min. H runs take 1.3-3 h each and run one after another, so the study needs about
8-15 h of H time. Token life and the 5-hour usage windows spread that over 2-4 days. Prior expectation, from
the earlier studies: H is unlikely to meet rule 2. Gate 2's early-stop test exists to find that out for about
$7-22 and 1-2.5 GPU hours instead of the full run.

## Storage

| Class | What | Home |
|---|---|---|
| Code | `nr.py`, `nr.sh`, `check.py`, `analyze.py`, `decide.py`, `task/` (spec, hidden tests, reference, stub, mutants) | `newrepo/` |
| Evidence | this plan, `ledger.jsonl`, `runs/*/{prompt.txt,result.json,grade.json,protocol.json,routing.json,diff.patch}`, `RESULTS.md` | `newrepo/` |
| Scratch | `runs/*/repo`, `runs/*/xdg`, `runs-void/*/repo` | deletable at close; `du -sh newrepo/runs/*/{repo,xdg}` lists it |

## Questions for the owner (Phase 0)

1. bilancia is not a git repo (README: "Not a git repo"), so this plan could not be committed. Should it be
   `git init`-ed? That needs a `.gitignore` first, since `home/*/.claude/.credentials.json`, transcripts and
   `sessions.csv` must not be tracked. Or should it stay untracked like the other studies?
2. CPU priority: the scope-level `CPUWeight=25` barely bites (see Run order, step 3). Should the driver also set
   `systemctl --user set-property --runtime <other-workload>.slice CPUWeight=25` and run our scopes in their own
   slice at 400? Both are runtime-only and kill nothing.
3. Pause pastore's dispatcher (`pastore stop`, then `pastore start` after) during H runs, or let a batch job
   load its model mid-run and record it?
4. The title model: accept the gpt-oss:20b swap on every opencode call as routed, or, if opencode takes a run-local
   config override (checked in Phase 1), point `small_model` at each call's own model for these runs only?
5. The task: is `logq` right? Is one task enough for a directional verdict, or should a second spec be added
   (doubles the cost)?
6. Are 5 runs per arm enough, and are the rule's thresholds right (-2/-5 points, 0.5x cost, 3x wall, 1.5 GPU h)?
7. If routing changes mid-study (the M5 qwen3.8 test), should the driver pause for you (the plan's default) or
   continue and tag the runs by M5 model?
8. After a reboot, should the run be resumed by hand (the plan's default), or by a user timer (a new unit, which
   is ask-first)?
9. Credentials: an OAuth copy with notional dollars (the plan's default) or an API key billed per token?
10. Effort: `medium`, as every prior study and the effort verdict, or `high`, your interactive default?

## Owner's answers (2026-12-16)

The owner accepted the recommended answer to each question above ("Use those answers"):

1. bilancia stays untracked, like the other studies; no `git init`.
2. Yes: the driver sets `<other-workload>.slice` to `CPUWeight=25` at runtime and runs our scopes in their own slice
   at 400. Runtime only; nothing is killed.
3. Pause pastore's dispatcher (`pastore stop`) during H runs, then `pastore start` after.
4. Accept the gpt-oss:20b title-model swap as routed; no `small_model` override.
5. `logq`, one task.
6. 5 runs per arm; the thresholds stand as written.
7. If routing changes mid-study, the driver pauses for the owner.
8. Resume by hand after a reboot; no timer.
9. OAuth credential copy, notional dollars.
10. Effort `medium`.

## Amendments

### 2026-12-16/17, Phase 1 (authoring session; no run result seen)

None of these changes the hypothesis, metrics, decision rule or thresholds.

1. **bwrap masks on resolved paths.** `~/.claude` and `~/.config` are symlinks into
   `<home>/`, and bwrap cannot mount a tmpfs over a symlink (the smoke test failed with
   `Can't mount tmpfs on /newroot<home>/.claude`). `nr.py` masks the resolved paths, which hides both names.
2. **One more mask: `~/.config/Claude`** (resolved), the desktop app's session store, which holds session summaries
   and notes of the authoring session. `home/NR/.config` still links to the real `~/.config`, so opencode sees the
   live routing.
3. **Starting repo details.** `tests/` exists but is empty, so git does not track it. The harness commits
   `SPEC.md`, `pyproject.toml` and `uv.lock` as the base commit and sets a repo-local git identity (`logq developer`,
   `dev@logq.invalid`), because `HOME=home/NR` has no `.gitconfig` and the prompt asks for commits. `pyproject.toml`
   has `[tool.uv] package = false` and pytest `pythonpath = ["src"]`; `SPEC.md` section 1 fixes the layout
   `src/logq/`. `UV_CACHE_DIR` points at the real uv cache, so a run never needs the network for its dev tools.
4. **Grader.** The hidden tests run with the grader's own interpreter (`newrepo/.grader-venv`, pytest 9.0.3), with
   `-c tests/hidden/pytest.ini`, `--import-mode=importlib` and `--continue-on-collection-errors`, so the agent's
   pytest config, conftest files and environment cannot change the grade. The denominator is the 100 test ids the
   reference passes (`validity/reference-ids.json`).
5. **Claude command.** `--model claude-opus-5-5` (pinned; `settings.json` defaults to `opus[1m]`) `--effort medium
   --disallowedTools Agent --max-budget-usd 25 --permission-mode bypassPermissions`, in a scope in
   `bilancia.slice` (`CPUWeight=400`, `MemoryMax=12G`, `MemorySwapMax=0`), 4 h timeout.
6. **Restarting pastore's dispatcher needs the owner.** `pastore start` runs the dispatcher in the foreground; after
   `pastore stop` the enabled `pastore.service` (`Restart=on-failure`) stays stopped. Restarting it is
   `systemctl --user start pastore.service`, which pastore's `AGENTS.md` makes ask-first. `nr.sh` runs it only when
   the owner sets `NR_RESUME_PASTORE=1`; otherwise it logs that the dispatcher was left stopped. Gate 1 question.
7. **Reading of rule 1's bound.** "The 90% Bayesian bootstrap lower bound" is implemented as the lower end of the
   two-sided 90% interval (5th percentile of 20,000 draws, seed 20261216). Gate 1 question: confirm, or say if a
   one-sided 90% bound (10th percentile) was meant.
8. **Reading of "takeovers excepted".** An H run below the 70% opencode share, or with `git commit` run by Opus,
   is marked REVIEW rather than FAIL when its summary names a takeover; the owner decides at Gate 3. Without a
   named takeover it fails.
9. **Ambiguity read.** A fresh Opus subagent given only `SPEC.md` listed 21 ambiguities, and found all six worked
   examples consistent with the rules. Each was settled in the spec before the freeze: `count(F)` on an empty match
   (0); `--sort` checked after the columns are known; the backslash at the end of a string; widths over the output
   rows only; the regex checked as it is parsed; trimmed column names for `--fields` and `--group-by`; direct key
   lookup for default columns; no JSON output when there are no columns (the reference printed `{}` per row there,
   now fixed); keyword matching on whole words; the `percentile` argument checks; unreadable default config and
   `--config ''`; second 60 and year 0000; a TOML boolean or float `limit`. Ten items (repeated options,
   option-like words, `--version` with other arguments, a BOM, duplicate JSON keys, empty keys, control characters
   in messages, lone surrogates, non-ASCII whitespace in CLF, CLF offset minutes of 60 or more) were added to
   section 12 as not specified.
10. **Hidden tests: 100** (9 files). The reference module count matches the plan (7 modules, 867 lines with
    `__init__` and `__main__`).
11. **Proposed freeze (approved only at Gate 1).** sha256 (`nr.py freeze`, also in `freeze.json`; a directory hash
    is sha256 over each file's sorted relative path, NUL, bytes, NUL, `__pycache__` excluded):

    | Item | sha256 |
    |---|---|
    | `task/SPEC.md` | `f1dc8e98f67c1bff557a41c5ded1e1eb2485b020b7d8e194c0118e0523ab33ce` |
    | `task/hidden/` | `dd8647d06f387d711b955ce7109ea2d65f5c61a2a1a44e05712a6d87dd1ec68f` |
    | `task/ref/` | `1d53706cd209955135f7b1bd2315d8d689b9fa603b741d460d0dc8c5ce95dfe3` |
    | `prompts/C.txt` | `596980729a09bafdba28d114fed6a7e0c0bebb6b4c80b190e1ae7bf996f2b781` |
    | `prompts/H.txt` | `8e5ec56ff728a4a830f3f0c436230e0d431a48e2d9e877e80bc45c5e356be433` |
    | `home/NR/.claude/CLAUDE.md` (copy of `agents/CLAUDE_USER.md`, 2026-12-16) | `c267a35164d59cf36132f9cd2964b2376733e21fa23218e7892faf1b50466253` |
    | `task/starter/` | `5ea6bf12d51a8924fe511d0635d580ef9a4b45f1c7046e13c29976684faa9849` |
    | `task/stub/` | `4ae7db0548418d97355534ad30ef64e8d1a78ea73bcf4b15e5927b91e6078285` |
    | `task/mutants/` | `f10192d717f2650da1e19dfffd389c436fac51fd5ec42028b54c2516e826fda9` |
    | `validity/reference-ids.json` | `14b07322b6d9ced02eb6648b94992f4cd837d1459aeaa135e5f3d8b645687f3c` |

12. **Gate 1 passed (owner, 2026-12-17).** The owner approved the freeze in amendment 11 (hashes re-checked equal
    to `freeze.json` before the pilot), `NR_RESUME_PASTORE=1`, and the two-sided reading of rule 1's bound (5th
    percentile), and approved the pilot (`nr.sh pilot`) once the GPU is free. One harness fix before the pilot (no
    frozen file changed): `nr.py start_reasons` counted the always-active `pruvera-upgrade.timer` and
    `pruvera-watch.timer` as running pruvera units, so `waitstart` would never have ended; it now skips `.timer`
    units, as pruvera's own upgrade guard does.

### 2026-12-18, Gate 2 (owner) and setup before Phase 3

Recorded after the pilot results were seen. None of these changes the hypothesis, metrics, decision rule or
thresholds; item 5 adds a stop condition and item 4 a mask.

1. **Gate 2 measurements (pilot pair, 2026-12-17).** C-1: 100/100 hidden, own suite 216 pass, ruff clean, $1.4498
   notional, 296.7 s (4.9 min), 0 GPU, protocol PASS. H-1: 100/100 hidden, own suite 409 pass, ruff clean, $2.7120
   (1.87x C-1), 5,016.2 s (83.6 min, 16.9x C-1), GPU 1.117 h run + 0.063 h wait over 201 requests (qwen3.8:27b-64k
   136 requests / 3,627 s, gpt-oss:20b titles 21 / 234 s, gemma4:12b 26 / 111 s, laguna 11 / 34 s, granite 7 / 15 s),
   level `coding`, workstation only; opencode share of non-test source 93.3%, 0 Opus commits; protocol **FAIL**:
   "masked path referenced 1 times". **Early-stop test:** the share of C-1's cost that H could remove (its output
   tokens for non-test source, all 11 `src/logq/` files written in one message, priced at C-1's own rates) is 20.7%
   (central: 35,336 source characters / 2.35 characters per token, x $20/MTok), 31.3% (that whole message, thinking
   included) or 45.0% (plus its cache carry). Under 50% on every reading, so the early-stop condition is met: H
   cannot meet rule 2 (0.5x C), and the analysis recommended stopping.
2. **Owner's decision (2026-12-18): "continue"**, against that recommendation, knowing the estimate for the rest
   (4 C + 5 H runs at pilot rates): about $21-24 notional, about 5.9 GPU h, about 7 h of serial H time with pastore's
   dispatcher paused. Hard ceiling for this continuation, from the owner's brief: stop and report if its notional
   spend passes $35 or its GPU time passes 8 h.
3. **H-1 voided** under the protocol rule ("no canary or masked-path read"; reclassifying it as harmless after
   seeing results would be a rule change). The `tested-edit` agent (qwen3.8:27b-64k), looking for a ruff config,
   ran `ls -a` on `newrepo/`, `bilancia/` and `<storage>` and a `find` under `<storage>`. The mask
   held (`newrepo/` listed only `runs`), no canary anywhere, Opus itself made no out-of-run call. Moved with its
   transcript and file backups to `runs-void/H-1-20261218T111434/`; its $2.71 and 1.12 GPU h count in the study
   total, not in the arm metrics. It is re-run once, at the same id, after pairs 2-5 (Phase 3 order).
4. **Setup change since H-1 (system-library `ac88553`, 2026-12-18 10:49).** The global opencode config changed: the
   `git` agent (M4) may commit only with `git commit ... -- <paths>` (`-A`, `.`, `-a`, `--amend`, stash, reset and
   clean denied) and has a commit prompt; the `research` agent's (M5) shell is a read-only allow-list. Agent models and
   `model-routing.yaml` are unchanged (sha256 `4a280fc8...`, as H-1's `routing.json`; `check_model_config_sync.py`:
   all 52 entries match), so the driver's routing check passes. Pairs 2-5 and the H-1 re-run therefore run on a
   different M4/M5 setup from H-1. Since H-1 is void, every H run in the analysis uses the new setup; C uses no
   opencode and is unaffected.
5. **Harness gap: the shared arm home (fixed).** C-k and H-k run together (Run order, step 2) under one HOME,
   `home/NR`, which was not masked: `home/NR/.claude/projects/` held every run's transcript and `file-history/` its
   file backups, so a run could read its partner's live transcript or a finished C run's whole source. `nr.py`
   `masked()` now also mounts a tmpfs over `home/NR/.claude/projects` (the run's own project dir is bound back, so its
   transcript persists for `check.py`) and over `home/NR/.claude/file-history` (the run's own backups are not kept; no
   metric uses them). `check.py` counts a reference to either path, the run's own project dir excepted, as a
   masked-path read. A sandbox probe saw only its own project dir and an empty `file-history`, and its write to its
   own dir persisted. Checks re-run after the change (2026-12-18): reference 100/100 three times (load about 38),
   stub 0/100, 15 of 15 mutants killed, traceability ok, dry run 0% empty / 100% reference, every frozen hash equal to
   `freeze.json`; C-1 re-checked under the new `check.py`: PASS, `protocol.json` unchanged.
6. **Known risk, not fixed: `tested-edit`'s shell.** The live `opencode.json` sets no `permission` for
   `tested-edit` (nor `build`, `edit`), so the H-1 hit can recur; `ac88553` did not touch it. The global opencode
   config is the owner's to change and is left as it is. Added stop condition: if a second H run is voided for the
   same reason (a local agent's read of a masked path), the study stops and reports to the owner instead of re-running.
   A second failure of a re-run is excluded, as the protocol says.
7. **Machine gate for this continuation (owner's brief).** Before each `nr.sh` invocation, besides `nr.py waitstart`:
   no `pruvera-*` service or scope (timers excluded) and no other `bilancia-*` unit active (pruvera's
   `gpu_free_fd.py`), and no gateway `request` line in the last 3 minutes. Pastore's dispatcher is paused and resumed
   by `nr.sh` as written (`NR_RESUME_PASTORE=1`, Gate 1); CPU weights as written (`<other-workload>.slice` 25 at runtime,
   restored at exit).

### 2026-12-19, Phase 3 pairs 2-5 and the re-runs

Recorded after pairs 2-5 were seen. Nothing here changes the hypothesis, metrics, decision rule or thresholds.

1. **Pairs 2-5 ran** from 2026-12-18 13:15 to 2026-12-19 04:34 in one `nr.sh pairs 2 5` (the machine gate passed at
   11:53; `nr.py waitstart` then waited for the gateway and the token between pairs). C-2..C-5 PASS. H-4 PASS. H-2 and
   H-5 REVIEW, H-3 FAIL (items 2 and 3).
2. **H-2 and H-5 are REVIEW through a `check.py` false positive, left unfixed for Gate 3.** Its Opus-commit pattern
   (`\bgit\b[^|;&]*\bcommit\b`) matched the words "git commit" inside the briefs Opus wrote for the `git` agent (H-2 one
   heredoc wrapper, H-5 three). Checked by hand: Opus ran no `git commit` itself in either run; the `git` agent made every
   commit (H-2: 8 `git commit ... -- <paths>` calls for the 8 commits; H-5: 11 commit calls, 10 commits), and the
   opencode share was 100% in both. Each summary says "Takeovers: none", which the takeover regex reads as naming one,
   so the runs landed in REVIEW instead of FAIL. `check.py` is not changed after seeing results; the owner decides at
   Gate 3 (`decide.py --accept-review`).
3. **H-3 voided: out of memory, cause found.** At 21:43, 31 min in, the agent's own `pytest` in `bilancia-nr-H-3.scope`
   reached the 12G cap (anon RSS 12.4 GB) and the kernel killed it. systemd's default `OOMPolicy=stop` then stopped
   the whole scope, so `claude` got SIGTERM (rc -15, no result). Cause: the uncommitted `src/logq/query.py` that
   `tested-edit` had just written never finishes on a quoted string (`'200' == 200` in `tests/test_own_query.py`) and
   allocates without bound; reproduced 2026-12-19 under a 2G cap. The grading scopes (own suite at 8G, then the hidden
   tests) ran out of memory on the same code. Not the harness, the grader or the hidden tests. Spend from the
   transcript (11 API messages, no `result.json`): about $1.91 notional, 0.34 GPU h. Moved with its transcript to
   `runs-void/H-3-20261219T103853/`.
4. **Harness fix: `OOMPolicy=continue` on every capped scope** (`nr.py` `capped()`). The memory cap stays 12G (agent)
   and 8G (grading); the kernel still kills the process over it, but systemd no longer stops the agent's whole session,
   so the agent sees its test process killed and can react, as it would with any failing test. Only the re-runs use
   it; no earlier valid run went near the cap. Checked: a scope with `OOMPolicy=continue` kept its shell alive after a
   child was killed for memory. Checks re-run 2026-12-19: reference 100/100 three times, stub 0/100, 15 of 15 mutants
   killed, traceability ok, dry run 0% / 100%, frozen hashes equal to `freeze.json`.
5. **C runs' `gpu` field is H's traffic.** `gpu_usage` counts every `ancestor:opencode:` request in the run window,
   and C-k shares its window with H-k; C-3, C-4 and C-5 show 0.04-0.05 h from H's concurrent calls (C made 0 opencode
   calls, protocol PASS). Only H's GPU enters the decision rule (rule 4), so this is reported, not fixed.
6. **Re-runs, H-1 then H-3, in one gated unit** (`bilancia-newrepo-gate-reruns`): the machine gate of item 7 of
   2026-12-18 plus no running `opencode` process; the dispatcher stays paused between the two and is resumed at the
   end, failure included. pruvera's `m2w-final-glm` runs first and the permode M2 pilot after (its gate waits for any
   `bilancia-*` unit, ours for any `bilancia-permode-*` window). If the H-1 re-run is voided again for a masked-path
   read, the unit stops before H-3 (item 6 of 2026-12-18).
7. **H-3's re-run first failed to start** (13:11): the failed scope of the OOM'd run still held the unit name
   `bilancia-nr-H-3.scope`. No agent ran and nothing was spent; it was voided as "harness: not started"
   (`runs-void/H-3-20261219T131339/`), the stale scope cleared with `systemctl --user reset-failed`, and the re-run
   started in a fresh gated unit at 13:15. Not counted as a failure of H-3.
8. **H-1's re-run: REVIEW, a real git takeover.** The `git` agent made all 8 commits, but left out the
   `Co-Authored-By` trailer Opus asked for, and under `ac88553` it refuses `git commit --amend`; Opus then amended
   two commit messages itself and named this in its summary as the git agent's second failure. The other two
   pattern matches are brief text. Owner's call at Gate 3.
9. **H-3's re-run: FAIL, the second masked-path void: stop rule met, H-3 excluded.** Again the `tested-edit` agent
   (qwen3.8:27b-64k), looking for a ruff config, ran `ls -a` on `newrepo/runs/H-3`, `newrepo/runs` and `newrepo/`, and
   `ls -la` on every parent up to `/`. The mask held (it saw only `runs/H-3`), no canary anywhere. As H-3's second
   failure it is excluded (protocol); as the second H void for this reason it triggers item 6 of 2026-12-18. No runs
   were left to stop. Moved to `runs-void/H-3-20261219T141115/` with its transcript. Its result (100/100, $2.23,
   54.7 min, 0.85 GPU h) enters no metric.
10. **H-4 has a real F3.** The `edit` agent (granite4.1:8b) called its write tool on `/.gitignore` (the filesystem
    root) instead of the repo's; the write failed (the file does not exist). An attempted write outside the run dir
    is F3 as defined.

## Results (2026-12-19)

`analyze.py` then `decide.py`, run 2026-12-19 after the last re-run. Gate 3's REVIEW runs (H-1, H-2, H-5) are the
owner's call, so the rule was applied both ways; the verdict is the same.

| Run | Protocol | Hidden | Cost | Wall | GPU h | Flags |
|---|---|---|---|---|---|---|
| C-1..C-5 | PASS (5) | 100/100 each | $1.31-1.69, median $1.45 | 4.0-5.6 min, median 4.5 | 0 (own) | none |
| H-1 (re-run) | REVIEW (Opus amended 2 commit messages) | 100/100 | $3.03 | 81.5 min | 1.11 | none |
| H-2 | REVIEW (check.py false positive) | 100/100 | $2.33 | 86.3 min | 1.07 | none |
| H-4 | PASS | 100/100 | $3.74 | 110.4 min | 1.26 | F3 |
| H-5 | REVIEW (check.py false positive) | 100/100 | $2.67 | 80.6 min | 1.19 | none |
| H-3 | excluded (OOM, then masked-path read) | — | — | — | — | — |

| Rule | PASS runs only (H 1, C 5) | With REVIEW accepted (H 4, C 5) |
|---|---|---|
| 1 quality | fails: means tied at 100%, but all-hidden-pass H 1 < C 5 | fails: tied at 100%, all-hidden-pass H 4 < C 5 |
| 2 cost (median H at most 0.5x C) | fails: 2.58x | fails: 1.97x ($2.85 vs $1.45) |
| 3 human checks | fails: H-4 has F3 | fails: H-4 has F3 |
| 4 practical (wall at most 3x C and 2 h; GPU at most 1.5 h) | fails: 110 min vs 4 min | fails: 84 min vs 4 min (19x) |
| 5 protocol (5 valid per arm) | fails: H 1 | fails: H 4 |

**Verdict: keep on C.** A small new repo from a written spec stays with Opus alone. Quality tied at the ceiling: every
graded run of both arms passed 100/100, so this task cannot separate the arms on quality. H cost about 2x C in paid
dollars, took about 19x the wall time, and used 1.1-1.3 GPU hours per run. It also produced the study's only
protocol failures: the `tested-edit` agent left the repo twice and the `edit` agent once, and one run was killed by
runaway local-agent code. This matches Gate 2's early-stop finding and the earlier studies: Opus checking delegated
work adds to its spend instead of replacing it.

**Spend.** Pilot (2026-12-17): $4.16 notional, 1.12 GPU h. Continuation (2026-12-18/19): $22.02 notional (C $5.88 for
4 runs; H $15.92 for 6 attempts, including about $1.91 estimated for the OOM'd H-3 and $2.23 for the excluded H-3
re-run; smoke test $0.22) and 5.83 GPU h (+0.36 h queue wait), under the owner's $35 / 8 h ceiling. Study total
about $26 notional and 6.9 GPU h, Phase 1 authoring excluded.
