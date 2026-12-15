// SPDX-License-Identifier: GPL-3.0-or-later
//! `pwcoco_fast selftest`, and the commands of examples/README.md against examples/expected (the
//! stored results of PWCoCo 1.1.1, written by tests/make_selftest.py).
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

fn root() -> PathBuf { PathBuf::from(env!("CARGO_MANIFEST_DIR")) }

#[test]
fn selftest_passes() {
    let o = Command::new(env!("CARGO_BIN_EXE_pwcoco_fast")).arg("selftest").output().unwrap();
    let text = String::from_utf8_lossy(&o.stdout);
    print!("{text}");
    assert!(o.status.success() && text.contains("selftest passed"), "selftest failed");
}

fn run(args: &[&str]) {
    let o = Command::new(env!("CARGO_BIN_EXE_pwcoco_fast")).args(args).current_dir(root()).stdin(Stdio::null()).output().unwrap();
    assert!(o.status.success(), "{:?}: exit {:?}\n{}", args, o.status.code(), String::from_utf8_lossy(&o.stderr));
}

/// Every file of examples/expected with this prefix equals the one the run wrote, and the run
/// wrote no other result file with it.
fn compare(out: &Path, prefix: &str) -> Vec<String> {
    let names = |d: &Path| -> Vec<String> {
        let mut v: Vec<String> = fs::read_dir(d).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().to_string())
            .filter(|n| n.starts_with(&format!("{prefix}.")) && [".coloc", ".included", ".cojo", ".badfreq"].iter().any(|x| n.ends_with(x)))
            .collect();
        v.sort();
        v
    };
    let want_dir = root().join("examples/expected");
    let (want, got) = (names(&want_dir), names(out));
    let mut bad = Vec::new();
    if want != got {
        bad.push(format!("{prefix}: files {got:?}, expected {want:?}"));
    }
    for n in &want {
        if fs::read(want_dir.join(n)).unwrap() != fs::read(out.join(n)).unwrap_or_default() {
            bad.push(format!("{n} differs from examples/expected"));
        }
    }
    bad
}

#[test]
fn examples_give_the_expected_files() {
    let out = std::env::temp_dir().join(format!("pwcoco_fast_examples_{}", std::process::id()));
    fs::create_dir_all(&out).unwrap();
    let p = |name: &str| out.join(name).to_string_lossy().to_string();
    let (pair, pair_log, batch, batch_log, batch2, batch2_log) = (p("pair"), p("pair_log"), p("batch"), p("batch_log"), p("batch2"), p("batch2_log"));
    run(&["--exact", "--bfile", "tests/data/panel", "--sum_stats1", "tests/data/gwas_t3a.txt", "--sum_stats2", "tests/data/gwas_t3b.txt",
          "--init_h4", "100", "--out", &pair, "--log", &pair_log]);
    run(&["--exact", "--bfile", "tests/data/panel", "--batch", "examples/jobs.tsv", "--init_h4", "100", "--out", &batch, "--log", &batch_log, "--threads", "2"]);
    run(&["--exact", "--bfile", "tests/data/panel", "--sum_stats1", "tests/data/gwas_t3a.txt",
          "--sum_stats2", "tests/data/gwas_t0.txt", "tests/data/gwas_t3b.txt", "tests/data/gwas_t1a.txt",
          "--init_h4", "100", "--out", &batch2, "--log", &batch2_log]);
    let mut bad = compare(&out, "pair");
    bad.extend(compare(&out, "batch"));
    // the batch without a table writes the same files under its own prefix
    for n in ["coloc", "gwas_t0.txt.included", "gwas_t1a.txt.included", "gwas_t3a.txt.included", "gwas_t3b.txt.included"] {
        if fs::read(out.join(format!("batch.{n}"))).ok() != fs::read(out.join(format!("batch2.{n}"))).ok() {
            bad.push(format!("batch2.{n} differs from batch.{n}"));
        }
    }
    let _ = fs::remove_dir_all(&out);
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}
