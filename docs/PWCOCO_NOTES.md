# What was learned about PWCoCo 1.1.1

The original: PWCoCo 1.1.1, https://github.com/jwr-git/pwcoco, commit 357eb2f, GPL-3.0, with the
Eigen 3.3.90, spdlog 1.8.1 (fmt 7.0.3) and DCDFLIB it bundles. Source lines below are
`src/<file>:<line>` at that commit. The recipe that builds it, pinned to the compiler and C library
(g++ 13.3.0, glibc 2.39), is `container/original/pwcoco_1.1.1.def`.

This file holds the original's errors and how they were found. What the default mode does about
each is in [CORRECTIONS.md](CORRECTIONS.md) and is not repeated here; how to call the tool, and
what `--exact` writes, is in [AGENTS.md](../AGENTS.md). Since 0.2.0 the default mode does not run
PWCoCo's selection, conditioning and colocalisation code (it uses cojo_fast and coloc_fast), so
the errors that live in that code (2, 3, 5, 6, 13) do not arise there; what is
written below is about PWCoCo, and so about `--exact`.

## The build the README gives is unoptimised

The README builds with `mkdir build; cd build; cmake ..; make`. The CMake file sets no build type,
so g++ runs without any `-O` flag (-O0) and without `-DNDEBUG` (Eigen's assertions stay on);
OpenMP is linked. This is the original that pwcoco_fast is compared with.

Built with `-O2` instead, the original gives the same numbers wherever its unset members (below)
hold the same bytes: no fused multiply-add and SSE2 packets in both builds. It is 6 to 19 times
faster. Timings of the README build against `-O2` on public data (1000 Genomes EUR panel, 633
samples; one run at a time, one thread; wall seconds):

| run | README build | `-O2` |
|---|---|---|
| the wiki's example, panel cut to its region (9,101 variants) | 39.3 | 2.1 |
| the wiki's example, whole chromosome 1 | 122 | 18.3 |
| 23 signals against none (MHC), region | 368 | 20.1 |
| a pair that stops at the initial colocalisation | 1.3 | 0.26 |

Where the time goes: on a whole chromosome, matching variant names to the panel (`std::find` of
each name over the whole `.bim`, `data.cpp:493-544`: 86 s of 122 s for the example); with many
signals, conditioning and colocalisation (330 s of 368 s for 23 signals), because the conditioning
of data set 2 is repeated for every signal of data set 1 (`options.cpp:620-627` sits inside the
data-set-1 loop) and every step rebuilds `B`, `Z` and two LDLT inverses. `--chr` does not make a
run faster: the whole `.bim` is parsed either way (`data.cpp:423-451`). The initial colocalisation
runs before the panel is read, so a pair that stops there is cheap. Threads only spread the name
search (`match_bim`, `data.cpp:493`); no arithmetic runs in parallel, and no loop reduces across
threads (`conditional.cpp:61-66` writes one element per iteration). `--threads` defaults to 8
(`options.cpp:30`).

## Two members that are never set: 16 possible outputs

The constructor of `cond_analysis` assigns its parameters to themselves
(`conditional.cpp:18-19`: `cond_ssize = cond_ssize; verbose = verbose;`, the parameters shadow
the members), so the members `cond_ssize` and `verbose` hold whatever was in the heap block that
`new` returned (`options.cpp:573, 577`). `cond_ssize` chooses the sample size that coloc gets for
conditioned variants, the effective `nD` or the stated N (`conditional.cpp:828-837`); `verbose`
decides whether `.badfreq` is written (`conditional.cpp:148`). The original makes one such object
per data set, so a run has four unset values: 16 possible outputs.

How it was found: the original, run 15 times per case (README and `-O2` builds at 1, 2 and 8
threads, each twice, and a build without OpenMP) on 15 public pairs, gave different `.coloc` files
or a `.badfreq` file only in some runs in 7 of the 15 cases; repeats of one configuration always
agreed. A copy of the README build that logs the members' raw bytes saw `cond_ssize` bytes 0, 18,
33, 48, 49, 101, 112, 160, 176, 193, 225 and `verbose` bytes 0, 130, 198, 225, 102, 111, 61, 124
depending on build and thread count (OpenMP's start-up allocates). Builds with the members forced
to false or true reproduced each class of output exactly. Every run of the original seen since
matches one of the 16 settings; the README build differs from the intended setting in 615 of the 771
bundled cases in which it was run (at one thread; 614 at eight; `tests/readme_build.tsv`).

`--exact` gives the output the authors meant (both members from `--cond_ssize` and `--verbose`,
"build A": the README build with those two lines corrected, `container/original/
cond_ssize_verbose.patch`); `--exact --exact-members` gives any of the other 15. AGENTS.md, "Which
output of the original", says how to find the setting of a given run.

`jma_snpnum_collinear` is never set to zero either; it is only incremented and never logged.

## The errors

Numbered as in the source comments (`QUIRK(bug N)`), the batch table's columns and
[CORRECTIONS.md](CORRECTIONS.md), whose row N says what the default mode does. **R**: changes a
result file.

| # | Where | What the original does |
|---|---|---|
| 1 **R** | `conditional.cpp:18-19` | the two members above |
| 2 **R** | `conditional.cpp:121, 124`; `sanitise_output` `915-953`; `makex` `571-595` | Matching a data set to the panel writes the panel's shared reference allele `ref->ref_A` (and flips `mu`). Data set 2 is matched before data set 1's `.cojo` files are written, so their `refA` column and the orientation of their LD r follow data set 2's alleles where the two differ; data set 2's `.badfreq` likewise |
| 3 **R** | `conditional.cpp:329-337`, `470-497` | A candidate rejected by the collinearity test restores `B` and `B_N` but not `B_i`, already overwritten with the inverse of the larger matrix; if the next candidate is above the cut-off, the selection ends with that stale `B_i`, which the next `massoc_conditional` multiplies with `Z` (an Eigen assertion at -O0, an out-of-bounds read at -O2). If every candidate fails, `min_element` of an empty vector is dereferenced (`480-481`) |
| 4 **R** | `options.cpp:636-643` | When only data set 2 is conditioned, `mdata(out_analysis, exposure)` passes the data sets in the other order, so in those `.coloc` rows H1 is data set 2's and H2 data set 1's. In the wiki's example: unconditioned row H2 = 0.0212; rows with only the eQTL conditioned H1 = 0.0214, H2 near 0 |
| 5 **R** | `conditional.cpp:236-262` | With `--p_cutoff` above 1e-3 it warns "P value level is too low" (meant: too high). GCTA switches to forward selection there; PWCoCo runs the backward step (`selected_stay`) after every entry at any cut-off |
| 6 **R** | `conditional.cpp:480` | Conditional p-values of a chi-square above about 1417 are 0 (DCDFLIB) and tie; `min_element` takes the first in name order, not the largest chi-square |
| 7 **R** | `data.cpp:194-196`; `checkEntry` (`helper_funcs.cpp`) | Rows with b exactly 1 or se exactly 1 are dropped (meant as missing-value tests); `NA`, `.`, empty and unreadable values read as -1 and are kept (unless freq) |
| 8 **R** | `data.cpp:105-253` | Any line with a field `SNP` (any case) is a header and skipped, wherever it is; the delimiter (tab, comma, space) is chosen per line; a 9th field in any row makes the data set case-control |
| 9 **R** | `data.cpp:499`, `reset_vectors` `608-618` | Folder mode: `bim_og_pos` is not reset, so every pair after the first indexes the previous pair's panel subset with positions of the whole panel (out of bounds; a crash or undefined results) |
| 10 **R** | `options.cpp:411-421` | Folder mode: files in `recursive_directory_iterator` order (the file system's, unspecified); sub-folders are entered and also read as empty files; the "same file" skip compares full paths in two different folders, so it never fires; `--pairwise` only changes the data sets' names |
| 11 | `options.cpp:543-559`; `coloc.cpp:74-77` | `initial_coloc` leaks both objects; when `perform_coloc` fails (`sdY` < 0), `pp_abf` is empty and `pp_abf[H4]` is read out of bounds. Crashes and exit statuses: next section |
| 12 | `conditional.cpp:769` | `selected[pos]` is read with `pos = -1` before the `pos >= 0` test (value unused) |
| 13 | `conditional.cpp:481, 483, 517` | "Selected entry SNP", "does not meet threshold" and "Erasing SNP" log `ja_snp_name[m]` with `m` a position in the candidate list, so they name another variant (log only) |
| 14 | `options.cpp:114` | The `.bfile` suffix test compares 5 characters with 6 (never true); `--bfile` shorter than 5 characters throws |
| 15 | `options.cpp:338-389, 440-453, 493-512` | Most fatal errors exit with status 0 |
| 16 | `options.cpp:204, 213, 220` | `--chr` is clamped to 1-23 and panel chromosomes X, Y, XY, MT are skipped; `--top_snp` clamped to 1-10000; `--ld_window` read with `stoi` (kb) and capped; other values clamped silently |
| 17 | `data.cpp:871-945`, `894` | The `.bed` magic bytes are not checked; `throw("...", bedfile)` throws the file name only (comma operator), uncaught |
| 18 | `data.cpp:469-544`, `977-1031` | `std::find` per variant: O(names x panel) and O(n^2) (speed only; the first section) |
| 19 | `data.cpp:820-862` | The `bim_allele2 == ref_A` flip branch can never be taken (no effect) |
| 20 | `coloc.cpp:170-200` | `ABF_sum` is never cleared, `pp_h4` unused, `ABF_1` points to a local (no effect on output found) |
| 21 | `helper_funcs.cpp:113-122` | `v_merge_nodupes` has an inverted condition (unused); `isNumber("")` is true |
| 22 | `data.cpp:676-716` | `.fam` sex and phenotype are read into `unsigned short`; `-9` wraps (harmless) |
| 23 | log | "statistcs", "independednt", "algorthim", "Treshold to termine" |

## Where the original crashes

The bundled cases (`tests/cases.tsv`) include 116 in which the original crashes (exit 134, an
uncaught exception or a failed assertion; exit 139, a segmentation fault) and 20 in which its
result is undefined. `--exact` stops at each with exit status 3 and a message naming the cause and
the source line; `tests/exact_stops.tsv` lists every such case. The causes:

| cause | where | bundled cases |
|---|---|---|
| the median of no values (`v_calc_median` reads element 0 of an empty vector) | `helper_funcs.cpp:295` | 23 |
| `SimplicialLDLT` of a 0 x 0 matrix, after the backward step erased the last selected variant: the AMD ordering of an empty matrix faults | `conditional.cpp:436` | 18 |
| `std::stod` or `std::stoi` on an option's value that is empty, not a number or out of range, uncaught | `options.cpp:145-302`, `202-287` | 48 |
| an option without its value: a `std::string` made from `argv[argc]`, a null pointer | `options.cpp:112-305` | 8 |
| no variant to select from: `max_element` of an empty vector is dereferenced | `conditional.cpp:224-226` | 10 |
| folder mode, a second pair that reaches the panel (error 9): a crash in 2, undefined in 11 | `data.cpp:499` | 13 |
| `--bfile` shorter than 5 characters (error 14) | `options.cpp:114` | 3 |
| every candidate failed the collinearity test (error 3) | `conditional.cpp:480-481` | 2 |
| the `.bed` file cannot be opened: the file name is thrown (error 17) | `data.cpp:894` | 1 |
| a zero pivot with every pivot 0: `B_i` copied from a `solve()` that wrote nothing (below); 9 exit 0, 1 crashes | `conditional.cpp:646` | 10 |

### Zero pivots: where the original reads memory it never set

Eigen's `SimplicialLDLT` stops factorising at the first zero pivot: `info()` becomes
`NumericalIssue`, the entries of `vectorD()` after that pivot keep whatever the allocator left
there, and `solve()` returns at once without writing its result. The original never checks
`info()`. A zero pivot appears when a selected variant has no genotype variance in the panel: an
empty or truncated `.bed` (read as zeros), a `.fam` that is not a PLINK sample file (no samples
read), every sample missing. What then happens at each site:

| site (original; port) | what the original does after a zero pivot | defined? |
|---|---|---|
| `conditional.cpp:641` (`sparse.rs:83`) | the test `dmin < 0 \|\| sqrt(max/min) > 30` reads `vectorD()`; with the zero pivot before the last column the entries after it are uninitialised | no: stop |
| `conditional.cpp:641`, zero pivot in the last column, the others positive | `max/0` is infinite, the test is true, the variant is rejected without reading unset memory | yes: reproduced |
| `conditional.cpp:646`, `653` (`cond.rs:913`, `923`) | reached only when every pivot is 0 (`0/0` is NaN and the test is false); `B_i = ldlt.solve(B_i).eval()` copies a matrix `solve()` never wrote | no: stop |
| `conditional.cpp:326-342` (`cond.rs:743`, `748`) | the same, when a variant is added in the forward step | no: stop |
| `conditional.cpp:436-444` (`cond.rs:833`, `840`) | the same, when a variant is removed in the backward step | no: stop |

`validation/valgrind_original.py` runs build A under valgrind (memcheck) on these cases;
`validation/valgrind_zero_pivot.tsv` is its result on the 17 cases of class `panel_zero_pivot`
and two controls: "Conditional jump or move depends on uninitialised value(s)" in Eigen's
`SparseView` assignment, from a heap block Eigen allocated, in exactly the 10 cases at which
`--exact` stops (9 exit 0, one aborts); none in the 7 others, nor in the controls. The original
gave the same bytes twice at 1 and at 8 threads in all 10, which is why the key could store them;
that is the allocator's luck, not a defined result. In two of the 7
(`rv_zp_rv_bed_cut_quarter_maf0_outcond`, `rv_zp_panel_trunc_maf0_t2`) valgrind reports an
invalid read of 8 bytes in `pw_conditional` but no use of an uninitialised value; `--exact` gives
the original's files there. The default mode does not compute on such panels: it checks the
genotype file (magic bytes and length) and the sample file and ends with an error naming the file
(exit 5, correction 11) before any result file is written.

## Folder mode

`--sum_stats1 DIR1 --sum_stats2 DIR2` (`options.cpp:400-470`) loops over the pairs of files but
reloads and re-matches everything per pair: on a whole chromosome, 40 pairs took as long in folder
mode as 40 separate runs (2,541 s against about 2,450 s, README build), and it keeps the whole
chromosome's panel in memory (`whole_bim`, `data.cpp:551-602`: 574 MB for chromosome 16 against
about 110 MB per separate run). Pairs after the first meet error 9; the order and the pairs
themselves are those of error 10. In folder mode each pair gets a new `cond_analysis` object, with
other heap contents (error 1), so its output can differ from the same pair run from two files:
it did for 2 of 40 genes in the `-O2` build and for none in the README build.

## Other facts

* The stored p-value column is read (`data.cpp:173-174`) and never used: p is recomputed as
  `pchisq((b/se)^2, 1)` with DCDFLIB (`conditional.cpp:194`), which returns 0 above a chi-square
  of about 1417. coloc uses no p-value (`coloc.cpp:51-103`).
* Variants are processed in name order (`std::map` and sorted names); nothing depends on the
  order of a hash table.
* Result files are written with `ostream <<` (`%.6g`); the log with fmt 7's shortest round-trip
  `{}`, `{:.2f}` and `{:.2e}` and spdlog's layout, time stamps in local time.
* Phenotypic variance, unless given: per row `h*n*se^2 + h*b^2*n/(n-1)` with `h = 2f(1-f)`, the
  median by `std::stable_sort` (`data.cpp:230-236, 248`), the mean of the two middle values when
  the count is even.
* `.bed` genotypes are read only for matched variants, so memory grows with the panel's variant
  list (24 MB on a region, 268 MB on chromosome 1), not with the samples.
* The Python interface (`PYTHON_INC`) and Windows builds of the original were not ported.
