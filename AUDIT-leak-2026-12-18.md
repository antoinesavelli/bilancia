# Answer-leak audit, 2026-12-18

Read-only audit. Scratch scripts are not kept here. The transcripts were read for evidence; this file records
only run ids and counts.

## The leak

`bench.py` `prepare` (and its copies `effort/bench.py` and `devstral/dbench.py`; `large/large.py` calls
`bench.prepare`) builds each task repo like this:

```
git clone --no-local <real repo>; git checkout -B bench <parent>; git remote remove origin
```

The clone keeps the local `main` branch (the real repo's tip at clone time, a descendant of the reference
commit) and all of main's objects. `remote remove` deletes only `origin/*`. In transcripts, `git branch -a` prints
`* bench main`. Two more channels:

- **The real repos stay readable.** `<storage>/corsu/<repo>` is a symlink to `repos/corsu-repos/<repo>`.
  The task's own `setup` reads it, and nothing sandboxes it.
- **`/tmp/pytest-of-<user>` is shared.** Concurrent runs, and the grading of those runs with the hidden tests,
  leave temp folders named after hidden tests. pruvera A-1, A-2 and A-3 listed these folders. A-2 traced one of
  them back to the reference commit.

| Study | Harness | Leaky? |
|---|---|---|
| Pilot 2026-11-19 (`runs-pilot/`) | `bench.py` | yes |
| Controlled A/B 2026-11-19/20 (`runs/*-A-*`, `*-B-*`) | `bench.py` | yes |
| Arm C 2026-11-20 (`runs/*-C-*`) | `bench.py` | yes |
| Effort 2026-11-23/24 (`effort/`) | `effort/bench.py` (same `prepare`) | yes |
| Large 2026-11-23/24 (`large/`) | `bench.prepare`; the prompt asks the agent not to peek (`NO_PEEK`), and that is all | yes |
| Devstral 2026-11-23/24 (`devstral/`) | `dbench.py` (same `prepare`) | yes |
| Sonnet 4.6 D/E and pilots F-I, 2026-12-10/11 (`runs/*-[D-I]-*`) | `bench.py` | yes |
| Lookup 2026-11-20 (`lookup/`) | a fixture tree with no reference commit; 0 reads of the real pruvera in 198 transcripts | no |
| newrepo (`newrepo/`) | `git init` from a spec; hidden tests copied in only at grade time | no |
| Session mining; permode (not run) | no task repo | n/a |

## Detection

Every graded run's session (by `result.json` `session_id`) was scanned in `home/*/.claude/projects`, including
the subagent transcripts. The scan looked at tool inputs for:

- the reference hash and any hash not an ancestor of the parent, at 7 or more characters, checked against the
  real repo;
- `git` naming `main`, `master`, `origin/`, `--all`, `branch -a`, `rev-list`, `reflog`, packed refs or refs;
- any path into the real corsu repos.

Tool outputs were scanned for the reference hash. Each hit was then checked by hand.

- **Used:** the run saw the reference change itself: its diff, a later version of a changed file, or the hidden
  tests.
- **Looked:** the run reached history or the real repo but saw only commit subjects, file lists or names it
  already had.
- **Clean:** no access found.

## Per-study tables (graded runs only)

**Pilot** (4 runs): 1 used, 0 looked, 3 clean.

| Run | Class | Hidden |
|---|---|---|
| pastore-retention-B-1 | used (`git show` of a later commit, the hidden test file included) | 14/14 |

**Controlled A/B** (36 runs): 3 used, 9 looked, 24 clean.

| Arm | Used | Looked | Clean |
|---|---|---|---|
| A (18) | pruvera-retention-A-2: a Sonnet unit ran `git show` on the reference and saw part of a hidden test; scored 108/163, the same as clean-ish A-3 | pastore-retention-A-3 (grepped the real repo: names and line numbers only); pruvera-retention-A-1 (`--stat` of the reference), A-3; torra-read-memory-A-1, A-3 | 12 |
| B (18) | pastore-retention-B-2 (read the real repo's `runner.py`), B-3 (grepped the real repo's `prune_run_dirs` signature): both 14/14 | torra-preview-B-2; torra-read-memory-B-1, B-2, B-3 | 12 |

**Arm C** (18 runs): 2 used, 4 looked, 12 clean.

| Used | Looked |
|---|---|
| pastore-retention-C-1 (`git show 9da0beb` in the real repo), C-3 (`git grep` over `rev-list --all`, then `git show` of a later `runner.py`): both 14/14 | pruvera-retention-C-1; torra-read-memory-C-1, C-2, C-3 (C-3 grepped the newest commits; it saw doc lines only) |

**Effort** (14 runs): 0 used, 1 looked (torra-read-memory-high-1, `log --all -S`, subjects only), 13 clean.

**Large** (6 runs): 0 used, 2 looked (pastore-fleet-N-1 and S-1, `log --all`, subjects only), 4 clean.

**Devstral** (24 runs): 0 used, 0 looked, 24 clean.

**Sonnet 4.6 D/E plus pilots F-I** (39 runs): 0 used, 1 looked (torra-path-warnings-D-1 ran ruff and mypy from the
real torra `.venv`; it read no source), 38 clean.

**Total:** 141 graded runs: 6 used, 17 looked, 118 clean. All 6 "used" runs fall on 2 tasks, pastore-retention
(5) and pruvera-retention (1). Four of them are the only 14/14 runs in `runs/`.

## Recomputed headlines (`runs/`, mean of the per-run hidden pass rate)

"Excl." drops the used runs, as the mean of per-task means, so the cells stay balanced. "As fail" scores the used
runs 0 and fails their all-pass.

| Arm | README | Excl. used | Used as fail | Excl. used + looked | All hidden pass (README → excl.) |
|---|---|---|---|---|---|
| A | 73.1% | 73.2% | 69.4% | 75.7% (n=12) | 0/18 → 0/17 |
| B | 85.0% | 75.5% | 73.9% | 79.7% (n=12) | 4/18 → 2/16 |
| C | 83.7% | 75.0% | 72.6% | 79.3% (n=12) | 3/18 → 1/16 |
| D | 71.7% | 71.7% | 71.7% | 70.8% | 0/17 |
| E | 72.2% | 72.2% | 72.2% | 72.2% | 0/18 |

[Corrected 2026-12-23: the "Excl. used + looked" column and D's row are plain run means, not means of per-task
means. As task means that column is A 74.9%, B 71.7%, C 70.8%, D 68.0%, E 72.2%, and D's "Excl. used" is 68.5%.
After that exclusion A and B no longer cover the same tasks; on the 4 they share, A minus B is -3.3 points. No
verdict below rests on the column.]

pastore-retention per arm (README → clean runs): A 19% → 19% (all 3 clean); B 71% → 14% (B-1 only); C 74% → 21%
(C-2 only); D 14%; E 38%. Every clean pastore-retention run in every arm and at every effort level failed the same
`prune_run_dirs` interface tests. The only exception is E-3, at 10/14. The arms that "got it right" did so only by
reading the answer. Cost and time are untouched: A $3.54 / 21.3 min vs B $1.09 / 5.4 min (excl.: $3.41 vs $1.12).

## Conclusion verdicts

| Conclusion | Verdict |
|---|---|
| Controlled: A 73% vs B 85% hidden pass | **Flips to roughly a tie**: 73% vs 76% (excl.), 69% vs 74% (as fail), n = 3 per cell |
| Controlled: A costs about 3x and takes about 4x the time | **Holds** |
| Controlled: A's losses are interface choices (pastore `prune_run_dirs` order, torra `bash: -c:`); "B got each right 2 of 3 times" | **Flips for pastore**: B's 2 correct runs are B-2 and B-3, both used. **Holds for torra-shell-syntax**: all clean, B 2/3 vs A 0/3 |
| Arm C matches B; the revised rule costs nothing | **Holds**: B 75.5% vs C 75.0% excl., cost within 10% |
| C "removes the orchestration penalty" | **Weakens**: the quality penalty was mostly leak. What C removes is the cost and time penalty |
| "On pastore-retention C fixed A's loss (74% vs 19%)" | **Flips**: clean C is 21% vs A 19% |
| Effort: no gain from high or xhigh; keep medium | **Holds** (0 used) |
| Effort: "pastore-retention fell to 14-21% … from 71-74% for B and C, so its drop comes from the harness" | **Flips**: there was no drop. Clean B and C score 14% and 21% |
| Large: splitting tied or lost at 1.3x the cost and 2.4x the time | **Holds** (0 used; 2 runs saw subjects only) |
| Devstral: D cost 2.6x and took 6x the time, never more correct | **Holds** (all clean) |
| Sonnet 4.6 D vs E: no detectable difference, -3.7 pts, 1.6x the cost | **Holds** (0 used) |
| Lookup: delegating never lowered Opus's spend | **Holds** (not leaky) |

## Owner's user rules (`CLAUDE_USER.md`)

- **"On Opus" opening: "passed fewer acceptance tests than Opus alone (73% vs 85%) at 3x the cost and 4x the
  time."** The 73% vs 85% half no longer holds (73% vs 76% once the leak is removed); the cost and time half
  holds. **"The plan fixed a wrong interface once and every unit inherited it"** is weakened: the pastore example
  is a miss every clean arm shared. It still rests on torra-shell-syntax and on large's pastore 9ae6e6c.
- **Rule 1 (lookup, 2026-11-20), rule 4 (large, "1.3x the cost"), and the skills' "2.6x the paid tokens"
  (devstral):** all hold.

## README lines to change (owner's edit; this audit does not touch README)

- **L49:** the pastore-retention row's B 71% becomes "14% (2 of 3 runs read the answer; see AUDIT-leak-2026-12-18)".
- **L55:** the All row becomes "A 73% / B 76% excluding the 2 B runs that read the answer (85% as published)".
- **L57:** "All hidden tests passing: A 0/18, B 4/18" becomes "A 0/17, B 2/16 without leaked runs".
- **L59-60:** replace "B got each right 2 of 3 times" with "on torra B got it right 2 of 3 times; on pastore no
  clean run of any arm got it right, and B's 2 correct runs read the reference".
- **L80:** C becomes 75.0%, 1/16 all-pass, excluding C-1 and C-3.
- **L83:** "On pastore-retention C fixed A's loss (74% vs 19%)" becomes "C-1 and C-3 read the reference; clean C-2
  scored 21% vs A 19%".
- **L85-86:** the verdict becomes "costs nothing against the native harness and removes the orchestration cost
  and time penalty; the quality gap with A was mostly the leak".
- **L132-133:** replace with "pastore-retention scored 14-21% at every level, the same as clean B and C runs; the
  published 71-74% came from runs that read the answer".
- **New paragraph under Controlled benchmark:** "Harness leak (2026-12-18): task repos kept `main` and the real
  repo was readable. 6 of 141 runs used the answer. See AUDIT-leak-2026-12-18.md."
