// SPDX-License-Identifier: GPL-3.0-or-later
//! `pwcoco_fast selftest`: runs this binary on the bundled cases of `selftest_cases.rs` (written
//! by tests/make_selftest.py) in a temporary folder, and compares the result files with the stored
//! ones: those PWCoCo 1.1.1 wrote for the `--exact` runs, the reviewed files of the default mode
//! for its runs. Needs no file from the user.
use crate::selftest_cases::{CASES, INPUTS};
use std::path::Path;
use std::process::{Command, Stdio};

const RESULT: [&str; 3] = [".coloc", ".included", ".cojo"];

fn result_files(dir: &Path) -> Vec<String> {
    let mut v: Vec<String> = std::fs::read_dir(dir)
        .map(|d| d.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().to_string()).collect())
        .unwrap_or_default();
    v.retain(|n| RESULT.iter().any(|x| n.ends_with(x)));
    v.sort();
    v
}

/// One case in its own folder: the problems found (empty: identical).
fn check(exe: &Path, dir: &Path, args: &[&str], want: &[(&str, &[u8])]) -> Vec<String> {
    if std::fs::create_dir_all(dir).is_err() || !INPUTS.iter().all(|(n, b)| std::fs::write(dir.join(n), b).is_ok()) {
        return vec![format!("cannot write to {}", dir.display())];
    }
    let o = match Command::new(exe).args(args).current_dir(dir).stdin(Stdio::null()).output() {
        Ok(o) => o,
        Err(e) => return vec![format!("cannot run {}: {}", exe.display(), e)],
    };
    let mut bad = Vec::new();
    if !o.status.success() {
        let err = String::from_utf8_lossy(&o.stderr);
        bad.push(format!("exit status {:?}: {}", o.status.code(), err.trim()));
    }
    let mut names: Vec<String> = want.iter().map(|(n, _)| n.to_string()).collect();
    names.sort();
    let got = result_files(dir);
    for n in got.iter().filter(|n| !names.contains(n)) {
        bad.push(format!("{n}: written, but not in the stored files"));
    }
    for (name, bytes) in want {
        match std::fs::read(dir.join(name)) {
            Ok(b) if b == *bytes => {}
            Ok(_) => bad.push(format!("{name}: differs from the stored file")),
            Err(_) => bad.push(format!("{name}: not written")),
        }
    }
    bad
}

pub fn run() -> i32 {
    let exe = match std::env::current_exe() {
        Ok(p) => p,
        Err(e) => {
            println!("selftest FAILED: cannot find this program's path: {e}");
            return 1;
        }
    };
    let top = std::env::temp_dir().join(format!("pwcoco_fast_selftest_{}", std::process::id()));
    println!("pwcoco_fast selftest: bundled runs on synthetic data, result files (.coloc, .included, .cojo)");
    println!("compared byte for byte with those PWCoCo 1.1.1 wrote (--exact) and with the default mode's reviewed files; working in {}", top.display());
    let (mut failed, mut files) = (0, 0);
    for (k, (label, args, want)) in CASES.iter().enumerate() {
        let bad = check(&exe, &top.join(format!("run{}", k + 1)), args, want);
        if bad.is_empty() {
            files += want.len();
            println!("  ok      {label}: {} files identical", want.len());
        } else {
            failed += 1;
            println!("  FAILED  {label}:");
            for b in bad {
                println!("            {b}");
            }
        }
    }
    let _ = std::fs::remove_dir_all(&top);
    if failed == 0 {
        println!("selftest passed: {} runs, {} files identical to the stored ones.", CASES.len(), files);
        0
    } else {
        println!("selftest FAILED: {} of {} runs differ from the stored files.", failed, CASES.len());
        1
    }
}
