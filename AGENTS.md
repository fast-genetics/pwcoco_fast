# Using pwcoco_fast (notes for AI agents and scripts)

`pwcoco_fast` is one command-line binary for PWCoCo 1.1.1's analysis (pair-wise conditional and
colocalisation analysis: GCTA-COJO's stepwise selection on each of two sets of summary
statistics, then coloc's approximate Bayes factors on every pair of conditioned data sets). It
has two modes, with different code underneath:

* **default mode** (no mode option): PWCoCo's flow and files, with the selection and conditioning
  of [cojo_fast](https://github.com/fast-genetics/cojo_fast) (GCTA-COJO's method) and the
  colocalisation of [coloc_fast](https://github.com/fast-genetics/coloc_fast) (coloc's `coloc.abf`,
  including its rule for priors), both used as libraries; the original's errors corrected. Every
  value that differs from `--exact` is named in a `Note:` line (docs/CORRECTIONS.md). Use this
  unless an existing analysis must be reproduced.
* **`--exact`**: the direct port of PWCoCo 1.1.1's own code (`src/cond.rs`, `src/coloc.rs`,
  `src/panel.rs`, `src/run.rs`); it writes the bytes PWCoCo 1.1.1 writes, errors included. It is
  slower than the default mode with large reference panels (docs/BENCHMARKS.md).

Both modes have a batch mode: one data set against many, many against many, or a table of jobs,
in one call (see "Batch mode").

## What of the original is here, and what is not

| PWCoCo 1.1.1 | here |
|---|---|
| two summary-statistics files (`--sum_stats1`, `--sum_stats2`) | yes, byte for byte |
| two folders of files (folder mode, with and without `--pairwise`) | yes; `--exact` stops at the second pair that reaches the panel (see "Folder mode") |
| every option of `options.cpp` (list below), unknown options ignored as the original ignores them | yes |
| `--out_cond` (`.cojo` files), `--verbose` (`.badfreq` files), appending to an existing `<out>.coloc` | yes |
| the log (`<log>.txt` and standard output), with fmt 7.0.3's number formats and spdlog's layout | yes; time stamps in UTC (the original uses local time) |
| OpenMP threads (`--threads`) | `--exact` in a run of one pair (one call with one `--sum_stats1` and one `--sum_stats2` file): echoed in the log, as the original does; batch and folder modes, and the default mode: threads over pairs and data sets (results do not depend on it) |
| the Python interface of the original (`PYTHON_INC`), Windows builds | no |
| where the original crashes (exit 134 or 139) or reads undefined memory | `--exact` stops: a message on standard error naming the cause and the source line, exit status 3 (`tests/exact_stops.tsv`) |

Build: `./build.sh` (needs a Rust toolchain) gives `bin/pwcoco_fast` and runs `pwcoco_fast selftest`,
which checks the build against bundled results of the original (exit 0 when they agree). A worked
example: `examples/README.md`.

## Call it

```bash
pwcoco_fast --bfile panel --sum_stats1 gwas.txt --sum_stats2 eqtl.txt --out res --log log [options]          # default mode
pwcoco_fast --exact --bfile panel --sum_stats1 gwas.txt --sum_stats2 eqtl.txt --out res --log log [options]  # the original's bytes
```

Options: the original's names; a value is the next argument. "Exact" is what `--exact` (and the
original) does; "default" is what the default mode does differently. Defaults in brackets.

| option | meaning |
|---|---|
| `--bfile P` | PLINK 1 panel `P.bim`, `P.fam`, `P.bed` (required). Exact: a value shorter than 5 characters crashes the original (exit 3); a missing file ends the run as the original does (mostly exit 0). Default: a missing or malformed file is exit 5 |
| `--sum_stats1 F`, `--sum_stats2 F` (or `--phen1_file`, `--phen2_file`) | data set 1 and data set 2: two files, two folders (folder mode), or several files after one option (batch mode, below). The option given twice is not a batch: exact keeps the last value, as the original; default is exit 2 |
| `--out X` | prefix of every output (`pwcoco_out`); its folder must exist. Default: a missing folder is exit 8 before any work. Exact: a warning on standard error, the original's run (whose writes fail), exit 8 |
| `--log X` | log `X.txt`, appended to; folders in its path are created (`pwcoco_log`); if it cannot be opened, `pwcoco_log.txt`. The log's lines also go to standard output |
| `--p_cutoff P`, `--p_cutoff1 P`, `--p_cutoff2 P` | stepwise selection threshold for both, data set 1, data set 2 (5e-8). Default: must be in (0, 1], else exit 2 |
| `--collinear R` | collinearity threshold, clamped to 0.01-0.99 (0.9) |
| `--maf M` | panel MAF filter, clamped to 0-0.5; 0 turns it off (0.1) |
| `--freq_threshold F` | largest allele-frequency difference to the panel, clamped to 0-1 (0.2) |
| `--ld_window KB` | integer kb, capped at 10000 (10000) |
| `--top_snp N` | limit on the signals selected, clamped to 1-10000 (no limit). The limit is tested after each entry after the first, so 1 and 2 both give up to two signals, as in PWCoCo and in GCTA's `--cojo-top-SNPs` (GCTA 1.95.4 run on `gwas_t3a`/`gwas_t3b`: two each with 1 and with 2) |
| `--chr C` | read this chromosome of the panel only. Exact: an integer, clamped to 1-23; panel chromosomes X, Y, XY, MT are skipped. Default: any integer from 1, or `X`, `Y`, `XY`, `MT` (23 to 26; with or without `chr`); 0, negative or other text is exit 2. The panel's chromosome column is read as GCTA reads it, integers only: a panel coded `X`, `Y`, `XY` or `MT` stops the run with exit 5 when variants the data sets name come after the first such line (recode it, `plink --bfile P --make-bed --output-chr 26`); a value the panel does not have leaves no variant (exit 6) |
| `--init_h4 H` | stop after the unconditioned colocalisation if its H4 is above H percent (strictly: H4 equal to H goes on, as in PWCoCo, whose log line says "at or above"), clamped to 0-100 (80) |
| `--coloc_pp P1 P2 P3` | coloc priors p1, p2, p12, each clamped to 1e-50-1 (1e-4 1e-4 1e-5) |
| `--n1 N`, `--n2 N`, `--n1_case N`, `--n2_case N` | sample sizes replacing the files' N and N_case columns (0: from the file). Default: negative is exit 2; `--n1_case`/`--n2_case` for a file without a case column makes the data set case-control with that number of cases, as PWCoCo's README describes (Note, correction 8). Exact: as the original, the option is then ignored (the data set stays quantitative), with a warning on standard error |
| `--pve1 V`, `--pve2 V`, `--pve_file1 F`, `--pve_file2 F` | phenotypic variance given, or estimated from a fuller summary-statistics file of the same format (otherwise estimated from the data set's own file) |
| `--out_cond` | write `.cojo` files (below) |
| `--cond_ssize` | coloc uses the conditional effective sample size |
| `--verbose` | `--out_cond`, plus `.badfreq` files (below) |
| `--pairwise` | folder mode: every pair of files, names kept as they are |
| `--threads T` | exact run of one pair: echoed in the log only (8). Batch and folder modes, and every default-mode run: threads used (default mode: all cores; 1-4096, else exit 2). Results never depend on it |
| `--help`, `--version` | print, then go on (as the original does) |
| `--exact` | the port of PWCoCo's code: the original's bytes and stops; without it, the default mode (cojo_fast and coloc_fast) |
| `--no-fix N[,N...]` | default mode with these corrections off (7, 8, 9, 11, 16, 23; for tests). 1-6 and 13 are part of the default mode's methods: accepted, ignored, with a Note. `--no-fix 9` runs folder mode through the port of PWCoCo's code |
| `--exact-members CS1,CS2,V1,V2` | `--exact` only (exit 2 otherwise): four 0/1 values, `cond_ssize` of data set 1's and of data set 2's analysis, `verbose` of data set 1's and of data set 2's; see "Which output of the original" |
| `--sum_stats1_list F`, `--sum_stats2_list F`, `--batch T`, `--batch-stop-on-error` | batch mode (below) |

A value outside a clamped range is clamped in both modes; the default mode says so in a Note
(correction 16). Unknown options: exact ignores them, default stops with exit 2. An option that
takes a value, given twice: exact keeps the last value (the original's rule for every option;
`--p_cutoff` and `--p_cutoff1`/`2` are different options and act in their order); default stops
with exit 2 and says how to give several files (correction 11). `--batch`, `--exact-members` and
the list options given twice are exit 2 in both modes. A default-mode error exit that a correction
makes is preceded by a Note naming it (docs/CORRECTIONS.md).

Summary statistics: one header line, then one row per variant, `SNP A1 A2 freq b se p N [N_case]`,
read by position (the header's names are not read, except the 9th; `freq` is A1's frequency, `b`
A1's effect).

* Exact (the original): tab, comma or space chosen per line; any line with a field `SNP` (any case)
  is a header and skipped; rows with se 0 or 1, freq missing, or b exactly 1 are dropped; `NA`, `.`
  or empty values read as -1; a 9th field in any row makes the data set case-control.
* Default: the first line is the header; its delimiter (tab, else comma, else space; runs of spaces
  are one) is used for every line; a UTF-8 BOM and CR line ends are removed. The header decides the
  trait type: 8 columns (7 if `--n1`/`--n2` gives N) quantitative; a 9th column named `n_case`,
  `ncase`, `n_cases`, `ncases`, `n_cas`, `ncas`, `cases` or `case` (any case; `-`, `.` and space
  read as `_`) case-control; a 9th column of any other name, or more than 9 columns, is exit 4 with
  a message naming the columns (name the case column `N_case` or remove the extra columns). A row
  with more fields than the header is exit 4 naming the line; a later line with a field `SNP` is
  exit 4. A row with fewer fields than the header, or with a missing or non-numeric value (`NA`,
  `.`, empty) in SNP, freq, b, se, N (unless `--n1`/`--n2`) or, case-control, N_case (unless
  `--n1_case`/`--n2_case`), is dropped and counted in a Note. b or se of exactly 1 are values
  (Note); se 0 rows are dropped as before; no usable row is exit 4.

Outputs (`<out>` is `--out`; `<name>` is a data set's file name without its folder; in folder mode
without `--pairwise`, `<file>.exp` for data set 1 and `<file>.out` for data set 2):

* `<out>.coloc`: appended to; a header line `Dataset1 Dataset2 SNP1 SNP2 nsnps H0 H1 H2 H3 H4
  log_abf_all` (tab-separated) when the file is new or empty. First the row
  `unconditioned unconditioned`; if its H4 is above `--init_h4` (strictly) the run ends there. Then one
  row per (signal of data set 1, or `unconditioned`) and (signal of data set 2, or
  `unconditioned`), except the first row again. No signal in either data set: the first row only.
  A signal's conditioned data set is the data set conditioned on the other signals; a data set
  with exactly one signal is conditioned on that signal itself, and its label is the signal's
  name followed by `*` (for example `rs123*`), as PWCoCo writes it.
* `<out>.<name>.included`, per data set, once the pair is past the initial colocalisation: the
  variants matched to the panel.
* `<out>.<name>.<SNP>.cojo` with `--out_cond` or `--verbose`, for each signal `<SNP>` of a data set
  with two or more signals: its estimates conditioned on the other signals. Default mode: one row
  per variant except the other signals, in the panel's order (as GCTA's `.cma.cojo` of
  `--cojo-cond`), so the signal's own row is in its panel position; `--exact`: PWCoCo's order.
* `<out>.<name>.badfreq` with `--verbose`, when variants of the data set failed the allele or
  frequency check (`--exact`); in the default mode `<out>.<name>.badsnps` (allele check) and
  `<out>.<name>.freq.badsnps` (frequency check), cojo_fast's files with GCTA's columns.
* In the default mode the `.cojo` files are cojo_fast's (GCTA's `.cma.cojo` columns, without
  PWCoCo's r2 column per signal).
* `<log>.txt`; batch and default folder mode: also `<out>.batch.tsv` (below).

Standard error: Notes (default mode: `Note: correction N (name): ...` for an error of the original
that is corrected, `Note: default method (name): ...` where GCTA-COJO's or coloc's method gives
another value than PWCoCo's, for example coloc's prior rule), warnings, and errors
(`pwcoco_fast: error: ...`; in `--exact`, the stop message). In the default mode the Notes said
before the log file is open (option values clamped, `--no-fix` numbers ignored) are written at
the top of the log too. `--exact` adds lines of its own only where the original is silent about
something the user must know: `pwcoco_fast --exact: warning: ...` (an output file that cannot be
written, two different files of one name in a pair, `--n1_case`/`--n2_case` without effect) and
`pwcoco_fast --exact: error: an output file could not be written completely: ...`.

Exit status. Exact: as the original, 0 after most fatal errors and 1 when a summary-statistics
file cannot be read; 1 also when a batch pair failed; 2 malformed `--exact-members` or batch
arguments; 3 where `--exact` stops; 8 an output file could not be written (the original's files,
standard output and log are otherwise those of its run). Default: 0 finished (also: stopped at `--init_h4`, or no
signal); 1 a batch or folder-mode pair failed; 2 command line or batch table; 4 summary-statistics
file (also: a share of cases N_case / N outside [0, 1), a sample size N of 0 or less); 5 panel; 6 no analysis possible (no variant in common, none left after the MAF filter); 7
cojo_fast's selection or conditioning stops (its message follows); 8 an output file (a result
file, the log, `<out>.batch.tsv`) could not be written completely: the message names the file and
the system's error (`No space left on device`, `File too large`, ...); the default mode stops at
the first such write, and before any work if the folder of `--out` does not exist. A run that
ends with another error keeps that status and reports the failed write too. docs/CORRECTIONS.md lists every
correction with its Note.

## Batch mode

```bash
pwcoco_fast --bfile panel --sum_stats1 gwas.txt --sum_stats2 e1.txt e2.txt e3.txt --out res [--exact]
pwcoco_fast --bfile panel --sum_stats1_list exposures.txt --sum_stats2_list outcomes.txt --out res
pwcoco_fast --bfile panel --batch jobs.tsv --out res --threads 8
```

A run is a batch when either side has more than one file, a list option is given, or `--batch`.

* `--sum_stats1 F1 F2 ...` / `--sum_stats2 ...`: the files up to the next option.
  `--sum_stats1_list L` / `--sum_stats2_list L`: a file of paths, one per line (blank lines, CR and a
  UTF-8 BOM ignored; relative paths relative to L's folder), added after the files given directly.
  Jobs: every data set 1 with every data set 2, data set 1 outer, in the order given.
* `--batch TABLE`: tab-separated, a header line, one row per job (blank lines ignored, CR and BOM
  removed). Columns, any order: `sum_stats1`, `sum_stats2`, `bfile`, `chr`, `out`, `n1`, `n2`,
  `n1_case`, `n2_case`, `pve1`, `pve2`, `p_cutoff1`, `p_cutoff2`; any other column name, or a
  column named twice, is exit 2. Every row has one cell per column (a row with more or fewer cells
  is exit 2, naming the line). An absent column or empty cell takes the command line's value
  (`sum_stats1`/`sum_stats2`: the command line's files; none there either: exit 2). The values are
  checked in both modes by the default mode's check of the same option (`run::checked_value`): a
  value the command line refuses (`pve1` -3, `n1` text, `p_cutoff2` 2, `chr` 0) is exit 2, naming
  the line and the column. A `sum_stats1` or `sum_stats2` cell may be a
  comma-separated list (no empty item: `a.txt,,b.txt` is exit 2) or `@file` (a list file): the row gives one job per combination. Relative
  paths (`sum_stats*`, `@file`, `bfile`, `out`) are relative to the table's folder. Every other
  option comes from the command line and holds for every job.
* Files: one `<out>.coloc` per distinct `out`, rows in job order whatever `--threads`; `.included`,
  `.cojo`, `.badfreq` named as a run of one pair names them (a file several jobs write holds the same
  bytes for all). Each pair's files are those of its own run (one run per pair) in the same mode. Exit 2 before
  anything runs for duplicate jobs (same two files, same `out`), for the same `<name>` from two
  different files under one `out`, and for two spellings of one place in `out` (`res` and
  `./res`, `sub/../res`: an `out` is compared by its folder's canonical path and its last part).
  Two different files of one name in one pair: exit 2 in the default mode; in `--exact` a warning
  and the original's result (data set 2's files replace data set 1's). Exit 8 before anything runs
  if the folder of an `out` (or of the command line's `--out`) does not exist, or if an existing
  `<out>.coloc` is not a regular file. Two jobs that would write different contents to one file name
  (in `--exact`, data set 1's `.cojo` files, which depend on the partner, bug 2) are found when the
  later of them has run: exit 2, and no file of the batch is written: give them different `out`.
* `<out>.coloc` is written to `<out>.coloc.part` (an existing `<out>.coloc` copied in first, so
  appending works as in runs of one pair) and renamed at the end; the other files likewise go to
  `<file>.part` first. A killed batch leaves the old files unchanged and its results so far in the
  `.part` files. Run it again.
* `<out>.batch.tsv` (the command line's `--out`; replaced each run): one row per job, columns `job`
  (1, 2, ...), `origin` (`pair N` or `line N of TABLE`), `sum_stats1`, `sum_stats2`, `dataset1`,
  `dataset2`, `out`, `status` (`ok`, `failed`, `not_run`), `exit` (the status of that pair's
  failure), `signals1`, `signals2`, `rows` (written to `.coloc`), `seconds`, `message`.
* A failing pair does not stop the others; exit 1 if any failed. `--batch-stop-on-error`: stop at
  the first failure (later jobs `not_run`) and exit with its status. A file of a pair that cannot
  be written completely (every write and the close are checked) fails that pair with status 8
  (its part file is removed; an existing file of that name is left as it was). A `<out>.coloc` or
  `<out>.batch.tsv` that cannot be written ends the batch with exit 8 (the existing `<out>.coloc`
  is left as it was; the pairs whose rows were lost are marked failed, status 8, in the batch
  table when it can be written).
* Shared, each once: the panel per (`bfile`, `chr`), loaded with the variants of all its data
  sets (every per-variant value is the same whatever subset is loaded, see "The structure of a
  run"); a data set's reading per (file, its role's `n`, `n_case`, `pve`, `pve_file`); its
  matching, stepwise selection and conditioned estimates per (data set, role options, panel), only
  when a pair gets past the initial colocalisation; `.cojo` rows per data set and pair. None of
  these reads anything of the partner (the partner-dependent part of bug 2 is applied per pair), so
  sharing cannot change a byte. The panel is loaded with every variant name any data set of its
  jobs can give (more than they keep; which panel variants beyond a data set's own are loaded
  changes no result).
* Memory follows the jobs in progress, not the size of the batch: each data set's reading, panel
  and preparation is made by the first job that needs it and dropped after the last job that uses
  it (planned from the job list), and the jobs run panel by panel and data set 1 by data set 1 (the
  output stays in job order). Peak memory is about that of the largest region's batch at the same
  `--threads`: one region at 1 thread 41 MB with 60 data sets and 43 MB with 500; a table of 20
  regions of 60 (1,200 jobs) 152 MB at 1 thread and 556 MB at 8 ([docs/BENCHMARKS.md](docs/BENCHMARKS.md),
  "The use the tool was made for" and "Twenty regions of 60 data sets in one call").
* Threads: jobs run in parallel; a job waits while another makes what both need (data set 1's
  preparation, the panel), so the wall time does not fall below that serial part (one region of 60:
  2.8 s at 1 thread, 1.0 s at 4, 0.74 s at 16, with the same CPU time). On Linux with glibc the
  batch raises the allocator's trim and mmap thresholds (`mallopt`) so that threads reuse freed
  memory instead of returning it to the system and faulting it in again.

## Which output of the original

The original's constructor of `cond_analysis` never sets two members, `cond_ssize` and
`verbose` (`conditional.cpp:18-19`), and makes one such object per data set. A build of the
original as its README builds it therefore runs with whatever the heap held: **a README build
mostly gives one of the other 15 of the 16 possible settings, not the output of the options you
gave** (in the bundled cases it differs from the authors' intended output in 615 of the 771 in which it was run, at one thread; `tests/readme_build.tsv`). The
port's `--exact` gives the intended output ("build A"): `cond_ssize` set by `--cond_ssize` and
`verbose` by `--verbose`, the same for both data sets. To reproduce a given run of a README
build, find its setting: run `pwcoco_fast --exact --exact-members a,b,c,d` with the same
options for the 16 values of `a,b,c,d` and keep the one whose files (`res.*` and the log, after
removing time stamps, the run time and the echoed `--cond_ssize.` / `--verbose.` lines) equal
the run's; `validation/public/readme_vs_a.py` does this comparison. Several settings often give
the same files. In folder mode the two objects of every pair take the values of data set 1 and
data set 2 in turn.

## Folder mode

`--sum_stats1 DIR1 --sum_stats2 DIR2`. Default mode: the files of each folder in name order,
sub-folders skipped (Note); without `--pairwise` a file of DIR1 is paired with the file of the same
name in DIR2 (data sets named `<file>.exp` and `<file>.out`; no common name: exit 4), with
`--pairwise` every file of DIR1 with every file of DIR2 (names as they are). The pairs run as a
batch (one `<out>.coloc`, `<out>.batch.tsv`, exit 1 if a pair failed), each with its one-pair
result.

`--exact`:

The original visits each folder in the order the file system lists it (`readdir`, folders
first-to-last as met, sub-folders recursively; a sub-folder itself is read as an empty file and
crashes it). It keeps the panel subset matched for the first pair and, for the next, indexes it
with positions of the whole panel (`data.cpp:499`, `reset_vectors` does not reset them), so a
second pair that reaches the panel gives undefined results. `--exact` stops there with exit 3.
Pairs that stop at the initial colocalisation, before the panel, are handled as the original
does. The listing order is the file system's: two copies of the same folder can list in
different orders, so the bundled folder cases compare only what precedes the stop.

## Where the original's errors are kept

Each reproduced error is marked `QUIRK(...)` at the one place that makes it, where the default
mode's switch (`src/fix.rs`, docs/CORRECTIONS.md) turns it off: the shared reference allele `ref_a` that the second data set's
matching overwrites (bug 2, `cond.rs`), the stale `B_i` after a rejected candidate (bug 3), H1/H2
of the rows where data set 1 is unconditioned (bug 4, `run.rs`), the backward step after every
entry and its "too low" warning (bug 5), ties of conditional p-values that underflow to 0 (bug
6), log lines that name a variant by the wrong index (bug 13), and the members never set (bug 1).

## The structure of a run (for batch use)

* (a) the panel, `panel.rs`: `Reference::read_bimfile`, `match_bim`, `sanitise_list`,
  `read_famfile`, `read_bedfile`, `filter_snp_maf`. Depends on the panel files, `--chr`, `--maf`
  and, in a run of one pair, on the union of the variant names of both data sets (the subset kept).
  The genotypes, allele counts and the MAF filter are per variant and do not depend on the subset.
* (b) one data set, `cond.rs`: `CondAnalysis::prepare` (matching to the panel, the stepwise
  selection). Depends on the data set, the panel of (a), `--freq_threshold`, its p cut-off,
  `--collinear`, `--ld_window`, `--top_snp`, and its two members. It writes `ref_a` for its own
  variants and reads only those, so it does not depend on the other data set except through the
  panel subset of (a).
* (c) the pair, `run.rs`: `pair_work`. Depends on both prepared analyses, both data sets (the
  rows the initial colocalisation matched, `coloc.rs`), the coloc priors, `--out_cond`. In exact
  mode the `.cojo` files of data set 1 read `ref_a` as data set 2's matching left it (bug 2):
  `refA` column and the orientation of the LD r of variants both data sets hold.

# Improving this repository

## Build and test

```bash
./build.sh                # cargo build --release, copies bin/pwcoco_fast, runs selftest
cargo test --release      # a few minutes on 8 cores
```

* `tests/golden.rs`, test `golden`: every case of `tests/cases.tsv` (and of
  `tests/cases_members.tsv`, with `--exact-members`) with `--exact`, in a directory made as
  `tests/make_golden.py` makes it; every file, both streams (after the key's normalisation of
  time stamps, run time and thread count) and the exit status against `tests/expected` (build A
  of the original; `tests/expected_members` for the member cases). A case listed in
  `tests/exact_stops.tsv` passes when `--exact` stops (exit 3); the table says why for each.
  Lines of pwcoco_fast's own on standard error (`pwcoco_fast --exact: warning: ...`) are compared
  apart: a case listed in `tests/exact_warnings.tsv` must have the line it names and the exit
  status it gives (8 where an output file cannot be written), everything else as in the key; any
  other case must have none. It needs no original. `PWCOCO_GOLDEN_ONLY` (part of the case ids) runs a subset,
  `PWCOCO_GOLDEN_REPORT` (a file) writes the per-case table.
* `tests/golden.rs`, test `default_vs_exact`: every key case in the default mode too: the files
  of `--exact`, or a difference explained by the Notes of the run (corrections, found by
  turning switches off with `--no-fix`, and the default method's differences, checked on the rows
  and files they name); nothing unexplained. Every row that differs must be a colocalisation's
  result (H0 to H4 in 0 to 1, summing to 1; nsnps at least 1), and the class "conditional
  estimates" has a bound (on the same variants each posterior within 1e-6 of `--exact`'s; on other
  variants, a share of them; docs/CORRECTIONS.md, "What the tests compare"). `default_vs_previous` (with `PWCOCO_PREVIOUS_BIN`)
  compares the default mode with an earlier release's.
* `tests/default.rs`: `tests/default_cases.tsv`, a changing and a non-changing case per correction
  and a case per difference of the default method (`m_*`),
  against `tests/expected_default/` (the port's own output, reviewed by hand;
  `PWCOCO_DEFAULT_BLESS=1` rewrites it, then review each case). Extra inputs in
  `tests/data_default/`.
* `tests/batch.rs`: batch runs against one run per pair of the same pairs (both modes, 1, 2 and 8
  threads), the failure paths, a killed batch.
* `tests/review_021.rs`: the findings of the external review of 0.2.0 (docs/releases/v0.2.1.md)
  in both modes: output files that cannot be written (`/dev/full`, a file-size limit, a missing
  folder; a pair and a batch), name collisions, batch-table checks, invalid values, `--n1_case`
  without a case column, Notes before the log. `PWCOCO_FAST_BIN` runs them with another binary.
* `tests/examples.rs`: `selftest`, and the commands of `examples/README.md` against
  `examples/expected`.
* `pwcoco_fast selftest`: six bundled runs compiled into the binary: four with `--exact` (three
  runs of one pair, one batch) against the original's files, two in the default mode against its
  reviewed files.
* The public campaign (`validation/public/`, below) compares `--exact` with the original on
  public data; it is run on demand, not by `cargo test`.

## Which file holds what

| File | Holds |
|---|---|
| `src/run.rs` | the original's `options.cpp`: options, the order of the steps of a run of one pair, the initial colocalisation, the pair (`pair_work`), the log lines, folder mode of `--exact`, the help text |
| `src/pheno.rs` | reading summary statistics (`data.cpp`), both modes; phenotypic variance |
| `src/panel.rs` | the PLINK panel as the original reads it: `.bim`, `.fam`, `.bed`, name matching, MAF filter |
| `src/cond.rs` | `cond_analysis` (`conditional.cpp`): allele matching, stepwise selection, joint and conditional estimates, `.cojo` and `.badfreq` |
| `src/sparse.rs` | Eigen's `SimplicialLDLT` with AMD ordering, operation for operation |
| `src/coloc.rs` | coloc's approximate Bayes factors (`coloc.cpp`, `helper_funcs.cpp`), the `.coloc` rows |
| `src/out.rs` | standard output and the log as spdlog writes them, file opening |
| `src/util.rs` | the original's helpers (`checkEntry`, the median with `std::stable_sort`, `getline`), file reading, exit statuses |
| `src/fix.rs` | the corrections of the default mode (switches 7, 8, 9, 11, 16, 23) and the Notes (docs/CORRECTIONS.md) |
| `src/combined.rs` | the default mode's methods: the glue to cojo_fast (library) and coloc_fast, PWCoCo's flow and files around them |
| `src/batch.rs` | batch mode and default folder mode: jobs, what is shared, threads, `<out>.batch.tsv` |
| `src/main.rs` | the command line around the original's options (`--exact`, `--no-fix`, batch options), `selftest` |
| `src/selftest.rs`; `src/selftest_cases.rs`, `src/selftest_expected/` | `selftest`; its cases and expected files, written by `tests/make_selftest.py` (do not edit) |
| [cojo_fast](https://github.com/fast-genetics/cojo_fast) and [coloc_fast](https://github.com/fast-genetics/coloc_fast), pinned by tag in `Cargo.toml` | the default mode's selection, conditioning and colocalisation (their library interfaces) |
| [fast_core](https://github.com/fast-genetics/fast_core), pinned by tag in `Cargo.toml` | number formatting and parsing as C++ and fmt do it (`fast_cxx`), glibc's maths (`fast_libm`), Eigen's reductions (`fast_eigen`), DCDFLIB's chi-square (`fast_dcdflib`); each with its own answer key |
| `tests/cases.tsv`, `tests/expected/` | the answer key: the bundled cases and what build A of the original wrote (SHA-256 manifest and gzip blobs), made by `tests/make_golden.py` |
| `tests/cases_members.tsv`, `tests/expected_members/`, `tests/members_base.tsv` | the per-object member cases (`--exact-members`), made by `tests/make_golden_members.py` |
| `tests/readme_build.tsv`, `tests/unstable.tsv` | what the README build gives against build A per case; what varies between runs of build A |
| `tests/exact_stops.tsv` | the cases where `--exact` stops, with the original's crash or undefined state and its source line |
| `tests/exact_warnings.tsv` | the key cases where `--exact` adds a warning of its own on standard error, and the exit status it ends with |
| `tests/data/` | the synthetic inputs (`MAKE.txt` lists them with their checksums; `validation/synthetic/` makes them) |
| `tests/make_selftest.py` | writes the cases of `selftest` and `examples/expected` from the answer key |
| `validation/` | the original against itself (`self_check.sh`), its cost (`cost.sh`, `phases.py`), the public inputs (`make_inputs.py`, `make_example.py`), profiling (`profile.sh`); `validation/public/` the public campaign (case lists, runner of the original, comparison of the port, batch sets, member settings of README runs); `validation/bench/` the benchmarks |
| `container/` | `Dockerfile` and `pwcoco_fast.def` (built from source); `original/` the original's recipe and the patches of builds A and P |
| `examples/` | a worked example on the bundled data, and `expected/`, the original's files for it |
| `docs/` | `CORRECTIONS.md` (the default mode), `PWCOCO_NOTES.md` (what was learned about the original), `BENCHMARKS.md`, charts in `img/` |

## Rules for a change

* **A change to anything that affects results** (the `src/` files above other than `main.rs`,
  `batch.rs` and `selftest*`, and the tag of fast_core) comes with the validation rerun: the
  whole of `cargo test --release`, and the public campaign compared with the original
  (`validation/public/compare_port.py` on the port's runs of `campaign/cases_pairs.tsv` and
  `cases_sets.tsv`), and the default mode against `--exact` on the campaign
  (`validation/default_mode/run_modes.py` and `compare.py`). `--exact` must keep writing the
  original's files byte for byte; every difference of the default mode from `--exact` must be
  named by a Note. A change to
  `batch.rs` comes with `tests/batch.rs` and `validation/public/batch_sets.py`.
* The order of floating-point operations is part of the result. Do not reorder a sum, replace a
  division by a multiplication, or let the compiler fuse a multiply and an add.
* **The shared library.** Numbers are formatted and parsed by `fast_cxx`, mathematics by
  `fast_libm`, the sparse algebra follows Eigen. A routine of the original's surroundings (the
  C++ or C library, fmt, Eigen, DCDFLIB) that is missing is added to fast_core with its answer
  key, not written here. No code here calls the platform's maths library (`f64::exp`, `ln`,
  `powf` and the like) or Rust's float formatting where the original's own is in `fast_cxx`.
* A behaviour of the original that is reproduced is marked `QUIRK(bug N)` at the one place that
  makes it.
* **Adding a correction** (an error of the original that the default mode should fix): give it a
  switch in `src/fix.rs` (on in the default mode, off with `--exact` and `--no-fix N`) at the
  `QUIRK` place; write a `Note: correction N (name): ...` to standard error and the log when it
  changes a value of a result file; add a changing and a non-changing case to
  `tests/default_cases.tsv` and bless them (`PWCOCO_DEFAULT_BLESS=1`), reviewing the files; let
  `default_vs_exact` explain the differences it causes in the key; count on the public campaign
  how often it changes a result; add its row to `docs/CORRECTIONS.md` and the error, with the
  original's source line, to `docs/PWCOCO_NOTES.md`.
* **Adding a speed-up** that changes no result: show that `cargo test --release` and the public
  campaign still give the same files, in both modes.
* **Adding a bundled case:** add a row to `tests/cases.tsv` (its inputs, synthetic, to
  `validation/synthetic/` and `tests/data/`), run `tests/make_golden.py --only` for it in the
  image of `container/original/pwcoco_1.1.1.def`, and commit the data, the new blobs and the
  manifest rows. If the original crashes there, add the case to `tests/exact_stops.tsv` with the
  cause and source line. Only synthetic or public data. A case for `selftest` or the example is
  chosen from the key in `tests/make_selftest.py`, which is then run again.
* **Platforms.** Linux x86-64 is the reference. Linux arm64, macOS on Apple silicon and Windows
  x86-64 build from source and must pass the same tests (run them there when you can: CI does
  not); no binary is released for them. Paths on Windows: `\` and `/` both separate, and a
  drive letter (`C:`) or UNC prefix makes a path absolute; the data set's name is the file's last
  component (`util::filename_on`, `parent_on`, `is_absolute_on`, tested on Linux for both rules;
  on Linux and macOS nothing changes, in `--exact` too). Check the other targets before pushing:
  `cargo check --release --tests --target aarch64-apple-darwin` (and `x86_64-pc-windows-msvc`,
  `aarch64-unknown-linux-gnu`), after `rustup target add`.
* Contributions: [CONTRIBUTING.md](CONTRIBUTING.md).

## What must never be written here

This repository is public, or will be made public with its whole history at once: every
commit of every branch, commit messages, branch names, release files, container images, CI
logs, and the text of issues, pull requests and their comments. A session that has worked on
a cluster or with private data knows things that must not arrive here. Before every commit,
push, issue, pull request and comment, read what you are about to write and look for:

* **Restricted data and what is derived from it:** genotypes, per-variant statistics, LD
  matrices, per-locus or per-sample results. Aggregate counts and timings of a private run
  may be reported, marked as private, if its data access agreement allows it; if you do not
  know that it does, ask.
* **What identifies an unpublished analysis:** the names of its cohorts, datasets, traits or
  studies, its dates, its design, the names of its pipeline stages, its file layout. Write
  "a private production run", not what it was.
* **Where the work ran:** the names of clusters, partitions, queues, accounts and projects,
  host names, user names, home and scratch paths, job logs and job ids.
* **Credentials:** tokens, keys, passwords, and the contents of environment variables.
* **Links into private places:** private documents, internal chats, private repositories.

Test data and examples are synthetic or public and downloadable, never a piece of private
data cut small. Validation scripts that are committed run on public data only; a script
written for a private run stays out of the repository.

If you are not sure whether something may be said, do not write it: describe it in general
terms and ask the person who directs the work. If you find that something of this kind is
already in the repository, in an issue or in a pull request, say so to that person at once,
without repeating it in a new public text, and do not rewrite history on your own.

## Contributing, and where the work is tracked

See [fast-genetics/skills, CONTRIBUTING.md](https://github.com/fast-genetics/skills/blob/main/CONTRIBUTING.md).
