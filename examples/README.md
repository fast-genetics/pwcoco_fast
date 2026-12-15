# A worked example

The data are the synthetic set of the tests (`tests/data`, described in `tests/data/MAKE.txt`): a
reference panel (`panel.bed`, `.bim`, `.fam`) and summary statistics of simulated traits on it.
`gwas_t3a.txt` has three signals, `gwas_t3b.txt` three, `gwas_t1a.txt` one and `gwas_t0.txt` none.
Run everything from the repository root:

```bash
./build.sh                       # once; writes bin/pwcoco_fast and runs its selftest
mkdir -p examples/out
```

## Two files, as with PWCoCo

```bash
bin/pwcoco_fast --exact --bfile tests/data/panel \
    --sum_stats1 tests/data/gwas_t3a.txt --sum_stats2 tests/data/gwas_t3b.txt \
    --init_h4 100 --out examples/out/pair --log examples/out/pair_log
column -t examples/out/pair.coloc
```

`--init_h4 100` makes the run go on to the conditional analyses whatever the H4 of the first,
unconditioned colocalisation (with the default, 80, a pair whose H4 is already high stops there).
Each data set's signals are selected stepwise (`snp187`, `snp54`, `snp90` in data set 1; `snp141`,
`snp188`, `snp54` in data set 2), and `pair.coloc` has one row per pair of signals, conditioned on
the data set's other signals, plus the rows with `unconditioned` on either side.
`pair.gwas_t3a.txt.included` and `pair.gwas_t3b.txt.included` list the variants matched to the
panel; `pair_log.txt` is the log.

`--exact` asks for PWCoCo 1.1.1's files, errors included. These are byte for byte what

```bash
pwcoco --bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out pair
```

writes (the bundled case `sig_t3a_t3b` of `tests/cases.tsv`). Its stored result is in
`expected/`: `pair.coloc`, `pair.gwas_t3a.txt.included`, `pair.gwas_t3b.txt.included`. To compare:

```bash
for f in examples/expected/pair.*; do cmp "$f" examples/out/${f##*/} && echo "identical: ${f##*/}"; done
```

Without `--exact` the tool runs in its default mode. On this pair it writes the same files
except the three rows with `SNP1 = unconditioned` and a conditioned `SNP2`: the original computes
these with the data sets exchanged, so their H1 and H2 belong to the wrong data set (correction 4,
`docs/CORRECTIONS.md`). The default mode says so on standard error and in the log:

```bash
bin/pwcoco_fast --bfile tests/data/panel \
    --sum_stats1 tests/data/gwas_t3a.txt --sum_stats2 tests/data/gwas_t3b.txt \
    --init_h4 100 --out examples/out/pair_default --log examples/out/pair_default_log
```

## One against many: a job table

`jobs.tsv` (tab-separated) pairs data set 1 with three others. Paths in the table are relative to
the table's folder; options not in the table come from the command line and hold for every job.

```
sum_stats1                  sum_stats2
../tests/data/gwas_t3a.txt  ../tests/data/gwas_t0.txt
../tests/data/gwas_t3a.txt  ../tests/data/gwas_t3b.txt
../tests/data/gwas_t3a.txt  ../tests/data/gwas_t1a.txt
```

```bash
bin/pwcoco_fast --exact --bfile tests/data/panel --batch examples/jobs.tsv \
    --init_h4 100 --out examples/out/batch --log examples/out/batch_log --threads 2
column -t examples/out/batch.batch.tsv
```

The panel and `gwas_t3a.txt` are read, and data set 1's signals selected, once for the three
jobs. `batch.coloc` holds the rows of the three pairs in job order under one header, as three
two-file runs with `--out examples/out/batch` would have appended them; each `.included` file is
that of the two-file runs. `batch.batch.tsv` has one row per job (`status`, `signals1`,
`signals2`, `rows`, `seconds`, ...). The same jobs without a table:

```bash
bin/pwcoco_fast --exact --bfile tests/data/panel --sum_stats1 tests/data/gwas_t3a.txt \
    --sum_stats2 tests/data/gwas_t0.txt tests/data/gwas_t3b.txt tests/data/gwas_t1a.txt \
    --init_h4 100 --out examples/out/batch2 --log examples/out/batch2_log
```

**Expected output.** The three jobs are the bundled cases `sig_t3a_t0`, `sig_t3a_t3b` and
`sig_t3a_t1a`. Their stored results, joined as the batch writes them, are `expected/batch.coloc`
and `expected/batch.gwas_*.txt.included`:

```bash
for f in examples/expected/batch.*; do cmp "$f" examples/out/${f##*/} && echo "identical: ${f##*/}"; done
```

`expected/` is written from the stored results of the original (`tests/expected`) by
`tests/make_selftest.py`; `cargo test` runs these commands and compares
(`tests/examples.rs`).
