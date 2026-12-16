// SPDX-License-Identifier: GPL-3.0-or-later
//! The command line: PWCoCo 1.1.1's options, plus `--exact`, `--exact-members CS1,CS2,V1,V2`,
//! `--no-fix N,...`, and the batch mode (several files after `--sum_stats1` / `--sum_stats2`,
//! `--sum_stats1_list`, `--sum_stats2_list`, `--batch TABLE`, `--batch-stop-on-error`), and
//! `pwcoco_fast selftest` (src/selftest.rs).
use pwcoco_fast::batch;
use pwcoco_fast::fix;
use pwcoco_fast::out;
use pwcoco_fast::run::{open_log, parse, run, Members};
use pwcoco_fast::util::{bytes_of_os, Stop, EXIT_STOP, EXIT_USAGE, EXIT_WRITE};
mod selftest;
mod selftest_cases;

fn members(v: &[u8]) -> Option<Members> {
    let f: Vec<&[u8]> = v.split(|&c| c == b',').collect();
    if f.len() != 4 || f.iter().any(|x| *x != b"0" && *x != b"1") {
        return None;
    }
    let b = |x: &[u8]| x == b"1";
    Some(Members { cs1: b(f[0]), cs2: b(f[1]), v1: b(f[2]), v2: b(f[3]) })
}

fn stopped(s: Stop) -> i32 {
    out::flush();
    if s.code == EXIT_STOP {
        eprintln!("pwcoco_fast --exact: stopped where PWCoCo 1.1.1 crashes or its result is undefined ({}): {}", s.at, s.cause);
    } else {
        if !s.at.is_empty() {
            out::critical(format!("{} ({})", s.cause, s.at).into_bytes());
            out::flush();
            eprintln!("pwcoco_fast: error: a state PWCoCo 1.1.1 leaves undefined and no correction covers ({}): {}", s.at, s.cause);
        } else {
            out::critical(s.cause.clone().into_bytes());
            out::flush();
            eprintln!("pwcoco_fast: error: {}", s.cause);
        }
    }
    s.code
}

fn usage(m: &str) -> ! {
    eprintln!("pwcoco_fast: error: {}", m);
    std::process::exit(EXIT_USAGE);
}

fn is_value(a: &[u8]) -> bool { !(a.starts_with(b"--") && a.len() > 2) }

fn main() {
    let raw: Vec<Vec<u8>> = std::env::args_os().map(|a| bytes_of_os(&a)).collect();
    if raw.len() == 2 && raw[1] == b"selftest" {
        std::process::exit(selftest::run());
    }
    let mut args: Vec<Vec<u8>> = Vec::new();
    let mut exact = false;
    let mut mem: Option<Members> = None;
    let mut no_fix: Vec<fix::Fix> = Vec::new();
    let mut no_fix_other: Vec<u32> = Vec::new();
    let mut table: Option<Vec<u8>> = None;
    let mut stop_on_error = false;
    let (mut s1, mut s2): (Vec<Vec<u8>>, Vec<Vec<u8>>) = (Vec::new(), Vec::new());
    let (mut l1, mut l2): (Vec<Vec<u8>>, Vec<Vec<u8>>) = (Vec::new(), Vec::new());
    // `--sum_stats1 A --sum_stats1 B` is not a batch: the original takes the last value (`--exact`),
    // the default mode refuses it (run::parse_checked); several values after one option are
    let count = |names: [&[u8]; 2]| raw.iter().skip(1).filter(|a| names.contains(&a.as_slice())).count();
    let repeated1 = count([b"--sum_stats1", b"--phen1_file"]) > 1;
    let repeated2 = count([b"--sum_stats2", b"--phen2_file"]) > 1;
    let mut once: Vec<&[u8]> = Vec::new();
    let mut i = 0;
    while i < raw.len() {
        let a = raw[i].as_slice();
        if matches!(a, b"--exact-members" | b"--batch" | b"--sum_stats1_list" | b"--sum_stats2_list") {
            if once.contains(&a) {
                usage(&format!("{} is given more than once: give it once", String::from_utf8_lossy(a)));
            }
            once.push(a);
        }
        if i == 0 {
            args.push(raw[i].clone());
        } else if a == b"--exact" {
            exact = true;
        } else if a == b"--exact-members" {
            match raw.get(i + 1).and_then(|v| members(v)) {
                Some(m) => mem = Some(m),
                None => usage("--exact-members takes CS1,CS2,V1,V2, each 0 or 1"),
            }
            i += 1;
        } else if a == b"--no-fix" {
            match raw.get(i + 1).and_then(|v| fix::parse_list(v)) {
                Some((v, other)) => {
                    no_fix.extend(v);
                    no_fix_other.extend(other);
                }
                None => usage("--no-fix takes correction numbers separated by commas (docs/CORRECTIONS.md)"),
            }
            i += 1;
        } else if a == b"--batch" {
            match raw.get(i + 1) {
                Some(v) if is_value(v) => table = Some(v.clone()),
                _ => usage("--batch needs a table"),
            }
            i += 1;
        } else if a == b"--batch-stop-on-error" {
            stop_on_error = true;
        } else if a == b"--sum_stats1_list" || a == b"--sum_stats2_list" {
            match raw.get(i + 1) {
                Some(v) if is_value(v) => {
                    if a == b"--sum_stats1_list" {
                        l1.push(v.clone())
                    } else {
                        l2.push(v.clone())
                    }
                }
                _ => usage(&format!("{} needs a file", String::from_utf8_lossy(a))),
            }
            i += 1;
        } else if (a == b"--sum_stats1" || a == b"--phen1_file") && repeated1 || (a == b"--sum_stats2" || a == b"--phen2_file") && repeated2 {
            // repeated: every word goes to the original's option loop, which keeps the last value
            args.push(raw[i].clone());
            if let Some(v) = raw.get(i + 1) {
                if a == b"--sum_stats1" || a == b"--phen1_file" {
                    s1 = vec![v.clone()];
                } else {
                    s2 = vec![v.clone()];
                }
            }
        } else if a == b"--sum_stats1" || a == b"--phen1_file" || a == b"--sum_stats2" || a == b"--phen2_file" {
            // the first value goes to the original's option loop; more values make a batch
            args.push(raw[i].clone());
            let one = a == b"--sum_stats1" || a == b"--phen1_file";
            let mut k = i + 1;
            while k < raw.len() && is_value(&raw[k]) {
                if k == i + 1 {
                    args.push(raw[k].clone());
                }
                if one {
                    s1.push(raw[k].clone());
                } else {
                    s2.push(raw[k].clone());
                }
                k += 1;
            }
            i = k - 1;
        } else {
            args.push(raw[i].clone());
        }
        i += 1;
    }
    if exact {
        fix::set_exact();
    } else {
        if mem.is_some() {
            usage("--exact-members is valid with --exact only (the default mode sets both data sets' members from --cond_ssize and --verbose)");
        }
        for f in &no_fix {
            fix::turn_off(*f);
        }
        // the default mode's methods are cojo_fast's and coloc_fast's (src/combined.rs)
        pwcoco_fast::combined::set(true);
        for n in &no_fix_other {
            let why = match n {
                3 | 4 | 6 => "it is part of the default mode's methods (cojo_fast and coloc_fast) and cannot be turned off",
                1 | 2 => "it holds by construction in the default mode (cojo_fast and coloc_fast) and cannot be turned off",
                _ => "it belonged to the port of PWCoCo's selection, which the default mode no longer runs",
            };
            out::note_line(format!("Note: --no-fix {}: ignored, {}; --exact gives PWCoCo's behaviour", n, why).as_bytes());
        }
    }
    let batch_mode = table.is_some() || s1.len() > 1 || s2.len() > 1 || !l1.is_empty() || !l2.is_empty();
    let code = match parse(&args) {
        Err(s) => stopped(s),
        Ok(o) => {
            let m = mem.unwrap_or(Members { cs1: o.cond_ssize, cs2: o.cond_ssize, v1: o.verbose, v2: o.verbose });
            let res = if batch_mode {
                let begin = std::time::Instant::now();
                (|| {
                    open_log(&o)?;
                    let mut a = s1.clone();
                    for l in &l1 {
                        a.extend(batch::read_list(l)?);
                    }
                    let mut b = s2.clone();
                    for l in &l2 {
                        b.extend(batch::read_list(l)?);
                    }
                    let jobs = match &table {
                        Some(t) => batch::jobs_of_table(&o, t, &a, &b)?,
                        None => {
                            if a.is_empty() || b.is_empty() {
                                return pwcoco_fast::util::fail(EXIT_USAGE, "the batch needs files for both --sum_stats1 and --sum_stats2 (or --batch)");
                            }
                            batch::jobs_of_lists(&o, &a, &b)
                        }
                    };
                    batch::run_batch(&o, jobs, m, stop_on_error, begin)
                })()
            } else {
                run(&o, &|_| m, exact)
            };
            match res {
                Ok(c) => {
                    out::flush();
                    c
                }
                Err(s) => stopped(s),
            }
        }
    };
    // an output file (results, log) that could not be written completely: exit status 8, unless
    // the run already ends with another error
    let code = match out::finish_writes() {
        Some(e) => {
            let prefix = if exact { "pwcoco_fast --exact: error: " } else { "pwcoco_fast: error: " };
            eprintln!("{}an output file could not be written completely: {}", prefix, e);
            if code == 0 {
                EXIT_WRITE
            } else {
                code
            }
        }
        None => code,
    };
    pwcoco_fast::stages::report();
    std::process::exit(code);
}
