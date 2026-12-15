# Benchmarks: PWCoCo 1.1.1 against pwcoco_fast

Every number here was measured on public or simulated data and can be repeated with the scripts in
[`validation/bench/`](../validation/bench). The raw timings of every run are in
[`validation/bench/results/`](../validation/bench/results) (one table per container, with the case, program, mode, threads,
CPU seconds, wall seconds, peak memory and CPU model of every run), and the tables below are made from them by
`validation/bench/summarise.py`.

![One region against 60 data sets: CPU time of the original (README build, -O2) and of pwcoco_fast](img/speedup-light.svg#gh-light-mode-only)
![One region against 60 data sets: CPU time of the original (README build, -O2) and of pwcoco_fast](img/speedup-dark.svg#gh-dark-mode-only)

## How it was measured

* **What.** For every run: CPU time (user plus system), wall time and peak memory of the one process
  (`validation/bench/timeit.c` runs the program and reports its own resource usage). One thread each unless a row says
  otherwise. The port is timed in `--exact` and in the default mode; the two are within a few per cent of each other.
* **CPU time is what is compared.** Ratios, totals and charts are in CPU time. Wall time and peak memory stand beside it. Here
  the inputs were on the container's local disk and nothing else ran in the container, so wall time is close to CPU time for
  every run with one thread; for runs with several threads both are given (CPU time summed over the threads is what the run
  costs, wall time is what the user waits).
* **Machine.** Cloud containers with one core each on AMD EPYC Milan (Zen 3, cpuid family 25 model 1); a container that landed on any
  other CPU did nothing and was started again. The cloud machine's model name and its other users are not known. A container had
  one core for a run with one thread and as many cores as threads for a batch with several threads. Memory was reserved generously (6 GiB, 24 GiB for whole-chromosome panels, 8 and 16
  GiB for the runs with threads); nothing ran into it.
* **Runs at once.** One run at a time in each container; many containers at the same time. Nothing ran beside a run with several
  threads.
* **Where the data were.** Copied to the container's local disk before the first run.
* **Which executables.** The original is PWCoCo 1.1.1 (`container/original/pwcoco_1.1.1.def`), built as its README builds it
  (no optimisation flag: `-O0`, Eigen assertions on) and with `-O2` (`pwcoco_O2`). The 1,063 pairs and the 600 set pairs of the public
  campaign were timed in the answer key with **build A**: the README build with its two constructor lines (`conditional.cpp:18-19`)
  corrected, and with the same corrected build at `-O2` (**build A -O2**). Build A runs within 2.5 % of the README build
  (1.018: README build against build A, CPU time, on 60 pairs of the campaign; 0.970 on the first 5 data
  sets of the region below). **"Original, README build" in the tables is build A unless it says otherwise**, and "original -O2" is
  build A -O2. Their times are the recorded ones of the campaign (`validation/public/campaign/times_*.tsv`, only those taken on
  AMD Zen 3), not made again, except where a row says it was measured here. A sample of 107 campaign pairs (every tenth) run
  again for this page took 653 s against the recorded 638 s with the `-O2` build (+2.5 %).
* **The port.** The release-style binary (built for glibc 2.17 and later) of commit 1db9453, SHA-256
  `ac5bb446f8b540edbafe1fb4c6c8e87c0d15bf04d2560719f1a6efaa6fbdfa26`; every container checked the hash before its first run. An
  earlier release candidate was measured first; every port number on this page was made again on this binary (the original's
  numbers were not made again: they are the campaign's recorded times and the runs of the first measurement, all on Zen 3). The
  port's runs and the original's runs were therefore made in different containers, not back to back. Where the page says "two-file" the port was run once per pair, as the original is;
  "batch" is one call of `pwcoco_fast` with one data set 1 and many data sets 2 (`--sum_stats2_list`), the use the tool was
  made for.
* **Repeats.** The batch runs of the 10 sets were made twice (the run with the least CPU time counts), the batch runs of the region
  twice (once on the whole-chromosome panel), the batches of the thread ladder three times (default mode) and twice (`--exact`). Everything else was run once.
* **Peak memory of the campaign's original runs.** The recorded memory of the original in the campaign tables is the size of the
  timing script (a constant of about 40 MB) and is not used. The memory of the original was measured again on the sample of 107
  pairs, and everywhere on this page the memory is from the timer of this page.
* **Estimates.** Marked "estimate" or "(est.)" wherever they appear, and drawn with dashed lines and open markers in the charts.
  Every estimate says what it was made from. The original is never run for hours here: a run of the original that was measured is
  one pair at a time, and what is added up or extended is written in the table's note.

## The whole public campaign

The 1,063 pairs and the 10 sets of 60 data sets of [VALIDATION.md](VALIDATION.md), one thread, every run on its own core.

**1,063 pairs, one thread each**

| program | runs | CPU s | wall s | peak MB (largest run) | note |
|---|---:|---:|---:|---:|---:|
| original, README build (build A) | 1063 | 107,974 | 107,893 | 67.2 | peak memory: largest of a sample of 107 pairs run again (the build does not change it) |
| original -O2 (build A) | 1063 | 6,799 | 6,960 | 67.2 | peak memory: largest of a sample of 107 pairs run again (the build does not change it) |
| port two-file exact | 1063 | 452 | 464 | 116 |  |
| port two-file default | 1063 | 448 | 460 | 118 |  |

**10 sets of 60 (600 pairs), one thread each**

| program | runs | CPU s | wall s | peak MB (largest run) | note |
|---|---:|---:|---:|---:|---:|
| original -O2 (build A) | 600 | 1,987 | 2,041 |  |  |
| original, README build (build A) (estimate) | 600 | 23,687 | 24,153 |  | -O2 total times 11.92, the ratio build A / -O2 of 48 sampled pairs |
| port two-file exact | 600 | 325 | 333 | 109 |  |
| port two-file default | 600 | 318 | 326 | 110 |  |
| port batch exact, 1 thread | 10 | 31 | 32 | 116 |  |
| port batch default, 1 thread | 10 | 32 | 33 | 119 |  |
| port batch exact, 8 threads | 10 | 35 | 12 | 268 |  |
| port batch default, 8 threads | 10 | 35 | 11 | 276 |  |

* The original's README-build time for the 600 pairs of the sets is **an estimate**: the sets were timed with build A -O2 only,
  plus a sample of 48 pairs with the README-like build A. The estimate is the -O2 total times the ratio of the sample (11.9).
  For the 1,063 pairs both builds were timed on every pair (the table's rows are measured).
* The ten set runs have 600 pairs; the "port batch" rows are ten calls (one per set), each with one GWAS against 60 data sets.
* The 30 set pairs that the campaign had timed on another CPU were run again on Zen 3 with build A -O2 for this table.
* Peak memory: on the sample of 107 pairs the median run needs 18 MB with the original and 16 MB with the port; the largest runs
  67 MB (original) and 92 MB (port). The largest run of the port in the whole campaign needed 118 MB. A batch releases a data set
  after its last job: one call with 60 data sets needed 119 MB (1 thread) and 276 MB (8 threads) at the largest of the ten sets.

**Per pair** (1,012 pairs with a signal count, exact mode against the recorded -O2 build A): the port is faster than the -O2 build
in every one of them. The CPU-time ratio is 2.4 at the least, 6.6 in the median and 55 at the most; against build A it is 20 at the
least, 63 in the median and 879 at the most. The median pair takes 1.0 s with -O2, 10.2 s with build A and 0.18 s with the port.

## The use the tool was made for: one GWAS region against many data sets

One region of the public campaign (a GWAS window of 1 Mb on chromosome 6 with the data sets of the GWAS Catalog and of three
eQTL Catalogue tissues; the sixth of the ten sets by total -O2 CPU time, 104 s; the median lies between it and the fifth, 102 s) against the first N of 500 data sets, one panel of
633 people. The 60 data sets of the campaign come first, in a seeded order, then other data sets that the rule of the campaign
(the other GWAS of the same window; genes of the three tissues with at least 300 rows in it) admits: 259 different data sets in all.
**Positions 260 to 500 are copies of earlier data sets under new names** (same rows, so the same work for either program, which
does not look at what a file holds); the rows N = 300, 400 and 500 contain them. The original and the port-in-two-file were run
pair by pair; "CPU s" of such a row is the sum of N separate runs (as it would cost a user who loops over the data sets). Every run
of the original at `-O2` that this table adds up was measured (the recorded campaign time for the first 60, a run made here for the
others); the README-build column is measured for N up to 20 and an estimate beyond (the -O2 sum times 9.3, the ratio of the
two builds on the first 20 data sets); the sum for the port two-file runs is measured for all N.

![CPU time against the number of data sets for one region](img/scaling_datasets-light.svg#gh-light-mode-only)
![CPU time against the number of data sets for one region](img/scaling_datasets-dark.svg#gh-dark-mode-only)

**Panel cut to the region** (633 people):

| N | original README build, CPU s | original -O2, CPU s | port two-file exact, CPU s | port two-file default, CPU s | batch default 1 thread, CPU s | batch exact 1 thread, CPU s | batch default 8 threads, CPU s (all threads) | 8 threads wall s | batch peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 11.1 | 1.09 | 0.230 | 0.250 | 0.200 | 0.200 | 0.200 | 0.216 | 20.9 |
| 5 | 66.0 | 7.13 | 1.27 | 1.28 | 0.310 | 0.310 | 0.330 | 0.254 | 25.0 |
| 10 | 147 | 16.9 | 2.63 | 2.68 | 0.530 | 0.520 | 0.560 | 0.291 | 26.9 |
| 20 | 300 | 34.7 | 5.33 | 5.47 | 0.910 | 0.890 | 1.02 | 0.400 | 28.5 |
| 40 | 606 (est.) | 65.1 | 10.2 | 10.5 | 1.47 | 1.44 | 1.55 | 0.465 | 36.4 |
| 60 | 972 (est.) | 104 | 15.7 | 16.3 | 2.39 | 2.35 | 2.59 | 0.803 | 40.6 |
| 100 | 1,544 (est.) | 166 | 25.9 | 27.0 | 3.67 | 3.60 | 3.94 | 0.869 | 40.1 |
| 200 | 3,004 (est.) | 323 | 52.2 | 53.9 | 6.90 | 6.80 | 7.38 | 1.41 | 41.2 |
| 300 | 4,531 (est.) | 487 | 78.6 | 81.0 | 10.4 | 10.2 | 11.2 | 2.29 | 41.4 |
| 400 | 5,993 (est.) | 644 | 104 | 107 | 13.7 | 13.4 | 14.4 | 2.60 | 42.4 |
| 500 | 7,458 (est.) | 801 | 131 | 135 | 16.8 | 16.5 | 17.8 | 3.11 | 43.1 |

**Panel of the whole chromosome 6** (the original finds the panel's variants by a name search along the whole chromosome; the port
indexes the panel's names). Original -O2: measured for 10 data sets (45 s each) and the sum for more is an estimate from their
mean; original README build: 3 data sets measured, the rest an estimate from the -O2 sum and the ratio of those 3; port two-file
runs: measured for the first 100 data sets, an estimate beyond.

| N | original README build, CPU s | original -O2, CPU s | port two-file exact, CPU s | port two-file default, CPU s | batch default 1 thread, CPU s | batch exact 1 thread, CPU s | batch default 8 threads, CPU s (all threads) | 8 threads wall s | batch peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 278 (est.) | 45.1 | 0.850 | 0.830 | 0.520 | 0.510 | 0.530 | 0.547 | 258 |
| 5 | 1,296 (est.) | 210 | 4.26 | 4.16 | 0.630 | 0.620 | 0.730 | 0.619 | 259 |
| 10 | 2,598 (est.) | 422 | 8.82 | 8.46 | 0.850 | 0.840 | 0.940 | 0.652 | 252 |
| 20 | 5,196 (est.) | 843 (est.) | 17.6 | 17.1 | 1.24 | 1.24 | 1.40 | 0.750 | 252 |
| 40 | 10,393 (est.) | 1,686 (est.) | 34.4 | 33.8 | 1.85 | 1.76 | 1.99 | 0.824 | 257 |
| 60 | 15,589 (est.) | 2,529 (est.) | 52.3 | 51.2 | 2.83 | 2.80 | 2.94 | 1.16 | 259 |
| 100 | 25,981 (est.) | 4,215 (est.) | 87.3 | 85.2 | 4.04 | 4.10 | 4.60 | 1.26 | 257 |
| 200 | 51,963 (est.) | 8,431 (est.) | 175 (est.) | 170 (est.) | 7.36 | 7.34 | 7.94 | 1.82 | 257 |
| 300 | 77,944 (est.) | 12,646 (est.) | 262 (est.) | 255 (est.) | 10.9 | 11.0 | 11.8 | 2.67 | 258 |
| 400 | 103,926 (est.) | 16,862 (est.) | 349 (est.) | 341 (est.) | 14.4 | 13.8 | 15.3 | 3.06 | 259 |
| 500 | 129,907 (est.) | 21,077 (est.) | 437 (est.) | 426 (est.) | 17.8 | 17.2 | 19.1 | 3.62 | 258 |

* In one thread the batch needs 2.39 s for 60 data sets against 104 s of the original -O2 (44 times less) and
  972 s of the README build (407, estimate); the port's own two-file runs need 16.3 s. With the whole-chromosome panel
  the same 60 data sets cost the batch 2.8 s and the original -O2 2,529 s (estimate).
* The batch costs about 0.03 s per further data set in one thread (500 against 60: 16.8 s against 2.39 s) where the
  original -O2 costs 1.6 s and the two-file runs of the port 0.26 s. 500 data sets take the batch 17 s of CPU, the two-file runs 131 s,
  the original -O2 801 s and the README build (estimate) 7,458 s, about two hours.
* Peak memory hardly grows with N: 21 MB for one data set, 41 MB for 60 and 43 MB for 500, because a data set is released after its last
  job. With the whole-chromosome panel it is 258 MB at every N (the panel's names).
* Eight threads cut the wall time (0.80 s for 60 data sets against 2.4 s) at about the same CPU time (2.59 s against 2.39 s). See "Threads of
  the batch" below.

![Peak memory of one batch call against the number of data sets](img/scaling_memory-light.svg#gh-light-mode-only)
![Peak memory of one batch call against the number of data sets](img/scaling_memory-dark.svg#gh-dark-mode-only)

## Hard cases by name

| case | panel | signals (data set 1 / 2) | original README build, CPU s | original -O2, CPU s | port exact, CPU s | port default, CPU s | ratio -O2 / port exact | original peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| the region with 42 signals in the GWAS (chr1) | region panel | 42/1 | 499 | 28.5 | 1.14 | 1.06 | 25 | 39.6 | 30.4 |
| most signals in both data sets (13 and 7) | region panel | 13/7 | 2,417 | 151 | 2.75 | 2.71 | 55 | 75.1 | 116 |
| MHC region, 23 and 3 signals | region panel | 23/3 | 495 | 26.8 | 1.01 | 0.990 | 27 | 59.7 | 39.5 |
| same pair, panel of the whole chr1 | whole chromosome | 42/1 | 819 | 79.7 | 1.57 | 1.58 | 51 | 256 | 307 |
| same pair, panel of the whole chr6 | whole chromosome | 23/3 | 629 | 54.8 | 1.65 | 1.62 | 33 | 196 | 243 |

* The campaign has no pair of 42 signals in the MHC: the region with 42 signals in the GWAS is on chromosome 1 (the window of
  GCST90239658 at 108.8 Mb); the MHC windows of the campaign (chromosome 6, 29.9 to 33.9 Mb) have at most 23 signals in a
  data set. The first row is the pair with the most signals together (42 and 1); the second the pair with the most in both data
  sets.
* On the whole-chromosome panels the original needs 80 s (chromosome 1) and 55 s (chromosome 6) at `-O2`
  and 819 and 629 s as README build for one pair; the port needs about 1.6 s.
* The port needs more memory than the original in some runs: for the pair with 13 and 7 signals it used 116 MB, the original 75 MB.

## Scaling, one factor at a time

### Variants in the region

Two real loci (the first pair of the campaign's classes "1 signal in the GWAS and 1 in the eQTL data set" and "5 and 1", by
name), windows of 0.1 to 4 Mb around the same centre, the panel of 633 people. The number of signals found changes with the window
(more variants, more signals): the factor is not alone, as it cannot be with real data; the next two sections change one thing each.
The README build was not run at 4 Mb (it would take about an hour; build A -O2 ran there).

![CPU time against the size of the region](img/scaling_variants-light.svg#gh-light-mode-only)
![CPU time against the size of the region](img/scaling_variants-dark.svg#gh-dark-mode-only)

| locus (signal class) | window kb | rows of the GWAS table | original README build, CPU s | original -O2, CPU s | port exact, CPU s | port default, CPU s | original -O2 peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| sig1_1 | 100 | 531 | 0.130 | 0.020 | 0.020 | 0.010 | 8.00 | 4.80 |
| sig1_1 | 250 | 1450 | 0.470 | 0.060 | 0.030 | 0.020 | 9.20 | 5.90 |
| sig1_1 | 500 | 3046 | 1.07 | 0.130 | 0.050 | 0.040 | 11.4 | 7.80 |
| sig1_1 | 1000 | 6535 | 3.41 | 0.350 | 0.100 | 0.110 | 15.9 | 11.9 |
| sig1_1 | 2000 | 13339 | 10.8 | 1.16 | 0.190 | 0.200 | 24.3 | 19.5 |
| sig1_1 | 4000 | 26852 | not run | 3.15 | 0.340 | 0.360 | 35.2 | 29.5 |
| sig5_1 | 100 | 1557 | 0.390 | 0.050 | 0.020 | 0.050 | 8.60 | 5.40 |
| sig5_1 | 250 | 3802 | 0.800 | 0.100 | 0.040 | 0.030 | 10.1 | 6.70 |
| sig5_1 | 500 | 7962 | 4.64 | 0.370 | 0.110 | 0.110 | 13.5 | 10.7 |
| sig5_1 | 1000 | 16222 | 13.4 | 1.45 | 0.210 | 0.220 | 20.5 | 17.9 |
| sig5_1 | 2000 | 31033 | 29.9 | 3.37 | 0.380 | 0.380 | 30.7 | 29.6 |
| sig5_1 | 4000 | 63347 | not run | 10.6 | 0.610 | 0.630 | 48.6 | 47.5 |

### Number of signals

The 1,063 pairs of the campaign, signals as the original's log counts them. The table takes the pairs with the signal count nearest to the
one asked for (a count of 10 does not occur: 9 is the nearest), restricted to data sets 2 with 0 or 1 signals.

![CPU time of every pair against its number of signals](img/scaling_signals-light.svg#gh-light-mode-only)
![CPU time of every pair against its number of signals](img/scaling_signals-dark.svg#gh-dark-mode-only)

| asked | n1 used | pairs | n2 | original README build, median CPU s | original -O2, median CPU s | port exact, median CPU s | port default, median CPU s | ratio -O2 / port exact |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 4 | 0-1 | 6.18 | 0.910 | 0.140 | 0.135 | 6 |
| 1 | 1 | 286 | 0-1 | 3.80 | 0.520 | 0.100 | 0.100 | 5 |
| 3 | 3 | 54 | 0-1 | 9.09 | 0.930 | 0.140 | 0.140 | 7 |
| 10 | 9 | 6 | 0-1 | 56.0 | 3.16 | 0.285 | 0.300 | 11 |
| 23 | 23 | 15 | 0-1 | 366 | 20.4 | 0.940 | 0.950 | 22 |
| 42 | 42 | 5 | 0-1 | 499 | 28.5 | 1.00 | 0.920 | 29 |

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

| case | people | original README build, CPU s | original -O2, CPU s | port exact, CPU s | port default, CPU s | original -O2 peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|
| sig1_1, 1 Mb window, 1000 Genomes Europeans | 633 | 3.41 | 0.350 | 0.100 | 0.110 | 15.9 | 11.9 |
| sig1_1, 1 Mb window, all of 1000 Genomes | 3202 | 15.6 | 1.03 | 0.320 | 0.330 | 21.8 | 17.5 |
| sig5_1, 1 Mb window, 1000 Genomes Europeans | 633 | 13.4 | 1.45 | 0.210 | 0.220 | 20.5 | 17.9 |
| sig5_1, 1 Mb window, all of 1000 Genomes | 3202 | 76.0 | 4.10 | 1.21 | 1.24 | 31.1 | 30.8 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 2000 | 14.8 | 0.740 | 0.310 | 0.290 | 13.8 | 12.0 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 10000 | 68.3 | 3.21 | 1.48 | 1.48 | 24.0 | 20.8 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 50000 | 375 | 16.9 | 6.66 | 6.91 | 70.6 | 64.1 |

With only 2,000 variants the gain on a large panel over the `-O2` build is small (2.5 times at 50,000 people, against 6.6 times for the median pair of the campaign); the profile of the port at this size was not taken here.

### Threads of the batch

One region against 60 data sets, the batch in a container with as many cores as threads.

![Wall time and CPU time of the batch against its threads](img/scaling_threads-light.svg#gh-light-mode-only)
![Wall time and CPU time of the batch against its threads](img/scaling_threads-dark.svg#gh-dark-mode-only)

| threads | mode | CPU s (all threads) | wall s | peak MB |
|---|---:|---:|---:|---:|
| 1 | default | 2.38 | 2.45 | 41.3 |
| 1 | exact | 2.36 | 2.42 | 40.9 |
| 2 | default | 2.70 | 1.53 | 48.4 |
| 2 | exact | 2.69 | 1.53 | 56.4 |
| 4 | default | 2.52 | 0.944 | 64.4 |
| 4 | exact | 2.48 | 0.927 | 70.4 |
| 8 | default | 2.63 | 0.821 | 104 |
| 8 | exact | 2.65 | 0.816 | 94.5 |
| 16 | default | 2.36 | 0.652 | 149 |
| 16 | exact | 2.30 | 0.646 | 145 |

Wall time falls from 2.45 s at one thread to 0.94 s at four, 0.82 s at eight and 0.65 s at sixteen; CPU time stays between 2.3 and 2.7 s at every
thread count. The gain from more threads is small beyond 4 for one region of 60 data sets (the work is 2.4 s in all); many regions in one
call are in the next section.

## Twenty regions of 60 data sets in one call

A job table (`--batch`) of 20 regions, each one GWAS against 60 data sets on its own panel: the campaign's ten regions and ten more
drawn by the same rule (`validation/public/make_sets.py --regions 20`; the first ten are the campaign's), 1,200 pairs. Against it the
same 1,200 pairs as two-file runs of the port, and the original's times: **recorded for the first 600 pairs and an estimate for the other
600** (the mean time of the recorded pairs, 3.31 s with -O2, times the number of pairs; the original was not run on them).

| run | pairs | CPU s (all threads) | wall s | peak MB |
|---|---:|---:|---:|---:|
| job table, 1 thread, default | 1200 | 83.1 | 85.0 | 152 |
| job table, 1 thread, exact | 1200 | 82.1 | 83.7 | 152 |
| job table, 8 threads, default | 1200 | 92.4 | 22.0 | 556 |
| job table, 8 threads, exact | 1200 | 91.1 | 21.8 | 509 |
| 1,200 two-file runs of the port, default | 1200 | 747 | 765 | 137 |
| 1,200 two-file runs of the port, exact | 1200 | 760 | 779 | 134 |
| original -O2: 600 recorded (10 regions) + 600 estimated (the mean of the recorded, 3.31 s a pair) | 1200 | 3,975 (estimate for half) |  |  |
| original README build: the same, times 11.92 (sample of 48 pairs) | 1200 | 47,373 (estimate) |  |  |

One call at one thread takes 83 s of CPU time, the 1,200 two-file runs 747 s (9.0 times more); the original -O2 about 3,975 s
(estimate for half of it) and the README build about 47,373 s (estimate). At 8 threads the call takes 22 s of wall time for 92 s of
CPU time and 556 MB of memory; at one thread 152 MB.

## Where the original is the better choice, or as good

* **One pair, or a handful, on a small panel with a build at `-O2`.** The median pair of the campaign takes the `-O2` build
  1.0 s of CPU time and the port 0.17 s; about half of the 1,063 pairs take the `-O2` build
  under one second. Ten such pairs cost 10 s against 1.7 s: for a handful of pairs the saving is seconds, and an `-O2` build of
  the original is fine. The port still wins every one of the 1,012 pairs.
* **The README build is not fine** even for one pair: median 10.2 s, 2,417 s for the pair with 13 and 7 signals, because the
  README's CMake gives no optimisation flag. Anyone who has built the original with `cmake ..; make` as the README says should expect
  the "README build" column.
* **A batch of one is as fast as a single run.** With one data set a batch call takes 0.20 s against 0.23 s for the two-file run on the
  region panel, and 0.52 s against 0.85 s on the whole chromosome-6 panel: the batch costs nothing extra, and from 5 data sets on it is clearly cheaper.
* **A big panel with few variants.** On the simulated panel of 50,000 people with 2,000 variants the port is 2.5 times faster than
  the `-O2` build and 56 times faster than the README build (375 s against 6.7 s). Both programs' times grow about in proportion to the people (the port 0.31, 1.5 and 6.7 s for 2,000, 10,000 and 50,000; the `-O2` build 0.74, 3.2 and 16.9 s).
* **Threads.** For one region of 60 data sets (2.4 s of work) the wall time falls from 2.45 s to 0.65 s at 16 threads; a call this short gains little from more than 4 threads.
* **Memory.** The port's peak memory is below the original's for most runs but not for all (116 MB against 75 MB for the pair with
  13 and 7 signals). A batch releases each data set after its last job: 43 MB for 500 data sets on the region panel.

## Three numbers for the README

Each is a ratio of CPU time, one thread, from a row of a table above.

1. **63 times less than the original built with `-O2`** for one GWAS region against 60 data sets: 31.7 s for the ten sets of 60 in
   batch calls (totals, sets, "port batch default, 1 thread") against 1,987 s of the `-O2` build A (the row "original -O2", sums of
   recorded and re-run times). Measured. In `--exact` mode 31.3 s (63 times).
2. **747 times less than the original built as its README builds it**, the same 600 pairs: 23,687 s (the row "original, README
   build", an **estimate** from a sample of 48 pairs: 11.9 times the `-O2` time). For the one region of the batch table, 60 data sets,
   the same comparison gives 972 s against 2.39 s (407 times, an estimate beyond the first 20 data sets).
3. **239 times less than the README build and 15 times less than `-O2`** for the 1,063 pairs of the campaign run one by one, not in
   a batch: 452 s in `--exact` against 107,974 s (build A, measured on every pair) and 6,799 s (build A -O2, measured on every pair).

## How to repeat

`validation/bench/` holds everything; the paths and the binaries come from arguments or environment variables.

```
# on any Linux x86-64 machine with the original built from container/original/pwcoco_1.1.1.def in /opt/pwcoco
cc -O2 -o timeit validation/bench/timeit.c
python3 validation/bench/bench_run.py --jobs validation/bench/jobs/<container>.tsv --inputs INPUTS --work SCRATCH \
        --out result.tsv --original-dir /opt/pwcoco --port PATH/pwcoco_fast --timer ./timeit --require-cpu 25/1
python3 validation/bench/summarise.py validation/bench/results validation/bench/results/derived
python3 validation/bench/plot.py validation/bench/results/derived docs/img        # matplotlib
```

* `make_bench_inputs.py` writes the inputs the campaign's own do not hold (more data sets of the region, the windows, the simulated
  cohorts) from the public tables that `select_pairs.py` and `make_inputs.py` use; `make_bench_jobs.py` writes `jobs/`, one list per
  container (`containers.tsv` gives each container's cores); `jobs/region_order.tsv` is the order of the 500 data sets.
  `jobs_port/` (`--port-only --sets20 jobs/sets20.tsv`) is the list of the port's runs of the second measurement, including the job table of 20 regions.
* The time of every run (`results/*.tsv`) was taken by a container of its own with one core per thread: on another machine the
  absolute times differ (the ratios of the same machine are what to compare).
* Every run was checked to finish (exit status 0) and to write a `.coloc` file; the results themselves are checked in
  [VALIDATION.md](VALIDATION.md), not here.
