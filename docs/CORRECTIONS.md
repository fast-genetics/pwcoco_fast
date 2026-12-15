# The default mode's corrections

Without `--exact`, pwcoco_fast corrects the errors of PWCoCo 1.1.1 listed below. Each correction is
one switch at the one place the original's behaviour is reproduced (marked `QUIRK(bug N)` in the
source). Where a correction changes a value of a result file, or ends a run with an error where the
original goes on or crashes, a line goes to standard error and to the log:

    Note: correction N (name): what was changed, and what the original does

An error exit that a correction makes writes this Note just before its `pwcoco_fast: error:` line
(for example correction 11 for an unknown or repeated option, 8 for a header the default mode
refuses, 16 for a value outside what an option can take). An error the original makes too (a file
that cannot be read) has no Note.

**What the claim covers, and what the test compares.** The result files are `.coloc`, `.included`,
`.cojo` and `.badfreq`. For a run whose `--exact` run does not stop (exit 3): with the corrections
its Notes name turned off (`--no-fix N,...`), the default mode writes the result files of `--exact`,
byte for byte. A correction can act only when another is off (with 16 off, a panel's chromosome X
is skipped and correction 11 then ends the run, as in the held-out review's calls c0666 and c0668):
the run with the named corrections off writes its own Notes, and those corrections are turned off
too, until the files are those of `--exact`; every correction turned off is one a Note named. The
test `default_vs_exact` (`tests/golden.rs`) does exactly this for every case of the key, and the
table [results/default_vs_exact.tsv](results/default_vs_exact.tsv) lists, per case, the corrections
it turned off. Not compared, and without a Note: the log and standard output, where the default
mode differs from `--exact` in wording (5, 13, 23), in the thread count it echoes (the default mode
uses every core unless `--threads` is given) and in the Notes themselves; the exit status and the
error messages, which differ wherever a correction ends a run.

`--no-fix N[,N...]` turns corrections off one by one (for tests and comparisons); `--exact` turns all
of them off and also keeps the original's stops (exit 3). The numbers are those of the list of the
original's errors; 10 is part of 9; 12, 14, 15 and 17 are part of 11. Where each error is in the
original's source, how it was found, and the crashes: [PWCOCO_NOTES.md](PWCOCO_NOTES.md).

| N | name | PWCoCo 1.1.1 | default mode | Note (shape) |
|---|---|---|---|---|
| 1 | members | `cond_ssize` and `verbose` of each analysis are never set (heap contents) | both set from `--cond_ssize` and `--verbose`, as `--exact` does; `--exact-members` is refused without `--exact` (exit 2) | none (the result is that of `--exact`) |
| 2 | own alleles | matching data set 2 overwrites the shared reference allele, so data set 1's `.cojo` (refA, orientation of the LD r) and data set 2's `.badfreq` show the other data set's alleles | each data set's files use its own reference alleles | `K variants of D are shown with its own reference allele in <out>.D.<SNP>.cojo (S files: refA and the orientation of the LD r2 columns); the original uses E's alleles there (bug 2)`; `K rows of <file>.badfreq show the data set's own reference allele (RefA); ...` |
| 3 | inverse restored | a candidate rejected by the collinearity test leaves its (one larger) inverse in place; if every remaining candidate is rejected, the empty candidate list is dereferenced | the inverse of the selected signals is restored; when every candidate is rejected the selection ends there | `[D] every remaining candidate failed the collinearity test: the selection ends with K signals (the original dereferences an empty vector)` |
| 4 | H1/H2 order | rows of `.coloc` with SNP1 = unconditioned and SNP2 conditioned are computed with the data sets exchanged: H1 is data set 2's, H2 data set 1's | H1 belongs to data set 1 and H2 to data set 2 in every row | `K rows of <out>.coloc with SNP1 = unconditioned (...): H1 is D1's and H2 D2's; the original computes these rows with the data sets exchanged (...)` |
| 5 | cut-off warning | with `--p_cutoff` above 1e-3 it warns "P value level is too low" | warns "too high". The backward step after every entry is kept: the wiki and the paper do not say that PWCoCo should switch to forward selection as GCTA does, so it is not changed | none (log wording) |
| 6 | zero-p ties | conditional p-values that underflow to 0 tie and the first candidate in name order enters | among candidates tied at the smallest p, the one with the largest conditional chi-square enters (p = 0 in an input file is a value, not missing) | `[D] K candidates tie at conditional p = 0.0: X (conditional chi-square C) is taken; the original takes Y (chi-square C'), the first in name order` |
| 7 | missing values | rows with b or se exactly 1 are dropped; `NA`, `.`, empty or non-numeric fields read as -1 (kept) | b or se of 1 are values; a row with a missing or non-numeric SNP, freq, b, se, N (and N_case when used) is dropped; se 0 rows are dropped as before | `F: K rows dropped for a missing or non-numeric value (column counts); the original reads such a value as -1 and keeps the row unless freq is missing`; `F: K rows with b or se exactly 1 kept as values (the original drops them)` |
| 8 | header | any line with a field `SNP` is a header; the delimiter is chosen per line; any row with a 9th field makes the data set case-control | the header is the first line only (a later line with a field `SNP` is exit 4 naming the line; a first line that looks like data is exit 4); the header's delimiter is used for every line (tab, else comma, else space; runs of spaces are one); a UTF-8 BOM and CR line ends are removed. The header decides the trait type, nothing is guessed: 8 columns (7 when `--n1`/`--n2` gives N) quantitative; a 9th column named `n_case`, `ncase`, `n_cases`, `ncases`, `n_cas`, `ncas`, `cases` or `case` (any case, `-`/`.`/space read as `_`) case-control; a 9th column of any other name, or more than 9 columns, is exit 4 (the message names the columns and says to name the case column `N_case` or remove the extra columns). A row with more fields than the header is exit 4 naming the line; a row with fewer fields has its missing values missing (correction 7: dropped and counted when a needed value is missing) | before an error exit: `the file is refused (the error that follows); the original reads it its own way`; `F: K lines read with the header's delimiter (...)`; `F: K lines with runs of spaces read as one delimiter (...)` |
| 9 | folder mode | files in the file system's listing order, every pair, sub-folders read as empty files, pairs after the first read the panel subset out of bounds | files in name order; sub-folders skipped; without `--pairwise` only files of the same name are paired (names get `.exp`/`.out`), with `--pairwise` every pair; each pair is run as the batch mode runs it, so each gives its two-file result (the result of a call with one `--sum_stats1` and one `--sum_stats2` file, that is one pair) | `D: K sub-folders skipped (...)`; `folder mode: K pairs, files in name order, ... each pair run as a two-file run (...)` |
| 11 | errors | crashes, out-of-bounds reads and exit status 0 after fatal errors; unknown options ignored; an option given twice takes the last value | a message naming the option, file or line and a documented exit status (below); an option that takes a value, given twice, is an error (several files: `--sum_stats2 A B` or `--sum_stats2_list FILE`); a sample (`.fam`) line whose sex or phenotype is not a number is an error naming the file; a data set with no variant left, or whose backward step removes its last signal, has no signal (Note) instead of a crash; the genotype file is checked (magic bytes, length = 3 + variants x ceil(samples / 4)); in a run of one pair the panel is read before the unconditioned row is written, so a panel that cannot be read (empty, truncated or not PLINK's `.bed`, a `.fam` that is not a sample file: where the original computes from values it never set, `PWCOCO_NOTES.md`) ends the run with an error naming the file and no result file | `[D] no variant left after matching to the panel: ...`; `[D] the backward step removes the last selected SNP X (...): no signal is left ...`; before an error exit: `the run ends with the error that follows; the original goes on here, or crashes` |
| 13 | log names | "Selected entry SNP", "does not meet threshold", "Erasing SNP" name the variant at the candidate's list position | name the variant itself | none (log only) |
| 16 | ranges | `--chr` clamped to 1-23 and non-numeric values crash; panel chromosomes X, Y, XY, MT skipped; `--ld_window`, `--top_snp`, `--collinear`, `--maf`, `--freq_threshold`, `--init_h4`, `--coloc_pp` clamped silently | `--chr` takes 1-26, X, Y, XY, MT, `chr` prefixes; panel X/Y/XY/MT read as 23-26; a value outside a clamped range is clamped as before but said; values that cannot be valid (`--p_cutoff` outside (0, 1], negative sample sizes, `--threads` outside 1-4096) are errors | `K panel variants with chromosome X, Y, XY or MT read as 23 to 26 (the original skips them)`; `--O V is outside A to B: C is used (as the original does, without saying so)`; before an error exit: `the value is refused (the error that follows); the original uses or clamps it` |
| 23 | spelling | "statistcs", "independednt", "algorthim", "Treshold to termine" | spelled right | none |

Not corrected (no effect on a result): 18 (speed only, see `AGENTS.md`), 19-22.

## Exit statuses

| status | meaning |
|---|---|
| 0 | finished (a pair that stops at the initial colocalisation, or has no signal, is finished) |
| 1 | batch or folder mode: at least one pair failed (`<out>.batch.tsv` says which); `--exact`: as the original (a summary-statistics file that cannot be read) |
| 2 | command line or batch table (unknown option, missing or invalid value, duplicate pairs, two files under one output name, an output that cannot be written) |
| 3 | `--exact` only: where the original crashes or reads undefined memory |
| 4 | a summary-statistics file (cannot be read, header, no usable row) |
| 5 | the reference panel (a file missing, malformed `.bim`, wrong or truncated `.bed`) |
| 6 | no analysis possible (no variant common to the data sets, none left after the MAF filter, negative variance in the initial colocalisation) |
| 7 | an undefined numerical state the corrections do not cover (should not happen; please report) |

## Threads

In the default mode `--threads` is used (default: every core the system reports): in a run of one
pair it has nothing to share; in the batch and folder modes pairs and data-set preparations run in
parallel. The output does not depend on it (each result is computed by one thread in the original's
order; the files are written in the order of the jobs). In `--exact` a run of one pair echoes the value
in the log as the original does.
