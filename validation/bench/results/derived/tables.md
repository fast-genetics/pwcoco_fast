## totals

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

README build against build A on the 60 sampled pairs: CPU time ratio 1.018.

## one region against N data sets, panel cut to the region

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

## one region against N data sets, panel of the whole chromosome 6

| N | original README build, CPU s | original -O2, CPU s | port two-file exact, CPU s | port two-file default, CPU s | batch default 1 thread, CPU s | batch exact 1 thread, CPU s | batch default 8 threads, CPU s (all threads) | 8 threads wall s | batch peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 278 (est.) | 45.1 | 0.850 | 0.830 | 0.520 | 0.510 | 0.530 | 0.547 | 258 |
| 5 | 1,296 (est.) | 210 | 4.26 | 4.16 | 0.630 | 0.620 | 0.730 | 0.619 | 259 |
| 10 | 2,598 (est.) | 422 | 8.82 | 8.46 | 0.850 | 0.840 | 0.940 | 0.652 | 252 |
| 20 | 5,196 (est.) | 843 (est.) | 17.6 | 17.1 | 1.24 | 1.24 | 1.40 | 0.750 | 252 |
| 40 | 10,393 (est.) | 1,686 (est.) | 34.4 | 33.8 | 1.85 | 1.76 | 1.99 | 0.824 | 257 |
| 60 | 15,589 (est.) | 2,529 (est.) | 52.2 | 51.2 | 2.83 | 2.80 | 2.94 | 1.16 | 259 |
| 100 | 25,981 (est.) | 4,215 (est.) | 87.3 | 85.2 | 4.04 | 4.10 | 4.60 | 1.26 | 257 |
| 200 | 51,963 (est.) | 8,431 (est.) | 175 (est.) | 170 (est.) | 7.36 | 7.34 | 7.94 | 1.82 | 257 |
| 300 | 77,944 (est.) | 12,646 (est.) | 262 (est.) | 255 (est.) | 10.9 | 11.0 | 11.8 | 2.67 | 258 |
| 400 | 103,926 (est.) | 16,862 (est.) | 349 (est.) | 341 (est.) | 14.4 | 13.8 | 15.3 | 3.06 | 259 |
| 500 | 129,907 (est.) | 21,077 (est.) | 437 (est.) | 426 (est.) | 17.8 | 17.2 | 19.1 | 3.62 | 258 |

Original README build (build A) against -O2 (build A) on the first 20 data sets of the region: CPU ratio 9.31; README build proper against build A on the first 5: 0.970.

Data sets in the order: {'campaign': 60, 'new': 199, 'copy': 241}. Positions 260 to 500 are copies of earlier data sets under new names.

## hard cases

| case | panel | signals (data set 1 / 2) | original README build, CPU s | original -O2, CPU s | port exact, CPU s | port default, CPU s | ratio -O2 / port exact | original peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| the region with 42 signals in the GWAS (chr1) | region panel | 42/1 | 499 | 28.5 | 1.14 | 1.06 | 25 | 39.6 | 30.4 |
| most signals in both data sets (13 and 7) | region panel | 13/7 | 2,417 | 151 | 2.75 | 2.71 | 55 | 75.1 | 116 |
| MHC region, 23 and 3 signals | region panel | 23/3 | 495 | 26.8 | 1.01 | 0.990 | 27 | 59.7 | 39.5 |
| same pair, panel of the whole chr1 | whole chromosome | 42/1 | 819 | 79.7 | 1.57 | 1.58 | 51 | 256 | 307 |
| same pair, panel of the whole chr6 | whole chromosome | 23/3 | 629 | 54.8 | 1.65 | 1.62 | 33 | 196 | 243 |

## variants in the region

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

## number of signals (campaign pairs with the signals found in data set 1; data set 2 with 0 or 1 where there are such pairs)

| asked | n1 used | pairs | n2 | original README build, median CPU s | original -O2, median CPU s | port exact, median CPU s | port default, median CPU s | ratio -O2 / port exact |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 4 | 0-1 | 6.18 | 0.910 | 0.140 | 0.135 | 6 |
| 1 | 1 | 286 | 0-1 | 3.80 | 0.520 | 0.100 | 0.100 | 5 |
| 3 | 3 | 54 | 0-1 | 9.09 | 0.930 | 0.140 | 0.140 | 7 |
| 10 | 9 | 6 | 0-1 | 56.0 | 3.16 | 0.285 | 0.300 | 11 |
| 23 | 23 | 15 | 0-1 | 366 | 20.4 | 0.940 | 0.950 | 22 |
| 42 | 42 | 5 | 0-1 | 499 | 28.5 | 1.00 | 0.920 | 29 |

## people in the reference panel

| case | people | original README build, CPU s | original -O2, CPU s | port exact, CPU s | port default, CPU s | original -O2 peak MB | port peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|
| sig1_1, 1 Mb window, 1000 Genomes Europeans | 633 | 3.41 | 0.350 | 0.100 | 0.110 | 15.9 | 11.9 |
| sig1_1, 1 Mb window, all of 1000 Genomes | 3202 | 15.6 | 1.03 | 0.320 | 0.330 | 21.8 | 17.5 |
| sig5_1, 1 Mb window, 1000 Genomes Europeans | 633 | 13.4 | 1.45 | 0.210 | 0.220 | 20.5 | 17.9 |
| sig5_1, 1 Mb window, all of 1000 Genomes | 3202 | 76.0 | 4.10 | 1.21 | 1.24 | 31.1 | 30.8 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 2000 | 14.8 | 0.740 | 0.310 | 0.290 | 13.8 | 12.0 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 10000 | 68.3 | 3.21 | 1.48 | 1.48 | 24.0 | 20.8 |
| simulated cohort, 2,000 variants, 2 traits (simulated) | 50000 | 375 | 16.9 | 6.66 | 6.91 | 70.6 | 64.1 |

## threads of the batch (one region, 60 data sets)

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

## sample of campaign pairs: time and peak memory measured again (every tenth pair)

| program | runs | CPU s | median peak MB | largest peak MB |
|---|---:|---:|---:|---:|
| orig_A | 60 | 344 | 17.6 | 38.5 |
| orig_A_O2 | 107 | 653 | 18.4 | 67.2 |
| port default | 107 | 47.5 | 15.6 | 91.6 |
| port exact | 107 | 47.7 | 15.5 | 90.8 |

The -O2 times of the campaign against the same 107 pairs run again: recorded 637.6 s, again 653.5 s.

## twenty regions of 60 data sets in one call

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
