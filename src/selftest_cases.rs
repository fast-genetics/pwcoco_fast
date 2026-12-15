// SPDX-License-Identifier: GPL-3.0-or-later
// Written by tests/make_selftest.py from tests/cases.tsv and tests/expected (the files
// PWCoCo 1.1.1 wrote). Do not edit: change that script and run it again.

/// The inputs of the cases, written into the selftest's folder.
pub const INPUTS: &[(&str, &[u8])] = &[
    ("gwas_t0.txt", include_bytes!("../tests/data/gwas_t0.txt")),
    ("gwas_t2a.txt", include_bytes!("../tests/data/gwas_t2a.txt")),
    ("gwas_t2b.txt", include_bytes!("../tests/data/gwas_t2b.txt")),
    ("gwas_t3a.txt", include_bytes!("../tests/data/gwas_t3a.txt")),
    ("gwas_t3b.txt", include_bytes!("../tests/data/gwas_t3b.txt")),
    ("panel.bed", include_bytes!("../tests/data/panel.bed")),
    ("panel.bim", include_bytes!("../tests/data/panel.bim")),
    ("panel.fam", include_bytes!("../tests/data/panel.fam")),
];

/// (what is checked, arguments, [(result file, the original's bytes)])
pub type Case = (&'static str, &'static [&'static str], &'static [(&'static str, &'static [u8])]);
pub const CASES: &[Case] = &[
    ("sig_t3a_t0 --exact", &["--bfile", "panel", "--sum_stats1", "gwas_t3a.txt", "--sum_stats2", "gwas_t0.txt", "--init_h4", "100", "--exact", "--out", "res"], &[
        ("res.coloc", include_bytes!("selftest_expected/sig_t3a_t0.res.coloc")),
        ("res.gwas_t0.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t0.txt.included")),
        ("res.gwas_t3a.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t3a.txt.included")),
    ]),
    ("sig_t3a_t0_outcond --exact", &["--bfile", "panel", "--sum_stats1", "gwas_t3a.txt", "--sum_stats2", "gwas_t0.txt", "--init_h4", "100", "--out_cond", "--exact", "--out", "res"], &[
        ("res.coloc", include_bytes!("selftest_expected/sig_t3a_t0.res.coloc")),
        ("res.gwas_t0.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t0.txt.included")),
        ("res.gwas_t3a.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t3a.txt.included")),
        ("res.gwas_t3a.txt.snp187.cojo", include_bytes!("selftest_expected/sig_t3a_t0_outcond.res.gwas_t3a.txt.snp187.cojo")),
        ("res.gwas_t3a.txt.snp54.cojo", include_bytes!("selftest_expected/sig_t3a_t0_outcond.res.gwas_t3a.txt.snp54.cojo")),
        ("res.gwas_t3a.txt.snp90.cojo", include_bytes!("selftest_expected/sig_t3a_t0_outcond.res.gwas_t3a.txt.snp90.cojo")),
    ]),
    ("sig_t3a_t3b --exact", &["--bfile", "panel", "--sum_stats1", "gwas_t3a.txt", "--sum_stats2", "gwas_t3b.txt", "--init_h4", "100", "--exact", "--out", "res"], &[
        ("res.coloc", include_bytes!("selftest_expected/sig_t3a_t3b.res.coloc")),
        ("res.gwas_t3a.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t3a.txt.included")),
        ("res.gwas_t3b.txt.included", include_bytes!("selftest_expected/sig_t3a_t3b.res.gwas_t3b.txt.included")),
    ]),
    ("c04_hypotheses (default mode, against its reviewed files)", &["--bfile", "panel", "--sum_stats1", "gwas_t2a.txt", "--sum_stats2", "gwas_t2b.txt", "--init_h4", "100", "--out", "res"], &[
        ("res.coloc", include_bytes!("selftest_expected/c04_hypotheses.res.coloc")),
        ("res.gwas_t2a.txt.included", include_bytes!("selftest_expected/c04_hypotheses.res.gwas_t2a.txt.included")),
        ("res.gwas_t2b.txt.included", include_bytes!("selftest_expected/c04_hypotheses.res.gwas_t2b.txt.included")),
    ]),
    ("m_cojo_files (default mode, against its reviewed files)", &["--bfile", "panel", "--sum_stats1", "gwas_t3a.txt", "--sum_stats2", "gwas_t3b.txt", "--init_h4", "100", "--out_cond", "--out", "res"], &[
        ("res.coloc", include_bytes!("selftest_expected/m_cojo_files.res.coloc")),
        ("res.gwas_t3a.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t3a.txt.included")),
        ("res.gwas_t3a.txt.snp187.cojo", include_bytes!("selftest_expected/m_cojo_files.res.gwas_t3a.txt.snp187.cojo")),
        ("res.gwas_t3a.txt.snp54.cojo", include_bytes!("selftest_expected/m_cojo_files.res.gwas_t3a.txt.snp54.cojo")),
        ("res.gwas_t3a.txt.snp90.cojo", include_bytes!("selftest_expected/m_cojo_files.res.gwas_t3a.txt.snp90.cojo")),
        ("res.gwas_t3b.txt.included", include_bytes!("selftest_expected/sig_t3a_t3b.res.gwas_t3b.txt.included")),
        ("res.gwas_t3b.txt.snp141.cojo", include_bytes!("selftest_expected/m_cojo_files.res.gwas_t3b.txt.snp141.cojo")),
        ("res.gwas_t3b.txt.snp188.cojo", include_bytes!("selftest_expected/m_cojo_files.res.gwas_t3b.txt.snp188.cojo")),
        ("res.gwas_t3b.txt.snp54.cojo", include_bytes!("selftest_expected/m_cojo_files.res.gwas_t3b.txt.snp54.cojo")),
    ]),
    ("batch_t3a_t0_t3b --exact (batch: sig_t3a_t0, sig_t3a_t3b)", &["--bfile", "panel", "--sum_stats1", "gwas_t3a.txt", "--sum_stats2", "gwas_t0.txt", "gwas_t3b.txt", "--init_h4", "100", "--exact", "--out", "res"], &[
        ("res.coloc", include_bytes!("selftest_expected/batch_t3a_t0_t3b.res.coloc")),
        ("res.gwas_t0.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t0.txt.included")),
        ("res.gwas_t3a.txt.included", include_bytes!("selftest_expected/sig_t3a_t0.res.gwas_t3a.txt.included")),
        ("res.gwas_t3b.txt.included", include_bytes!("selftest_expected/sig_t3a_t3b.res.gwas_t3b.txt.included")),
    ]),
];
