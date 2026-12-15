// SPDX-License-Identifier: GPL-3.0-or-later
//! The default mode's own cases (tests/default_cases.tsv): for each correction, a case where it
//! changes the result and one where it does not, and for each place where the default mode's
//! methods (cojo_fast, coloc_fast) differ from PWCoCo's, a case where they do (`m_*`). Each case is
//! run in the default mode and with `--exact`; the test checks
//!
//! * the default mode's result files (`.coloc`, `.included`, `.cojo`, `.badfreq`, `.badsnps`), exit status, Notes
//!   and error lines against tests/expected_default/<case>/ (made by the port and reviewed case by
//!   case: the table's last column says what was checked);
//! * which result files differ from `--exact`: exactly those the table's `differs` column names
//!   (`-` for none; `exact_stops` where `--exact` stops);
//! * the corrections (by number) and the default method's differences (by name) named in Notes:
//!   exactly those of the table's `notes` column.
//!
//! PWCOCO_DEFAULT_BLESS=1 (or =DIR) writes tests/expected_default/ (or DIR) from the current binary;
//! the result is then reviewed case by case.
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

fn here() -> PathBuf { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests") }

fn words(s: &str) -> Vec<String> { s.split_whitespace().map(|x| x.to_string()).collect() }

fn link_all(src: &Path, run: &Path) {
    let rd = match fs::read_dir(src) {
        Ok(r) => r,
        Err(_) => return,
    };
    for e in rd {
        let e = e.unwrap();
        let n = e.file_name();
        if n == "MAKE.txt" || n == "FOLDERS.txt" || n == "README.md" {
            continue;
        }
        let d = run.join(&n);
        if d.exists() {
            continue;
        }
        if e.file_type().unwrap().is_dir() {
            copy_dir(&e.path(), &d);
        } else {
            #[cfg(unix)]
            std::os::unix::fs::symlink(e.path(), &d).unwrap();
        }
    }
}

fn copy_dir(src: &Path, dst: &Path) {
    fs::create_dir_all(dst).unwrap();
    let mut es: Vec<_> = fs::read_dir(src).unwrap().map(|e| e.unwrap()).collect();
    es.sort_by_key(|e| e.file_name());
    for e in es {
        if e.file_type().unwrap().is_dir() {
            copy_dir(&e.path(), &dst.join(e.file_name()));
        } else if e.file_name() != "KEEP_DIRECTORY_EMPTY" {
            fs::copy(e.path(), dst.join(e.file_name())).unwrap();
        }
    }
}

pub struct Run {
    pub exit: i32,
    pub files: BTreeMap<String, Vec<u8>>,
    pub notes: Vec<String>,
    pub log: String,
}

const RESULT: [&str; 5] = [".coloc", ".included", ".cojo", ".badfreq", ".badsnps"];

fn run(exe: &Path, work: &Path, id: &str, args: &[String], exact: bool) -> Run {
    let dir = work.join(format!("{}{}", id, if exact { "__x" } else { "__d" }));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    link_all(&here().join("data_default"), &dir);
    link_all(&here().join("data"), &dir);
    let mut a = args.to_vec();
    if !a.iter().any(|x| x == "--out") {
        a.extend(["--out".into(), "res".into()]);
    }
    if !a.iter().any(|x| x == "--log") {
        a.extend(["--log".into(), "log".into()]);
    }
    if !a.iter().any(|x| x == "--threads") {
        a.extend(["--threads".into(), "1".into()]);
    }
    if exact {
        a.push("--exact".into());
    }
    let o = Command::new(exe).args(&a).current_dir(&dir).stdin(Stdio::null()).output().unwrap();
    let mut files = BTreeMap::new();
    let mut stack = vec![dir.clone()];
    while let Some(d) = stack.pop() {
        for e in fs::read_dir(&d).unwrap() {
            let e = e.unwrap();
            let ft = e.file_type().unwrap();
            if ft.is_symlink() {
                continue;
            }
            if ft.is_dir() {
                stack.push(e.path());
                continue;
            }
            let rel = e.path().strip_prefix(&dir).unwrap().to_string_lossy().into_owned();
            if RESULT.iter().any(|x| rel.ends_with(x)) || rel.ends_with(".batch.tsv") {
                let mut b = fs::read(e.path()).unwrap();
                if rel.ends_with(".batch.tsv") {
                    // the seconds column varies
                    b = String::from_utf8_lossy(&b)
                        .lines()
                        .map(|l| {
                            let mut f: Vec<&str> = l.split('\t').collect();
                            if f.len() > 12 && f[0] != "job" {
                                f[12] = "<s>";
                            }
                            f.join("\t") + "\n"
                        })
                        .collect::<String>()
                        .into_bytes();
                }
                files.insert(rel, b);
            }
        }
    }
    let log = fs::read_to_string(dir.join("log.txt")).unwrap_or_default();
    let notes = String::from_utf8_lossy(&o.stderr).lines().filter(|l| l.starts_with("Note:") || l.starts_with("pwcoco_fast")).map(|l| l.replace(&dir.to_string_lossy().into_owned(), "<run>")).collect();
    let _ = fs::remove_dir_all(&dir);
    Run { exit: o.status.code().unwrap_or(-1), files, notes, log }
}

/// The corrections (by number) and the default method's differences (by name) that the Notes name.
fn noted(notes: &[String]) -> BTreeSet<String> {
    let mut s: BTreeSet<String> = notes.iter().filter_map(|l| l.strip_prefix("Note: correction ")).filter_map(|r| r.split(' ').next().map(|x| x.to_string())).collect();
    s.extend(notes.iter().filter_map(|l| l.strip_prefix("Note: default method (")).filter_map(|r| r.split(')').next().map(|x| x.to_string())));
    s
}

#[test]
fn default_cases() {
    let exe = PathBuf::from(env!("CARGO_BIN_EXE_pwcoco_fast"));
    let t = here();
    let bless_dir = std::env::var("PWCOCO_DEFAULT_BLESS").ok().map(|v| if v == "1" { t.join("expected_default") } else { PathBuf::from(v) });
    let bless = bless_dir.is_some();
    let work = std::env::temp_dir().join(format!("pwcoco_defcases_{}", std::process::id()));
    fs::create_dir_all(&work).unwrap();
    let table = fs::read_to_string(t.join("default_cases.tsv")).unwrap();
    let mut bad = Vec::new();
    let mut n = 0;
    for line in table.lines().skip(1) {
        if line.trim().is_empty() || line.starts_with('#') {
            continue;
        }
        let f: Vec<&str> = line.split('\t').collect();
        let (id, args, differs, want_notes, log_has) = (f[0], words(f[2]), f[3], f[4], f.get(5).copied().unwrap_or(""));
        n += 1;
        let d = run(&exe, &work, id, &args, false);
        let x = run(&exe, &work, id, &args, true);
        let exp_dir = bless_dir.clone().unwrap_or_else(|| t.join("expected_default")).join(id);
        let summary = format!("exit {}\n{}\n", d.exit, d.notes.join("\n"));
        if bless {
            let _ = fs::remove_dir_all(&exp_dir);
            fs::create_dir_all(&exp_dir).unwrap();
            fs::write(exp_dir.join("status.txt"), &summary).unwrap();
            for (name, b) in &d.files {
                let p = exp_dir.join("files").join(name);
                fs::create_dir_all(p.parent().unwrap()).unwrap();
                fs::write(p, b).unwrap();
            }
            let diff: Vec<String> = {
                let names: BTreeSet<&String> = d.files.keys().chain(x.files.keys()).filter(|k| !k.ends_with(".batch.tsv")).collect();
                names.into_iter().filter(|k| d.files.get(*k) != x.files.get(*k)).cloned().collect()
            };
            eprintln!("BLESS {}: exit {} (exact {}); differs from exact: {:?}; notes {:?}", id, d.exit, x.exit, diff, noted(&d.notes));
            let strip = |s: &str| -> Vec<String> { s.lines().map(|l| l.splitn(2, "] [").nth(1).unwrap_or(l).to_string()).collect() };
            let (dl, xl) = (strip(&d.log), strip(&x.log));
            for l in dl.iter().filter(|l| !xl.contains(l)).take(6) {
                eprintln!("  log default only: {}", l);
            }
            for l in xl.iter().filter(|l| !dl.contains(l)).take(6) {
                eprintln!("  log exact only:   {}", l);
            }
            for l in d.notes.iter().take(8) {
                eprintln!("  stderr: {}", l);
            }
            continue;
        }
        // 1. the stored, reviewed result
        let want_summary = fs::read_to_string(exp_dir.join("status.txt")).unwrap_or_default();
        if want_summary != summary {
            bad.push(format!("{}: status/notes differ:\n  want {:?}\n  got  {:?}", id, want_summary, summary));
        }
        let mut want_files = BTreeMap::new();
        let fd = exp_dir.join("files");
        let mut stack = vec![fd.clone()];
        while let Some(dd) = stack.pop() {
            if let Ok(rd) = fs::read_dir(&dd) {
                for e in rd {
                    let e = e.unwrap();
                    if e.file_type().unwrap().is_dir() {
                        stack.push(e.path());
                    } else {
                        want_files.insert(e.path().strip_prefix(&fd).unwrap().to_string_lossy().into_owned(), fs::read(e.path()).unwrap());
                    }
                }
            }
        }
        if want_files != d.files {
            let names: BTreeSet<&String> = want_files.keys().chain(d.files.keys()).collect();
            let dif: Vec<&String> = names.into_iter().filter(|k| want_files.get(*k) != d.files.get(*k)).collect();
            bad.push(format!("{}: result files differ from expected_default: {:?}", id, dif));
        }
        // 2. what differs from --exact
        if differs == "exact_stops" {
            if x.exit != 3 {
                bad.push(format!("{}: --exact was expected to stop (3), got {}", id, x.exit));
            }
        } else {
            let names: BTreeSet<&String> = d.files.keys().chain(x.files.keys()).filter(|k| !k.ends_with(".batch.tsv")).collect();
            let got: BTreeSet<String> = names.into_iter().filter(|k| d.files.get(*k) != x.files.get(*k)).cloned().collect();
            let want: BTreeSet<String> = if differs == "-" { BTreeSet::new() } else { differs.split(',').map(|s| s.to_string()).collect() };
            if got != want {
                bad.push(format!("{}: files differing from --exact: want {:?}, got {:?}", id, want, got));
            }
        }
        // 3. the corrections named
        let want_n: BTreeSet<String> = if want_notes == "-" { BTreeSet::new() } else { want_notes.split(',').map(|s| s.to_string()).collect() };
        if noted(&d.notes) != want_n {
            bad.push(format!("{}: corrections noted: want {:?}, got {:?}", id, want_n, noted(&d.notes)));
        }
        // 4. a log line that must be there (default) and not in --exact
        if !log_has.is_empty() && log_has != "-" {
            let (must, not_exact) = match log_has.split_once(" | ") {
                Some((a, b)) => (a, Some(b)),
                None => (log_has, None),
            };
            if !d.log.contains(must) {
                bad.push(format!("{}: the log lacks {:?}", id, must));
            }
            if let Some(ne) = not_exact {
                if !x.log.contains(ne) {
                    bad.push(format!("{}: the --exact log lacks {:?}", id, ne));
                }
            }
        }
    }
    let _ = fs::remove_dir_all(&work);
    for b in &bad {
        eprintln!("FAIL {}", b);
    }
    eprintln!("default cases: {} run, {} problems", n, bad.len());
    assert!(bad.is_empty() || bless);
}
