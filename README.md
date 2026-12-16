<h1 align="center">pwcoco_fast</h1>

<p align="center"><b>Pair-wise conditional and colocalisation analysis (PWCoCo) of two sets of summary statistics.<br>GCTA-COJO's and coloc's methods by default; PWCoCo 1.1.1's output files byte for byte with <code>--exact</code>; 704× less CPU time (<code>--exact</code>) and 651× (default mode) for one GWAS region against 60 traits in a batch.</b></p>

<p align="center">
  <a href="https://github.com/fast-genetics/pwcoco_fast/releases/latest"><img alt="release" src="https://img.shields.io/github/v/release/fast-genetics/pwcoco_fast?color=2a78d6"></a>
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-GPL--3.0-2a78d6"></a>
  <a href="#install"><img alt="platform" src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-59636e"></a>
  <a href="docs/VALIDATION.md"><img alt="validated" src="https://img.shields.io/badge/validated-1%2C663%20runs%20identical-1baf7a"></a>
</p>

| 704× | 0 of 1,663 | 1 file |
|:---:|:---:|:---:|
| less CPU time than PWCoCo built as its README builds it, for 10 regions of 60 traits each in batch calls (`--exact`; 651× in the default mode) (a trait is a gene of one of 3 GTEx tissues, or another GWAS) | runs differ from PWCoCo 1.1.1 on public data | no dependencies, Linux, macOS, Windows |

pwcoco_fast is a rewrite of [PWCoCo](https://github.com/jwr-git/pwcoco) 1.1.1 in Rust: GCTA-COJO's
stepwise selection of signals in each of two sets of summary statistics, then coloc's approximate
Bayes factors for every pair of conditioned signals. It has two modes, with different code
underneath:

* **The default mode** runs PWCoCo's analysis with [cojo_fast](https://github.com/fast-genetics/cojo_fast)
  (GCTA-COJO's selection and conditioning) and [coloc_fast](https://github.com/fast-genetics/coloc_fast)
  (coloc's colocalisation, including its rule for priors), and corrects PWCoCo's errors. Every value
  that differs from PWCoCo's is named in a `Note:` line. **Most people should use this mode.**
* **`--exact`** is the direct port of PWCoCo's own code. It writes PWCoCo 1.1.1's files byte for
  byte, errors included, for reproducing an existing analysis. It is slower than the default mode
  with large reference panels.

On the public campaign the two modes select the same signals in every pair. The unconditioned
rows differ only where coloc lowers a prior (from 10,000 variants with the default priors). Rows
conditioned on a signal can differ a lot in the MHC, where the default mode conditions the
variants that the selection set aside, as GCTA does and PWCoCo does not; there the conclusion at
H4 >= 0.8 changes in 7 of 1,663 pairs
([the comparison](docs/VALIDATION.md#the-default-mode-on-the-public-campaign)).

**The batch mode is what the tool is for.** One GWAS region against 40 or 500 traits (genes of eQTL tissues, other GWAS), or many
regions, in one call: the panel is read once, the files are prepared once, and each pair's files
are those of its run per pair (one call with one `--sum_stats1` and one `--sum_stats2` file). For one pair, or a handful, with few
signals, PWCoCo itself is good enough
([when the original is good enough](docs/BENCHMARKS.md#when-the-original-is-good-enough)).

**A README build of PWCoCo mostly gives another output than `--exact`.** PWCoCo's constructor
leaves two members unset (`conditional.cpp:18-19`), so a program built as its README says
(`cmake ..; make`, which also gives no optimisation) writes whatever the heap held: one of 16
outputs, and in 615 of the 771 bundled cases in which it was run, not the one the options ask for.
`--exact` writes the output the options ask for; `--exact-members` writes any of the other 15.
How to find the one that a given run of the README build gave: [AGENTS.md](AGENTS.md#which-output-of-the-original)
and [docs/VALIDATION.md](docs/VALIDATION.md#the-original-against-itself).

In the `.coloc` file each row names the signal each data set was conditioned for (`SNP1`,
`SNP2`), or `unconditioned`. A data set with two or more signals is conditioned, for each signal,
on all the other signals; a data set with exactly one signal is conditioned on that signal itself,
and its label carries a `*` (`rs123*`), as in PWCoCo.

It covers PWCoCo's analysis from start to end, not its Python interface:
[what is here and what is not](AGENTS.md#what-of-the-original-is-here-and-what-is-not).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/speedup-dark.svg">
  <img alt="CPU time of PWCoCo 1.1.1 (README build) against pwcoco_fast, one thread: one region against 60 traits in batch calls, total over 10 regions 6.0 h against 31 s with --exact, 704 times less, and 33 s in the default mode, 651 times less; 1,063 separate comparisons, total 30.0 h against 8 min with --exact, 228 times less, and 6 min in the default mode, 311 times less; typical single comparison (median) 9.0 s against 0.15 s with --exact, 60 times less, and 0.12 s in the default mode, 75 times less; hard cases, total over 5 pairs (measured on 0.1.0, --exact only) 81 min against 8.1 s with --exact, 598 times less" src="docs/img/speedup-light.svg" width="760">
</picture>

<sub>Every bar is CPU time (user plus system) on one thread, on the same kind of machine; the grey bar is PWCoCo 1.1.1 built as its README builds it, the blue bars pwcoco_fast with `--exact` and in the default mode, both run in the same containers with 0.2.0. The reference panel is 633 people (the Europeans of 1000 Genomes), cut to each 1 Mb region, except for two hard cases. <b>One region against 60 traits, total</b>: the ten regions of the public campaign, 600 pairs; each trait is a gene of one of 3 GTEx tissues (57 files a region) or another GWAS (3 files a region); PWCoCo ran once per trait (600 runs), pwcoco_fast made ten batch calls. <b>1,063 comparisons, total</b>: 1,063 separate comparisons of two traits in one region, each run on its own by both programs; the bars are the total CPU time. <b>Typical single comparison (median)</b>: the one of these 1,063 whose time with PWCoCo is the median. <b>Hard cases, total (0.1.0 round)</b>: measured on 0.1.0, `--exact` only; five pairs (the region with 42 signals, the pair with 13 and 7 signals, the MHC with 23 and 3 signals on the 1 Mb panel, and two on whole-chromosome panels of the same 633 people), one run each; `--exact` only. Every number and its source: <a href="docs/BENCHMARKS.md">docs/BENCHMARKS.md</a>.</sub>

The numbers, each from [docs/BENCHMARKS.md](docs/BENCHMARKS.md#three-numbers-for-the-readme), CPU time on one thread, all measured, panel of 633 people.
pwcoco_fast's two modes were run in the same containers (0.2.0); the original's times are the campaign's:

* **704×, total over 10 regions** of 60 traits each (57 genes of 3 GTEx tissues and 3 other GWAS), in batch calls: 600 pairs,
  31 s with `--exact` and 33 s in the default mode (651×) against 21,755 s of PWCoCo built as its README builds it.
* **228×, total over 1,063 comparisons** of two traits in one region, each run on its own: 473 s with `--exact`
  and 348 s in the default mode (311×) against 107,974 s.
* **Typical single comparison (median)**: 9.04 s with PWCoCo, 0.15 s with `--exact`
  (60×) and 0.12 s in the default mode (75×).
* **598×, total over the five hard cases** (measured on 0.1.0; `--exact`, unchanged since): 8 s against 4,858 s.

A batch releases a trait after its last job: one region against 60 traits needs 41 MB, against 500 43 MB.
Twenty regions of 60 in one job table (1,200 pairs): 82 s of CPU time at one thread, 22 s of wall time at 8.

## Install

```bash
curl -L -o pwcoco_fast https://github.com/fast-genetics/pwcoco_fast/releases/latest/download/pwcoco_fast-x86_64-linux
chmod +x pwcoco_fast && ./pwcoco_fast selftest
```

One file, nothing else to install: Linux on Intel or AMD, the reference platform, where `--exact`
gives the original's files byte for byte. The release binary is built in the manylinux2014
container (CentOS 7, glibc 2.17; the newest glibc symbol it needs is `GLIBC_2.16`, by
`objdump -T`), so it runs on glibc 2.17 or newer; the test suite and `selftest` pass on that build.
A binary built from source needs at least the glibc of the machine that built it. On other systems build it from
source, which needs a Rust toolchain (1.89 or newer) and a minute:

```bash
git clone https://github.com/fast-genetics/pwcoco_fast && cd pwcoco_fast
cargo build --release && target/release/pwcoco_fast selftest
```

| System | Results |
|---|---|
| Linux, arm64 | not run; the code is checked to compile |
| macOS on Apple silicon | not run; the code is checked to compile |
| Windows, x86-64 | not run; the code is checked to compile |

No workflow of this repository runs on these systems, and no result from them is stored here.
What the results rest on (number formatting and parsing, glibc's `exp`, `log` and `pow`, Eigen's
sums, DCDFLIB's chi-square) is in [fast_core](https://github.com/fast-genetics/fast_core)
0.25.0, whose routines are tested on Linux x86-64 and arm64, macOS arm64 and Windows before each of
its releases. Run `selftest` on your machine: it compares a build with the original's stored
files and exits 0 when they agree ([docs/VALIDATION.md](docs/VALIDATION.md#the-platforms)).

Containers: `docker run ghcr.io/fast-genetics/pwcoco_fast:latest` (or
`apptainer pull docker://ghcr.io/fast-genetics/pwcoco_fast:latest`), or the Apptainer image of the
release, `pwcoco_fast-X.Y.Z-x86_64.sif`.

## Quick start

```bash
pwcoco_fast --bfile panel --sum_stats1 gwas.txt --sum_stats2 eqtl.txt --out res --log log
```

The original's options and file formats: a PLINK 1 panel (`panel.bed`, `.bim`, `.fam`), two
summary-statistics files (`SNP A1 A2 freq b se p N`, with `N_case` as a ninth column for
case-control data) and the outputs `res.coloc` (one row per pair of signals, with H0 to H4), the
`.included` files and `log.txt`. A small run with its expected output is in
[`examples/`](examples).

One data set against many files, in one call:

```bash
pwcoco_fast --bfile panel --sum_stats1 gwas.txt --sum_stats2_list datasets.txt --out res --threads 8
pwcoco_fast --bfile panel --batch jobs.tsv --out res        # many regions: one row per job
```

Each pair's rows in `res.coloc` are those of its run per pair (one call with one `--sum_stats1` and one `--sum_stats2` file), in the order of the jobs, whatever
`--threads` is; `res.batch.tsv` says what each pair did. See [AGENTS.md](AGENTS.md).

By default pwcoco_fast runs the default mode (cojo_fast and coloc_fast, PWCoCo's errors corrected:
[what differs from PWCoCo](#errors-that-are-fixed)). `--exact` gives PWCoCo's results exactly,
errors included, for reproducing an existing analysis.

## Is it really the same?

| What was compared with PWCoCo 1.1.1 (`--exact`) | How much | Different |
|---|---:|---:|
| Bundled cases (synthetic): options, damaged inputs, signals, panels, failures | 818 | **0** |
| Per-object cases of the two unset members (`--exact-members`), against the original's stored files | 693 | **0** |
| The same, settings of build A's flags, against the port's run of that setting | 27 | **0** |
| Public campaign: pairs of a GWAS window and a gene, run one at a time | 1,063 | **0** |
| Public campaign: 10 regions against 60 traits each, as pairs | 600 | **0** |
| The same 600 pairs as 10 batches, at 1 and 8 threads | 600 | **0** |
| Runs of the original as its README builds it, each against the 16 member settings | 328 | all 328 match one setting |
| Batch against the runs per pair of its pairs, both modes, 1, 2 and 8 threads | 186 | **0** |

In 11 of the 818 `--exact` adds a warning of its own on standard error where the original is
silent (an output file it cannot write, in 2 of them, which then end with exit status 8 instead of
the original's 0; two different files of one name; `--n1_case` without effect); the files, standard
output and log are the original's. In another 136 bundled cases the original crashes (116) or reads memory it never wrote (20).
`--exact` stops there with a message that names the cause and the source line (exit status 3);
they are not compared.

The comparison is of `--exact` on Linux x86-64, the reference platform; the other platforms are
not run (above). The campaign is on public data: the 1000 Genomes European panel, GWAS Catalog
summary statistics and the eQTL Catalogue, and can be repeated with the scripts in
[`validation/`](validation). The bundled cases need only this repository (`cargo test --release`).
Details and commands: [docs/VALIDATION.md](docs/VALIDATION.md).

The default mode was compared with `--exact` on the 818 cases: 50 give the same files, and every
difference in the other 768 is named by a Note (below). On the public campaign the two modes
select the same signals in all 1,063 pairs; the first row differs in 106 pairs, all with 10,000
variants or more, where coloc lowers a prior; rows conditioned on a signal differ by more than 0.01
in H4 only in MHC regions, and 5 of the 1,063 pairs change their conclusion at H4 >= 0.8 (none at
H3 >= 0.8) ([the comparison](docs/VALIDATION.md#the-default-mode-on-the-public-campaign)).

<a name="errors-that-are-fixed"></a>
<details>
<summary><b>What the default mode does differently from PWCoCo</b></summary>

The default mode uses GCTA-COJO's method (cojo_fast) and coloc's (coloc_fast) where PWCoCo has its
own code, and corrects the errors of PWCoCo 1.1.1 that change a result. It writes a `Note:` line
to standard error and to the log for each value that differs from `--exact`:
`Note: correction N (name)` for an error corrected, `Note: default method (name)` where the
methods differ. [docs/CORRECTIONS.md](docs/CORRECTIONS.md) lists them all.

The methods differ in a few places:

- **coloc's prior rule.** coloc lowers a prior p to 1/(nsnps + 1) when p x nsnps >= 1, from
  10,000 variants with the default priors; PWCoCo does not. The Note gives the old and new value
  and the number of variants; `--exact` keeps PWCoCo's value.
- **`.cojo` and `--verbose` files** are cojo_fast's (GCTA's columns).
- **Rows coloc refuses** (a frequency of 0 or 1, a name given twice) are left out; rows with
  b = 0 are kept, as coloc keeps them.
- **`--p_cutoff` above 1e-3** follows GCTA-COJO's rule.
- **Conditioned data sets** hold every variant except the signals conditioned on, as GCTA's
  `--cojo-cond` gives them, including variants the stepwise selection set aside as collinear or
  eliminated; PWCoCo leaves those out. A Note gives their number.
- **A share of cases N_case / N outside [0, 1)** stops the run with a message; PWCoCo warns and
  caps it.
- **Panels with X, Y, XY or MT chromosome codes** stop the run with an error that names the code,
  its line and the remedy (recode the panel with integer codes, or use `--exact`); 0.1.0 read them
  as 23 to 26.

In the 818 cases of the key that `--exact` reproduces, the corrections that changed a result most
often:

- **H1 and H2 swapped** (correction 4). In the rows of `.coloc` with `unconditioned` for data set 1
  and a conditioned signal of data set 2, PWCoCo passes the data sets in the other order, so H1 is
  data set 2's and H2 is data set 1's. Changed 521 cases.
- **Values of exactly 1 dropped** (correction 7). PWCoCo drops a row whose b or se is exactly 1,
  meant as a test for a missing value, and reads `NA`, `.` and empty fields as -1 and keeps the
  row. The default mode keeps 1 as a value and drops rows with a missing value. Changed 61 cases.
- **Failures** (correction 11). Crashes, out-of-bounds reads and exit status 0 after a fatal error
  become a message and a documented exit status. Changed 138 cases.
- **Option ranges** (correction 16) and **header** (correction 8): a value outside the range that
  PWCoCo clamps silently is clamped as before and said; the header is the first line only;
  `--n1_case`/`--n2_case` for a file without a case column makes the data set case-control, as
  PWCoCo's README says (PWCoCo ignores it).
- **Output files that cannot be written** (both modes): PWCoCo, and pwcoco_fast up to 0.2.0, ended
  with exit status 0 when a disk was full or a file too large; every write is now checked and the
  run ends with exit status 8 and a message naming the file.

One case can need several corrections, so these counts do not add up to the cases that differ.
The others are in [docs/CORRECTIONS.md](docs/CORRECTIONS.md), among them folder mode, which in the
original reads out of bounds from the second pair on. PWCoCo's errors inside its own selection
and colocalisation code (corrections 2, 3, 5, 6 and 13 of 0.1.0) do not arise in the default mode,
which does not run that code.
`--exact` turns all of this off. Long form, with the source lines: [docs/PWCOCO_NOTES.md](docs/PWCOCO_NOTES.md).

</details>

<details>
<summary><b>Commands and options</b></summary>

| Command | Does |
|---|---|
| `pwcoco_fast <PWCoCo options>` | one pair, PWCoCo's interface and files |
| `pwcoco_fast ... --sum_stats2 a.txt b.txt` | batch: several files after an option, a list file (`--sum_stats1_list`, `--sum_stats2_list`), or a table of jobs (`--batch`) |
| `pwcoco_fast ... --sum_stats1 DIR1 --sum_stats2 DIR2` | folder mode, as PWCoCo; each pair is run as a batch pair in the default mode |
| `pwcoco_fast selftest` | six bundled runs against stored files: four `--exact` runs against PWCoCo's, two default-mode runs against their reviewed files |

Every option of PWCoCo 1.1.1 is here, with its name. Not in PWCoCo: `--exact`, `--exact-members`,
`--no-fix`, `--sum_stats1_list`, `--sum_stats2_list`, `--batch`, `--batch-stop-on-error`. Not
available: the Python interface. Everything is in [AGENTS.md](AGENTS.md) and `pwcoco_fast --help`.

</details>

<details>
<summary><b>How it was validated</b></summary>

PWCoCo 1.1.1 and pwcoco_fast `--exact` were run on the same inputs and every output file, the log
and both output streams were compared by SHA-256: 954 synthetic cases (818 identical, 136 where
`--exact` stops), 720 per-object cases (693 against the original's stored files, 27 of build A's
flag settings against the port's own run of that setting, counted apart), then on public data 1,063 pairs and 10 regions against 60
traits each (1,663 runs, all identical), the 600 pairs of the regions also as batches. The
comparison needs an original whose output is defined, which the README build is not: the answer
key is "build A", the README build with the two unset members set as the options say, and for
`--exact-members` a build that sets them per data set. The original was also run against itself
(15 cases, up to 15 configurations) and on the campaign (328 runs of the README build against
the 16 settings).

Things in PWCoCo that are odd and reproduced: the backward step after every entry, `p` read and
never used (it is recomputed from b and se), and the log's `%g` and fmt 7.0.3 number formats. Time stamps in the log are UTC, where the
original uses local time.

How to repeat it: [docs/VALIDATION.md](docs/VALIDATION.md).

Held-out review, by another model: 932 calls made before the tool was run; on the first binary
`--exact` gave 854 identical and 70 expected stops, and the 8 others led to two fixes (repeated
options, absent batch columns); no default-mode result differed without a named correction
([the review](docs/VALIDATION.md#held-out-review)).

</details>

<details>
<summary><b>Time and memory as the problem grows</b></summary>

All times are CPU seconds on one thread; wall time, memory and every single run are in
[docs/BENCHMARKS.md](docs/BENCHMARKS.md). The panel is 633 people, cut to the 1 Mb region unless
said. pwcoco_fast's times here are those of PWCoCo's own code (`--exact`, and 0.1.0's default
mode, which ran the same code); the default mode of 0.2.0 was not run on these ladders.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/scaling_datasets-dark.svg">
  <img alt="CPU time against the number of traits for one region, 1 to 500: PWCoCo README build, pwcoco_fast one run per pair and pwcoco_fast batch" src="docs/img/scaling_datasets-light.svg" width="760">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/scaling_signals-dark.svg">
  <img alt="CPU time of every pair against its number of signals" src="docs/img/scaling_signals-light.svg" width="760">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/scaling_memory-dark.svg">
  <img alt="Peak memory of one batch call against the number of traits" src="docs/img/scaling_memory-light.svg" width="760">
</picture>

One region against N traits (gene-level files of the same 3 tissues and other GWAS; first chart; positions 260 to 500 are copies of earlier traits
under new names):

| Traits | PWCoCo, README build | pwcoco_fast, one run per pair | pwcoco_fast, batch | Batch peak memory |
|---:|---:|---:|---:|---:|
| 1 | 11.1 s | 0.23 s | 0.20 s | 21 MB |
| 5 | 66 s | 1.3 s | 0.31 s | 25 MB |
| 60 | 915 s | 15.7 s | 2.4 s | 41 MB |
| 500 | 7,344 s | 131 s | 16.8 s | 43 MB |

Hard cases, 633 people, one pair: the region with 42 signals in the GWAS takes PWCoCo 499 s and
pwcoco_fast 1.14 s; the MHC with 23 and 3 signals 495 s and 1.01 s; the pair with 13 and 7
signals 2,417 s and 2.75 s. The gain for one pair is 20 times at the least
(median 63, most 879) over the 1,012 pairs of the campaign with a signal count, and it is larger
with more signals. On a simulated panel of 50,000 people with 2,000 variants the gain is 56 times. With large
simulated panels the default mode needs less time than `--exact`: for a pair with many signals,
10.45 s against 50.35 s at 20,000 people ([the table](docs/BENCHMARKS.md#people-in-the-reference-panel)).
A batch of one trait costs as much as a run per pair (0.20 s against 0.23 s). Threads shorten the wall time of a batch of 60
from 2.45 s to 0.65 s at 16 threads at the same CPU time. Numbers marked "simulated" in
[docs/BENCHMARKS.md](docs/BENCHMARKS.md#people-in-the-reference-panel) come from simulated cohorts,
written by `validation/synthetic/simulate.py` with the command given there.

</details>

<details>
<summary><b>How it is fast without changing the result</b></summary>

* PWCoCo finds the panel's variants by a `std::find` of each name over the whole `.bim`; pwcoco_fast
  indexes the names. On a whole chromosome this was 86 s of 122 s in the original's example.
* PWCoCo conditions data set 2 again for every signal of data set 1 (`options.cpp:620-627` is inside
  the data-set-1 loop) and rebuilds `B`, `Z` and two inverses at every step. in batch mode pwcoco_fast
  makes what does not depend on the partner once per data set.
* The sparse inverse (Eigen's `SimplicialLDLT` with its minimum-degree ordering) is ported
  operation for operation, and the sums are in Eigen's order, so the bits are the original's.
* In batch mode the panel is read once for all files of a region, each file is read,
  matched and conditioned once, and jobs run in parallel; memory follows the jobs in progress, not
  the size of the batch.
* PWCoCo's README builds it without an optimisation flag. That is not where the gain comes from: with the original built
  at `-O2` the gain is still 15 times and 63 times
  ([the numbers](docs/BENCHMARKS.md#if-the-original-is-built-with--o2)).

</details>

<details>
<summary><b>Limitations</b></summary>

* Panels as PLINK 1 binary filesets, as for PWCoCo. **The default mode stops on a panel with the
  chromosome codes X, Y, XY or MT** (or any other code that is not an integer) when variants it needs
  come after them, with a message that says so; 0.1.0 read them as 23 to 26. Recode the panel with
  integer codes (`plink --bfile P --make-bed --output-chr 26 --out P26`), or use `--exact`. Linux x86-64 is the platform of the release
  binary and of the comparison with the original; on the other three systems the code is only
  checked to compile (above).
* Out of scope: the Python interface of the original and the original's Windows builds.
* `--exact` stops where the original crashes or reads undefined memory (exit status 3), and
  reproduces only the output the options ask for unless `--exact-members` names the setting of the
  unset members. In folder mode `--exact` stops at the second pair that reaches the panel.
* A batch holds the panel and the files of the region it is working on (41 MB for 60 traits on a region panel, 258 MB
  with a whole-chromosome panel).
* The answer key is the original built with g++ 13.3.0 on glibc 2.39. Another compiler or C
  library can give other bits in the last digit.

</details>

## Upstream and licence

| | |
|---|---|
| Original | [PWCoCo](https://github.com/jwr-git/pwcoco) 1.1.1 (commit `357eb2f`), by Jamie W. Robinson and colleagues |
| Licence of the original | GPL-3.0 |
| What was ported | `src/run.rs`, `src/pheno.rs`, `src/panel.rs`, `src/cond.rs` and `src/coloc.rs` follow `options.cpp`, `data.cpp`, `conditional.cpp`, `coloc.cpp` and `helper_funcs.cpp` of PWCoCo (`--exact`). Nothing was written from the paper alone |
| Used by the default mode | [cojo_fast](https://github.com/fast-genetics/cojo_fast) 2.3.0 (a port of GCTA-COJO 1.95.4) and [coloc_fast](https://github.com/fast-genetics/coloc_fast) 0.1.3 (a port of coloc 5.2.3), both GPL-3.0-or-later |
| Other code followed | Eigen 3.3.90 (MPL 2.0): the sparse LDLT and reductions, in [fast_core](https://github.com/fast-genetics/fast_core); fmt 7.0.3 and spdlog 1.8.1 (MIT): the log's formats; DCDFLIB (public domain): the chi-square; the GNU C Library (LGPL 2.1 or later) and libstdc++ (GPL-3.0 with the GCC Runtime Library Exception): maths and sorting. Notices in [THIRD_PARTY.md](THIRD_PARTY.md) |
| Licence of pwcoco_fast | GPL-3.0-or-later |

## More

- [AGENTS.md](AGENTS.md): every command and option, compact, for people, scripts and AI agents, and how to work on this repository
- [docs/VALIDATION.md](docs/VALIDATION.md): how it was tested, and how to repeat it
- [docs/BENCHMARKS.md](docs/BENCHMARKS.md): every timing, with CPU time, wall time and peak memory
- [docs/CORRECTIONS.md](docs/CORRECTIONS.md): the default mode: what it corrects and where its methods differ from PWCoCo's
- [docs/PWCOCO_NOTES.md](docs/PWCOCO_NOTES.md): what was learned about PWCoCo while porting it
- [CONTRIBUTING.md](CONTRIBUTING.md): how to report a result that differs from the original, and how to contribute

The port was written by Claude Opus 5.5; the answer key and the benchmarks by Claude Sonnet 5.5;
all in Claude Code, directed from one orchestrating session (Claude Fable 5.2).

## How to cite

PWCoCo is the work of Jamie W. Robinson and colleagues. Please cite their paper, not this
repository:

* Robinson JW, Hemani G, Babaei MS, Huang Y, Baird DA, Tsai EA, Chen C-Y, Gaunt TR, Zheng J (2022).
  [An efficient and robust tool for colocalisation: Pair-wise Conditional and Colocalisation
  (PWCoCo)](https://doi.org/10.1101/2022.08.08.503158). *bioRxiv* (pre-print).

The analysis was first described in:

* Zheng J, et al. (2020). [Phenome-wide Mendelian randomization mapping the influence of the plasma
  proteome on complex diseases](https://doi.org/10.1038/s41588-020-0682-6). *Nature Genetics* 52.

PWCoCo's own README asks for the pre-print.
The conditional analysis is COJO (Yang et al., 2012, *Nature Genetics* 44:369-375) and the
colocalisation is coloc (Giambartolomei et al., 2014, *PLoS Genetics* 10:e1004383): their papers
are in [THIRD_PARTY.md](THIRD_PARTY.md).

A sentence to copy if you have used pwcoco_fast:

**With `--exact`:**

> Pair-wise conditional and colocalisation analysis was performed with PWCoCo ([Robinson et al., 2022](https://doi.org/10.1101/2022.08.08.503158)) using pwcoco_fast v0.2.1, a reimplementation of PWCoCo 1.1.1 that, run with `--exact` as here, reproduces its results exactly.

**Without `--exact` (the default mode):**

> Pair-wise conditional and colocalisation analysis was performed with PWCoCo ([Robinson et al., 2022](https://doi.org/10.1101/2022.08.08.503158)) using pwcoco_fast v0.2.1 in its default mode, which runs PWCoCo 1.1.1's analysis with GCTA-COJO's stepwise selection and conditional analysis (cojo_fast 2.3.0) and coloc's approximate Bayes factors (coloc_fast 0.1.3, including coloc's adjustment of priors), with documented corrections of PWCoCo's errors.
