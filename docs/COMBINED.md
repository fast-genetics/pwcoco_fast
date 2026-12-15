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
* **coloc_fast 0.1.2**, by its release tag: `abf::coloc_abf_ordered` and `abf::Dataset`, unchanged.
* **Three copies of fast_core.** This crate pins fast_core v0.25.0, cojo_fast pins v0.7.0 and coloc_fast pins v0.3.0. The
  build therefore compiles three copies of the crates they share (`Cargo.lock` lists 13 fast_core packages).
* **Glue: 510 lines of Rust code, not counting comments or blank lines.**
  * `src/combined.rs`: 388 lines.
  * Hooks in `main.rs`, `run.rs` and `batch.rs`: 107 lines.
  * The wrapper: 15 lines.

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

Neither tool has a control for `--threads`, so the glue sets rayon's pool to that size. Folder mode and `--pairwise` go
through the batch framework and so through the same code, but were not run.

### Batch mode

Batch mode reuses **this crate's batch framework** (`src/batch.rs`). cojo_fast's batch command runs whole cojo jobs from
files, and coloc_fast's batch reads tabix tables, so neither can run a PWCoCo pair. The combined engine adds two slot
families beside the framework's own:

* cojo_fast's panel, loaded once per panel;
* each data set's selection and conditioning, made once per data set and p cut-off.

They use the same reference counts, so each is released after its last pair. On the 10 sets, the batch rows equal the
two-file rows (10,531 of 10,531 at 1 and at 8 threads).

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

The binary is the prototype's release build. Its own and exact modes are the code of 0.1.0.

| | exact: CPU s | own: CPU s | combined: CPU s | own: largest peak MB | combined: largest peak MB |
|---|---:|---:|---:|---:|---:|
| 1,063 pairs, one process each | 470.4 | 468.2 | **355.0** (−24 %) | 116 | **99** |
| 600 set pairs, one process each | 323.3 | 314.6 | **268.6** (−15 %) | 113 | **58** |
| 10 sets as batch calls, 1 thread (best of 2) | – | **33.5** | 65.2 (+95 %) | 117 | **78** |
| 10 sets as batch calls, 8 threads: CPU s (wall s) | – | **34.4 (11.0)** | 80.4 (14.1) | **275** | 308 |
| one set (60 data sets) on the whole chromosome-6 panel, batch, 1 thread | 3.3 | **3.4** | 4.9 | 261 | **89** |

Hard cases, one process, one thread (CPU s; peak MB):

| case | exact | own | combined |
|---|---|---|---|
| 42 signals on chr1 (`…QTD000356_ENSG00000181754`, regional panel) | 1.20; 31 | 1.09; 31 | 1.58; 35 |
| the same pair on the whole chromosome-1 panel | 1.79; 308 | 1.80; 313 | **1.73; 85** |
| 13/7 signals (`GCST90239676_6_32159923_QTD000116_ENSG00000237541`) | 2.70; 112 | 2.68; 116 | **2.44; 99** |
| MHC 23/3 (`GCST90239664_6_31410718_QTD000356_ENSG00000196735`), regional panel | 1.19; 40 | 1.10; 39 | 1.28; 41 |
| the same pair on the whole chromosome-6 panel | 1.49; 251 | 1.55; 252 | **1.25; 73** |

How to read these numbers:

* **Pair by pair, combined is faster.** Here each run prepares both data sets, so selection and conditioning dominate,
  and cojo_fast is the faster of the two.
* **In batch, combined is about twice as slow.** There, each data set is prepared once and the colocalisations dominate.
  coloc_fast builds R-like named vectors for every call and joins them by variant name. The glue also rebuilds the
  unconditioned data sets for each pair. That is the likely reason, but it was not profiled.
* **Memory is lower on whole-chromosome panels** (85 MB against 313 MB): cojo_fast reads only the panel variants that the
  data sets name.
* **Combined uses slightly more CPU than wall time at `--threads 1`** (355 s against 342 s in total): rayon's one worker
  runs beside the main thread for short spells. The CPU time is what is compared.

## Code and upkeep

* **Glue added:** 510 lines of Rust code (above), plus the wrapper's `Cargo.toml`. It also adds the dependency on a clone of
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
  about 360 lines net, and would compile fast_core three times.
* **Changes to cojo_fast and coloc_fast:** none were made. The following are *proposals* for a clean integration:
  1. **cojo_fast:** a library target (`src/lib.rs` exporting its modules), so that the clone and the `#[path]` wrapper are not
     needed and the crate can be a normal git dependency.
  2. **cojo_fast:** a way to set the phenotypic variance (`--pve`) through `read_and_match` or `Data`, so the effective-N
     formula is not restated.
  3. **cojo_fast:** an option to end the selection, rather than fail, when every candidate of a round is collinear (convention 3).
  4. **coloc_fast:** return `log_abf_all` (the log of the normalising sum) in the summary.
  5. **coloc_fast:** a typed entry point, taking slices and a precomputed join, for callers that colocalise the same data
     set many times. This is the likely fix for the batch slowdown.
  6. **coloc_fast:** an option to turn off `adjust_prior`, if PWCoCo's numbers are wanted.
  7. **Both:** the same fast_core tag.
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
  * 15–24 % less CPU pair by pair.
* **Losses for users:**
  * posteriors of colocalisations with ≥ 10,000 variants move away from PWCoCo's (up to 0.29 here), so the default mode
    and `--exact` disagree there for a reason that is not an error of PWCoCo;
  * batch runs take twice the CPU;
  * `.cojo` and `.badfreq` change layout;
  * `log_abf_all` is lost;
  * one more error exit (convention 3).

## Recommendation

On the public campaign the two engines reach the same signals, the same conditional estimates and the same conclusions
for every pair. The only numerical difference is coloc's prior adjustment above 10,000 variants. That is a choice of
method, not an error of either engine. Combined is faster pair by pair but twice as slow in batch, the use the tool was
made for. Because `--exact` must keep this crate's own engine, switching would delete about 150 lines and add about 510
lines of glue. I would therefore keep `own` as the default. Combined could become an option once cojo_fast offers a
library target and coloc_fast a fast repeated-call entry point; whether to adopt coloc's prior adjustment is a separate
decision, which `--coloc_pp` cannot express today.

A release of combined would need:

* cojo_fast published with a library target and depended on by tag;
* the batch slowdown removed (proposal 5, or caching in the glue);
* decisions on `log_abf_all`, the `.cojo` and `.badfreq` layouts and convention 3;
* tests of combined in `tests/`, with golden files;
* a note on prior adjustment in the documentation;
* a run of the options not met here (`--p_cutoff` above 1e-3 on more cases, folder mode, case-control data, non-integer
  chromosome codes);
* one fast_core tag.

## Not done

* Folder mode, `--pairwise` and the batch table (`--batch`) were not run with combined.
* Options other than the campaign's were checked on one pair each.
* Convention 3 and non-integer chromosomes were not met.
* The batch slowdown was not profiled.
