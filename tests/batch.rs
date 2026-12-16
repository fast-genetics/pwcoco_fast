// SPDX-License-Identifier: GPL-3.0-or-later
//! The batch mode against two-file runs. For each shape (1 x N, N x 1, N x M, a table with options
//! per row and two panels), in both modes and at 1, 2 and 8 threads, the batch's result files
//! (`.coloc`, `.included`, `.cojo`, `.badfreq`) must be byte for byte those of the two-file runs of
//! its pairs, run one after the other in the order of the jobs, in a folder of their own, at 1 thread.
//! Then the failure paths: their exit status, message and the files left.
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

fn here() -> PathBuf { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests") }
fn exe() -> PathBuf { PathBuf::from(env!("CARGO_BIN_EXE_pwcoco_fast")) }
fn w(s: &str) -> Vec<String> { s.split_whitespace().map(|x| x.to_string()).collect() }

fn copy_dir(src: &Path, dst: &Path) {
    fs::create_dir_all(dst).unwrap();
    for e in fs::read_dir(src).unwrap() {
        let e = e.unwrap();
        if e.file_type().unwrap().is_dir() {
            copy_dir(&e.path(), &dst.join(e.file_name()));
        } else if e.file_name() != "KEEP_DIRECTORY_EMPTY" {
            fs::copy(e.path(), dst.join(e.file_name())).unwrap();
        }
    }
}

/// A fresh folder with the bundled inputs linked in, and `extra` files written.
fn folder(work: &Path, name: &str, extra: &[(&str, &[u8])]) -> PathBuf {
    let d = work.join(name);
    let _ = fs::remove_dir_all(&d);
    fs::create_dir_all(&d).unwrap();
    for e in fs::read_dir(here().join("data")).unwrap() {
        let e = e.unwrap();
        if e.file_type().unwrap().is_dir() {
            copy_dir(&e.path(), &d.join(e.file_name()));
        } else {
            #[cfg(unix)]
            std::os::unix::fs::symlink(e.path(), d.join(e.file_name())).unwrap();
        }
    }
    for (n, b) in extra {
        let p = d.join(n);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, b).unwrap();
    }
    d
}

fn run(dir: &Path, args: &[String], env: &[(&str, &str)]) -> Output {
    let mut c = Command::new(exe());
    c.args(args).current_dir(dir).stdin(Stdio::null());
    for (k, v) in env {
        c.env(k, v);
    }
    c.output().unwrap()
}

fn results(dir: &Path) -> BTreeMap<String, Vec<u8>> {
    let mut m = BTreeMap::new();
    let mut stack = vec![dir.to_path_buf()];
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
            let rel = e.path().strip_prefix(dir).unwrap().to_string_lossy().into_owned();
            if [".coloc", ".included", ".cojo", ".badfreq"].iter().any(|x| rel.ends_with(x)) {
                m.insert(rel, fs::read(e.path()).unwrap());
            }
        }
    }
    m
}

fn code(o: &Output) -> i32 { o.status.code().unwrap_or(-1) }
fn err(o: &Output) -> String { String::from_utf8_lossy(&o.stderr).into_owned() }

struct Shape {
    name: &'static str,
    extra: Vec<(&'static str, Vec<u8>)>,
    batch: Vec<String>,
    /// the two-file runs of the pairs, in job order
    pairs: Vec<Vec<String>>,
}

fn shapes(mode_default: bool) -> Vec<Shape> {
    let common = "--init_h4 100";
    let oc = if mode_default { " --out_cond" } else { "" };
    let mut v = Vec::new();
    let b2 = ["gwas_t3b.txt", "gwas_t2b.txt", "gwas_t0.txt", "gwas_t6a.txt"];
    v.push(Shape {
        name: "one_by_n",
        extra: vec![],
        batch: w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 {} {}{} --out res", b2.join(" "), common, oc)),
        pairs: b2.iter().map(|b| w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 {} {}{} --out res", b, common, oc))).collect(),
    });
    let a1 = ["gwas_t3a.txt", "gwas_t2a.txt", "gwas_t1a.txt", "gwas_t6a.txt"];
    v.push(Shape {
        name: "n_by_one",
        extra: vec![("l1.txt", a1.join("\n").into_bytes())],
        batch: w(&format!("--bfile panel --sum_stats1_list l1.txt --sum_stats2 gwas_t3b.txt {} --out_cond --out res", common)),
        pairs: a1.iter().map(|a| w(&format!("--bfile panel --sum_stats1 {} --sum_stats2 gwas_t3b.txt {} --out_cond --out res", a, common))).collect(),
    });
    let (l1, l2) = (["gwas_t2a.txt", "gwas_t3a.txt"], ["gwas_t2b.txt", "gwas_t3b.txt", "gwas_t0.txt"]);
    let mut pairs = Vec::new();
    for a in &l1 {
        for b in &l2 {
            pairs.push(w(&format!("--bfile panel --sum_stats1 {} --sum_stats2 {} {}{} --out res", a, b, common, oc)));
        }
    }
    v.push(Shape {
        name: "n_by_m",
        extra: vec![("l1.txt", l1.join("\n").into_bytes()), ("l2.txt", (l2.join("\n") + "\n").into_bytes())],
        batch: w(&format!("--bfile panel --sum_stats1_list l1.txt --sum_stats2_list l2.txt {}{} --out res", common, oc)),
        pairs,
    });
    // files, then a list for the same data set: the list adds to the files (not a repeat)
    let b3 = ["gwas_t3b.txt", "gwas_t2b.txt", "gwas_t0.txt"];
    v.push(Shape {
        name: "files_then_list",
        extra: vec![("l2.txt", b"gwas_t0.txt\n".to_vec())],
        batch: w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt gwas_t2b.txt --sum_stats2_list l2.txt {}{} --out res", common, oc)),
        pairs: b3.iter().map(|b| w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 {} {}{} --out res", b, common, oc))).collect(),
    });
    // a table: options per row, two panels, a list cell and an @file cell
    let table = "sum_stats1\tsum_stats2\tbfile\tout\tp_cutoff1\tn1\tchr\n\
gwas_t3a.txt\tgwas_t3b.txt\t\tr1\t\t\t\n\
gwas_t2a.txt\tgwas_t2b.txt\tpanel\tr1\t1e-5\t\t\n\
gwas_t3a.txt\tgwas_t0.txt,gwas_t2b.txt\tpanel\tr2\t\t5000\t\n\
gwas_tcoll_x.txt\t@x2.txt\tpanel_x\tr3\t\t\t\n";
    let pairs = vec![
        w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt {}{} --out r1", common, oc)),
        w(&format!("--bfile panel --sum_stats1 gwas_t2a.txt --sum_stats2 gwas_t2b.txt --p_cutoff1 1e-5 {}{} --out r1", common, oc)),
        w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t0.txt --n1 5000 {}{} --out r2", common, oc)),
        w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t2b.txt --n1 5000 {}{} --out r2", common, oc)),
        w(&format!("--bfile panel_x --sum_stats1 gwas_tcoll_x.txt --sum_stats2 gwas_t2b_x.txt {}{} --out r3", common, oc)),
        w(&format!("--bfile panel_x --sum_stats1 gwas_tcoll_x.txt --sum_stats2 gwas_t2a_x.txt {}{} --out r3", common, oc)),
    ];
    v.push(Shape {
        name: "table",
        extra: vec![("jobs.tsv", table.as_bytes().to_vec()), ("x2.txt", b"gwas_t2b_x.txt\ngwas_t2a_x.txt\n".to_vec())],
        batch: w(&format!("--bfile panel --batch jobs.tsv {}{} --out res", common, oc)),
        pairs,
    });
    // a table without some columns: each absent column takes the command line's value (the
    // held-out review's call c0941 is the first)
    let pair = |a: &str, b: &str, more: &str| w(&format!("--bfile panel --sum_stats1 {} --sum_stats2 {} {}{}{}", a, b, common, oc, more));
    v.push(Shape {
        name: "table_cli_sum_stats1",
        extra: vec![("jobs.tsv", b"sum_stats2\tout\ngwas_t3b.txt\tr1\ngwas_t0.txt\tr2\n".to_vec())],
        batch: w(&format!("--bfile panel --sum_stats1 gwas_t3a.txt --batch jobs.tsv {}{} --out res", common, oc)),
        pairs: vec![pair("gwas_t3a.txt", "gwas_t3b.txt", " --out r1"), pair("gwas_t3a.txt", "gwas_t0.txt", " --out r2")],
    });
    v.push(Shape {
        name: "table_cli_sum_stats2",
        extra: vec![("jobs.tsv", b"sum_stats1\ngwas_t3a.txt\ngwas_t2a.txt\n".to_vec())],
        batch: w(&format!("--bfile panel --sum_stats2 gwas_t3b.txt --batch jobs.tsv {}{} --out res", common, oc)),
        pairs: vec![pair("gwas_t3a.txt", "gwas_t3b.txt", " --out res"), pair("gwas_t2a.txt", "gwas_t3b.txt", " --out res")],
    });
    v.push(Shape {
        name: "table_cli_options",
        extra: vec![("jobs.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\ngwas_t2a.txt\tgwas_t2b.txt\n".to_vec())],
        batch: w(&format!("--batch jobs.tsv --bfile panel --n1 5000 --p_cutoff2 1e-5 {}{} --out res", common, oc)),
        pairs: vec![pair("gwas_t3a.txt", "gwas_t3b.txt", " --n1 5000 --p_cutoff2 1e-5 --out res"), pair("gwas_t2a.txt", "gwas_t2b.txt", " --n1 5000 --p_cutoff2 1e-5 --out res")],
    });
    v.push(Shape {
        name: "table_cli_both_files",
        extra: vec![("jobs.tsv", b"out\tp_cutoff1\nr1\t\nr2\t1e-5\n".to_vec())],
        batch: w(&format!("--bfile panel --sum_stats1 gwas_t2a.txt --sum_stats2 gwas_t2b.txt --batch jobs.tsv {}{} --out res", common, oc)),
        pairs: vec![pair("gwas_t2a.txt", "gwas_t2b.txt", " --out r1"), pair("gwas_t2a.txt", "gwas_t2b.txt", " --p_cutoff1 1e-5 --out r2")],
    });
    v
}

fn work(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("pwcoco_batch_{}_{}", std::process::id(), tag));
    fs::create_dir_all(&d).unwrap();
    d
}

/// The two-file runs of `pairs` one after the other in one folder.
fn reference(work: &Path, tag: &str, extra: &[(&str, &[u8])], pairs: &[Vec<String>], exact: bool, prior: Option<(&str, &[u8])>) -> BTreeMap<String, Vec<u8>> {
    let d = folder(work, tag, extra);
    if let Some((n, b)) = prior {
        fs::write(d.join(n), b).unwrap();
    }
    for p in pairs {
        let mut a = p.clone();
        a.extend(w("--threads 1 --log log"));
        if exact {
            a.push("--exact".into());
        }
        let o = run(&d, &a, &[]);
        assert!(code(&o) == 0, "two-file run {:?} failed: {}", a, err(&o));
    }
    let r = results(&d);
    let _ = fs::remove_dir_all(&d);
    r
}

fn diff(a: &BTreeMap<String, Vec<u8>>, b: &BTreeMap<String, Vec<u8>>) -> Vec<String> {
    let names: std::collections::BTreeSet<&String> = a.keys().chain(b.keys()).collect();
    names.into_iter().filter(|k| a.get(*k) != b.get(*k)).cloned().collect()
}

#[test]
fn batch_equals_two_file_runs() {
    let work = work("shapes");
    let mut bad = Vec::new();
    let mut compared = 0;
    // docs/results/batch_vs_twofile.tsv (PWCOCO_RESULTS_DIR): one row per pair compared
    let mut table = String::from("mode\tthreads\tshape\tpair\tsum_stats1\tsum_stats2\tresult\n");
    for exact in [false, true] {
        for s in shapes(!exact) {
            let extra: Vec<(&str, &[u8])> = s.extra.iter().map(|(n, b)| (*n, b.as_slice())).collect();
            let want = reference(&work, &format!("{}_ref", s.name), &extra, &s.pairs, exact, None);
            assert!(!want.is_empty());
            for threads in [1, 2, 8] {
                let d = folder(&work, &format!("{}_t{}", s.name, threads), &extra);
                let mut a = s.batch.clone();
                a.extend(["--threads".into(), threads.to_string(), "--log".into(), "log".into()]);
                if exact {
                    a.push("--exact".into());
                }
                let o = run(&d, &a, &[]);
                let got = results(&d);
                let summary = fs::read_to_string(d.join("res.batch.tsv")).unwrap_or_default();
                let mode = if exact { "--exact" } else { "default" };
                let tag = format!("{} {} threads {}", s.name, mode, threads);
                let ok = if code(&o) != 0 {
                    bad.push(format!("{}: exit {}: {}", tag, code(&o), err(&o)));
                    false
                } else if got != want {
                    bad.push(format!("{}: files differ from the two-file runs: {:?}", tag, diff(&got, &want)));
                    false
                } else if summary.lines().count() != s.pairs.len() + 1 || summary.lines().skip(1).any(|l| l.split('\t').nth(7) != Some("ok")) {
                    bad.push(format!("{}: summary {:?}", tag, summary));
                    false
                } else {
                    compared += s.pairs.len();
                    true
                };
                for (k, p) in s.pairs.iter().enumerate() {
                    let arg = |n: &str| p.iter().position(|x| x == n).map(|i| p[i + 1].clone()).unwrap_or_default();
                    table.push_str(&format!("{}\t{}\t{}\t{}\t{}\t{}\t{}\n", mode, threads, s.name, k + 1, arg("--sum_stats1"), arg("--sum_stats2"), if ok { "identical" } else { "differs" }));
                }
                let _ = fs::remove_dir_all(&d);
            }
        }
    }
    let _ = fs::remove_dir_all(&work);
    if let Ok(d) = std::env::var("PWCOCO_RESULTS_DIR") {
        fs::create_dir_all(&d).unwrap();
        fs::write(Path::new(&d).join("batch_vs_twofile.tsv"), &table).unwrap();
    }
    for b in &bad {
        eprintln!("FAIL {}", b);
    }
    eprintln!("batch shapes: {} pairs compared byte for byte (2 modes x 3 thread counts)", compared);
    assert!(bad.is_empty());
}

/// One failure path: the batch's arguments, files, expected exit status and a piece of its message.
struct Fail {
    name: &'static str,
    extra: Vec<(&'static str, Vec<u8>)>,
    args: &'static str,
    exit: i32,
    message: &'static str,
    /// the two-file runs whose files the batch must leave (in order); None: no result file at all
    pairs: Option<Vec<&'static str>>,
    env: Vec<(&'static str, &'static str)>,
}

#[test]
fn batch_failure_paths() {
    let work = work("fail");
    let p = "--bfile panel --init_h4 100 --out res";
    let pair = |a: &str, b: &str| -> String { format!("--bfile panel --init_h4 100 --out res --sum_stats1 {} --sum_stats2 {}", a, b) };
    let leak = |s: String| -> &'static str { Box::leak(s.into_boxed_str()) };
    let cases = vec![
        Fail { name: "empty_table", extra: vec![("t.tsv", b"".to_vec())], args: "--batch t.tsv", exit: 2, message: "the table is empty", pairs: None, env: vec![] },
        Fail { name: "header_only", extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\n".to_vec())], args: "--batch t.tsv", exit: 2, message: "has a header but no job", pairs: None, env: vec![] },
        Fail { name: "unknown_column", extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\tfoo\ngwas_t3a.txt\tgwas_t3b.txt\tx\n".to_vec())], args: "--batch t.tsv", exit: 2, message: "unknown column", pairs: None, env: vec![] },
        Fail {
            name: "missing_file_row",
            extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\nnot_there.txt\tgwas_t3b.txt\ngwas_t2a.txt\tgwas_t2b.txt\n".to_vec())],
            args: "--batch t.tsv",
            exit: 1,
            message: "1 of 3 pairs failed",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("gwas_t2a.txt", "gwas_t2b.txt"))]),
            env: vec![],
        },
        Fail {
            name: "stop_on_error",
            extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\nnot_there.txt\tgwas_t3b.txt\ngwas_t2a.txt\tgwas_t2b.txt\n".to_vec())],
            args: "--batch t.tsv --batch-stop-on-error",
            exit: 4,
            message: "not_there.txt",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt"))]),
            env: vec![],
        },
        Fail { name: "table_no_sum_stats1_anywhere", extra: vec![("t.tsv", b"sum_stats2\ngwas_t3b.txt\n".to_vec())], args: "--batch t.tsv", exit: 2, message: "no sum_stats1 (neither in the table nor --sum_stats1", pairs: None, env: vec![] },
        Fail { name: "repeated_sum_stats1", extra: vec![], args: "--sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --sum_stats1 gwas_t2a.txt", exit: 2, message: "--sum_stats1 is given more than once", pairs: None, env: vec![] },
        Fail { name: "repeated_sum_stats2_after_several", extra: vec![], args: "--sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt gwas_t0.txt --sum_stats2 gwas_t2b.txt", exit: 2, message: "--sum_stats2 is given more than once", pairs: None, env: vec![] },
        Fail { name: "repeated_sum_stats1_after_several", extra: vec![], args: "--sum_stats1 gwas_t3a.txt gwas_t2a.txt --sum_stats1 gwas_t1a.txt --sum_stats2 gwas_t3b.txt", exit: 2, message: "--sum_stats1 is given more than once", pairs: None, env: vec![] },
        Fail { name: "repeated_phen2_file_after_several", extra: vec![], args: "--sum_stats1 gwas_t3a.txt --phen2_file gwas_t3b.txt gwas_t0.txt --sum_stats2 gwas_t2b.txt", exit: 2, message: "--sum_stats2 is given more than once", pairs: None, env: vec![] },
        Fail { name: "repeated_batch", extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\n".to_vec())], args: "--batch t.tsv --batch t.tsv", exit: 2, message: "--batch is given more than once", pairs: None, env: vec![] },
        Fail {
            // the held-out review's calls c0942 and c0943: a data set that cannot be read
            name: "missing_file_list",
            extra: vec![],
            args: "--sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt not_there.txt gwas_t0.txt",
            exit: 1,
            message: "1 of 3 pairs failed",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("gwas_t3a.txt", "gwas_t0.txt"))]),
            env: vec![],
        },
        Fail { name: "duplicate_rows", extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\ngwas_t3a.txt\tgwas_t3b.txt\n".to_vec())], args: "--batch t.tsv", exit: 2, message: "the same pair", pairs: None, env: vec![] },
        Fail {
            name: "same_file_two_names",
            extra: vec![("copy/gwas_t3a.txt", fs::read(here().join("data/gwas_t3a.txt")).unwrap()), ("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\ncopy_a.txt\tgwas_t3b.txt\n".to_vec()), ("copy_a.txt", fs::read(here().join("data/gwas_t3a.txt")).unwrap())],
            args: "--batch t.tsv",
            exit: 0,
            message: "",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("copy_a.txt", "gwas_t3b.txt"))]),
            env: vec![],
        },
        Fail {
            name: "same_name_two_files",
            extra: vec![("copy/gwas_t3a.txt", fs::read(here().join("data/gwas_t2a.txt")).unwrap()), ("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\ncopy/gwas_t3a.txt\tgwas_t3b.txt\n".to_vec())],
            args: "--batch t.tsv",
            exit: 2,
            message: "different",
            pairs: None,
            env: vec![],
        },
        Fail {
            name: "both_sides",
            extra: vec![("l.txt", b"gwas_t3a.txt\ngwas_t3b.txt\n".to_vec())],
            args: "--sum_stats1_list l.txt --sum_stats2_list l.txt",
            exit: 0,
            message: "",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3a.txt")), leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("gwas_t3b.txt", "gwas_t3a.txt")), leak(pair("gwas_t3b.txt", "gwas_t3b.txt"))]),
            env: vec![],
        },
        Fail {
            name: "role_change",
            extra: vec![("t.tsv", b"sum_stats1\tsum_stats2\ngwas_t3a.txt\tgwas_t3b.txt\ngwas_t3b.txt\tgwas_t3a.txt\n".to_vec())],
            args: "--batch t.tsv",
            exit: 0,
            message: "",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("gwas_t3b.txt", "gwas_t3a.txt"))]),
            env: vec![],
        },
        Fail { name: "unwritable_out", extra: vec![], args: "--sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt gwas_t0.txt --out no_such_dir/res", exit: 8, message: "no output file can be written there", pairs: None, env: vec![] },
        Fail {
            name: "list_blank_crlf",
            extra: vec![("l.txt", b"\r\ngwas_t3b.txt\r\n\r\n  \ngwas_t0.txt\r\n".to_vec())],
            args: "--sum_stats1 gwas_t3a.txt --sum_stats2_list l.txt",
            exit: 0,
            message: "",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("gwas_t3a.txt", "gwas_t0.txt"))]),
            env: vec![],
        },
        Fail {
            name: "table_bom_crlf",
            extra: vec![("t.tsv", b"\xef\xbb\xbfsum_stats1\tsum_stats2\r\ngwas_t3a.txt\tgwas_t3b.txt\r\ngwas_t2a.txt\tgwas_t2b.txt\r\n".to_vec())],
            args: "--batch t.tsv",
            exit: 0,
            message: "",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt")), leak(pair("gwas_t2a.txt", "gwas_t2b.txt"))]),
            env: vec![],
        },
        Fail {
            name: "relative_to_table",
            extra: vec![("sub/t.tsv", b"sum_stats1\tsum_stats2\n../gwas_t3a.txt\t../gwas_t3b.txt\n".to_vec())],
            args: "--batch sub/t.tsv",
            exit: 0,
            message: "",
            pairs: Some(vec![leak(pair("gwas_t3a.txt", "gwas_t3b.txt"))]),
            env: vec![],
        },
    ];
    let mut bad = Vec::new();
    for c in &cases {
        let extra: Vec<(&str, &[u8])> = c.extra.iter().map(|(n, b)| (*n, b.as_slice())).collect();
        let d = folder(&work, c.name, &extra);
        let mut a = if c.args.contains("--out ") { w(p.trim_end_matches(" --out res")) } else { w(p) };
        a.extend(w(c.args));
        a.extend(w("--threads 4 --log log"));
        let o = run(&d, &a, &c.env.iter().map(|(k, v)| (*k, *v)).collect::<Vec<_>>());
        let e = err(&o);
        if code(&o) != c.exit {
            bad.push(format!("{}: exit {} (want {}): {}", c.name, code(&o), c.exit, e));
        }
        if !c.message.is_empty() && !e.contains(c.message) && !fs::read_to_string(d.join("log.txt")).unwrap_or_default().contains(c.message) {
            bad.push(format!("{}: message lacks {:?}: {}", c.name, c.message, e));
        }
        let got = results(&d);
        match &c.pairs {
            None => {
                if !got.is_empty() {
                    bad.push(format!("{}: files written: {:?}", c.name, got.keys().collect::<Vec<_>>()));
                }
            }
            Some(ps) => {
                let ps: Vec<Vec<String>> = ps.iter().map(|x| w(x)).collect();
                let want = reference(&work, &format!("{}_ref", c.name), &extra, &ps, false, None);
                if got != want {
                    bad.push(format!("{}: files differ from the two-file runs: {:?}", c.name, diff(&got, &want)));
                }
            }
        }
        if d.join("res.coloc.part").exists() {
            bad.push(format!("{}: res.coloc.part left", c.name));
        }
        let _ = fs::remove_dir_all(&d);
    }

    // killed in the middle: the existing .coloc is untouched, the rows are in .coloc.part; a rerun
    // appends to the existing file as two-file runs do
    let prior = fs::read(here().join("data/prior.coloc")).unwrap();
    let d = folder(&work, "killed", &[]);
    fs::write(d.join("res.coloc"), &prior).unwrap();
    let a = w(&format!("{} --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt gwas_t2b.txt gwas_t0.txt --threads 2 --log log", p));
    let o = run(&d, &a, &[("PWCOCO_FAST_TEST_ABORT_AFTER", "1")]);
    if o.status.success() || fs::read(d.join("res.coloc")).unwrap() != prior || !d.join("res.coloc.part").exists() {
        bad.push(format!("killed: exit {:?}, res.coloc changed or no .part", o.status.code()));
    }
    let o = run(&d, &a, &[]);
    let got = results(&d);
    let ps: Vec<Vec<String>> = ["gwas_t3b.txt", "gwas_t2b.txt", "gwas_t0.txt"].iter().map(|b| w(&pair("gwas_t3a.txt", b))).collect();
    let want = reference(&work, "killed_ref", &[], &ps, false, Some(("res.coloc", &prior)));
    if code(&o) != 0 || got != want || d.join("res.coloc.part").exists() {
        bad.push(format!("killed then rerun: exit {}, differs {:?}", code(&o), diff(&got, &want)));
    }
    let _ = fs::remove_dir_all(&work);
    for b in &bad {
        eprintln!("FAIL {}", b);
    }
    eprintln!("batch failure paths: {} cases + kill, {} problems", cases.len(), bad.len());
    assert!(bad.is_empty());
}

/// In --exact, data set 1's `.cojo` files depend on the partner (bug 2): two partners that leave
/// different alleles under one out are refused before anything runs, with the advice.
#[test]
fn batch_exact_cojo_clash() {
    let work = work("clash");
    let d = folder(&work, "clash", &[]);
    let a = w("--bfile panel --init_h4 100 --out res --out_cond --exact --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt al_mismatch.txt --log log");
    let o = run(&d, &a, &[]);
    let e = err(&o);
    let files = results(&d);
    let _ = fs::remove_dir_all(&work);
    assert_eq!(code(&o), 2, "{}", e);
    assert!(e.contains("give them different out"), "{}", e);
    assert!(files.is_empty(), "{:?}", files.keys().collect::<Vec<_>>());
}

/// Memory follows the jobs still to run: a batch of 4 regions x 8 data sets (copies of the bundled
/// inputs under new names; each region its own copy of the panel and of data set 1), the rows of
/// the table interleaved region by region, holds only a few data sets, panels and preparations at
/// once (`PWCOCO_FAST_TEST_LIVE`), not all 36, 4 and 36; and its files are those of the two-file
/// runs in the order of the table. Fails if what is held grows with the number of jobs.
#[test]
fn batch_memory_follows_the_jobs() {
    let work = work("live");
    let (regions, per) = (4usize, 8usize);
    let data = |n: &str| fs::read(here().join("data").join(n)).unwrap();
    let src = ["gwas_t3b.txt", "gwas_t2b.txt", "gwas_t0.txt", "gwas_t6a.txt"];
    let mut extra: Vec<(String, Vec<u8>)> = Vec::new();
    let mut table = String::from("sum_stats1\tsum_stats2\tbfile\n");
    let mut pairs = Vec::new();
    for r in 0..regions {
        for ext in ["bed", "bim", "fam"] {
            extra.push((format!("p{r}.{ext}"), data(&format!("panel.{ext}"))));
        }
        extra.push((format!("r{r}_gwas.txt"), data("gwas_t3a.txt")));
        for k in 0..per {
            extra.push((format!("r{r}_d{k}.txt"), data(src[k % src.len()])));
        }
    }
    for k in 0..per {
        for r in 0..regions {
            table.push_str(&format!("r{r}_gwas.txt\tr{r}_d{k}.txt\tp{r}\n"));
            pairs.push(w(&format!("--bfile p{r} --sum_stats1 r{r}_gwas.txt --sum_stats2 r{r}_d{k}.txt --init_h4 100 --out res")));
        }
    }
    extra.push(("jobs.tsv".into(), table.into_bytes()));
    let extra: Vec<(&str, &[u8])> = extra.iter().map(|(n, b)| (n.as_str(), b.as_slice())).collect();
    let mut bad = Vec::new();
    for threads in [1usize, 2, 4] {
        let d = folder(&work, &format!("live{threads}"), &extra);
        let a = w(&format!("--batch jobs.tsv --init_h4 100 --out res --log log --threads {threads}"));
        let o = run(&d, &a, &[("PWCOCO_FAST_TEST_LIVE", "1")]);
        let e = err(&o);
        if code(&o) != 0 {
            bad.push(format!("{threads} threads: exit {}: {e}", code(&o)));
            continue;
        }
        let line = e.lines().find(|l| l.contains("most held at once")).unwrap_or("");
        let n: Vec<usize> = line.split(|c: char| !c.is_ascii_digit()).filter_map(|x| x.parse().ok()).collect();
        let t = threads;
        if n.len() != 3 || n[0] > 2 * t + 2 || n[1] > t + 1 || n[2] > 2 * t + 2 {
            bad.push(format!("{threads} threads: {line:?} (at most {} data sets, {} panels, {} preparations)", 2 * t + 2, t + 1, 2 * t + 2));
        }
        let got = results(&d);
        if threads == 1 {
            let want = reference(&work, "live_ref", &extra, &pairs, false, None);
            if got != want {
                bad.push(format!("files differ from the two-file runs: {:?}", diff(&got, &want)));
            }
        }
        if fs::read_dir(&d).unwrap().any(|e| e.unwrap().file_name().to_string_lossy().ends_with(".part")) {
            bad.push(format!("{threads} threads: a .part file left"));
        }
        eprintln!("{threads} threads: {line}");
    }
    let _ = fs::remove_dir_all(&work);
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}
