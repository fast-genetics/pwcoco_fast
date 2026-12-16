# How pwcoco_fast was validated, and how to repeat it

The claim is that pwcoco_fast, with `--exact`, writes the files that PWCoCo 1.1.1 writes. It was
tested by running both on the same inputs and comparing every byte of every output file, the log
and both output streams. The bundled cases need nothing but this repository. The public campaign
runs on public data and can be repeated with the scripts in [`validation/`](../validation).
Timings are in [BENCHMARKS.md](BENCHMARKS.md). Every count on this page comes from a table that the
test or script itself wrote, in [`results/`](results) (listed at the end) or in
`validation/public/campaign/`; where the page and a table disagree, the table is right.

## The original, and what "the original" is here

PWCoCo 1.1.1, <https://github.com/jwr-git/pwcoco>, commit `357eb2f`, built by
[`container/original/pwcoco_1.1.1.def`](../container/original/pwcoco_1.1.1.def) with g++ 13.3.0 and
glibc 2.39. The README of PWCoCo builds it with `cmake ..; make`, which gives no optimisation flag
(`-O0`). That is the "README build".

The constructor of the original's `cond_analysis` never sets two of its members, `cond_ssize` and
`verbose` (`conditional.cpp:18-19`). They hold what was in the heap when the object was made, so a
README build gives one of 16 outputs (four values: `cond_ssize` and `verbose` of each of the two
data sets), and mostly not the one the options ask for. The comparison therefore needs a version
of the original whose output is defined:

* **Build A**: the README build with those two lines corrected
  ([`cond_ssize_verbose.patch`](../container/original/cond_ssize_verbose.patch)), so that
  `cond_ssize` follows `--cond_ssize` and `verbose` follows `--verbose`, for both data sets. It is
  what the authors meant. `--exact` is compared with build A. Build A at `-O2` gave
  build A's files in all 1,063 pairs of the campaign (`validation/public/campaign/times_pairs.tsv`,
  column `against_reference`).
* **Build P**: the README build with
  [`cond_per_object.patch`](../container/original/cond_per_object.patch), which sets the four
  values from the environment. It writes the other 15 outputs, and is what `--exact-members`
  (four values `CS1,CS2,V1,V2`) is compared with.

## Results

| What was compared with PWCoCo 1.1.1 | Cases | Identical | Not compared | Table |
|---|---:|---:|---:|---|
| Bundled cases, `--exact` against build A | 954 | 818 | 136 (`--exact` stops) | [golden_exact.tsv](results/golden_exact.tsv) |
| Per-object member cases, `--exact-members` against build P's stored output | 693 | 693 | 0 |
| Per-object member cases whose setting is that of build A (`1100`, `0011`), against the port's run of that setting | 27 | 27 | 0 | [golden_exact.tsv](results/golden_exact.tsv) |
| Public campaign, one pair per run: 1,063 pairs | 1,063 | 1,063 | 0 | [campaign_pairs.tsv](results/campaign_pairs.tsv) |
| Public campaign, 10 regions against 60 traits each, as 600 pairs | 600 | 600 | 0 | [campaign_sets.tsv](results/campaign_sets.tsv) |
| The same 10 regions as batches (`--exact`, 1 and 8 threads) | 600 pairs | 600 | 0 | [campaign_sets_batch.tsv](results/campaign_sets_batch.tsv) |
| Runs of the original as its README builds it, each against the 16 member settings | 328 | 328 match a setting | 0 | [`readme_members.tsv`](../validation/public/campaign/readme_members.tsv) |
| The same 328 runs against `--exact --exact-members` with the first setting they match | 328 | 328 | 0 | [campaign_readme_members.tsv](results/campaign_readme_members.tsv) (110), [campaign_readme_earlier.tsv](results/campaign_readme_earlier.tsv) (218) |

The 954 bundled cases are synthetic (`tests/data`, made by `validation/synthetic/make_cases.py` and, for the 65 cases taken from the held-out review, `validation/synthetic/make_review_cases.py`);
the campaign is on public data. Nothing here rests on restricted data.

## What is compared

For every case, both programs get the same files and the same command line, and write into a new
folder `res.coloc`, the `.included`, `.cojo` and `.badfreq` files that apply, the log `log.txt` and
standard output. A case is identical when the exit status, the standard error and every file have
the same SHA-256. Three things are removed before the comparison (the same three in the stored
key and in the test, `tests/make_golden.py`): the time stamp at the start of each log line, the
run time on the last line (`Computational time: ... secs`), and the thread count that the log
echoes (cases that run with 1 and with 8 threads).

## The bundled cases

[`tests/cases.tsv`](../tests/cases.tsv) lists 954 cases in these classes: 272 input formats and
damaged inputs, 188 option values, 105 failures (missing option values, unknown options, bad
values), 89 signal configurations, 41 combinations of options, 38 allele-frequency cases, 37
collinearity cases, 37 panels, 26 folder-mode cases, 22 panel failures, 21 allele flips and 13
thread settings, and from the held-out review (an independent run of 932 calls of its own;
the cases whose ids start with `rv_`): 29 repeated options (`repeat`), 17 panels that are empty,
truncated or have a one-column `.fam` (`panel_zero_pivot`), 11 hard summary-statistics files
(`input_hard`), 7 panels with odd names, alleles or positions (`panel_odd`) and 1 thread
setting. The review's failing calls are among them (their notes in `cases.tsv` name the call);
its classes that the key lacked were sampled with a fixed seed, and every input is small and
synthetic. Like every other case, they were made by the original through `tests/make_golden.py`. Each was run with build A at 1 and 8 threads, twice each (four times for the folder
cases, where the original reads out of bounds), and is part of the key only when all runs gave the
same bytes; the stored files are in `tests/expected/` (a SHA-256 manifest and gzip blobs). The
results of the README build at 1 and 8 threads are in [`tests/readme_build.tsv`](../tests/readme_build.tsv).

`cargo test --release` runs them (`tests/golden.rs`, test `golden`). The 720 per-object cases
(`tests/cases_members.tsv`, made with build P) are run with `--exact-members` in the same test:
693 against the stored output of their setting (a row `same_as` another setting is resolved to
that setting's stored files), 27 whose setting is one of build A's flags (`1100`, `0011`, not
stored) against the port's run of that setting, counted apart. The test fails on a case with no
key entry, a key entry no case uses, and a data file that is missing, unlisted or whose SHA-256
differs from `tests/data/MAKE.txt`.

**Repeat:** `cargo test --release golden`. To make the key again, in the image of
`container/original/pwcoco_1.1.1.def`: `python3 tests/make_golden.py` (see its header).

## The original against itself

An answer key is only worth something if the original gives one answer. Two kinds of check:

* **The 16 outputs.** `validation/self_check.sh` runs the original on 15 cases (the wiki's example
  and public pairs; `validation/self_check_cases.tsv`) in up to 15 configurations: the
  README build, the `-O2` build and a build without OpenMP, at 1, 2 and 8 threads, repeated, and compares every file (`validation/compare_runs.py`). Repeats of one
  configuration agree. Different builds and thread counts do not always agree, because of the two
  unset members above, which make the output depend on the heap.
  `validation/public/campaign/readme_vs_a.tsv` lists, for each of 218 earlier runs of the original
  (README, `-O2` and no-OpenMP builds), the settings of the 16 whose files it equals: every run
  equals at least one (`validation/public/readme_vs_a.py` and `readme_members.py scoping`).
* **README builds on the campaign.** `validation/public/readme_members.py` runs the README build
  again on a sample of the campaign (60 pairs and the sets) and runs build P in each of the 16
  settings: the README build's files match at least one setting in each of the 328 runs (110 on
  the campaign and the 218 earlier runs above), none matches none
  (`validation/public/campaign/readme_members.tsv`). pwcoco_fast `--exact --exact-members` with
  the first setting each run matches writes its files in all 328 (`readme_port.py`;
  [`campaign_readme_members.tsv`](results/campaign_readme_members.tsv),
  [`campaign_readme_earlier.tsv`](results/campaign_readme_earlier.tsv)). Several settings often give the
  same files. For 281 of the 328 runs, build A with its flags (the settings `0000`, `1100`, `0011` and `1111`
  of `CS1,CS2,V1,V2`) can give the same files; for 47
  it cannot, and `--exact-members` is needed.
* **How often the README build differs from build A.** At one thread, the files of the README
  build differ from build A's in 615 of the 771 bundled cases in which it was run
  (`tests/readme_build.tsv`; in the other 118 it was not run). So
  for a README build, `--exact` mostly does not give the output that the build gave; to reproduce
  a given run, find its setting ([AGENTS.md](../AGENTS.md), "Which output of the original").

## What `--exact` stops on, and why

136 of the 954 cases are not compared, because the original has no defined output there.
`--exact` stops with a message that names the cause and the source line, and exit status 3
([`tests/exact_stops.tsv`](../tests/exact_stops.tsv) lists each case with its reason). The test
passes such a case when `--exact` stops. A case goes on the list only when the original crashes
(116 cases: exit 134, an uncaught exception or a failed assertion; exit 139, a segmentation
fault) or its result is undefined (20 cases). No case is on the list for convenience.

| Cause | Where in the original | Cases |
|---|---|---:|
| the median of no values | `helper_funcs.cpp:295` | 23 |
| `SimplicialLDLT` of a 0 x 0 matrix, after the backward step erased the last selected variant | `conditional.cpp:436` | 18 |
| `std::stod` or `std::stoi` on a value that is empty, not a number or out of range | `options.cpp:145-302` | 48 |
| an option without its value | `options.cpp:112-305` | 8 |
| no variant to select from | `conditional.cpp:224-226` | 10 |
| folder mode, a second pair that reaches the panel (2 crash, 11 undefined) | `data.cpp:499` | 13 |
| `--bfile` shorter than 5 characters | `options.cpp:114` | 3 |
| every candidate failed the collinearity test | `conditional.cpp:480-481` | 2 |
| the `.bed` file cannot be opened | `data.cpp:894` | 1 |
| a zero pivot: no genotype was read (empty or truncated `.bed`, a `.fam` that is not a sample file), `SimplicialLDLT` stops and `solve()` leaves `B_i` unset; the original exits 0 with values from memory it never set (9; valgrind shows it, [`valgrind_zero_pivot.tsv`](../validation/valgrind_zero_pivot.tsv)) or crashes (1) | `conditional.cpp:646` | 10 |

How the original's errors were found is in [PWCOCO_NOTES.md](PWCOCO_NOTES.md).

## The public campaign

Inputs, all public:

* reference panel: the 633 European samples of the 1000 Genomes high-coverage release (GRCh38),
  cut to each window;
* GWAS summary statistics from the GWAS Catalog (harmonised files): coronary artery disease
  (GCST90132314) and LDL cholesterol, triglycerides and total cholesterol (GCST90239658,
  GCST90239664, GCST90239676);
* eQTL summary statistics from the eQTL Catalogue, GTEx gene expression in liver, whole blood and
  adipose tissue (QTD000266, QTD000356, QTD000116).

`validation/public/select_pairs.py` chooses by a seeded rule 1,063 pairs of a GWAS window and a
gene (windows of 1 Mb around lead variants, in and outside the MHC, with 0 to 42 signals);
`make_sets.py` chooses 10 regions of the GWAS windows with at least 3 signals and fills each with
60 traits (the other GWAS of the same window and genes of the three tissues with at least 300
rows in it), 600 pairs. Each set has 3 other GWAS and 57 genes of the three tissues; over the ten sets there are 30 GWAS files and
570 gene files (206 of QTD000116, 194 of QTD000266, 170 of QTD000356). A trait is one such file, a gene of one tissue or a GWAS: "60 traits"
is not 60 tissues or 60 studies. The campaign has three eQTL tissues and no splicing or chromatin QTLs; a run against many different
QTL studies is not measured yet. The tables are in `validation/public/campaign/` (`pairs.tsv`, `sets.tsv`).

* **Pairs.** `run_campaign.py` runs build A on each (the reference), build A at `-O2`, and the README
  build on a seeded sample of 60; the SHA-256 of every file of the reference run is in
  `manifest_pairs.tsv`. `compare_port.py` runs the port's `--exact` the same way and compares:
  1,063 of 1,063 identical, with the original's exit status.
* **Sets.** The same for the 600 pairs of the ten regions (`manifest_sets.tsv`): 600 of 600.
* **Sets as batches.** `batch_sets.py` runs each region as one batch call in `--exact`, at 1 and at
  8 threads. Each pair's files (its rows of `res.coloc` after the header, its `.included` files)
  are compared with the original's manifest of the run of that pair alone (one call with one `--sum_stats1` and one `--sum_stats2` file), and the 8-thread files with the
  1-thread files: 600 of 600 identical. The default mode is run as a batch too, and compared
  with its own 60 runs of one pair each: 600 of 600 identical at 1 and at 8 threads
  ([`campaign_sets_batch.tsv`](results/campaign_sets_batch.tsv): pair, mode, threads).

Together 1,663 of 1,663 runs are identical in `--exact` (1,063 + 600).

**Repeat:** the data and the panel are made by `validation/make_inputs.py` and
`validation/public/select_pairs.py` and `make_sets.py` (see their headers for the files to
download); `campaign_cases.py` writes the case lists; then, in the image of the original:

```bash
python3 validation/public/run_campaign.py --cases validation/public/campaign/cases_pairs.tsv --inputs INPUTS --out OUT_ORIGINAL
python3 validation/public/summarise.py validation/public/campaign/cases_pairs.tsv OUT_ORIGINAL RESULT
# the port, run the same way (scratch folder, link `in`, the case's options, --out res --log log --threads 1 --exact):
python3 validation/public/compare_port.py --manifest validation/public/campaign/manifest_pairs.tsv \
    --times validation/public/campaign/times_pairs.tsv --port PORT.tsv
python3 validation/public/batch_sets.py --binary target/release/pwcoco_fast --inputs INPUTS \
    --cases validation/public/campaign/cases_sets.tsv --manifest validation/public/campaign/manifest_sets.tsv \
    --group REGION --work WORK --out result.tsv
```

## The two modes

* **`--exact`** is the direct port of PWCoCo 1.1.1's own code (`src/run.rs`, `src/pheno.rs`, `src/panel.rs`,
  `src/cond.rs`, `src/coloc.rs`). Everything above this section is about it: it writes PWCoCo's files byte for byte.
* **The default mode** runs PWCoCo's flow and writes its files, but the selection and conditioning are cojo_fast's
  (GCTA-COJO's method) and the colocalisation is coloc_fast's (coloc's `coloc.abf`, with its rule for priors), both
  used as libraries (`src/combined.rs`); PWCoCo's errors in the steps around them are corrected. Every value that
  differs from `--exact` is named by a Note ([CORRECTIONS.md](CORRECTIONS.md)). cojo_fast and coloc_fast are each
  validated against GCTA-COJO and coloc in their own repositories; this page checks the default mode against `--exact`.

## The default mode against `--exact`

The test `default_vs_exact` (`tests/golden.rs`) runs every case of the key that `--exact` reproduces (818) in both
modes. A difference passes only when the Notes of the default run explain it: a correction whose switch, turned off
(`--no-fix`), removes the difference; or a difference of the default method whose Note names the rows or files that
differ (what is compared: [CORRECTIONS.md](CORRECTIONS.md), "What the tests compare").

* **50 of the 818 cases** give the same files in both modes;
* **768** differ, every difference named by a Note; **0** are unexplained
  ([`default_vs_exact.tsv`](results/default_vs_exact.tsv), one row per case with what explains it; counts by reason and
  by combination in [`default_vs_exact_summary.tsv`](results/default_vs_exact_summary.tsv));
* in the other **136** cases `--exact` stops (the original crashes or reads undefined memory).

| What explains a difference | Cases |
|---|---:|
| correction 4, H1 and H2 of the rows with `unconditioned` in data set 1 | 521 |
| correction 11, failures reported with a message and a status (from 0.2.1 also a sample size of 0 or less, and two files of one name in a pair) | 138 |
| default method: `.cojo` files are cojo_fast's | 82 |
| correction 7, values of exactly 1 kept as values (from 0.2.1 also rows with a negative se dropped) | 61 |
| default method: `.badfreq` files are cojo_fast's `.badsnps` | 34 |
| both modes stop (with different messages or statuses) | 29 |
| default method: the run stops where GCTA-COJO's method stops (`stops`) | 16 |
| default method: rows coloc refuses | 18 |
| the last digits of a posterior (relative difference below 1e-5) | 11 |
| conditional estimates (rows conditioned on a signal; GCTA-COJO's and PWCoCo's sums) | 9 |
| default method: variants set aside by the selection are conditioned, as GCTA's `--cojo-cond` (`collinear variants conditioned`) | 16 |
| default method: a panel with X, Y, XY or MT stops the run (`panel chromosomes`) | 8 |
| default method: a share of cases outside [0, 1) stops the run | 3 |
| default method: non-finite values | 6 |
| default method: b = 0 kept | 4 |
| default method: coloc's prior rule | 4 |
| correction 8, header (from 0.2.1 also `--n1_case`/`--n2_case` without a case column) | 8 |
| correction 9, folder mode | 2 |
| default method: colocalisation refused | 1 |
| default method: panel columns | 1 |
| default method: posteriors lost precision | 1 |

One case can have several reasons. **Each correction and each default method on its own:**
[`tests/default_cases.tsv`](../tests/default_cases.tsv) has 65 cases: for each correction one in which it changes a
result and one in which it does not, and for each difference of the default method a case in which it acts (`m_*`),
against files that were reviewed by hand (`tests/expected_default/`; `PWCOCO_DEFAULT_BLESS=1` rewrites them, to be
reviewed again). `tests/default.rs` also checks which files differ from `--exact` and which Notes are written.

**Repeat:** `cargo test --release default`.

## The default mode on the public campaign

The campaign's inputs (1000 Genomes Europeans, 633 people, each region cut to 1 Mb; GWAS Catalog and eQTL Catalogue
summary statistics), run in both modes with this release's binary, one thread, each pair on its own
(`validation/default_mode/run_modes.py`), and compared by `validation/default_mode/compare.py`. The tables are in
[`results/`](results), `default_vs_exact_campaign_pairs_*.tsv` and `default_vs_exact_campaign_sets_*.tsv`.

| | 1,063 pairs | 10 regions of 60 traits (600 pairs) |
|---|---:|---:|
| pairs that fail in either mode | 0 | 0 |
| selected signals (pair sides with the same variants) | 2,104 of 2,104 | 1,168 of 1,168 |
| `.included` files with the same variants | 2,104 of 2,104 | 1,168 of 1,168 |
| first (unconditioned) row: pairs that differ by more than 1e-6 (at all) | 106 (125) | 38 (51) |
| first row: largest difference of a posterior | 0.105 | 0.287 |
| first row: pairs whose H4 crosses 0.8 | 0 | 0 |
| first row: pairs whose number of variants differs | 1 | 0 |
| rows conditioned on a signal, in both modes | 7,419 | 9,931 |
| of these, rows whose H4 differs by more than 1e-6 | 3,120 | 2,499 |
| of these, rows whose H4 differs by more than 0.01 (all in MHC regions) | 758 | 641 |
| largest difference of H4 in such a row | 1 | 1 |
| pairs with a row at H4 >= 0.8: `--exact` / default | 30 / 31 | 42 / 40 |
| pairs with a row at H3 >= 0.8: `--exact` / default | 165 / 165 | 86 / 86 |
| pairs whose conclusion at H4 >= 0.8 differs | 5 (2 lose it, 3 gain it) | 2 (both lose it) |

* **Every pair whose first row differs has 10,000 variants or more** in its colocalisation: coloc's prior rule lowers
  p1 and p2 there (`Note: default method (prior rule)`), PWCoCo does not. With fewer variants the first rows are the same.
* **The one pair whose number of variants differs** (`GCST90239664_6_30802341_QTD000266_ENSG00000204528`, in the MHC: 11,455
  in the default mode against 11,454 with `--exact` in the first row): the eQTL file has the variant `chr6:31380423:A:G` with
  b = 1 exactly. PWCoCo drops a row whose b is exactly 1, meant as a test for a missing value (`data.cpp:194-196`); the
  default mode keeps it as a value (correction 7, "missing values", with its Note). H4 of that row is below 1e-13 in both modes.
* **Rows conditioned on a signal** differ mainly because the default mode conditions every variant except the
  signals conditioned on, as GCTA's `--cojo-cond` does, including the variants the stepwise selection set aside as
  collinear or eliminated (`Note: default method (collinear variants conditioned)`); PWCoCo leaves those out of the
  conditioned data sets. Where a region has many signals in strong LD (the MHC), PWCoCo's conditioned data sets lose
  much of the region (in the extreme row 87 variants against 142) and the colocalisation can change completely
  (H4 0.9999 with `--exact`, 3e-6 in the default mode). Every row whose H4 differs by more than 0.01 is in an MHC
  window of chromosome 6; the pairs whose conclusion changes are all there (`*_changed_pairs.tsv`). Elsewhere the rows
  differ in the last digits, or where the prior rule applies.
* **The 10 regions as batch calls** (one call per region, one thread): 10,531 rows in both modes,
  6,062 with the same number of variants and the same posteriors as text; the others differ as the pairs do.
* **Against the prototype of the default mode** (measured before the held-out review, below): every row was the same.
  The fix of finding F1 changed 4,228 of the 8,482 rows of the pairs (263 pairs) and 4,331 of the 10,531 rows of the
  regions (204 pairs); the first rows and the signals did not change.

**Repeat:** `validation/default_mode/run_modes.py` on `validation/public/campaign/cases_pairs.tsv` and `cases_sets.tsv`
(both modes), then `compare.py --runs DIR --cases CASES --out PREFIX`.

## Independent held-out review, 0.2.0

Another model reviewed the default mode without seeing its code: it wrote 179 calls (334 pairs) on
simulated and public data, and their expected results from GCTA 1.95.4 (`--cojo-slct`, then
`--cojo-cond` on the other signals) and R coloc 5.2.3, run in PWCoCo's flow, before the tool was
run; the manifest of calls and expected results has SHA-256
`7268e994317fd889c28b403aa6e93a08e18835aae157fbaf7f260c23021830df`, unchanged from start to end.
After the reviewer corrected three errors of its own, no posterior was wrong without a Note except
in finding F1. Findings and what was done:

| | finding | fix |
|---|---|---|
| F1 | variants that the stepwise selection set aside as collinear (or eliminated) were missing from the conditioned data sets and so from the conditioned colocalisations; GCTA's `--cojo-cond` on the other signals gives them values (calls s061: 2,808 against 2,809 variants; s063: 2,693 against 2,800) | the default mode conditions every variant except the signals conditioned on, as GCTA's `--cojo-cond` does (GCTA's source conditions all variants not given; a variant collinear with the given ones gets no value); a Note gives the number per data set; `--exact` keeps PWCoCo's flow. Both calls are test cases (`m_collinear_s061`, `m_collinear_s063`, with the review's simulated inputs); their variant counts now match the review's expectation in every row (H4 to a relative 1.5e-4, the precision of GCTA's 6-digit output). On the public campaign it changes rows of 263 of 1,063 pairs and 204 of 600, by up to 1 in H4 in the MHC ("The default mode on the public campaign") |
| F2 | a data set with exactly one signal is conditioned on that signal and its label carries `*` (as PWCoCo), not documented | documented in the README, AGENTS.md and CORRECTIONS.md, with what the `*` means |
| F3 | AGENTS.md said `--init_h4` stops at or above the value; the tool stops only above | PWCoCo compares with `>` (`options.cpp:553`), though its log line says "at or above"; both modes keep `>`, the documents and the default mode's log line now say "above" |
| F4 | `.cojo`: the conditioned signal's own row came last, not in the panel's order of GCTA's `.cma.cojo` | the default mode writes the rows in the panel's order, as GCTA's `--cojo-cond` (the same rows) |
| F5 | a data set whose N_case exceeds N (call s111) went on without a Note | the default mode stops (exit 4) where the share of cases N_case / N is outside [0, 1), which coloc refuses, with a Note and the row; PWCoCo, and `--exact`, warns and caps it. Test case `m_cases_above_n` |
| F6 | b = 0 kept, rows coloc refuses: documented differences, confirmed with their Notes | none needed |

Two checks asked for by the review: (a) of the 6 pairs where an original rejects the input and the
tool went on, 5 carry the Note `default method (rows coloc refuses)` (one also `b = 0 kept`); the
sixth is call s111, which now stops (F5). (b) No Note for data sets with two or more variants at
|z| above 37.6 is right: the first signal is chosen by the largest chi-square, not by the p-value,
so p-values that underflow to 0 cannot tie there; a tie at 0 in a later round of the selection is
broken by the largest conditional chi-square and announced by correction 6's Note; none was announced in those calls,
so no such tie occurred.

## External review, 0.2.0 (fixed in 0.2.1)

An external review with another model ran 0.2.0 against build A of the original on 2,599 calls:
4 simulated loci and 5 public loci (a 1000 Genomes European panel of 633 people, GWAS Catalog and
eQTL Catalogue files), 253 calls aimed at particular options and inputs, 1,800 drawn at random and
546 with deeper selections. **`--exact`** gave build A's files, standard output, log, standard
error and exit status byte for byte in 2,592 calls; the 7 others are the documented stops (exit 3):
six where build A crashes, and one folder-mode call where the original reads the panel subset of
the previous pair (correction 9, "What `--exact` stops on"). **The default mode** was compared with
GCTA 1.95.4 and R's coloc run in PWCoCo's flow; every result that differed from `--exact`'s carried
a Note. The review's findings, and what 0.2.1 does:

| | finding | 0.2.1 |
|---|---|---|
| F1 | `--top_snp 1` selects two signals | as PWCoCo and GCTA: the limit is tested after each entry after the first. GCTA 1.95.4's `--cojo-top-SNPs 1` and `2` both select two signals on the bundled `gwas_t3a`/`gwas_t3b` (snp54 and snp90; snp54 and snp141), as PWCoCo and cojo_fast do. The documents said "most signals"; corrected (AGENTS.md, README, `tests/cases.tsv`) |
| F2 | `--n1_case`/`--n2_case` for a file without a case column is ignored | the default mode makes the data set case-control with that number of cases, as PWCoCo's README describes, with a Note (correction 8); `--exact` keeps the original's result and warns on standard error that the option has no effect |
| F3 | a full disk, a file-size limit or a missing output folder ended with exit status 0 and files cut short or missing | every write and close is checked in both modes: exit status 8 with the file and the system's error; the default mode stops at the first and checks the folder before any work; `--exact` writes what the original writes and warns (CORRECTIONS.md, "Output files that cannot be written") |
| F4 | two different files of one name in a pair write one set of files; `res` and `./res` in a batch table were two outputs | the default mode stops before any work (exit 2); `--exact` keeps the original's files and warns; a batch refuses two spellings of one place (exit 2) |
| F5 | H3 lost by cancellation at a prior p12 far below any used value | coloc's arithmetic, kept (CORRECTIONS.md) |
| F6 | `default_vs_exact` accepted any conditioned row | every differing row must be a valid result, and each class of difference has a bound (CORRECTIONS.md, "What the tests compare") |
| F7 | the batch table accepted a duplicated column, rows with too few or too many cells, empty list items and values the command line refuses | each is exit 2 with the line and the column, by the command line's own check of the value; a truly empty cell keeps the command line's value, as documented |
| F8 | where conditional p-values tie at 0, the default mode's selection differs from GCTA's | cojo_fast's default (the largest chi-square), its own correction of GCTA; on one public data set GCTA selected 24 signals, cojo_fast with `--zero-p-ties first` the same 24 (byte for byte GCTA's `.jma.cojo`), the default mode 23. The Note and documents now say so (correction 6); behaviour unchanged |
| F9 | a negative standard error was used | no original refuses it (PWCoCo, GCTA and coloc use its square); the default mode drops such rows with a Note (correction 7). A sample size N of 0 or less now stops it (exit 4: GCTA and coloc stop too). se 0 was already dropped; non-finite values, frequencies outside 0 to 1 and p-values outside 0 to 1 were checked: handled and said |
| F10 | the documents gave the wrong `--chr` range and said that Notes before the log opens go to the log | the range is corrected, and those Notes are now written at the top of the log |

Also found while fixing: at a standard error near 0 (case `inp_val_sensmall_a`, se 1e-30) coloc's
posteriors lose their precision and need not sum to 1 (R's coloc gives the same); the default
mode now says so in a Note ("posteriors lost precision"). Each finding has a test in
`tests/review_021.rs`, in both modes; with 0.2.0's binary these tests fail. No result changes for
valid input that was written completely, in either mode.

**The largest gap against GCTA, 1.2e-4 in H4.** The review recomputed the conditioned
colocalisations from GCTA's `.cma.cojo` and found the default mode within 1.2e-4 of it in H4 (call
`plain_g2cd`, signal chr8:19754163:G:C against chr8:19789582:A:G, 328 variants: 0.45419 against
0.454069). GCTA prints 6 significant digits. Rounding cojo_fast's conditional b and se to 6
significant digits before the colocalisation, in an otherwise unchanged run, gives 0.454069 in that
row, GCTA's value to every printed digit (and 0.795911 for the next largest gap, 0.795965
unrounded, again GCTA's value), so the gap is the rounding of GCTA's output, not a difference of
method. Rounding the frequencies too changes nothing further.

## The batch

`tests/batch.rs` runs nine shapes of batch: one data set against many, many against one, many
against many, a table with options per row, two panels, a list cell and an `@file` cell, and
four tables that leave columns out (no `sum_stats1`, no `sum_stats2`, no files at all, options
only on the command line): an absent column or an empty cell takes the command line's value;
and files followed by a list for the same data set (`--sum_stats2 A B --sum_stats2_list L`), which adds to them.
Each is run in both modes at 1, 2 and 8 threads, and the files of the batch must be, byte for byte,
those of its pairs run one pair per call, one after the other: 31 pairs by 2 modes by 3 thread
counts, 186 pair comparisons ([`batch_vs_twofile.tsv`](results/batch_vs_twofile.tsv), one row each). It also tests the failure paths (exit status, message, files
left), a killed batch, a clash of two jobs that would write different contents to one file, and
that memory follows the jobs in progress and not the size of the batch. The batch on the public
sets is above.

**Repeat:** `cargo test --release batch`.

## The platforms

Linux on x86-64 is the reference platform: the original was run there, all comparisons above were
made there, and the release binary is built there.

* **What was run elsewhere.** Nothing of this repository is run on Linux arm64, macOS or Windows by
  a workflow, and no result from there is stored. The code is checked to compile for Linux arm64,
  macOS on Apple silicon and Windows x86-64 (`cargo check --release --tests --target ...`, as
  [AGENTS.md](../AGENTS.md) asks before a push). That finds code that does not compile there and
  runs none of it. It is weaker than running the tests there. Last check: 2026-12-15, on Linux
  x86-64, with rustc 1.99.1 (58cf8f9c3 2026-10-13) and cargo 1.99.1 (the toolchain of
  `rust-toolchain.toml`), source of release 0.2.0 (all three targets pass):

  | Target | Command (after `rustup target add TARGET`) | Result |
  |---|---|---|
  | `aarch64-unknown-linux-gnu` | `cargo check --release --tests --target aarch64-unknown-linux-gnu` | compiles |
  | `aarch64-apple-darwin` | `cargo check --release --tests --target aarch64-apple-darwin` | compiles |
  | `x86_64-pc-windows-msvc` | `cargo check --release --tests --target x86_64-pc-windows-msvc` | compiles |
* **What the results rest on.** The number formatting and parsing, glibc's mathematical functions
  (`exp`, `log`, `pow`), Eigen's reductions and DCDFLIB's chi-square come from
  [fast_core](https://github.com/fast-genetics/fast_core) 0.27.0, whose routines are tested on
  Linux x86-64 and arm64, macOS arm64 and Windows before each of its releases, each against its own
  answer key. The routines are written to give the same bits on every platform.
* **Paths on Windows.** The original has no Windows build. The port treats `\` and `/` as
  separators and a drive letter or UNC prefix as an absolute path (`util::filename_on`,
  `parent_on`, `is_absolute_on`), tested on Linux for both rules; on Linux and macOS nothing
  changes.
* **On your machine.** `pwcoco_fast selftest` and `cargo test --release` check a build where it is
  made.

## The result tables

In [`results/`](results), written by the tests and scripts, not typed: the default mode's tables
(`default_vs_exact*`) with the source of release 0.2.0, the others with the source files of commit
47e19d0 on 2026-12-15 (`--exact` is unchanged since; `golden_exact.tsv` and `batch_vs_twofile.tsv`
were written again with 0.2.0 and are the same):

| File | Rows | Written by |
|---|---|---|
| [`golden_exact.tsv`](results/golden_exact.tsv) | every key and member case: identical, or stop with the reason of `tests/exact_stops.tsv` | `PWCOCO_RESULTS_DIR=docs/results cargo test --release --test golden golden` |
| [`default_vs_exact.tsv`](results/default_vs_exact.tsv), [`default_vs_exact_summary.tsv`](results/default_vs_exact_summary.tsv) | the 818 cases `--exact` reproduces: identical, or what explains the difference; counts by reason and by combination | the same, test `default_vs_exact` |
| `default_vs_exact_campaign_pairs_*.tsv`, `default_vs_exact_campaign_sets_*.tsv` | the public campaign in both modes: failures, first rows, signals, conditioned rows, conclusions, `.included` files, CPU time, the median pair | `validation/default_mode/compare.py` |
| [`batch_vs_twofile.tsv`](results/batch_vs_twofile.tsv) | the 186 pair comparisons of the batch: mode, threads, shape, pair | `PWCOCO_RESULTS_DIR=docs/results cargo test --release --test batch batch_equals_two_file_runs` |
| [`campaign_pairs.tsv`](results/campaign_pairs.tsv), [`campaign_sets.tsv`](results/campaign_sets.tsv) | each campaign case, `--exact` run of one pair against build A's manifest | `validation/public/compare_port.py --run BIN --table` |
| [`campaign_sets_batch.tsv`](results/campaign_sets_batch.tsv) | each pair of the 10 sets as batches, both modes of 0.1.0 (`--exact` unchanged since), 1 and 8 threads | `validation/public/batch_sets.py --pairs-out` |
| [`campaign_readme_members.tsv`](results/campaign_readme_members.tsv) | the 110 README-build runs of the campaign against `--exact --exact-members` | `validation/public/readme_port.py` |
| [`campaign_readme_earlier.tsv`](results/campaign_readme_earlier.tsv) | the 218 earlier runs of the original against `--exact --exact-members` (the first setting they match) | the port run on each run's case and compared with its files in the same way; those runs' files are not in this repository, only their settings in `readme_vs_a.tsv` |

## Held-out review

On 15 December 2026 the port (written by Claude Opus 5.5) was reviewed by Claude Sonnet 5.5, both in
Claude Code: a fresh agent that had only a brief, the original's source and documentation, the
part of [AGENTS.md](../AGENTS.md) for users and the recipe of the original's image. It made its set
of calls and the original's expected output before the tool was run, and the SHA-256 of its
manifest (`85251c29…43e8`) was posted in fast-genetics/skills#96 first. The whole set, its scripts
and the summaries of both runs are in
[`validation/heldout/2026-12-15/`](../validation/heldout/2026-12-15/) (`NOTE.md` says what was
left out).

**The set.** 932 calls: 845 of one pair, 17 folder mode, 70 batch (66 with 398 pairs in all, 4 that
must be refused), on 7 simulated cohorts, 68 hand-made (many damaged) summary-statistics files, 27
damaged or odd panels and public data (1000 Genomes EUR panels, GWAS Catalog and eQTL Catalogue
files of 11 loci). The expected output is build A's, each run made twice. 24 calls were taken out
before the hash: 21 where the original did not finish in 150 s, and 3 by the reviewer's mistake
(two log names its normaliser missed, one command whose last option took the appended `--threads`).
Overlap with the development key: no input data in common (four empty files match); 400 of the 845
calls of one pair use an option list that the key also has, on other data.

**First run** (binary `808c2e80…`, commit 47e19d0):

* `--exact`: 854 identical, 70 stops where the original crashes, 8 differing. Two were defects: a
  repeated `--sum_stats1` ran a batch where the original keeps the last value (c0757), and a batch
  table without a `sum_stats1` column was refused, against [AGENTS.md](../AGENTS.md) (c0941). Four
  were damaged panels (c0657, c0676, c0677, c0697) where the tool stopped at a zero pivot and the
  original exits 0: valgrind shows the original reading an uninitialised value there, so the stop
  was right. Two (c0942, c0943, a dataset that cannot be read in a batch) were the reviewer's rule:
  the tool exits 1 as documented. The batch calls gave the same files at 1 and 8 threads.
* Default mode: no result file differs without a named correction. Of the 582 calls whose result
  files differ from the original's, 579 give the original's files with the corrections their Notes
  name switched off (`--no-fix`); 2 (c0666, c0668, a panel of chromosome X) need correction 11 too,
  whose Note comes with the error that ends the run once the others are off; 1 is the repeated
  option. 36 calls differ in the log only:
  the thread count it echoes (33) and the spelling "statistics" (3).

**Findings and what became of them** (all fixed at the cause, in the commit after the first run):

| | finding | now |
|---|---|---|
| F1 | a batch table needed `sum_stats1` and `sum_stats2` columns | an absent column, or an empty cell, takes the command line's value in both modes; absent in both places is an error; four table shapes compared with runs of one pair each |
| F2 | a repeated `--sum_stats1`/`--sum_stats2` became a batch | `--exact` keeps the last value of every option, as the original; the default mode refuses any repeated option that takes a value and says how to give several files; 29 key cases |
| F3 | the README said glibc 2.17, true only of the release build | the README says what `objdump -T` shows for the manylinux2014 build (`GLIBC_2.16`) |
| F4 | the zero-pivot stops had no case and no row here | 17 key cases of damaged panels, 10 of them stops with valgrind's evidence ([above](#what---exact-stops-on-and-why), [`PWCOCO_NOTES.md`](PWCOCO_NOTES.md)); the default mode refuses such panels before writing anything |
| F5 | `default_vs_exact` turned off corrections no Note named | it turns off exactly the corrections the Notes name; [CORRECTIONS.md](CORRECTIONS.md) says what is compared |
| F6 | member cases `same_as` another setting were compared with the port's own output | resolved to the original's stored output (693); the 27 of build A's flag settings counted apart |
| F7 | the key test did not fail on a case without a key entry | it fails on that, on an unused key entry and on a bad data file |

The failing calls and a seeded sample of the classes the key lacked are now key cases (`rv_` in
`tests/cases.tsv`, made by the original through `tests/make_golden.py`).

**Second run** (binary `ac5bb446…`, commit 1db9453), the same set unchanged: `--exact` 856
identical and 70 stops; the 6 others are the reviewer's own rules (the 4 damaged panels and the 2
batch calls above). Default mode: no result file differs without a Note.

**Run it again.** In the original's image (`container/original/pwcoco_1.1.1.def`), from
`validation/heldout/2026-12-15/`: `python3 scripts/prep.py OUT DATA` (DATA: the public files named
in its `README.md`), `python3 scripts/plan.py OUT/in OUT/plan`, `HELD_ROOT=OUT HELD_DATA=DATA
python3 scripts/run_stage.py main` (and `again`, `o2`, `threads`, `readme`), `HELD_ROOT=OUT
HELD_DATA=DATA python3 scripts/assemble.py OUT OUT/manifest`; the SHA-256 of `manifest.json` must be
the one above. Then `HELD_ROOT=OUT HELD_DATA=DATA PW_SRC=BINARY PW_SHA=ITS_SHA256 OUT=RESULTS bash
scripts/phase2.sh`.

## What is not tested

* Anything run on the other three platforms (above).
* Data other than the 1000 Genomes European panels and the summary statistics above, apart from
  the synthetic cases.
* Runs of the original's folder mode beyond the first pair (undefined in the original), and the
  original's Python interface and Windows builds, which are not ported.
* The original's own behaviour on other C++ libraries, compilers or CPUs than the pinned ones.
  The answer key is that of g++ 13.3.0 and glibc 2.39 (see the first section), on x86-64.
