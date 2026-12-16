# The default mode, and what it corrects

pwcoco_fast has two modes, with different code underneath.

* **The default mode** (no mode option) runs PWCoCo's flow (the initial colocalisation, its
  `--init_h4` stop, which data sets are conditioned on what, which pairs are colocalised, the
  output files) with the methods of two other tools of this organisation: the stepwise selection
  and the conditional estimates of [cojo_fast](https://github.com/fast-genetics/cojo_fast)
  (GCTA-COJO's method, used as a library) and every colocalisation by
  [coloc_fast](https://github.com/fast-genetics/coloc_fast) (coloc's `coloc.abf`, including coloc's
  rule for priors). The reading of the summary statistics, the options, folder mode and the errors
  are this repository's, with the corrections below.
* **`--exact`** runs the direct port of PWCoCo 1.1.1's own code (`src/cond.rs`, `src/coloc.rs`,
  `src/panel.rs`, `src/run.rs`) and writes PWCoCo's files byte for byte, its errors included. It is
  for reproducing an existing analysis. It is slower than the default mode with large reference
  panels ([BENCHMARKS.md](BENCHMARKS.md#people-in-the-reference-panel)).

Release 0.1.0's default mode was the port of PWCoCo's code with 13 corrections. From 0.2.0 that
code runs only with `--exact`; what changed for a 0.1.0 user is in
[releases/v0.2.0.md](releases/v0.2.0.md).

Every place where the default mode gives another value than `--exact` writes a line to standard
error and to the log, of one of two kinds:

    Note: correction N (name): what was changed, and what the original does
    Note: default method (name): what the default mode's method does, and what PWCoCo does

How a data set is conditioned, in both modes (PWCoCo's flow): with two or more signals, each
signal's conditioned data set is the data set conditioned on all the other signals, and the
`.coloc` rows name that signal; with **exactly one signal**, the data set is conditioned on that
signal itself, and its label in `SNP1` or `SNP2` of `.coloc` is the signal's name followed by `*`
(for example `rs123*`): the `*` marks "conditioned on this signal, the only one", not "conditioned
on the others". `unconditioned` is the data set as read.

A **correction** is an error of PWCoCo 1.1.1 (numbered as in [PWCOCO_NOTES.md](PWCOCO_NOTES.md)).
A **default method** Note is a place where GCTA-COJO's or coloc's method differs from PWCoCo's
without either being an error: the default mode follows the two tools, `--exact` follows PWCoCo.

## The corrections

Six corrections are switches, tested at the one place where the original makes the error (marked
`QUIRK(bug N)` in the source): 7, 8, 9, 11, 16 and 23. `--no-fix N[,N...]` turns them off one by
one (for tests and comparisons); `--exact` turns all of them off and also keeps the original's
stops (exit 3). The others hold in the default mode because of its methods and cannot be turned
off: `--no-fix 1`, `2`, `3`, `4`, `5`, `6` or `13` is accepted, has no effect, and writes
`Note: --no-fix N: ignored, ...` (the numbers 10, 12, 14, 15 and 17 are parts of 9 and 11).

| N | name | PWCoCo 1.1.1 (and `--exact`) | default mode | switch | Note (shape) |
|---|---|---|---|---|---|
| 1 | members | `cond_ssize` and `verbose` of each analysis are never set (heap contents) | not applicable: cojo_fast is given `--cond_ssize`; `--exact-members` is refused without `--exact` (exit 2) | no | none |
| 2 | own alleles | matching data set 2 overwrites the shared reference allele, so data set 1's `.cojo` and data set 2's `.badfreq` show the other data set's alleles | each data set is matched to the panel on its own (cojo_fast) | no | none |
| 3 | collinear round | a candidate rejected by the collinearity test leaves its inverse in place; if every remaining candidate is rejected, an empty vector is dereferenced | cojo_fast's selection keeps the inverse of the selected signals; when every remaining candidate of a round fails the collinearity test, the selection ends with the signals selected before that round | no | `[D] every remaining candidate failed the collinearity test: the selection ends with K signals (...)` |
| 4 | H1/H2 order | rows with SNP1 = unconditioned and SNP2 conditioned are computed with the data sets exchanged | H1 belongs to data set 1 and H2 to data set 2 in every row | no | `K rows of <out>.coloc with SNP1 = unconditioned (...): H1 is D1's and H2 D2's; the original computes these rows with the data sets exchanged (...)` |
| 5 | cut-off warning | with `--p_cutoff` above 1e-3 it warns "P value level is too low" | not applicable: cojo_fast's selection (see "selection above p = 1e-3" below) | no | none |
| 6 | zero-p ties | conditional p-values that underflow to 0 tie and the first candidate in name order enters | the candidate with the largest conditional chi-square enters: cojo_fast's default, its own correction of GCTA, which takes the first in panel order (cojo_fast `--zero-p-ties first`). So here the default mode's selection can differ from GCTA 1.95.4's too: on a public HDL cholesterol data set of the external review GCTA selected 24 signals, cojo_fast with `--zero-p-ties first` the same 24 (its `.jma.cojo` byte for byte GCTA's), cojo_fast's default and the default mode 23 (6 out, 5 in) | no | `[D] K round(s) of the selection with conditional p-values tied at 0: the candidate with the largest conditional chi-square is taken (cojo_fast's default; GCTA 1.95.4 takes the first in panel order); ...` |
| 7 | missing values | rows with b or se exactly 1 are dropped; `NA`, `.`, empty or non-numeric fields read as -1 (kept); a negative se is used (only its square counts: GCTA-COJO and coloc do the same); a sample size N of 0 or less is used | b or se of 1 are values; a row with a missing or non-numeric SNP, freq, b, se, N (and N_case when used) is dropped; a row with a negative se is dropped (a standard error cannot be negative, and none of the three tools refuses it, so the row is left out rather than used); a sample size N of 0 or less in the file stops the run (exit 4, naming the line: GCTA-COJO stops on a sample size below 10, coloc on one of 0 or less); se 0 rows are dropped as before | yes | `F: K rows dropped for a missing or non-numeric value (...)`; `F: K rows with b or se exactly 1 kept as values (...)`; `F: K rows dropped because se is negative (...)`; before an error exit: `the run ends with the error that follows (...)` |
| 8 | header | any line with a field `SNP` is a header; the delimiter is chosen per line; any row with a 9th field makes the data set case-control; `--n1_case`/`--n2_case` for a file without a 9th column is ignored (the data set stays quantitative), although PWCoCo's README says the case numbers "may also be provided through the command line arguments" | the header is the first line only and decides the trait type; its delimiter is used for every line; a UTF-8 BOM and CR line ends are removed; a 9th column must be named as a case count (`N_case` and the like); `--n1_case`/`--n2_case` for a file without a case column makes the data set case-control with that number of cases, as the README describes (`--exact` warns that the option has no effect) | yes | before an error exit: `the file is refused (...)`; `F: K lines read with the header's delimiter (...)`; `F: no case column, and --n1_case/--n2_case gives K cases: the data set is case-control (...)` |
| 9 | folder mode | files in the file system's order, every pair, sub-folders read as empty files, pairs after the first read the panel subset out of bounds | files in name order; sub-folders skipped; without `--pairwise` only files of the same name are paired, with `--pairwise` every pair; each pair gives the result of its own run | yes | `D: K sub-folders skipped (...)`; `folder mode: K pairs, ...` |
| 11 | errors | crashes, out-of-bounds reads and exit status 0 after fatal errors; unknown options ignored; an option given twice takes the last value; two different files of one name in a pair (two folders, or `--pairwise`) write their files under one name, data set 2's replacing data set 1's | a message naming the option, file or line, and a documented exit status (below); an option that takes a value, given twice, is an error; two different files of one name in a pair are an error before any work (exit 2): rename one | yes | before an error exit: `the run ends with the error that follows; the original goes on here, or crashes` |
| 13 | log names | log lines of the selection name the variant at the candidate's list position | not applicable: the selection's log lines are cojo_fast's | no | none |
| 16 | ranges | `--chr` clamped to 1-23 and non-numeric values crash; `--ld_window`, `--top_snp`, `--collinear`, `--maf`, `--freq_threshold`, `--init_h4`, `--coloc_pp` clamped silently | `--chr` takes any integer from 1, and X, Y, XY, MT (23 to 26) with or without a `chr` prefix (the panel's own column must be integers: "panel chromosomes" below); a value outside a clamped range is clamped as before but said; values that cannot be valid are errors | yes | `--O V is outside A to B: C is used (...)`; before an error exit: `the value is refused (...)` |
| 23 | spelling | "statistcs", "independednt", "algorthim", "Treshold to termine" | spelled right | yes | none |

Not corrected (no effect on a result): 18 (speed only, see `AGENTS.md`), 19-22.

Not an error, and the same in both modes: H3 is computed as coloc computes it, as the log of the
difference of two sums (`logdiff(logsum(l1) + logsum(l2), logsum(l1 + l2))`). When one variant
dominates both data sets the two sums are equal in double precision and H3 becomes 0; it matters
only for a prior p12 of about 1e-28 or less (the external review: H3 0.98 instead of 0 at
p12 = 1e-32), and at the default 1e-5 the H3 lost is about 6e-26. R's coloc and PWCoCo give the
same numbers, so it is not corrected: the default mode promises coloc's `coloc.abf`.

**Output files that cannot be written** (a full disk, a file-size or disk quota limit, a folder
that does not exist). The original and 0.2.0 ignored the error of a write (the original warns only
when `<out>.coloc` cannot be opened) and ended with exit status 0, so a result file could be cut
short or missing without a word. Every write of every output file (`.coloc`, `.included`, `.cojo`,
`.badfreq` and the like, the log, `<out>.batch.tsv`, and the batch's part files) is now checked,
the close too, in both modes. The default mode stops at the first failure with exit status 8 and
`pwcoco_fast: error: cannot write FILE: REASON`; a folder of `--out` that does not exist is that
error before any work. `--exact` goes on as the original does, so that every file it can write is
the original's (and its standard output and log too), says each failed write on standard error
(`pwcoco_fast --exact: warning: cannot write FILE: REASON`) and ends with exit status 8. A batch
marks the pair whose file failed (status 8 in `<out>.batch.tsv`, exit 1 by the batch's rule);
a `<out>.coloc` or `<out>.batch.tsv` that cannot be written ends it with exit 8. The exit status is
not part of the original's files, so it is right in both modes.

**Two different files of one name in a pair** (`--exact`). The original writes both data sets'
files under the one name (`<out>.<name>.included` and the like), data set 2's replacing data set
1's, without a word. `--exact` reproduces that (the files are the original's, the stored answer key
of cases `fold_1x1_pairwise` and `fold_same_names_pairwise` has them) and adds a warning on standard
error. It does not stop: stopping would leave no file at all where the original leaves a complete
`.coloc` and data set 2's files, and `--exact` exists to give the original's files. The default
mode stops before any work (correction 11).

With `--no-fix 9`, folder mode runs as the original's: through the port of PWCoCo's code, with its
methods (the default mode's other corrections stay on). That is the one place where the default
mode still runs the port's methods.

## Where the default method differs

These are not errors of PWCoCo: GCTA-COJO or coloc does a step another way, and the default mode
follows them. Each writes `Note: default method (name): ...` where it changes a result.

| name | PWCoCo 1.1.1 (and `--exact`, and 0.1.0's default mode) | default mode |
|---|---|---|
| prior rule | `--coloc_pp` p1, p2, p12 are used as given | coloc's rule: a prior p with p x nsnps >= 1 is lowered to 1/(nsnps + 1). The Note gives the colocalisation (data sets, SNP1, SNP2), the number of variants, the old and the new value, and says that `--exact` keeps PWCoCo's value. With the default priors (1e-4, 1e-4, 1e-5) this happens from 10,000 variants on |
| selection above p = 1e-3 | a backward step after every entry, whatever the p cut-off | GCTA-COJO's rule: with `--p_cutoff` above 1e-3, signals are added forward only, with one backward elimination at the end; the signals can differ |
| .cojo files | PWCoCo's conditional results, with an r2 column for each signal | cojo_fast's (GCTA's `.cma.cojo` columns, `NA` where a variant has no estimate), one row per variant except the other signals in the panel's order as GCTA's `--cojo-cond` writes it (so the signal's own row is in its panel position), each data set with its own reference alleles; the Note is written once per run |
| collinear variants conditioned | a signal's conditioned data set holds only the variants left in the selection's list: those the selection set aside (collinear with the signals entered, or eliminated in a backward step) are left out of it and of its colocalisations | every variant except the signals conditioned on is conditioned, as GCTA's `--cojo-cond` does (it conditions all variants not given, `joint_meta.cpp:290-316` with `read_fixed_snp`); a variant collinear with the given signals gets no estimate and is left out. The Note gives, per data set, the number of variants this adds |
| case share outside 0 to 1 | a share of cases N_case / N below 0 or at or above 1 is warned about and capped (0, or 1 - 1e-8); N_case is otherwise not used | the run stops (exit 4) with the row and the remedy (correct N or N_case): coloc refuses such a share (`s must be between 0 and 1`) |
| .badfreq files | `<out>.<name>.badfreq`, PWCoCo's columns | `<out>.<name>.badsnps` (allele check) and `<out>.<name>.freq.badsnps` (frequency check), cojo_fast's files with GCTA's columns (Note with `--verbose`) |
| rows coloc refuses | rows with a frequency of 0 or 1, and a variant named twice, are used | left out of the colocalisations (coloc refuses them; the first of two rows of one name is kept) |
| b = 0 kept | variants with b = 0 are left out of every colocalisation | kept (coloc keeps them) |
| panel chromosomes | X, Y, XY and MT are skipped (0.1.0's default mode read them as 23 to 26) | cojo_fast reads only integer chromosome codes, as GCTA does, and stops reading the `.bim` at the first other code. If variants the data sets name, or integer-coded variants, come after that line, the run stops (exit 5) with an error naming the code, its line and the remedy: recode the panel (`plink --bfile P --make-bed --output-chr 26 --out P26`) or use `--exact`. Otherwise nothing is lost and there is no Note |
| panel duplicate names | the first of two panel variants of one name is used | the second is renamed `<name>_<line>` (cojo_fast, as GCTA); a data set naming it matches the first |
| panel columns | a `.bim` with more than six columns is read six fields at a time across the line ends, so the names shift and no variant matches | the first six columns of each line, as GCTA and PLINK read them |
| missing allele | a row without A1 or A2 is checked on A1 only | the row fails the allele check of GCTA-COJO's method, which compares both alleles with the panel's, and is left out of selection and conditioning |
| non-finite values | rows with `nan` or `inf` in freq, b, se or N are used | left out of selection and conditioning (GCTA-COJO's method cannot use them) |
| stops | PWCoCo goes on (or crashes; `--exact` exit 3) where GCTA-COJO's method cannot go on, for example a sample size below 10 | the run ends with the error that follows (exit 4, 5 or 7) |
| posteriors lost precision | (PWCoCo's own sums) | at Bayes factors as large as a standard error near 0 gives (`log_abf_all` of about 1e58 in the bundled case `inp_val_sensmall_a`, se 1e-30), coloc's arithmetic loses the posteriors' precision and H0 to H4 need not sum to 1 (there H1 and H4 are both 1). R's coloc gives the same; the row is written as coloc gives it and the Note names it |
| colocalisation refused | a colocalisation coloc cannot do (no variant in common after conditioning, or a variance of 0) gives a row anyway | coloc_fast refuses it: the row is not written; for the first (unconditioned) row the run stops |

Every Note of the default method has the form `Note: default method (name): ...`, with the name of
the table's first column. The prior rule's Note reads, for example:

```
Note: default method (prior rule): gwas_t3a.txt and gwas_t3b.txt, SNP1 unconditioned, SNP2 unconditioned (240 variants): p1 0.01 -> 0.00414938, p2 0.01 -> 0.00414938; coloc lowers a prior p to 1/(nsnps + 1) when p x nsnps >= 1; PWCoCo does not, and --exact keeps its value
```

**The variants of a colocalisation.** coloc's `coloc.abf` merges the two data sets by variant
name and works on the variants both have; the default mode does the same, and every value of a
colocalisation, H0 to H4 and `nsnps`, is computed on those common variants only. That includes
the estimate of the trait's standard deviation (sdY) of a quantitative data set, which coloc
estimates from the variances of the effects, the frequencies and N of the variants it is given:
in the default mode from the common variants of that pair, as coloc does it, so the same data set
can get a slightly different sdY against two partners. PWCoCo works on the variants both data sets
have too (its `mdata`), so this is not a difference between the modes.

Without a Note, because no value of a result file changes: `log_abf_all` in `.coloc` is the log of
coloc's normalising sum (coloc computes it but does not return it; it is restated from coloc_fast's
`logsum` and `logdiff`, so it is the denominator of the posteriors in the row); the log's lines
about matching and selection are cojo_fast's; `--threads` also sizes the pool of threads that
cojo_fast uses.

## What the tests compare

`default_vs_exact` (`tests/golden.rs`) runs every case of the answer key in the default mode and
with `--exact`, and sorts each case into one of three classes; the table
[results/default_vs_exact.tsv](results/default_vs_exact.tsv) lists them:

* **identical**: the same result files (`.coloc`, `.included`, `.cojo`, `.badfreq`, `.badsnps`)
  and exit status;
* **explained**: the files differ, and every difference is named by a Note of the default run
  (the column `explained_by`): a correction whose switch, turned off, removes the difference; or a
  default method or a correction without a switch, whose Note is on the rows or files that differ.
  Every row of the default run that differs from `--exact`'s must be a colocalisation's result
  (nsnps at least 1, H0 to H4 each from 0 to 1 and summing to 1 up to the printed digits,
  `log_abf_all` finite), unless the Note "posteriors lost precision" names that row. The classes
  and their bounds:
  * **last digits**: the same rows and variants, every number within a relative 1e-5 (the two
    modes add up in different orders);
  * **conditional estimates**: a row conditioned on a signal, the same variants, each posterior
    within 1e-6 of `--exact`'s (GCTA-COJO's joint estimates and PWCoCo's agree to the precision of
    their sums; the largest difference over the key's cases is 2e-8);
  * **conditional estimates, other variants**: a conditioned row whose `nsnps` differs: cojo_fast
    gives no estimate for a variant collinear with the signals conditioned on, PWCoCo one for every
    variant of its list; the posteriors are then any valid result (the default mode's are
    computed on its own variants); the variants may differ by at most 2% of them (the largest
    over the key's cases: 3 of 206, 1.5%, all fewer in the default mode);
  * a correction or a default method's difference whose Note names the rows or files (for example
    the prior rule, H1/H2 order, the selection when a Note says it changed): any valid row;
  * both modes stopping, or the default mode stopping with a Note that says so (correction 11 and
    the like, `stops`, `case share outside 0 to 1`, `panel chromosomes`);
* **unexplained**: anything else. The test fails on any.

The test prints the largest difference of a posterior per class
(`largest difference of a posterior (H0 to H4) per class`).

`default_cases` (`tests/default.rs`) runs the default mode's own cases (`tests/default_cases.tsv`,
for each correction and default method a case where it acts) and compares the files, the exit
status and the Notes with stored results that were reviewed case by case
(`tests/expected_default/`).

## Exit statuses

| status | meaning |
|---|---|
| 0 | finished (a pair that stops at the initial colocalisation, or has no signal, is finished) |
| 1 | batch or folder mode: at least one pair failed (`<out>.batch.tsv` says which); `--exact`: as the original (a summary-statistics file that cannot be read) |
| 2 | command line or batch table (unknown option, missing or invalid value, duplicate pairs, two files under one output name, two spellings of one `out`, a duplicated column or a row with another number of cells than the header) |
| 3 | `--exact` only: where the original crashes or reads undefined memory |
| 4 | a summary-statistics file (cannot be read, header, no usable row, a sample size N of 0 or less) |
| 5 | the reference panel (a file missing, malformed `.bim`, wrong or truncated `.bed`) |
| 6 | no analysis possible (no variant common to the data sets, none left after the MAF filter, negative variance in the initial colocalisation) |
| 7 | a numerical state that stops the method (in the default mode: cojo_fast's selection stops, with its message) |
| 8 | both modes: an output file (a result file, the log, `<out>.batch.tsv`) could not be written completely; the message names the file and the system's error. In the default mode also a folder of `--out` that does not exist (before any work). A run that ends with another error keeps that status and says the failed write too |

## Threads

In the default mode `--threads` is used (default: every core the system reports): pairs and
data-set preparations of a batch run in parallel, and cojo_fast's own steps use the same number of
threads. The output does not depend on it (the files are written in the order of the jobs). In
`--exact` a run of one pair echoes the value in the log as the original does.
