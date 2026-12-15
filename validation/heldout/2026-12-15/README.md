# Held-out set for pwcoco_fast (PWCoCo 1.1.1, commit 357eb2f): phase 1

Made by an independent reviewer who had read only the original's source and documentation, the part of the tool's
`AGENTS.md` above "Improving this repository", the recipe `container/original/`, and the review skill. Everything is
seeded. Manifest: `manifest/manifest.json`; its SHA-256 is in `MANIFEST_SHA256.txt`.

## What is here

| path | content |
|---|---|
| `scripts/prep.py` | the inputs: 7 simulated cohorts (simulate.py with seeds 101..707, LD, rare variants, missing genotypes, families, a tiny one), their traits, derived data sets (replicates, mixtures, allele flips, subsets, case-control, no-N, csv, space), 68 hand-made summary-statistics files (many damaged), 22 (plus 5 other panels) damaged or odd panels, public data (1000 Genomes EUR panels chromosomes 19-22; GWAS Catalog files and eQTL Catalogue files of 11 loci) |
| `scripts/plan.py` | the list of calls (956) and of the runs of the original they need (1310): `plan/calls.json`, `plan/runs.json` |
| `scripts/runner.py`, `scripts/run_stage.py` | run the original (pinned image, `container/original/`) on the runs, record exit status, standard output and error, every file written with SHA-256, the log without time stamps |
| `scripts/assemble.py` | turns the runs into the expected output of each call, the manifest, and the checks below |
| `manifest/` | `manifest.json`, `inputs_sha256.txt` (every input file), `stats.json`, `readme_build_vs_P.json` |

A call is run in a fresh working folder in which `in` is the inputs folder made by `prep.py`/`plan.py` and `panel` is the folder
with the public data; every path in the calls is relative to it. Calls are mode-neutral: the tool is run on the same
arguments with and without `--exact`. Files named in the manifest are the files the call writes in the working folder.

## Calls

956 calls made, 24 excluded by name (below), 932 in the set: 845 two-file, 17 folder, 70 batch (66 with 398 pairs in
all, 4 that must be refused). Two-file calls: every option of `options.cpp` alone with each of a list of values (140),
seeded random combinations of 2-8 options (229), basic runs on all seven cohorts (127), 70 public-data pairs (GWAS vs
eQTL, same locus, 4 panels), hard summary statistics (165), hard panels (40 plus 15 on other panels), the command line
(59: no arguments, `--help`, `--version`, missing values, unparsable numbers, `nan`/`inf`, repeated options, folders for
files, unwritable outputs). `--exact` is expected to stop (exit 3) where the original exits with 134 or 139: 70 calls
(36 with 139 and 27 with 134 among the two-file calls, six folder calls).

## Which executable of the original defines the expected output

* **Build A** (`/opt/pwcoco/pwcoco_A`, the README build with the two unset members of `conditional.cpp:18-19` set as
  the authors meant, `-O0`) for every call. Reason: `AGENTS.md` says the README build reads two members it never sets, so
  its output depends on the heap; `--exact` is documented to give build A's bytes. A reviewer cannot use the README build
  as the key for a claim about "the original's bytes" when the original itself is not defined by the options.
* **README build** (`pwcoco`) on 80 sampled two-file runs, each against the 16 settings of build P (`-O2`): `stats.json`
  and `readme_build_vs_P.json` give for each which of the 16 settings reproduces it. This is for phase 2 (to test
  `--exact-members`), not part of the manifest hash.
* **-O2 forms** were NOT used for any expected output. They were run on every run for the comparison only: identical
  bytes (exit status, standard output, every file, log without time stamps) on 1282 of 1310 runs; the 28 others are
  21 runs that did not finish in 150 s and 7 where the two forms differ (2 of them also differ from themselves between two runs of the same build).
* Every run was made twice (build A): `original_reproducible` in the manifest. A sample of 120 runs was made again at
  `--threads 1` and `--threads 4`: files and log (without the echo of the thread count) identical on 233 of 240 (the
  7 are runs that timed out, and one run, `r059bac00b3`, that crashes with the default 8 threads and exits 1 at 1 or 4).

## What is compared (fixed now)

Per call, from the original's run (two-file calls) or derived from its two-file runs (batch, default-mode folder):

1. **Exit status.** `--exact`: equal to the original's; where the original ends by a signal (134, 139), the tool must
   exit 3 with a message on standard error naming the cause. Default mode: equal, or one of the documented codes
   (2, 4, 5, 6, 7) where the document says the default mode stops on input the original handled or crashed on, with an
   `pwcoco_fast: error:` message on standard error.
2. **Files written** (names and bytes): `.coloc`, `.included`, `.cojo`, `.badfreq`. The log `<log>.txt` is compared after
   removing the leading time stamp of each line and the line `Analysis finished. Computational time ...`; the
   `--threads` echo lines are compared (they are the tool's to echo). Where a call has `exact_stop_expected`, no file is compared.
3. **Standard output**: the log lines as written to the terminal, colour codes and time stamps removed, the
   `Analysis finished` line removed (`stdout_norm_sha256`).
4. **Standard error**: `stderr_empty` says whether the original wrote anything; the tool in `--exact` must write nothing where
   the original wrote nothing, and a stop message where it crashed. The text of the original's crash message is not compared.
5. **Batch and folder calls** compare the files and the exit status (the log and `<out>.batch.tsv` are not
   compared byte for byte; `batch.tsv` is checked for the columns `status` and `rows` of every job against `jobs`).
6. **Default mode**: it may differ from the original's bytes (files, log, standard output) only where a correction
   applies, and then only if standard error carries a `Note:` line naming it (`Note: correction N (name): ...`). A call
   without a `Note:` line must be identical to the original on all of the above. A `Note:` for a correction that
   changes nothing in this call is a finding, not an error. Corrections never apply to `--exact`.
7. **`--exact` must stop, not guess**, where the original crashes (exit 134 or 139) or reads undefined memory: a
   run of the original that does not give the same result twice, or does not finish in 150 s, is out of the set
   (excluded by name), not expected to stop.

## Mapping of batch outputs to two-file outputs

From the wording of `AGENTS.md`: the expected result of a batch is the original's result for each pair as a two-file run.

* `<out>.coloc` of a batch = the header line once, then the rows of each pair's two-file `.coloc` in job order (data set 1
  outer, as listed; for a table the row order, comma lists and `@file` cells expanded in given order; for default-mode
  folder mode, name order). An existing `<out>.coloc` (calls with a prior file) comes first and no new header is written.
* `.included`, `.cojo`, `.badfreq`: the file names of the two-file run with `--out <out>`; the bytes of that run.
  If several pairs write one name, the manifest records the sha of the first and lists the name under
  `conflicting_file_names` where the pairs' two-file results differ.
* In `--exact`, a batch where data set 1's `.cojo` files differ between pairs of one `out` is expected to be refused,
  exit 2, before anything runs (`AGENTS.md`, bug 2); in the default mode no such conflict is expected.
* Exit status: 0; 1 if any pair's two-file run of the original fails (it exits non-zero); with `--batch-stop-on-error`,
  the later jobs are `not_run`, the exit is the failing pair's status in `--exact` (1) and 1 or 4 in default mode.
* Calls that must be refused (exit 2, nothing written): the same pair twice, the same file name from two different
  files under one `out`, an unknown table column, a table row with no data set 2.
* **Folder mode, `--exact`**: the original's own run of the folder walk (build A). Where two or more pairs of the folder reach the
  panel (known from the two-file runs: "Reading data from bim file"), the expected result is the stop (exit 3); no
  files compared. Where at most one pair reaches the panel the `.coloc` rows of pairs that stop early come in the order
  of the file system listing, so `.coloc` is compared as a set of rows after the header. In the original, a folder without
  `--pairwise` pairs every file of folder 1 with every file of folder 2 (the name test compares whole paths), so the
  expected pairs are all combinations, named `<file>.exp` and `<file>.out`.
* **Folder mode, default**: pairs as `AGENTS.md` says (same name in both folders, or every pair with `--pairwise`;
  no common name: exit 4), each as the original's two-file run on copies of the files named as folder mode names data sets.

## Notes on the original found while making the set (facts, not findings about the tool)

* `--init_h4 0` stops the run after the unconditioned colocalisation, always (the test is `H4 > threshold`), against
  the README: use `--init_h4 100` to always continue. Calls use `100` where the conditional part is wanted.
* 21 of 1310 runs (e.g. very small `--ld_window`, `--p_cutoff` of 1 or above with `--cond_ssize`, some damaged files) do
  not finish in 150 s: the 24 excluded calls are these (21 calls), two that differ between two runs of the original, and the
  `--threads`-dependent one. They are listed with reasons in `manifest.json` (`excluded`) and `stats.json`.
* A first and second attempt of the main stage were cut by the platform (the job was interrupted, 33 runs recorded with
  exit 130, one killed process tree not reaped); those results were thrown away and the runs made again, with a kill of
  the whole process group on timeout. Only the final results are in the manifest.

## Making it again

`prep.py OUT DATA`, `plan.py OUT/in OUT/plan`, `HELD_ROOT=OUT HELD_DATA=DATA run_stage.py {main,again,o2,threads,readme}`
in the original's image, `HELD_ROOT=OUT HELD_DATA=DATA assemble.py OUT OUT/manifest`. The manifest hash holds if the
inputs are made again with numpy 2.1.3 (the simulator's stream) and the same public files.
