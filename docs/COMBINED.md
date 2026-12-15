# A combined engine: PWCoCo's flow on cojo_fast and coloc_fast

This page reports a prototype, `--engine combined`, of the default mode. It runs PWCoCo's flow, but it takes its
two methods from the organisation's released tools instead of from this crate's own port of PWCoCo's code:

* **Selection and conditioning** come from [cojo_fast](https://github.com/fast-genetics/cojo_fast) 2.2.1 (GCTA-COJO).
* **Colocalisation** comes from [coloc_fast](https://github.com/fast-genetics/coloc_fast) 0.1.2 (`coloc.abf` of coloc 5.2.3).

The page compares the prototype with the default mode as released (`own`) and with `--exact`, the answer key. It also
covers speed, memory and upkeep. The prototype lives on a branch only. Nothing here changes the default mode: without
`--engine combined`, the binary behaves as release 0.1.0, and `cargo test --release` passes unchanged.

All tables were made by the scripts in [`validation/combined/`](../validation/combined). The tables themselves are in
`docs/results/combined_*.tsv`.

## What is reused, and how

* **cojo_fast 2.2.1, unmodified.** cojo_fast has no library target, so a clone of its release tag is placed in `deps/cojo_fast`.
  `deps/` is not part of this repository and stays in `.gitignore`. A wrapper crate, `crates/cojo_fast_lib` (15 lines of
  code), mounts cojo_fast's unmodified source files as modules under the names its `main.rs` gives them:
  `cojo`, `fmtg`, `kernels`, `panel`, `prof`, `run` and `sparse`. `batch.rs` and `cli.rs` are not needed. These modules need
  nothing from cojo_fast's `main.rs`, so nothing is restated. Every item the glue calls is public in 2.2.1:
  * `run::{PanelBase::load_for, Panel::new, read_and_match, cond_output, Opts, Log}`;
  * `cojo::{Engine::new, stepwise_slct, massoc_cond, Params, Data}`.

  No step needed a private item, and no step runs cojo_fast as a child process.
* **coloc_fast 0.1.2**, by its release tag, unchanged. The glue uses the public parts of its `coloc_abf_ordered`, in that
  function's order:
  * `prepare_numeric`, its entry point for numbers without names, which its own batch command uses; it falls back to
    `prepare` on a named `Dataset` when N is not one number;
  * `checked_pair`;
  * `adjust_prior`;
  * `summary_of`.

  The glue joins the rows itself by variant name. The first version called `coloc_abf_ordered` on named datasets; see
  "Speed and memory" for why it changed. The numbers are the same: every `.coloc` row of the 1,663 campaign pairs is
  identical with the two versions.
* **Three copies of fast_core.** This crate pins fast_core v0.25.0, cojo_fast pins v0.7.0 and coloc_fast pins v0.3.0. The
  build therefore compiles three copies of the crates they share (`Cargo.lock` lists 13 fast_core packages).
* **Glue: about 520 lines of Rust code, not counting comments, blank lines or the stage timers.**
  * `src/combined.rs`: 391 lines.
  * Hooks in `main.rs`, `run.rs` and `batch.rs`: 113 lines.
  * The wrapper: 15 lines.

  The stage timers of the profile below are another 48 lines (`src/stages.rs`) plus about 75 lines at the points they
  time, in both engines. They are off unless `PWCOCO_FAST_STAGES` is set.

  No code of either tool is copied into `src/`. There is one exception: the formula for the effective N is restated once
  (see "Options"), because cojo_fast has no call that sets the phenotypic variance after matching.

## How PWCoCo's flow maps onto the two tools

| step of PWCoCo (default mode) | combined engine | same convention? |
|---|---|---|
| Read both summary-statistics files (`--n1`, `--n1_case`, `--pve1`, corrections 7 and 8) | This crate's reader, unchanged. Each data set is then passed to cojo_fast as the `.ma` text GCTA reads (SNP A1 A2 freq b se p N), in memory | yes |
| Initial colocalisation on the variants both data sets have; stop if H4 > `--init_h4` | coloc_fast's `coloc.abf` on the same variants; the same stop rule (glue) | priors differ: see cause 1 |
| Read the panel; match the alleles (A1 must be one of the panel's alleles); frequency difference < `--freq_threshold`; MAF filter `--maf` | cojo_fast's `read_and_match` with `diff_freq = --freq_threshold`, `maf = --maf`, `chr = --chr` | same rules |
| Phenotypic variance (median of h·n·se² + h·b²·n/(n−1)) and effective N | cojo_fast's (the same formula) | same |
| Stepwise selection: p ≤ `--p_cutoff`, collinearity `--collinear`, window `--ld_window`, at most `--top_snp`, a backward step after every entry | `Engine::stepwise_slct` (GCTA's: backward steps when p ≤ 1e-3, forward selection only above that; ties of p = 0 broken by the largest chi-square, as correction 6 does) | same on every case run (including `--p_cutoff 1e-2`) |
| Each signal: the data set conditioned on the other signals (one signal: conditioned on itself; its name gets `*`) | `Engine::massoc_cond` with the same sets (glue) | same |
| What coloc gets for a conditioned data set: conditional b and se; MAF from the panel; the stated N (`--cond_ssize`: effective N); variants whose estimate is missing are left out | the same, from cojo_fast's `Data` (`mu`/2, `nd`), and pC = NA left out (glue) | same |
| Every pair of (signal or "unconditioned") × (signal or "unconditioned"), except the first again | the same loop (glue); data set 1 is always coloc's dataset 1 | same (correction 4 is built in) |
| Case-control data sets | `type = "cc"`. The share of cases changes no number in `coloc.abf`, in either | same |
| Outputs: `.coloc`, `.included`, log; `--out_cond`: `.cojo` files; `--verbose`: `.badfreq` | `.coloc` and `.included` in PWCoCo's columns. `.cojo` files in cojo_fast's `.cma.cojo` layout. `--verbose`: cojo_fast's `.badsnps` / `.freq.badsnps` | `.coloc`: yes except `log_abf_all` (NA); `.cojo` and `.badfreq`: other layouts |

Conventions that differ, and whether the comparison met them:

1. **coloc's prior adjustment.** coloc 5.2.3 lowers a prior p to 1/(nsnps+1) when p·nsnps ≥ 1. With the default
   p1 = p2 = 1e-4, that means 10,000 variants or more. PWCoCo never adjusts. This is the only cause of a difference in the
   comparison (below).
2. **Forward selection above p = 1e-3** (GCTA) against backward steps at any cut-off (PWCoCo). This was not met: the campaign
   uses the default cut-off. The one case run at `--p_cutoff 1e-2` gave identical results (207 rows).
3. **Every candidate rejected for collinearity in a round.** cojo_fast stops with an error (exit 7 in the prototype). The default
   mode ends the selection there (correction 3). This was not met in any run.
4. **Rows coloc refuses.** coloc_fast refuses a MAF outside (0,1) and repeated names; the glue leaves such rows out and
   counts them in the log. It keeps b = 0, as coloc does; PWCoCo drops b = 0. In the campaign, the number of variants
   given to coloc never differed.
5. **`log_abf_all`.** coloc_fast does not return it, so the `.coloc` column is NA.
6. **`.cojo` and `.badfreq` layouts**, and a chromosome code that is not an integer (cojo_fast's panel reader stops at it).
   These were not compared.

### Options

These options act the same way in both engines, checked on one public pair each (`docs/results/combined_options.tsv`:
identical `.coloc` rows):

* `--maf`, `--p_cutoff` (1e-6 and 1e-2), `--collinear`, `--top_snp`, `--freq_threshold`, `--ld_window`;
* `--cond_ssize`, `--n1`/`--n2`, `--pve1`/`--pve2`;
* `--chr`, `--init_h4`, `--out_cond`, `--verbose`.

`--coloc_pp` reaches coloc_fast as p1, p2 and p12. Its values then go through coloc's adjustment (cause 1): with 1e-3, the rows
differ by up to 0.138.

With `--pve1`/`--pve2`, the glue replaces cojo_fast's variance estimate and recomputes the effective N with cojo_fast's formula.
This is the one restated formula.

Neither tool has a control for `--threads`, so the glue sets rayon's pool to that size.

### Batch mode

Batch mode reuses **this crate's batch framework** (`src/batch.rs`). cojo_fast's batch command runs whole cojo jobs from
files, and coloc_fast's batch reads tabix tables, so neither can run a PWCoCo pair. The combined engine adds three slot
families beside the framework's own:

* cojo_fast's panel, loaded once per panel;
* each data set's selection and conditioning, made once per data set and p cut-off;
* each data set as read, made into coloc's input once.

They use the same reference counts, so each is released after its last pair.

Every batch form runs with `--engine combined`, and its rows equal those of the same pairs run one at a time with
`--engine combined` (`docs/results/combined_batch.tsv`, `combined_modes.tsv`). Times are CPU s (wall s); peak memory is
the largest process. Machines and rules are as in "Speed and memory":

| form | pairs | rows equal to two-file runs | own | combined | peak MB, own / combined |
|---|---:|---:|---:|---:|---:|
| `--sum_stats2_list`, 10 sets, 1 thread | 600 | 10,531 of 10,531 | 32.7 (33.3) | 35.3 (34.9) | 120 / 90 |
| `--sum_stats2_list`, 10 sets, 8 threads | 600 | 10,531 of 10,531 | 36.3 (11.6) | 52.2 (9.5) | 277 / 230 |
| `--batch`, job table of 20 regions × 60 data sets, 1 thread | 1,200 | 20,065 of 20,065 | 91.3 (92.8) | 85.2 (83.9) | 151 / 121 |
| `--batch`, the same table, 8 threads | 1,200 | 20,065 of 20,065 | 91.6 (21.2) | 125.5 (16.0) | 537 / 423 |
| folder mode, files of the same name, whole chromosome-6 panel | 3 | 66 of 66 | 2.8 | 1.6 | 262 / 98 |
| folder mode, `--pairwise`, whole chromosome-6 panel | 9 | 87 of 87 | 2.9 | 1.6 | 264 / 104 |

* **Job table:** the 20-region table of [BENCHMARKS.md](BENCHMARKS.md). The reference is its 1,200 pairs run one at a
  time with `--engine combined`; all of them exit 0.
* **Folder mode:** three chromosome-6 regions, each with its GWAS in the first folder and one data set in the second.
* **`--pairwise` exits 1 in both engines.** Its second folder's files are renamed, because both folders may not hold a
  file of the same name in that mode. 4 of its 9 pairs join regions that share no variant, so they fail, as they do one
  at a time (exit 6). The other 5 pairs give the 87 rows.
* The `--sum_stats2_list` rows were also compared with the two-file runs of the 600 set pairs.

## Results

Each pair ran three ways, one process and one thread per pair:

* `--exact`, the answer key;
* `own`, the default mode of release 0.1.0;
* `combined`.

The pairs were the 1,063 pairs and the 600 set pairs of the public campaign ([VALIDATION.md](VALIDATION.md), all with
`--out_cond`). One pair stopped after the initial colocalisation in 11 of the 1,063 cases and 16 of the 600; the rest ran
the conditional analyses.

**Failures.** None: every run of all three programs exited 0 (`combined_*_failures.tsv` is empty).

**Initial colocalisation** (`combined_*_first_row.tsv`). Largest absolute difference of H0–H4, own against combined:

| | pairs | identical | differ > 1e-6 | differ > 0.01 | largest | pairs that cross H4 = 0.8 |
|---|---:|---:|---:|---:|---:|---:|
| 1,063 pairs | 1,063 | 955 | 106 | 86 | 0.105 | 0 |
| 600 set pairs | 600 | 559 | 38 | 31 | 0.287 | 0 |

Every pair that differs has 10,000 variants or more. The number of variants never differs.

**Signals per data set** (`combined_*_signals_agreement.tsv`): the same variants in every data set, for every two of the
three programs.

| | data sets compared | signals (exact / own / combined) | same variants: own vs combined | exact vs own | exact vs combined |
|---|---:|---:|---:|---:|---:|
| 1,063 pairs | 2,104 | 6,011 / 6,011 / 6,011 | 2,104 | 2,104 | 2,104 |
| 600 set pairs | 1,168 | 7,311 / 7,311 / 7,311 | 1,168 | 1,168 | 1,168 |

The `.included` files list the same variants in all 2,104 and 1,168 data sets.

**Conditioned rows, matched by signal pair** (`combined_*_cond_rows_summary.tsv`). Every row has a partner.

| | rows | ΔH4: median / max | ΔH3: median / max | rows with ΔH4 > 1e-6 | rows crossing 0.8 (H4 / H3) |
|---|---:|---:|---:|---:|---:|
| 1,063 pairs | 7,419 | 0 / 0.0019 | 0 / 0.0098 | 8 | 0 / 0 |
| 600 set pairs | 9,931 | 0 / 0 | 0 / 0 | 0 | 0 / 0 |

The 8 rows that differ are rows with "unconditioned" on one side and 10,000 variants or more.

**Conclusions per pair** (`combined_*_conclusions.tsv`: some row with H4 ≥ 0.8; some row with H3 ≥ 0.8). Each 2×2 table
is diagonal. The counts are the same for own vs combined, exact vs own and exact vs combined:

| | H4 ≥ 0.8: yes/yes | yes/no | no/yes | no/no | H3 ≥ 0.8: yes/yes | yes/no | no/yes | no/no |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,063 pairs | 30 | 0 | 0 | 1,033 | 165 | 0 | 0 | 898 |
| 600 set pairs | 42 | 0 | 0 | 558 | 86 | 0 | 0 | 514 |

**Changed pairs:** none (`combined_*_changed_pairs.tsv` is empty).

### Causes

There is one cause.

**1. coloc's prior adjustment (coloc 5.2.3, `adjust_prior`).** It changes no pair's conclusion. It moves H0–H4 in the
following colocalisations, all of which have at least 10,000 variants:

* 106 + 38 initial colocalisations;
* 8 conditioned rows.

Worked example: the set pair `GCST90239676_6_32850007__GCST90239658` has 18,866 variants in its initial colocalisation.

* `--exact` and own give H3 = 0.190, H4 = 0.810.
* combined gives H3 = 0.062, H4 = 0.938.

coloc lowers p1 and p2 from 1e-4 to 1/18,867 = 5.3e-5, which shrinks H1–H3 against H4. Running own with
`--coloc_pp 5.30026e-05 5.30026e-05 1e-5` reproduces combined's row to every printed digit. Both values are above 0.8, so the
pair stops in both.

Which side is closer to the published method depends on which publication is meant:

* own (and `--exact`) give PWCoCo 1.1.1's numbers, with the priors exactly as stated;
* combined gives what `coloc.abf` in the current R package returns for the same inputs.

No other cause appeared. Neither the selection nor the conditional estimates differ in any data set.

## Speed and memory

The rules of [BENCHMARKS.md](BENCHMARKS.md) apply:

* one thread unless stated, and CPU time is user + system;
* each container has one core for a one-thread run, and runs one run at a time;
* only AMD Zen 3 (family 25 model 1), checked in every container;
* inputs on the container's local disk.

The binary is the prototype's release build after the glue fixes below. Its own and exact modes are the code of 0.1.0.
The tables of the first measurement, before the fixes, are kept in the history of this page.

| | exact: CPU s | own: CPU s | combined: CPU s | own: largest peak MB | combined: largest peak MB |
|---|---:|---:|---:|---:|---:|
| 1,063 pairs, one process each | 470.4 | 447.2 | **312.6** (−30 %) | **121** | 122 |
| 600 set pairs, one process each | 323.3 | 316.5 | **250.0** (−21 %) | 113 | **79** |
| 10 sets as batch calls, 1 thread (best of 2) | – | **32.7** | 35.3 (+8 %) | 120 | **90** |
| 10 sets as batch calls, 8 threads: CPU s (wall s) | – | **36.3** (11.6) | 52.2 (**9.5**) | 277 | **230** |
| 20 regions as one job table, 1 thread | – | 91.3 | **85.2** (−7 %) | 151 | **121** |
| 20 regions as one job table, 8 threads: CPU s (wall s) | – | **91.6** (21.2) | 125.5 (**16.0**) | 537 | **423** |
| one set (60 data sets) on the whole chromosome-6 panel, batch, 1 thread | 2.7 | 2.8 | **2.3** | 261 | **87** |

Notes on the table:

* The exact column of the first two rows is from the first measurement; own and combined were measured again.
* The `.coloc` rows of the 1,663 campaign pairs are identical before and after the glue fixes, in both engines.
* Combined's largest peak over the 1,063 pairs rose from 99 to 122 MB. Each conditioned data set now keeps an index of its
  variant names.

Hard cases, one process, one thread (CPU s; peak MB):

| case | exact | own | combined |
|---|---|---|---|
| 42 signals on chr1 (`…QTD000356_ENSG00000181754`), regional panel | 1.20; 31 | 0.99; 30 | 1.39; 42 |
| the same pair on the whole chromosome-1 panel | 1.75; 309 | 1.69; 309 | **1.57; 86** |
| 13/7 signals (`GCST90239676_6_32159923_QTD000116_ENSG00000237541`) | 2.70; 112 | 2.77; 121 | **2.02; 121** |
| MHC 23/3 (`GCST90239664_6_31410718_QTD000356_ENSG00000196735`), regional panel | 1.19; 40 | 1.12; 39 | **0.95**; 49 |
| the same pair on the whole chromosome-6 panel | 1.69; 250 | 1.65; 247 | **1.02; 75** |

The exact column of the regional rows is from the first measurement.

### Where the time goes

`perf` cannot run in the cloud containers: `perf_event_open` fails with ENODEV. Instead, both engines got timers around
their stages. Setting `PWCOCO_FAST_STAGES` writes the seconds per stage to standard error; it changes nothing else.
Each profile ran both engines in one container (Zen 3) on the 10 set batches (best of 2) and on four pairs. The tables
are in `docs/results/combined_stages.tsv` (made by `validation/combined/stages_summary.py`).

The 10 set batches, 1 thread, CPU s:

| stage | own | combined, before the glue fixes | combined, after | whose code (combined) |
|---|---:|---:|---:|---|
| reading the summary statistics | 4.0 | 3.8 | 4.2 | this crate's reader (both) |
| reading the panel | 0.6 | 0.8 | 0.8 | cojo_fast `PanelBase::load_for` |
| a data set as `.ma` text for cojo_fast | – | (in matching) | 2.0 | glue |
| matching, variance, effective N | 9.5 | 4.0 | 4.5 | cojo_fast `Panel::new`, `read_and_match` |
| stepwise selection | 7.2 | 0.2 | 0.3 | cojo_fast `Engine::stepwise_slct` |
| conditional estimates | 1.2 | 3.4 (glue included) | 3.3 | cojo_fast `Engine::new` + `massoc_cond`, per signal |
| a conditioned data set as coloc's input | (in the line above) | | 0.4 | glue |
| coloc's inputs: rows both sides have, the tables | 5.7 | 15.8 | 3.5 | glue |
| coloc_fast: check and process each dataset | – | 7.9 | 9.9 | coloc_fast `prepare` → `prepare_numeric` |
| coloc_fast: join by name | – | 5.8 | – | coloc_fast `merge_rows` (no longer called) |
| coloc_fast: posteriors | 1.0 (own's whole coloc) | 4.2 | 2.9 | coloc_fast `finish` → `checked_pair`, `adjust_prior`, `summary_of` |
| writing (`.included`, `.cojo` text, rows) | 0.2 | 0.2 | 1.5 | glue, and cojo_fast `cond_output` |
| not in any stage | 2.1 | 9.0 | 0.6 | |
| **total** | **31.5 / 29.6** | **55.0** | **33.9** | |

In the total row, own was 29.6 s in the container that measured "before" and 31.5 s in the one that measured
"after"; each combined figure is compared with own in its own container.

**The batch slowdown, explained.** Before the fixes, combined took 25.4 s more than own (55.0 against 29.6). About 21 s
of that was the glue:

* Each colocalisation built named datasets as strings: every name was copied as a `String` up to four times (the
  `Dataset`, coloc_fast's copy of it, `as_character`, the joined table). coloc_fast then joined the two tables by
  text keys (`merge_rows`, 5.8 s) and built the joined table (`finish`, 4.2 s). Freeing those strings is most of the
  9.0 s outside every stage.
* The unconditioned data sets were made again for every pair, and their names hashed twice per colocalisation
  (`coloc_inputs`, 15.8 s).

The fixes are in the glue only:

* Each data set as read is made into coloc's input once per batch, with an index of its names.
* The rows both sides have are found through that index, with no name copied.
* coloc_fast is called through its numeric entry point (`prepare_numeric`) and `summary_of`, as its own batch command
  does, instead of `coloc_abf_ordered` on named datasets.

After them combined takes 2.4 s more than own (33.9 against 31.5), 8 % of the batch. A fourth fix was tried and
dropped: keeping coloc_fast's prepared dataset when a side meets the same rows again. It saved 1 s and raised peak
memory from 87 to 152 MB.

**What remains is inside coloc_fast.** Its `prepare_numeric` takes 9.9 s for 21,062 datasets (two per colocalisation),
0.47 ms each, plus 2.9 s for `summary_of` and the steps around it. Own's whole colocalisation (`estimate_bf` and the
sums) takes 1.0 s for the same 10,531 colocalisations. coloc_fast reproduces R's arithmetic operation for operation:

* sdY is estimated with R's `lm` and long-double sums (`lm_one_pass`);
* logarithms come from its port of glibc's `log`;
* the p-value check runs when no |z| reaches 6.

How the 9.9 s divides among these steps cannot be measured without changing coloc_fast. Proposal: a coloc_fast entry
point that prepares one dataset once and gives the log Bayes factors of any subset of its rows; only sdY depends on the
subset, through two sums. That would remove most of the 12.8 s.

**The rest of the gap, and the other direction:**

* **Glue that the tools' interfaces make necessary** (about 7.5 s in all):
  * the `.ma` text that `read_and_match` parses (2.0 s);
  * coloc's inputs (3.5 s);
  * the `.included` and `.cojo` text (1.5 s);
  * the conditioned inputs (0.4 s).

  A typed entry point to `read_and_match` would remove the first.
* **cojo_fast's conditional estimates cost 3.3 s against own's 1.2 s.** The glue makes a new `Engine` for each signal,
  because `massoc_cond` starts from scratch. Own's port keeps the selection's matrices and conditions each signal from
  them. Proposal: a cojo_fast call that gives the estimates conditioned on every selected signal but one, reusing the
  selection's inverse.
* **Pair by pair, combined is 21–30 % faster.** There each run prepares both data sets, and that is where cojo_fast wins:
  * own's matching takes 9.5 s against cojo_fast's 4.5 s;
  * own's stepwise selection takes 7.2 s against 0.3 s. Own ports PWCoCo's selection, which runs the backward step after
    every entry at any cut-off; on the 13/7 pair that is 1.66 s against 0.05 s.

  In a batch each data set is prepared once, so this saving is spread over all its pairs.
* **Memory on whole-chromosome panels: 75 MB against 247 MB** (the MHC pair on the chromosome-6 panel). Own's
  `read_bimfile` reads the whole `.bim` file into memory and keeps every variant's name and alleles, then matches
  (0.65 s and most of the peak). cojo_fast's `PanelBase::load_for` keeps only the variants the data sets name while it
  reads (0.10 s). Own's default mode could make the same saving by keeping only the named variants as it reads. The same
  change in `--exact` would need care: its outputs must stay those of PWCoCo, whose reading order some of its quirks
  depend on.
* **With 8 threads, combined uses more CPU (52 s against 36 s) but less wall time (9.5 s against 11.6 s).** cojo_fast's
  loops run on rayon's pool, whose idle workers wait actively before they sleep. This was not profiled; the profile above
  is at one thread.
* **Combined uses slightly more CPU than wall time at `--threads 1`** (313 s against 298 s over the 1,063 pairs): rayon's
  one worker runs beside the main thread for short spells. CPU time is what is compared.

## Code and upkeep

* **Glue added:** about 520 lines of Rust code (above), plus the wrapper's `Cargo.toml` and the stage timers. It also adds the dependency on a clone of
  cojo_fast at a fixed tag outside the repository, which a release cannot ship that way (below).
* **What could really be deleted if combined became the default.** `--exact` must stay, and it runs this crate's own
  reading, matching, selection, conditioning and colocalisation (`cond.rs`, `coloc.rs`, `panel.rs`, `run.rs`). None of those
  files could go. What becomes dead is only the default-mode side of the corrections that live inside the methods:
  * 2: own alleles in `.cojo` and `.badfreq`;
  * 3: restored inverse;
  * 4: H1/H2 order;
  * 6: zero-p ties;
  * 13: log names in the selection.

  That is about 150 lines (an estimate from the code, counted by hand) of 7,137 in `src/`. The crate would grow by
  about 370 lines net, and would compile fast_core three times.
* **Changes to cojo_fast and coloc_fast:** none were made. The following are *proposals* for a clean integration:
  1. **cojo_fast:** a library target (`src/lib.rs` exporting its modules), so that the clone and the `#[path]` wrapper are not
     needed and the crate can be a normal git dependency.
  2. **cojo_fast:** a way to set the phenotypic variance (`--pve`) through `read_and_match` or `Data`, so the effective-N
     formula is not restated.
  3. **cojo_fast:** an option to end the selection, rather than fail, when every candidate of a round is collinear (convention 3).
  4. **coloc_fast:** return `log_abf_all` (the log of the normalising sum) in the summary.
  5. **coloc_fast:** an entry point that prepares a dataset once and gives the log Bayes factors of any subset of its
     rows. `prepare_numeric` and `summary_of` take 12.8 s of the 33.9 s of the set batches, against 1.0 s for own's
     whole colocalisation (see "Where the time goes").
  6. **coloc_fast:** an option to turn off `adjust_prior`, if PWCoCo's numbers are wanted.
  7. **cojo_fast:** the estimates conditioned on every selected signal but one, reusing the selection's inverse
     (3.3 s against own's 1.2 s on the set batches), and a typed entry point to `read_and_match` (its `.ma` text costs
     2.0 s).
  8. **Both:** the same fast_core tag.
* **The 13 corrections under combined:**
  * 1, 5, 7, 8, 9, 11, 16 and 23 stay as they are, because the reading, the options, folder mode, the errors and the
    messages stay this crate's. The p cut-off warning of 5 is not printed, because cojo_fast makes no such warning.
  * 4 and 6 hold by construction, since GCTA's rule is correction 6's.
  * 2 and 13 become moot: cojo_fast writes its own files and log.
  * 3 is replaced by cojo_fast's behaviour, an error where correction 3 ends the selection.
* **Gains for users:**
  * one implementation of COJO and coloc across the organisation's tools, so a pair gives the same signals in cojo_fast and
    the same posteriors in coloc_fast;
  * coloc's prior adjustment, as in the R package;
  * lower memory on whole-chromosome panels;
  * 21–30 % less CPU pair by pair, 7 % less on the 20-region job table at one thread, and less wall time with 8 threads.
* **Losses for users:**
  * posteriors of colocalisations with ≥ 10,000 variants move away from PWCoCo's (up to 0.29 here), so the default mode
    and `--exact` disagree there for a reason that is not an error of PWCoCo;
  * 8 % more CPU on the 10 set batches at one thread, and 37–44 % more CPU with 8 threads (less wall time);
  * `.cojo` and `.badfreq` change layout;
  * `log_abf_all` is lost;
  * one more error exit (convention 3).

## Recommendation

On the public campaign the two engines reach the same signals, the same conditional estimates and the same conclusions
for every pair. The only numerical difference is coloc's prior adjustment above 10,000 variants, which is a choice of
method, not an error of either engine.

After the glue fixes, speed no longer separates them in a clear direction:

* combined is 21–30 % faster pair by pair and 7 % faster on the 20-region job table;
* combined takes 8 % more CPU on the 10 set batches;
* at 8 threads combined uses more CPU but less wall time;
* combined needs a third of the memory on whole-chromosome panels.

What still separates them is upkeep. `--exact` must keep this crate's own engine, so switching deletes about 150 lines
and adds about 520 lines of glue, plus a dependency on cojo_fast that cannot yet be declared normally. It would also
change posteriors above 10,000 variants and two output layouts. I would keep `own` as the default for now, and offer
combined as an option once cojo_fast has a library target. Whether to adopt coloc's prior adjustment is a separate
decision.

A release of combined would need:

* cojo_fast published with a library target and depended on by tag;
* decisions on `log_abf_all`, the `.cojo` and `.badfreq` layouts and convention 3;
* tests of combined in `tests/`, with golden files, including the batch forms;
* a note on prior adjustment in the documentation;
* a run of the options not met here (`--p_cutoff` above 1e-3 on more cases, case-control data, non-integer chromosome
  codes);
* one fast_core tag;
* optionally, proposals 5 and 7, which would make combined faster than own in batch too.

## Not done

* Options other than the campaign's were checked on one pair each.
* Convention 3 and non-integer chromosomes were not met.
* The split of coloc_fast's `prepare_numeric` time among its steps, and the extra CPU with 8 threads, were not measured
  (no `perf` in the containers).
