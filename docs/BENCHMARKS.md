# Benchmarks: PWCoCo 1.1.1 against pwcoco_fast

Every number here was measured on public or simulated data and can be repeated with the scripts in
[`validation/bench/`](../validation/bench). The raw timings of every run are in
[`validation/bench/results/`](../validation/bench/results) (one table per container, with the case, program, mode, threads,
CPU seconds, wall seconds, peak memory and CPU model of every run), and the tables below are made from them by
`validation/bench/summarise.py`.

The original is PWCoCo 1.1.1 **built as its README builds it** (`cmake ..; make`, which gives no optimisation flag). That is the
only baseline on this page, apart from one short section near the end, [If the original is built with -O2](#if-the-original-is-built-with--o2).

![CPU time of PWCoCo 1.1.1 (README build) and of pwcoco_fast, 633 people: one region against 60 traits in batch calls, total; 1,063 comparisons, total; typical single comparison (median); the hard cases, total](img/speedup-light.svg#gh-light-mode-only)
![CPU time of PWCoCo 1.1.1 (README build) and of pwcoco_fast, 633 people: one region against 60 traits in batch calls, total; 1,063 comparisons, total; typical single comparison (median); the hard cases, total](img/speedup-dark.svg#gh-dark-mode-only)

## How it was measured

* **What.** For every run: CPU time (user plus system), wall time and peak memory of the one process
  (`validation/bench/timeit.c` runs the program and reports its own resource usage). One thread each unless a row says
  otherwise. On 0.1.0 the port was timed in `--exact` and in its default mode (the same code; within a few per cent of
  each other). The default mode of 0.2.0 (cojo_fast and coloc_fast) was timed on the campaign totals and the median pair
  (["The whole public campaign"](#the-whole-public-campaign)) and, as a prototype, on simulated panels
  (["People in the reference panel: the default mode against `--exact`"](#people-in-the-reference-panel-the-default-mode-against---exact-simulated-panels)).
* **Panel size.** Unless a row says otherwise, the reference panel is the 633 Europeans of 1000 Genomes, cut to the 1 Mb
  region of the pair.
* **A run per pair.** A "run per pair" is an ordinary call with one `--sum_stats1` file and one `--sum_stats2` file: one pair per
  run, as PWCoCo is made to be called. The original is always timed this way. "Batch" is one call of `pwcoco_fast` with one data
  set 1 and many files for data set 2 (`--sum_stats2_list`), the use the tool was made for; "job table" is one call with many regions
  (`--batch`).
* **CPU time is what is compared.** Ratios, totals and charts are in CPU time. Wall time and peak memory stand beside it. Here
  the inputs were on the container's local disk and nothing else ran in the container, so wall time is close to CPU time for
  every run with one thread; for runs with several threads both are given (CPU time summed over the threads is what the run
  costs, wall time is what the user waits).
* **Machine.** Cloud containers with one core each on AMD EPYC Milan (Zen 3, cpuid family 25 model 1); a container that landed on any
  other CPU did nothing and was started again. The cloud machine's model name and its other users are not known. A container had
  one core for a run with one thread and as many cores as threads for a batch with several threads. Memory was reserved generously
  (3 to 24 GiB, 8 and 16 GiB for the runs with threads); nothing ran into it.
* **Runs at once.** One run at a time in each container; many containers at the same time. Nothing ran beside a run with several
  threads. A container that the cloud took away (preemption) started its list again from the first run; only the finished
  container's table was kept.
* **Where the data were.** Copied to the container's local disk before the first run.
* **Which executable.** The original is PWCoCo 1.1.1 (`container/original/pwcoco_1.1.1.def`), built as its README builds it: no
  optimisation flag (`-O0`, Eigen assertions on). Every original time on this page was taken with **build A**: the README build
  with its two constructor lines (`conditional.cpp:18-19`) corrected, the build whose output is the answer key. Build A runs within
  2.5 % of the README build proper (ratio 1.018: README build against build A, CPU time, on 60 pairs of the campaign; 0.970 on the
  first 5 traits of the region below). The 1,063 pairs are the campaign's recorded times (`validation/public/campaign/times_*.tsv`,
  only those taken on AMD Zen 3); everything else was run for this page. **"Original, README build" in the tables is build A.**
* **The port.** The release-style binary (built for glibc 2.17 and later) of commit 1db9453, SHA-256
  `ac5bb446f8b540edbafe1fb4c6c8e87c0d15bf04d2560719f1a6efaa6fbdfa26`; every container checked the hash before its first run. An
  earlier release candidate was measured first; every port number on this page was made again on this binary. The port's runs and the
  original's runs were made in different containers, not back to back.
* **Repeats.** The batch runs of the 10 sets were made twice (the run with the least CPU time counts), the batch runs of the region
  twice (once on the whole-chromosome panel), the batches of the thread ladder three times (default mode) and twice (`--exact`).
  Everything else was run once. Positions 1 to 20 of the region's traits were timed twice with build A (once for the ladder, once as
  pairs of the ten sets): see the note under the first ladder table.
* **Peak memory of the original.** The recorded memory of the original in the campaign tables is the size of the timing script (a
  constant of about 40 MB) and is not used. The memory of the original was measured again on a sample of 107 pairs, and everywhere on
  this page the memory is from the timer of this page.
* **Estimates.** None. Every number on this page is a run (the original's too); a single run of the original that would take more than
  2 hours would have been left an estimate and marked, and none came near it. See [What is still an estimate](#what-is-still-an-estimate).

## The whole public campaign

The 1,063 pairs and the 10 sets of [VALIDATION.md](VALIDATION.md), one thread, every run on its own core. A set is one GWAS region
against 60 traits: 57 genes of three GTEx tissues (one file per gene and tissue) and 3 other GWAS; over the ten sets 570 gene files
(206, 194 and 170 of the tissues QTD000116, QTD000266 and QTD000356) and 30 other GWAS files. A "trait" below is one such file: a gene
of one tissue or one GWAS; "60 traits" is not 60 tissues or 60 studies. The campaign has three eQTL tissues and no splicing or chromatin
QTLs; a run against many different QTL studies is not measured yet.

**1,063 pairs, one thread each**

| program | runs | CPU s | wall s | peak MB (largest run) | note |
|---|---:|---:|---:|---:|---:|
| original, README build (build A) | 1063 | 107,974 | 107,893 | 67.2 | peak memory: largest of a sample of 107 pairs run again (the build does not change it) |
| port, one run per pair, exact | 1063 | 452 | 464 | 116 |  |
| 0.1.0 default, one run per pair | 1063 | 448 | 460 | 118 |  |

**10 sets of 60 (600 pairs), one thread each**

| program | runs | CPU s | wall s | peak MB (largest run) | note |
|---|---:|---:|---:|---:|---:|
| original, README build (build A) | 600 | 21,755 | 22,303 |  |  |
| port, one run per pair, exact | 600 | 325 | 333 | 109 |  |
| 0.1.0 default, one run per pair | 600 | 318 | 326 | 110 |  |
| port batch exact, 1 thread | 10 | 31 | 32 | 116 |  |
| 0.1.0 default batch, 1 thread | 10 | 32 | 33 | 119 |  |
| port batch exact, 8 threads | 10 | 35 | 12 | 268 |  |
| 0.1.0 default batch, 8 threads | 10 | 35 | 11 | 276 |  |

* The 600 pairs of the sets were run with the README build for this page (build A, 552 pairs run here, 48 from the campaign's
  recorded times on Zen 3): 21,755 s, 36 s a pair on average.
* The ten set runs have 600 pairs; the "port batch" rows are ten calls (one per set), each with one GWAS against 60 traits.
* Peak memory: on the sample of 107 pairs the median run needs 18 MB with the original and 16 MB with the port; the largest runs
  67 MB (original) and 92 MB (port). The largest run of the port in the whole campaign needed 118 MB. A batch releases a trait
  after its last job: one call with 60 traits needed 119 MB (1 thread) and 276 MB (8 threads) at the largest of the ten sets.


**The default mode of 0.2.0 on the same campaign** (new measurements, same CPU type, one thread; the binary of this release).
`--exact` was run again beside it in the same containers, so the two columns compare like with like:

| set of runs | `--exact`, CPU s | default mode, CPU s | default / `--exact` |
|---|---:|---:|---:|
| 1,063 comparisons of two traits in one region, each run on its own: total | 473.2 | 347.7 | 0.73 |
| 600 pairs of the 10 regions, each run on its own: total | 332.9 | 260.1 | 0.78 |
| 10 batch calls (one region against 60 traits each): total, best of 2 | 30.9 | 33.4 | 1.08 |

**Typical single comparison (median).** Of the 1,063 comparisons, the one whose CPU time with the original is the median
(`GCST90239658_6_25078205_QTD000356_ENSG00000260286`, a 1 Mb region, 633 people): 9.04 s with the original (README build),
0.15 s with `--exact` (60 times less) and 0.12 s in the default
mode (75 times less). The port's times are this release's; the timer counts in steps of 0.01 s.

The tables above this paragraph, and the rest of this page, were measured on 0.1.0: "port ... exact" is `--exact`, which this
release does not change, and "0.1.0 default" is 0.1.0's default mode, which ran PWCoCo's own code like `--exact`.

**Per pair** (1,012 pairs with a signal count, exact mode against the README build): the port is faster in every one of them. The
CPU-time ratio is 20 at the least, 63 in the median and 879 at the most. The median pair takes 10.2 s with the README build and
0.17 s with the port; 502 of the pairs take the README build under 10 s.

## The use the tool was made for: one GWAS region against many traits

One region of the public campaign (a GWAS window of 1 Mb on chromosome 6, the files being genes of three eQTL Catalogue tissues and other GWAS of the GWAS Catalog;
the sixth of the ten sets by total CPU time) against the first N of 500 traits, one panel of
633 people. The 60 traits of the campaign come first, in a seeded order, then other traits that the rule of the campaign
(the other GWAS of the same window; genes of the three tissues with at least 300 rows in it) admits: 259 different traits in all, gene-level files of the same three tissues and the other GWAS.
**Positions 260 to 500 are copies of earlier traits under new names** (same rows, so the same work for either program, which
does not look at what a file holds); the rows N = 300, 400 and 500 contain them. The original and the port-in-one-run-per-pair were run
pair by pair; "CPU s" of such a row is the sum of N separate runs (as it would cost a user who loops over the traits). **Every
run of the original that these sums add up was measured**, one run per trait, for every N and for both panels (positions 21 to 60
of the region-cut panel are pairs of the ten sets, whose time is the one measured there).

![CPU time against the number of traits for one region](img/scaling_datasets-light.svg#gh-light-mode-only)
![CPU time against the number of traits for one region](img/scaling_datasets-dark.svg#gh-dark-mode-only)

**Panel cut to the region** (633 people):

| N | original README build, CPU s | port, one run per pair, exact, CPU s | 0.1.0 default, one run per pair, CPU s | batch, 0.1.0 default, 1 thread, CPU s | batch exact 1 thread, CPU s | batch, 0.1.0 default, 8 threads, CPU s (all threads) | 8 threads wall s | batch peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 11.1 | 0.230 | 0.250 | 0.200 | 0.200 | 0.200 | 0.216 | 20.9 |
| 5 | 66.0 | 1.27 | 1.28 | 0.310 | 0.310 | 0.330 | 0.254 | 25.0 |
| 10 | 147 | 2.63 | 2.68 | 0.530 | 0.520 | 0.560 | 0.291 | 26.9 |
| 20 | 300 | 5.33 | 5.47 | 0.910 | 0.890 | 1.02 | 0.400 | 28.5 |
| 40 | 573 | 10.2 | 10.5 | 1.47 | 1.44 | 1.55 | 0.465 | 36.4 |
| 60 | 915 | 15.7 | 16.3 | 2.39 | 2.35 | 2.59 | 0.803 | 40.6 |
| 100 | 1,491 | 25.9 | 27.0 | 3.67 | 3.60 | 3.94 | 0.869 | 40.1 |
| 200 | 2,936 | 52.1 | 53.9 | 6.90 | 6.80 | 7.38 | 1.41 | 41.2 |
| 300 | 4,432 | 78.6 | 81.0 | 10.4 | 10.2 | 11.2 | 2.29 | 41.4 |
| 400 | 5,887 | 104 | 107 | 13.7 | 13.4 | 14.4 | 2.60 | 42.4 |
| 500 | 7,344 | 131 | 135 | 16.8 | 16.5 | 17.8 | 3.11 | 43.1 |

The 19 pairs of positions 1 to 20 that are also pairs of the ten sets were timed twice with build A, in two runs on two containers: 286 s and
287 s of CPU time in all (ratio 1.003).

**Panel of the whole chromosome 6** (the original finds the panel's variants by a name search along the whole chromosome; the port
indexes the panel's names). The original was run on every one of the 500 traits, one run each (about 4 minutes a run); the
port's runs one per pair were run for all 500.

| N | original README build, CPU s | port, one run per pair, exact, CPU s | 0.1.0 default, one run per pair, CPU s | batch, 0.1.0 default, 1 thread, CPU s | batch exact 1 thread, CPU s | batch, 0.1.0 default, 8 threads, CPU s (all threads) | 8 threads wall s | batch peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 255 | 0.850 | 0.830 | 0.520 | 0.510 | 0.530 | 0.547 | 258 |
| 5 | 1,259 | 4.26 | 4.16 | 0.630 | 0.620 | 0.730 | 0.619 | 259 |
| 10 | 2,506 | 8.82 | 8.46 | 0.850 | 0.840 | 0.940 | 0.652 | 252 |
| 20 | 5,130 | 17.6 | 17.1 | 1.24 | 1.24 | 1.40 | 0.750 | 252 |
| 40 | 9,888 | 34.4 | 33.8 | 1.85 | 1.76 | 1.99 | 0.824 | 257 |
| 60 | 15,021 | 52.2 | 51.2 | 2.83 | 2.80 | 2.94 | 1.16 | 259 |
| 100 | 24,684 | 87.3 | 85.2 | 4.04 | 4.10 | 4.60 | 1.26 | 257 |
| 200 | 49,328 | 179 | 175 | 7.36 | 7.34 | 7.94 | 1.82 | 257 |
| 300 | 73,929 | 278 | 272 | 10.9 | 11.0 | 11.8 | 2.67 | 258 |
| 400 | 98,060 | 370 | 362 | 14.4 | 13.8 | 15.3 | 3.06 | 259 |
| 500 | 122,690 | 459 | 448 | 17.8 | 17.2 | 19.1 | 3.62 | 258 |

* In one thread the batch needs 2.35 s (`--exact`; 2.39 s in 0.1.0's default mode) for 60 traits on the region panel against 915 s of the original (389
  times less); the port's runs per pair need 15.7 s. With the whole-chromosome panel the same 60 traits cost the batch 2.8 s and the
  original 15,021 s (4.2 hours; 5,400 times less).
* The batch costs about 0.03 s per further trait in one thread (500 against 60: 16.8 s against 2.39 s) where the original costs
  14.6 s and the runs per pair of the port 0.26 s. 500 traits take the batch 17 s of CPU, the runs per pair of the port 131 s and the
  original 7,344 s, 2.0 hours; on the whole-chromosome panel the original needs 122,690 s (34 hours) and the batch 17.2 s.
* Peak memory hardly grows with N: 21 MB for one trait, 41 MB for 60 and 43 MB for 500, because a trait is released after its last
  job. With the whole-chromosome panel it is 258 MB at every N (the panel's names).
* Eight threads cut the wall time (0.80 s for 60 traits against 2.4 s) at about the same CPU time (2.59 s against 2.39 s). See
  "Threads of the batch" below.
* A trait is a gene of one of three tissues or a GWAS (above); positions 260 to 500 are copies, which the original and the port do not
  tell from other traits.

![Peak memory of one batch call against the number of traits](img/scaling_memory-light.svg#gh-light-mode-only)
![Peak memory of one batch call against the number of traits](img/scaling_memory-dark.svg#gh-dark-mode-only)

## Hard cases by name

| case | panel | signals (first file / second file) | original README build, CPU s | port exact, CPU s | 0.1.0 default, CPU s | ratio README build / port exact | original peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| the region with 42 signals in the GWAS (chr1) | region panel | 42/1 | 499 | 1.14 | 1.06 | 437 | 39.6 | 30.4 |
| most signals in both files (13 and 7) | region panel | 13/7 | 2,417 | 2.75 | 2.71 | 879 | 75.1 | 116 |
| MHC region, 23 and 3 signals | region panel | 23/3 | 495 | 1.01 | 0.990 | 490 | 59.7 | 39.5 |
| same pair, panel of the whole chr1 | whole chromosome | 42/1 | 819 | 1.57 | 1.58 | 522 | 261 | 307 |
| same pair, panel of the whole chr6 | whole chromosome | 23/3 | 629 | 1.65 | 1.62 | 381 | 198 | 243 |

* The campaign has no pair of 42 signals in the MHC: the region with 42 signals in the GWAS is on chromosome 1 (the window of
  GCST90239658 at 108.8 Mb); the MHC windows of the campaign (chromosome 6, 29.9 to 33.9 Mb) have at most 23 signals in a
  file. The first row is the pair with the most signals together (42 and 1); the second the pair with the most in both
  files.
* On the whole-chromosome panels the original needs 819 s (chromosome 1) and 629 s (chromosome 6) for one pair; the port needs about
  1.6 s.
* The five cases together (the third bar of the chart at the top): 4,858 s of CPU time with the README build, 8.1 s with the port
  in `--exact`.
* The port needs more memory than the original in some runs: for the pair with 13 and 7 signals it used 116 MB, the original 75 MB.

## Scaling, one factor at a time

### Variants in the region

Two real loci (the first pair of the campaign's classes "1 signal in the GWAS and 1 in the eQTL file" and "5 and 1", by
name), windows of 0.1 to 4 Mb around the same centre, the panel of 633 people. The number of signals found changes with the window
(more variants, more signals): the factor is not alone, as it cannot be with real data; the next two sections change one thing each.
The 4 Mb windows took the README build 24 s and 79 s (one run each).

![CPU time against the size of the region](img/scaling_variants-light.svg#gh-light-mode-only)
![CPU time against the size of the region](img/scaling_variants-dark.svg#gh-dark-mode-only)

| locus (signal class) | window kb | rows of the GWAS table | original README build, CPU s | port exact, CPU s | 0.1.0 default, CPU s | original peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|
| sig1_1 | 100 | 531 | 0.130 | 0.020 | 0.010 | 8.90 | 4.80 |
| sig1_1 | 250 | 1450 | 0.470 | 0.030 | 0.020 | 9.90 | 5.90 |
| sig1_1 | 500 | 3046 | 1.07 | 0.050 | 0.040 | 12.2 | 7.80 |
| sig1_1 | 1000 | 6535 | 3.41 | 0.100 | 0.110 | 16.7 | 11.9 |
| sig1_1 | 2000 | 13339 | 10.8 | 0.190 | 0.200 | 25.1 | 19.5 |
| sig1_1 | 4000 | 26852 | 23.5 | 0.340 | 0.360 | 36.0 | 29.5 |
| sig5_1 | 100 | 1557 | 0.390 | 0.020 | 0.050 | 9.40 | 5.40 |
| sig5_1 | 250 | 3802 | 0.800 | 0.040 | 0.030 | 10.9 | 6.70 |
| sig5_1 | 500 | 7962 | 4.64 | 0.110 | 0.110 | 14.3 | 10.7 |
| sig5_1 | 1000 | 16222 | 13.4 | 0.210 | 0.220 | 21.1 | 17.9 |
| sig5_1 | 2000 | 31033 | 29.9 | 0.380 | 0.380 | 31.7 | 29.6 |
| sig5_1 | 4000 | 63347 | 79.0 | 0.610 | 0.630 | 49.6 | 47.5 |

### Number of signals

The 1,063 pairs of the campaign, signals as the original's log counts them. The table takes the pairs with the signal count nearest to the
one asked for (a count of 10 does not occur: 9 is the nearest), restricted to second files with 0 or 1 signals.

![CPU time of every pair against its number of signals](img/scaling_signals-light.svg#gh-light-mode-only)
![CPU time of every pair against its number of signals](img/scaling_signals-dark.svg#gh-dark-mode-only)

| asked | n1 used | pairs | n2 | original README build, median CPU s | port exact, median CPU s | 0.1.0 default, median CPU s | ratio README build / port exact |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 4 | 0-1 | 6.18 | 0.140 | 0.135 | 44 |
| 1 | 1 | 286 | 0-1 | 3.80 | 0.100 | 0.100 | 38 |
| 3 | 3 | 54 | 0-1 | 9.09 | 0.140 | 0.140 | 65 |
| 10 | 9 | 6 | 0-1 | 56.0 | 0.285 | 0.300 | 196 |
| 23 | 23 | 15 | 0-1 | 366 | 0.940 | 0.950 | 389 |
| 42 | 42 | 5 | 0-1 | 499 | 1.00 | 0.920 | 499 |

### People in the reference panel

The 633 and the 3,202 people are public (the same 1 Mb window cut from the 1000 Genomes Europeans and from all of 1000 Genomes).
**The rows marked "simulated" are simulated cohorts**: a reference panel of 2,000, 10,000 and 50,000 people (two traits simulated on
it; the cohort is the panel; 2,000 variants in linkage disequilibrium) and are not part of the totals. The data are not committed;
`validation/synthetic/simulate.py` writes them from the seed, and `validation/bench/make_bench_inputs.py sim` makes the summary
statistics, the same commands and numpy 2.1.3 give the same files:

| people | command (`simulate.py ...`) | SHA-256 of the genotype file |
|---:|---|---|
| 2,000 | `--n 2000 --m 2000 --k 1 --fst 0.01 --admixed 0 --related 0 --duplicates 0 --ld 0.98 --founders 200 --spacing 1000 --seed 20261215 --traits 2 --causal 4 --h2 0.3` | `28dd5b02ee0cc487dab6a26cc0d4ac917414c3d1aad09b58447a4ee82153889a` |
| 10,000 | the same with `--n 10000 --h2 0.06` | `cb412f7cbf6cfc1e1f0542c92c9a14df3c6648941c522b15025e8bc63d29485b` |
| 50,000 | the same with `--n 50000 --h2 0.012` | `f81afa3af10fabb6012cbe50a1ec215ac3a29fe5d7142a6f3690f37ac202fa3d` |

![CPU time against the number of people in the panel](img/scaling_panel-light.svg#gh-light-mode-only)
![CPU time against the number of people in the panel](img/scaling_panel-dark.svg#gh-dark-mode-only)

| case | people | original README build, CPU s | port exact, CPU s | 0.1.0 default, CPU s | original peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|
| sig1_1, 1 Mb window, 1000 Genomes Europeans | 633 | 3.41 | 0.100 | 0.110 | 16.7 | 11.9 |
| sig1_1, 1 Mb window, all of 1000 Genomes | 3202 | 15.6 | 0.320 | 0.330 | 22.6 | 17.5 |
| sig5_1, 1 Mb window, 1000 Genomes Europeans | 633 | 13.4 | 0.210 | 0.220 | 21.1 | 17.9 |
| sig5_1, 1 Mb window, all of 1000 Genomes | 3202 | 76.0 | 1.21 | 1.24 | 32.0 | 30.8 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 2000 | 14.8 | 0.310 | 0.290 | 14.6 | 12.0 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 10000 | 68.3 | 1.48 | 1.48 | 24.9 | 20.8 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 50000 | 375 | 6.66 | 6.91 | 71.4 | 64.1 |

With only 2,000 variants the gain on a large panel is smaller than for the median pair of the campaign (56 times at 50,000 people,
against 63 times for the median pair); the profile of the port at this size was not taken here.

### People in the reference panel: the default mode against `--exact` (simulated panels)

How the two modes grow with the people in the panel. **Every number of this section is from simulated cohorts** and
was measured on the prototype of the default mode, before this release; the prototype gave the same rows as this release on the public campaign until the fix of the held-out review's finding F1 (VALIDATION.md), which conditions more variants, and the release's times were not measured on these panels again. The cohorts are made by `validation/synthetic/simulate.py`
(`validation/synthetic/make_ladder_cohorts.py` makes them again; the commands and SHA-256 of every cohort are in
`validation/synthetic/ladder_cohorts.tsv`): one population, a 1 Mb region of 10,000 variants in LD (`--ld 0.98`), the
traits simulated on the panel's people. The typical pair is trait 1 against trait 2 of a cohort with few causal variants,
the hard pair the same in a cohort with 20 causal variants per trait, the batch trait 1 against traits 2 to 61 in one
call (the original: 60 runs, its time the sum). One thread, AMD Zen 3, CPU time; every row in
[`results/panel_ladder.tsv`](results/panel_ladder.tsv), with the time per stage and the 0.1.0 default mode
(PWCoCo's own code, as `--exact`).

**Typical pair (simulated)**

| people in the panel | variants | original README build, CPU s | `--exact`, CPU s | default mode, CPU s | `--exact` / default | `--exact` peak MB | default peak MB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 633 | 10,000 (1 Mb) | 16.5 | 0.38 | 0.13 | 2.9 | 32.2 | 24.6 |
| 1,000 | 10,000 (1 Mb) | 24.3 | 0.51 | 0.20 | 2.5 | 34.1 | 25.8 |
| 2,000 | 10,000 (1 Mb) | 40.0 | 0.85 | 0.21 | 4.0 | 38.9 | 30.5 |
| 5,000 | 10,000 (1 Mb) | 73.0 | 1.87 | 0.25 | 7.5 | 53.6 | 41.3 |
| 10,000 | 10,000 (1 Mb) | 166 | 3.61 | 0.31 | 11.6 | 78.1 | 54.2 |
| 20,000 | 10,000 (1 Mb) | 294 | 7.03 | 0.38 | 18.5 | 127 | 78.9 |

**Hard pair, 20 causal variants per trait (simulated)**

| people in the panel | variants | original README build, CPU s | `--exact`, CPU s | default mode, CPU s | `--exact` / default | `--exact` peak MB | default peak MB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 633 | 10,000 (1 Mb) | 569 | 1.20 | 0.58 | 2.1 | 71.3 | 57.4 |
| 1,000 | 10,000 (1 Mb) | 1,444 | 2.14 | 0.82 | 2.6 | 80.2 | 66.4 |
| 2,000 | 10,000 (1 Mb) | 6,374 | 5.02 | 1.55 | 3.2 | 104 | 90.0 |
| 5,000 | 10,000 (1 Mb) | not run ¹ | 13.9 | 4.46 | 3.1 | 143 | 109 |
| 10,000 | 10,000 (1 Mb) | not run ¹ | 22.9 | 8.22 | 2.8 | 182 | 115 |
| 20,000 | 10,000 (1 Mb) | not run ¹ | 50.4 | 10.4 | 4.8 | 233 | 137 |

**One region against 60 traits, one batch call (simulated)**

| people in the panel | variants | original README build, CPU s | `--exact`, CPU s | default mode, CPU s | `--exact` / default | `--exact` peak MB | default peak MB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 633 | 10,000 (1 Mb) | 1,198 | 9.54 | 4.84 | 2.0 | 39.3 | 33.2 |
| 1,000 | 10,000 (1 Mb) | 1,560 | 12.3 | 5.35 | 2.3 | 40.4 | 35.3 |
| 2,000 | 10,000 (1 Mb) | 2,613 | 24.8 | 4.73 | 5.2 | 44.9 | 41.3 |
| 5,000 | 10,000 (1 Mb) | 5,914 | 52.6 | 6.84 | 7.7 | 60.6 | 50.4 |
| 10,000 | 10,000 (1 Mb) | 10,703 | 111 | 9.97 | 11.2 | 84.9 | 74.3 |
| 20,000 | 10,000 (1 Mb) | 22,428 | 249 | 15.4 | 16.1 | 133 | 119 |

¹ not run.

`--exact` grows in proportion to the people (it turns every variant's genotypes into numbers at each step of the
selection, as PWCoCo does); the default mode grows much less (cojo_fast keeps the genotypes as 2-bit codes and
computes only the LD the selection asks for). At 20,000 people the default mode needs 18 times
less CPU time than `--exact` for the typical pair and 4.8 times less for the hard pair.

### Threads of the batch

One region against 60 traits, the batch in a container with as many cores as threads.

![Wall time and CPU time of the batch against its threads](img/scaling_threads-light.svg#gh-light-mode-only)
![Wall time and CPU time of the batch against its threads](img/scaling_threads-dark.svg#gh-dark-mode-only)

| threads | mode | CPU s (all threads) | wall s | peak MB |
|---|---:|---:|---:|---:|
| 1 | 0.1.0 default | 2.38 | 2.45 | 41.3 |
| 1 | exact | 2.36 | 2.42 | 40.9 |
| 2 | 0.1.0 default | 2.70 | 1.53 | 48.4 |
| 2 | exact | 2.69 | 1.53 | 56.4 |
| 4 | 0.1.0 default | 2.52 | 0.944 | 64.4 |
| 4 | exact | 2.48 | 0.927 | 70.4 |
| 8 | 0.1.0 default | 2.63 | 0.821 | 104 |
| 8 | exact | 2.65 | 0.816 | 94.5 |
| 16 | 0.1.0 default | 2.36 | 0.652 | 149 |
| 16 | exact | 2.30 | 0.646 | 145 |

Wall time falls from 2.45 s at one thread to 0.94 s at four, 0.82 s at eight and 0.65 s at sixteen; CPU time stays between 2.3 and 2.7 s at every
thread count. The gain from more threads is small beyond 4 for one region of 60 traits (the work is 2.4 s in all); many regions in one
call are in the next section.

## Twenty regions of 60 traits in one call

A job table (`--batch`) of 20 regions, each one GWAS against 60 traits on its own panel: the campaign's ten regions and ten more
drawn by the same rule (`validation/public/make_sets.py --regions 20`; the first ten are the campaign's), 1,200 pairs. Against it the
same 1,200 pairs as runs per pair of the port, and the original's times: **measured for all 1,200 pairs** (the 600 pairs of the
campaign's ten regions as above, and the 600 pairs of the ten further regions run for this page; those took 58 s a pair on average,
the campaign's 36 s).

| run | pairs | CPU s (all threads) | wall s | peak MB |
|---|---:|---:|---:|---:|
| job table, 1 thread, 0.1.0 default | 1200 | 83.1 | 85.0 | 152 |
| job table, 1 thread, exact | 1200 | 82.1 | 83.7 | 152 |
| job table, 8 threads, 0.1.0 default | 1200 | 92.4 | 22.0 | 556 |
| job table, 8 threads, exact | 1200 | 91.1 | 21.8 | 509 |
| 1,200 runs of the port, one per pair, 0.1.0 default | 1200 | 747 | 765 | 137 |
| 1,200 runs of the port, one per pair, exact | 1200 | 760 | 779 | 134 |
| original README build: 600 pairs of the ten campaign regions (21,755 s) + 600 pairs of the ten further regions (34,842 s) | 1200 | 56,597 | 58,028 |  |

One call at one thread takes 82 s of CPU time (`--exact`), the 1,200 runs per pair of the port 760 s (9.3 times more); the original
56,597 s, 689 times the call. At 8 threads the call takes 22 s of wall time for 92 s of CPU time and 556 MB of memory; at one thread 152 MB.

## When the original is good enough

The original as its README builds it is never the faster choice: the port took less CPU time in every one of the 1,012 pairs of the
campaign that have a signal count (20 times less at the least), and in every row of every table above. What the original costs, for
which use that is still acceptable:

* **One pair, or a handful, with few signals, on a panel cut to the region.** The median pair with one signal in the first file takes the
  README build 3.8 s of CPU time (286 pairs; 9.1 s for three signals, 6.2 s for none, 4 pairs) and the port 0.10 s. A window of 0.1 Mb
  takes 0.13 s against 0.02 s. Ten such pairs cost the original 38 s against 1 s: the saving is half a minute, and running the
  original is fine. Half of the 1,063 pairs take the README build more than 10 s, and the ones with many signals take minutes: 366 s
  for the median pair with 23 signals, 2,417 s for the pair with 13 and 7 signals.
* **A whole-chromosome panel makes even one pair slow**: 255 s for one trait on chromosome 6 (the original finds the panel's
  variants by a name search); the port needs 0.85 s.
* **A batch of one is as fast as a single run of the port.** With one trait a batch call takes 0.20 s against 0.23 s for the run
  per pair on the region panel, and 0.52 s against 0.85 s on the whole chromosome-6 panel: the batch costs nothing extra, and from 5
  traits on it is clearly cheaper.
* **A big panel with few variants.** On the simulated panel of 50,000 people with 2,000 variants the port is 56 times faster than
  the README build (375 s against 6.7 s). Both programs' times grow about in proportion to the people (the port 0.31, 1.5 and 6.7 s
  for 2,000, 10,000 and 50,000; the original 14.8, 68 and 375 s).
* **Threads.** For one region of 60 traits (2.4 s of work) the wall time falls from 2.45 s to 0.65 s at 16 threads; a call this
  short gains little from more than 4 threads.
* **Memory.** The port's peak memory is below the original's for most runs but not for all (116 MB against 75 MB for the pair with
  13 and 7 signals). A batch releases each trait after its last job: 43 MB for 500 traits on the region panel.

## Three numbers for the README

Each is a ratio of CPU time, one thread, `--exact`, from a row of a table above. All are measured.

Each ratio below is labelled: "total over" a set of runs, or "typical single comparison (median)". Panel: 633 people.

1. **695 times less, total over 10 regions**, than PWCoCo built as its README builds it, for one GWAS region against 60 traits (ten regions of the
   campaign, 600 pairs): 21,755 s of the README build (totals, sets, "original, README build") against 31.3 s for ten batch calls (row
   "port batch exact, 1 thread"). For the one region of the ladder, 60 traits: 915 s against 2.35 s (389 times). In the 0.2.0 round
   (both modes in the same containers): 30.9 s with `--exact` (704 times) and 33.4 s in the default mode (651 times); the README
   chart shows this round.
2. **239 times less, total over 1,063 comparisons** of two traits in one region, each run on its own: 107,974 s of the README build
   (measured on every pair) against 452 s (row "port, one run per pair, exact"; 0.1.0 round). In the 0.2.0 round (both modes in
   the same containers): 473.2 s with `--exact` (228 times) and 347.7 s in the default mode (311 times); the README chart shows this round.
3. **Typical single comparison (median)**: 9.04 s against 0.15 s (`--exact`) and 0.12 s (default mode).
4. **598 times less, total over the five hard cases** of the table "Hard cases by name", 4,858 s against 8.1 s (`--exact`, 0.1.0 round;
   the default mode was not run on them).

## If the original is built with -O2

A reader may ask whether the gain is only the compiler flag. The campaign also timed the original built with `-O2` (build A at `-O2`,
`pwcoco_A_O2` in the image of `container/original/pwcoco_1.1.1.def`; nobody builds it so from the README). Its two campaign totals,
against the port in `--exact` (CPU time, one thread):

| set of runs | original built with -O2, CPU s | port, CPU s | times less |
|---|---:|---:|---:|
| 1,063 pairs, one run per pair | 6,799 | 452 (one run per pair) | 15 |
| 10 sets of 60 traits (600 pairs) | 1,987 | 31.3 (ten batch calls) | 63 |

The gain stays at 15 times for one run per pair and 63 times for the batch.

## What is still an estimate

Nothing in the tables and the charts above is an estimate (where the original was not run, the cell says "not run"). Every time of the original is a run of the original (the 1,063 pairs, the 600
pairs of the ten sets, the further 600 of the job table, every N of both ladders, the 4 Mb windows), and every time of the port is a run
of the port; no run of the original needed anything near 2 hours (the longest, 2,417 s, is the pair with 13 and 7 signals). The
sums "of N runs" are sums of measured runs, not extrapolations. 52 of the raw table's lines appear twice with identical numbers (a
container that the cloud restarted wrote its table twice); `summarise.py` counts each run once.

## How to repeat

`validation/bench/` holds everything; the paths and the binaries come from arguments or environment variables.

```
# on any Linux x86-64 machine with the original built from container/original/pwcoco_1.1.1.def in /opt/pwcoco
cc -o timeit validation/bench/timeit.c
python3 validation/bench/bench_run.py --jobs validation/bench/jobs/<container>.tsv --inputs INPUTS --work SCRATCH \
        --out result.tsv --original-dir /opt/pwcoco --port PATH/pwcoco_fast --timer ./timeit --require-cpu 25/1
python3 validation/bench/summarise.py validation/bench/results validation/bench/results/derived
python3 validation/bench/plot.py validation/bench/results/derived docs/img        # matplotlib; the README chart is written as SVG text
```

* `make_bench_inputs.py` writes the inputs the campaign's own do not hold (more traits of the region, the windows, the simulated
  cohorts) from the public tables that `select_pairs.py` and `make_inputs.py` use; `make_bench_jobs.py` writes `jobs/`, one list per
  container (`containers.tsv` gives each container's cores); `jobs/region_order.tsv` is the order of the 500 traits.
  `jobs_port/` (`--port-only --sets20 jobs/sets20.tsv`) is the list of the port's runs of the second measurement, including the job table of 20 regions.
  `make_readme_jobs.py` writes `jobs_readme/`, the lists of the third round: the original as its README builds it on every pair that the
  first rounds had not timed, and the port's runs per pair on the whole-chromosome panel beyond 100 traits.
* The time of every run (`results/*.tsv`) was taken by a container of its own with one core per thread: on another machine the
  absolute times differ (the ratios of the same machine are what to compare).
* Every run was checked to finish (exit status 0) and to write a `.coloc` file; the results themselves are checked in
  [VALIDATION.md](VALIDATION.md), not here.
