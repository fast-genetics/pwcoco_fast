Inputs of `tests/default_cases.tsv` besides `tests/data`: `gwas_t2a_cc.txt` with the 9th header
field renamed to `controls` (not a number-of-cases name: an error) and to `N-Case` (read as
`n_case`: case-control).

Held-out review of 0.2.0 (simulated, synthetic data): the panel `ho_sim_s3` (PLINK 1 fileset) with `ho_s3m_t1.txt`, `ho_s3m_t2.txt` (call s061) and `ho_s3u_t1.txt`, `ho_s3u_t2.txt` (call s063): data sets in which the stepwise selection sets variants aside as collinear (cases `m_collinear_*`).

Release 0.2.1: `val_n5.txt` is `tests/data/val_n0.txt` with the sample sizes of 0 set to 5 (case
`m_stops`: cojo_fast stops on a sample size below 10; a sample size of 0 or less is refused when the
file is read, case `c07_n_zero`).
`neg_se.txt` is `tests/data/gwas_t3a.txt` with the standard errors of its first three rows made
negative (case `c07_negative_se`); `sn_a/x.txt` and `sn_b/x.txt` are copies of `gwas_t3a.txt` and
`gwas_t3b.txt`: two different files of one name (case `c11_same_name`).
