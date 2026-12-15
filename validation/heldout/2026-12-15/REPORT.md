# Held-out review of pwcoco_fast: report of the first run (15 December 2026)

Written down by the orchestrating session from the reviewer's final message of phase 2 (the reviewer could not create this file itself).
Reviewer: Claude Sonnet 5.5 in Claude Code, a fresh agent with a brief only. Port: Claude Opus 5.5.

Binary: SHA-256 `808c2e80ed9c53acb2e5db8b2c89449923bc507294160a465085c71b29269b5c` (commit 47e19d0), checked in the job.
Manifest: SHA-256 `85251c29d8456341480c1d7b32e67101bc374a57e2f3bae546214dbb888943e8`.

## First run (932 calls, one core each)

| run | identical | stop as expected | allowed (default) | differing |
|---|---:|---:|---:|---:|
| `--exact`, 1 thread | 854 | 70 | – | **8** |
| `--exact`, 70 batch calls, 8 threads | 67 | 0 | – | **3** |
| default, 1 thread | 7 | – | 889 | **36** |
| default, 70 batch calls, 8 threads | 5 | – | 65 | **0** |

The comparison script crashed once after the tool had run, on a type error; that `--exact` 1-thread pass was run again unchanged.
Batch files and exit statuses are identical at 1 and 8 threads in both modes.

### The 8 `--exact` differences

* **c0657, c0676, c0677, c0697 (damaged panels): the tool is right, the expectation was wrong.** The tool stops (exit 3, zero pivot at
  `conditional.cpp:646`); the original exits 0 with a result. valgrind on the original shows an uninitialised value in Eigen. The
  reviewer's rule only caught undefined behaviour that crashes or varies between runs.
* **c0757: a real difference.** With a repeated `--sum_stats1`, the tool runs a batch of 2 pairs; the original takes the last value.
  The default mode differs the same way.
* **c0941: a real difference.** A batch table without a `sum_stats1` column exits 2, though `AGENTS.md` says an absent column takes the
  command-line value.
* **c0942, c0943: the reviewer's rule was wrong.** The original exits 0 on a missing file, so "a pair fails when the original exits
  non-zero" gave an expected exit 0. The tool exits 1, as `AGENTS.md` says.

The 3 differences of the batch calls at 8 threads are c0941, c0942 and c0943 again.

### The 36 default-mode differences

All in the log or standard output only; none in a result file.

* 33: the thread echo ("1 threads" against the original's default of 8): the reviewer's one-core setup.
* 3: the corrected spelling "statistics". `docs/CORRECTIONS.md` says wording fixes carry no Note, so the reviewer's rule was too strict.

The Notes were checked independently with `--no-fix`: of 582 calls whose result files differ from the original's, 579 are reproduced
exactly by turning off the corrections the Notes name. Two (c0666, c0668, panel chromosome X) also need correction 11, which only turns a
silent no-op into an error exit; the third is c0757.

### The comparison can fail

One hexadecimal digit of one expected `log.txt` hash (c0001) was changed: a violation was reported.

### Overlap with the port's key

No call shares input data with it. Four input files match, all empty. 400 of the 845 two-file calls have an option list that occurs in
the key, on other data. 1 of the 11 public loci falls in one of its 100 windows.

## Findings from reading the port (section 5 of review-port)

* **F1** (`src/batch.rs:1108-1112`): a `--batch` table must contain `sum_stats1` and `sum_stats2`, against `AGENTS.md`. Checked with c0941.
* **F2** (`src/main.rs:100-118`): repeated `--sum_stats*` options accumulate into a batch. Checked with c0757.
* **F3** (README, "Install"): it says glibc 2.17 or newer. `objdump -T` shows the binary under review needs GLIBC_2.39 (`pidfd_getpid`).
* **F4**: the zero-pivot stops (`src/cond.rs:743,748,833,840,913,923`, `src/sparse.rs:83`) have no case in `tests/exact_stops.tsv` and no row
  in the table of `docs/VALIDATION.md`. valgrind shows they are justified.
* **F5** (`tests/golden.rs`, `default_vs_exact`): the test adds corrections the run did not note and compares only result files, so it is
  weaker than the claim of `docs/CORRECTIONS.md`. The claim holds on the held-out set.
* **F6**: 157 of the 720 per-object cases are compared with the port's own output for another setting, yet README and VALIDATION count all
  720 as identical to the per-object build of the original.
* **F7**: `golden` does not fail on a case with no key entry.
* **Nothing found:** special-casing of test inputs, an edited key, or a wrong count of the README-build comparison (615 of 771).

## What phase 1 saw of the original

* **`-O2` against the unoptimised build (5 runs apart from the 21 time-outs):** the `-O2` run was killed at the 150 s limit under load, so
  its files are a prefix of the other's. No byte differs.
* **The 2 calls where two runs differed: the reviewer's mistake.** Their log files are named `.txt` and `in.txt`, so the normaliser did
  not strip the time stamps. The original reproduces; both calls were excluded wrongly.
* **The thread-dependent call: the reviewer's mistake.** The command ends in a bare `--sum_stats1`; the thread test appended
  `--threads 1`, which became its value.

Spend: about $2.52 for the set in total.

Files: `verdict/` (first-run results), `scripts/verdict.py`, `scripts/nofix.py`, `scripts/overlap.py`, `scripts/vg.py`.
