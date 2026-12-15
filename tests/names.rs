// SPDX-License-Identifier: GPL-3.0-or-later
//! The batch loads a panel with `pheno::candidate_names` of its data sets before reading them in
//! full: those names must include every name the full reading keeps, for every bundled
//! summary-statistics file, in the default mode, without correction 8, and in `--exact`.
//! (One test: the corrections are switched for the whole process.)
use pwcoco_fast::fix;
use pwcoco_fast::pheno::{candidate_names, init_pheno};
use std::collections::HashSet;
use std::path::PathBuf;

fn check(mode: &str, bad: &mut Vec<String>) -> usize {
    let mut n = 0;
    for dir in ["tests/data", "tests/data_default"] {
        let d = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(dir);
        let mut files: Vec<PathBuf> = std::fs::read_dir(&d).unwrap().map(|e| e.unwrap().path()).filter(|p| p.is_file() && p.extension().is_some_and(|x| x == "txt")).collect();
        files.sort();
        for f in files {
            let name = f.to_string_lossy().as_bytes().to_vec();
            let p = match init_pheno(&name, b"x", 0.0, 0.0, 0.0, b"") {
                Ok(p) if !p.failed => p,
                _ => continue,
            };
            let cand: HashSet<Vec<u8>> = candidate_names(&name).into_iter().collect();
            n += 1;
            if let Some(m) = p.snp_name.iter().find(|s| !cand.contains(*s)) {
                bad.push(format!("{mode}: {}: {:?} is not among the candidate names", f.display(), String::from_utf8_lossy(m)));
            }
        }
    }
    n
}

#[test]
fn candidate_names_include_every_name_read() {
    let mut bad = Vec::new();
    let a = check("default", &mut bad);
    fix::turn_off(fix::Fix::Header);
    let b = check("default without correction 8", &mut bad);
    fix::set_exact();
    let c = check("exact", &mut bad);
    eprintln!("files read: {a} default, {b} without correction 8, {c} exact");
    assert!(a > 100 && c > 100);
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}
