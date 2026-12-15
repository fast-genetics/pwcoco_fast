Inputs of `tests/default_cases.tsv` besides `tests/data`: `gwas_t2a_cc.txt` with the 9th header
field renamed to `controls` (not a number-of-cases name: an error) and to `N-Case` (read as
`n_case`: case-control).

Held-out review of 0.2.0 (simulated, synthetic data): the panel `ho_sim_s3` (PLINK 1 fileset) with `ho_s3m_t1.txt`, `ho_s3m_t2.txt` (call s061) and `ho_s3u_t1.txt`, `ho_s3u_t2.txt` (call s063): data sets in which the stepwise selection sets variants aside as collinear (cases `m_collinear_*`).
