# Numbers and their sources

The numbers in `README.md`, mapped to the file and line they came from. Paths are relative to the
repository root; `RESULTS.md` is bilancia's original README, cited by line. "Computed" marks a ratio the
draft derives from sourced numbers. Line numbers are as of 2026-12-23. `reproduce.py` reruns the published analyses.

Not published: `lookup/grades.jsonl`, `*/ledger.jsonl`, `runs-void/`, `result.json`, `diff.patch`, transcripts and
`sessions.csv`. The lookup study therefore has no public data.

## Thesis, why, method

| Draft number | Source | Note |
|---|---|---|
| 8 split studies, 2 stopped early | the draft's own count: A/B, lookup, large, devstral, Sonnet 4.6, newrepo, permode, cascade | Arm C and effort test a rule and a setting, not a split; cascade added 2026-12-21 when probe 2 ended |
| 1,493 sessions | `RESULTS.md:23` | |
| 100 hidden acceptance tests | `RESULTS.md:197`; `newrepo/PLAN.md:322` | |
| 85 runs; $20, $8, $0.20 per million tokens | `permode/PLAN.md:27` | Opus 5.5 notional rates fitted from `result.json` files |
| 7 points; arXiv 2611.33893 | `sonnet46/PREREG.md:39-40`; `newrepo/PLAN.md:143` | |
| 20,000 draws | `sonnet46/PREREG.md:74`; `newrepo/PLAN.md:132-133`; `permode/PLAN.md:125-126` | |
| 141 graded runs: 6 used, 17 looked, 118 clean; two tasks | `AUDIT-leak-2026-12-18.md:86-87`; `RESULTS.md:66-67` | |
| Six earlier studies without a written decision rule | `RESULTS.md:16-187` (no rule stated); `effort/RESULTS.md`, `large/RESULTS.md`, `devstral/RESULTS.md` (no rule stated) | Pilot, A/B, C, lookup, effort, large, devstral are 7 sections; the pilot is reported separately as uncontrolled, so 6 |

## Controlled A/B

| Draft number | Source | Note |
|---|---|---|
| 6 tasks x 3 reps x 2 arms; pastore 1, torra 4, pruvera 1 | `RESULTS.md:42-43` | |
| Every reference passes 100% | `RESULTS.md:45` | |
| A 73.2%, B 75.5% (corrected) | `AUDIT-leak-2026-12-18.md:96-97` | `RESULTS.md` rounds to 73% vs 76% (`RESULTS.md:55`) |
| 73.1% vs 85.0% as first reported | `RESULTS.md:84-85` | |
| All-pass A 0/17, B 2/16 | `RESULTS.md:57`; `AUDIT-leak-2026-12-18.md:96-97` | |
| Regressions 0 | `RESULTS.md:57` | |
| $3.54 vs $1.09; 21.3 vs 5.4 min | `RESULTS.md:55` | |
| 3.3x cost, 4.0x time | computed from `runs/*-{A,B}-*/grade.json`: 3.544 / 1.087 = 3.26; 21.33 / 5.35 = 3.99 | `AUDIT-leak-2026-12-18.md:117` and `CLAUDE_USER.md` say "3x" and "4x". Older texts say 3.2x |
| 3.2x and 4.2x with the used runs removed; -2.3 [-8.5, +1.4]; +0.6 without torra-shell-syntax | computed: `analyze.py`, last block | Per-task means. As plain run means the ratios are 3.0x and 4.2x |
| Solo Opus kept the prefix in 6 of 9 | computed from `hidden.failing` in `runs/torra-shell-syntax-{B,C}-*/grade.json` and `effort/runs/torra-shell-syntax-*/grade.json` | B 1, C 2, effort 3 |
| Sonnet $0.67 of $3.54 | `RESULTS.md:58` | |
| torra-shell-syntax: A 0/3, B 2/3 (all clean) | `AUDIT-leak-2026-12-18.md:118`; `RESULTS.md:60` | |
| n = 3 per cell | `RESULTS.md:62` | |

## Arm C

| Draft number | Source | Note |
|---|---|---|
| 75.0%, 1/16 (corrected); 83.7% as first reported | `RESULTS.md:86`; `AUDIT-leak-2026-12-18.md:98` | |
| $1.16, 5.9 min vs $1.09, 5.4 | `RESULTS.md:85-86` | |
| Cost within 10%, time about 11% higher | `RESULTS.md:88`; computed: 1.16 / 1.09, 5.94 / 5.35 | |

## Lookup

| Draft number | Source | Note |
|---|---|---|
| 33 questions, 4 arms, one run each | `RESULTS.md:97-102` | |
| Exact 33, 32, 33, 33 of 33; median s 6, 24, 12, 13 | `RESULTS.md:106-109` | |
| Opus spend $0.297, $0.307, $0.315, $0.313 | `RESULTS.md:112-113` | Table gives H $0.315 total minus $0.003 subagent = $0.312; text says $0.313. Rounding; the raw mean of H's Opus spend is $0.3125 (`lookup/grades.jsonl`), so the text's $0.313 is right |

## Effort

| Draft number | Source | Note |
|---|---|---|
| Planned 6 x 3 x 3; 14 graded runs; n = 1 | `effort/RESULTS.md:25-27` | |
| 4 tasks at all 3 levels | `effort/RESULTS.md:42`; `RESULTS.md:127` | |
| 67.5%, 67.1%, 70.3%; $0.90, $1.16, $2.63; 1.0x, 1.3x, 2.9x; 6.8 and 11.3 min | `effort/RESULTS.md:46-48` | |
| A gain under about 10 points is invisible | `effort/RESULTS.md:66` | |

## Large

| Draft number | Source | Note |
|---|---|---|
| torra 7b7f10d 23 files ~10 areas; pastore 2225118 11 files 2 modules; pastore 9ae6e6c 8 files 13 fixes | `large/RESULTS.md:27-29`; `RESULTS.md:147-148` | |
| 8-23 files | `large/RESULTS.md:27-29` | |
| 3-5 Sonnet units | `RESULTS.md:156`; `large/RESULTS.md:56` | |
| 64.5% vs 63.9%; 20.6% vs 19.8%; 0 regressions; $13.75 vs $17.75; 42 vs 98 min | `large/RESULTS.md:45-50`; `large/large.py summary` | |
| 72.6% vs 70.7%; 45.2% vs 42.0% as per-task means | computed from the table at `large/RESULTS.md:39-44` | |
| 1-7 tests; 1.3x; 2.4x | `large/RESULTS.md:52` | |
| 7 tests lost to the plan's signature | `large/RESULTS.md:61` | |

## Devstral

| Draft number | Source | Note |
|---|---|---|
| devstral-small-2:24b | `devstral/RESULTS.md:26` | |
| 4 commits; 5-29 files; 3 reps | `devstral/RESULTS.md:12-17,33` | |
| 12/12 vs 11/12; $0.36 vs $0.94; 1.9 vs 11.7 min | `devstral/RESULTS.md:47-48` | |
| 2.6x; 6.1x; about 4 GPU minutes per run | `devstral/RESULTS.md:50` | |

## Sonnet 4.6

| Draft number | Source | Note |
|---|---|---|
| Rule: +7 points and 4 of 6 | `sonnet46/PREREG.md:39-42` | |
| 18 E, 17 D valid | `sonnet46/PREREG.md:139` | |
| -3.7; [-12.2, +0.4]; D >= E on 3 of 6 | `sonnet46/PREREG.md:150-151` | |
| $3.27 vs $1.99; 1.6x; 15.9 vs 10.7 min; no all-pass run | `sonnet46/PREREG.md:155-157` | |
| Mean gap -1.0 without E-3 (10 of 14) | computed from `runs/*-[DE]-*/grade.json` | |
| Second re-run; voided -13.6 output | `sonnet46/PREREG.md:90-93` | |
| Three runs with too few subagent calls | `sonnet46/PREREG.md:152-153`; `sonnet46/PREREG.md:79-81,88-89` | |
| pastore-retention D over 2 reps | `sonnet46/PREREG.md:88-89,143` | |
| Side pilot +7 at 1.0x, -2 at 1.2x, 0 at 3.3x | `sonnet46/PREREG.md:129-131` | n = 1 per cell |
| The pre-registration's 26 tasks | `sonnet46/PREREG.md:43-44,161` | |

## newrepo

| Draft number | Source | Note |
|---|---|---|
| 7 modules | `newrepo/PLAN.md:27` | |
| 5 valid runs per arm; 0.5x; 3x and 2 h; 1.5 GPU h | `newrepo/PLAN.md:130-140` | |
| 100/100 in every graded run | `newrepo/PLAN.md:461-465` | |
| C median $1.45, 4.5 min | `newrepo/PLAN.md:461` | |
| 4 graded H runs; 1.07-1.26 GPU h | `newrepo/PLAN.md:462-465`; `RESULTS.md:203` | PLAN text (L477) rounds to 1.1-1.3 |
| 2.58x on the PASS run alone; 3 of 4 H runs under review | `newrepo/decide.py`; `newrepo/runs/*/protocol.json` | 1.97x needs `--accept-review` |
| About 1.8 times as many tests | computed from `newrepo/runs/*/grade.json`: median own-suite passes H 367.5, C 200 | |
| H median $2.85, 1.97x | `newrepo/PLAN.md:471` | |
| 84 min, about 19x | `newrepo/PLAN.md:473` | |
| All-pass 4 vs 5 (rule 1) | `newrepo/PLAN.md:470` | See conflict 1 |
| About $26, 6.9 GPU h | `newrepo/PLAN.md:485-486` | |

## permode

| Draft number | Source | Note |
|---|---|---|
| 22 native runs; median 25% of output; a median of about 10% of cost | `permode/PLAN.md:28` | About 15% at 2.35 characters per token (`newrepo/PLAN.md:359`); `permode/ceiling.py` assumes 3.5 |
| 8 tasks | `permode/PLAN.md:87-88`; `cascade/PLAN.md:79-80` | |
| Pilot 2 tasks x 1; stop at 1.25x or 0/2 vs 2/2 | `permode/PLAN.md:138-140` | |
| 0.85x | `permode/PLAN.md:128` | |
| N $1.97, D $2.29, 1/2 correct each, D/N 1.17 | `permode/PLAN.md:209` | |
| 15.5-15.8 vs 3.6-4.7 min | `permode/PLAN.md:196-199` | |
| D/N 1.06 over one pair | `permode/PLAN.md:210-211`; `permode/pilot-M2.txt:6` | |
| 57-60% before first handoff; about 0.95x | `permode/PLAN.md:332-334` | |

## cascade

| Draft number | Source | Note |
|---|---|---|
| Six checks | `cascade/PLAN.md:59-65`, amended by `cascade/PLAN.md:360-379` (amendments 26-27) | |
| Amended G accepts 5 of 8 references | `cascade/PLAN.md:396-397` | |
| 8 tasks; probe 8 x 1 | `cascade/PLAN.md:79-80,137` | |
| Stop: fewer than 2 of 8; 2 or more of 8 | `cascade/PLAN.md:137-139` | |
| 0 of 8 passed G; 7 of 8 failed `3_new_test`, `6_scope` | `cascade/probe1/probe-M2.txt:1-8,10` | The 8th (torra-bd440b3) failed check 5 |
| 3 of 8 valid | `cascade/probe1/probe-M2.txt:9` | |
| 3 opencode errors, 2 masked-path references | `cascade/probe1/runs/*/protocol.json` | One masked-path run also logged a gateway request for an unrouted model |
| Verdict label; 0.456 GPU h over the valid runs | `cascade/probe1/probe-M2.txt:11-13` | 0.613 h over all 8 final runs: sum of `gpu.run_h` in `cascade/probe1/runs/*/grade.json` |
| Title model gpt-oss:20b, then granite4.1:8b | `gpu.by_model` in `cascade/probe1/runs/*/grade.json` and `cascade/runs/*/grade.json` | |
| 65,536 tokens; the missing `limit` | `cascade/PLAN.md:426` | |
| Opus spends most before handoff (60-76% of N's run) | `cascade/PLAN.md:29-31` | |
| 35 of 36 | `cascade/PLAN.md:36` | pruvera's M2-wide final; not re-checked in pruvera |

## Earlier work

| Draft number | Source | Note |
|---|---|---|
| Pilot: 2 tasks, 1 rep, 4 runs, zero subagent calls | `RESULTS.md:16-19` | |
| 901k vs 320k; 443k | `RESULTS.md:34` | Mined from `sessions.csv`, which is not publishable |

## Limits

| Draft number | Source | Note |
|---|---|---|
| 1-5 reps per cell; 1-8 tasks per study | computed from the sections above | Lookup has 33 questions, counted apart |

## Conflicts between sources

The draft follows the later or more specific source in each case and says so here.

Conflicts 1-4 were corrected in their source files on 2026-12-21, each with a dated note; the original
wording is kept where the file is a pre-registration. Conflict 6 needed no change.

1. **newrepo, rule 1.** `RESULTS.md:206-207` first said H "failed every rule except quality, which tied at the
   ceiling" (since corrected). `newrepo/PLAN.md:470` says rule 1 fails both ways: means tie at 100%, but the all-hidden-pass
   count is H 4 vs C 5 (H had fewer valid runs). The draft follows the PLAN: quality tied, rule 1 failed
   formally on the count.
2. **Effort, pastore-retention drift.** `effort/RESULTS.md:63-65` first said the task "fell from 71-74%" because of
   the harness. The audit (`AUDIT-leak-2026-12-18.md:123`) and `RESULTS.md:139-140` say there was no drop: the
   71-74% came from runs that read the answer. `effort/RESULTS.md` predates the audit and was corrected on 2026-12-21.
   The draft follows the audit.
3. **Pre-audit A/B figures in later plans.** `sonnet46/PREREG.md:9` ("73% vs 85% ... 3.2x"),
   `sonnet46/PREREG.md:159` ("orchestration -12 points") and `newrepo/PLAN.md:13-14` ("73% vs 85%") quote the
   A/B result before the leak correction. The draft uses the corrected 73.2% vs 75.5%.
4. **newrepo H-1 cost.** `permode/PLAN.md:16-17` cites "newrepo H-1 $2.71 vs C-1 $1.45, 84 vs 5 min". That is the
   pilot H-1 (`newrepo/PLAN.md:353`, $2.7120), later voided; the results table's H-1 is the re-run at $3.03
   and 81.5 min (`newrepo/PLAN.md:462`). The draft uses only the results table.
5. **Audit coverage of permode.** `AUDIT-leak-2026-12-18.md:36` lists permode as "not run". The audit is dated
   2026-12-18; permode's pilot ran 2026-12-19 with the `git archive` build. Not a conflict in numbers, a date.
6. **Lookup H spend.** $0.312 from the table vs $0.313 in the text (`RESULTS.md:109,112`). Rounding: the raw mean is $0.3125 (`lookup/grades.jsonl`); $0.313 is right, the table subtraction rounds twice.
7. **The brief's "each study fixed its decision rule before the runs".** Only the four later studies have a
   written decision rule fixed before runs. The draft says so in its method section.

## Cascade probe 2 (added 2026-12-21 by the coordinating session)

| Draft number | Source | Note |
|---|---|---|
| Up to 49 min (48.86) vs probe 1's 21 (21.12) | `cascade/probe-M2.txt` (torra-5237e6e row); `cascade/probe1/probe-M2.txt` (torra-bd440b3 row) | L wall time |
| 2 of 8 passed G; 5237e6e correct, 8f9ddc9 not | `cascade/probe-M2.txt` rows | |
| 8f9ddc9: 1 of 234 hidden tests failing | `cascade/runs/M2-torra-8f9ddc9-L-1/grade.json` (`hidden.passed` 233, `total` 234) | |
| Other 6 failed G, 5 on `3_new_test`/`6_scope`, 1 on `2_lint` | `cascade/probe-M2.txt` | |
| 1.89 GPU h over the final runs | sum of `gpu.run_h` in `cascade/runs/*/grade.json` | |
| Item 17 reads "incomplete"; the `explore` agent | `cascade/PLAN.md` item 17 and amendment 34; `cascade/runs/M2-torra-5237e6e-L-1/protocol.json` | |
| 2.95 GPU h in probe 2 | `cascade/ledger.jsonl` probe-end `spent`: 3.741 cumulative minus probe 1's 0.791 | includes voided re-runs |
| 3.74 GPU h, $0.04 Opus in total | `cascade/ledger.jsonl` last probe-end | the $0.04 is Phase 1's review smoke test |
| Protocol reasons; 1 of 8 and 0 of 4 readings | `cascade/runs/*/protocol.json`, `cascade/runs-void/*/protocol.json`; `cascade/PLAN.md` amendment 33 | |

