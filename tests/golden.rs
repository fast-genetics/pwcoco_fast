// SPDX-License-Identifier: GPL-3.0-or-later
//! The answer key: every case of tests/cases.tsv run with `--exact` against tests/expected (and,
//! when they exist, the per-object member cases of tests/cases_members.tsv against
//! tests/expected_members). A case passes when every file, both streams (after the key's
//! normalisation, tests/make_golden.py) and the exit status are those of build A, or when it is
//! listed in tests/exact_stops.tsv and `--exact` stops (status 3).
//!
//! The run directory of a case is made as make_golden.py makes it. Environment: PWCOCO_GOLDEN_ONLY
//! (a substring of the case ids to run), PWCOCO_GOLDEN_REPORT (a file for the table of results),
//! PWCOCO_RESULTS_DIR (a folder for the tables of docs/results).
use flate2::read::GzDecoder;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};

const STOP_STATUS: &str = "3";

#[derive(Clone)]
struct Case {
    id: String,
    class: String,
    args: String,
    prelude: String,
    extra: Vec<String>,
    /// where its expected outputs are: (manifest key, case id there)
    expect: Expect,
}

#[derive(Clone)]
enum Expect {
    Key(usize, String),
    /// same output as this other run of the port (a member setting build A reaches with flags)
    SameAsPort(Vec<String>),
}

fn here() -> PathBuf { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests") }

/// tests/data/MAKE.txt lists the SHA-256 of every file of tests/data (top level): each must be
/// there with that content, and no other file may be there; every folder of FOLDERS.txt must exist.
fn data_problems(data: &Path) -> Vec<String> {
    let mut v = Vec::new();
    let make = fs::read_to_string(data.join("MAKE.txt")).unwrap_or_default();
    let mut listed = BTreeSet::new();
    for l in make.lines().skip(1) {
        if let Some((h, name)) = l.split_once("  ") {
            listed.insert(name.to_string());
            match fs::read(data.join(name)) {
                Ok(b) if sha(&b) == h => {}
                Ok(_) => v.push(format!("data file {} differs from its SHA-256 in MAKE.txt", name)),
                Err(_) => v.push(format!("data file {} is missing", name)),
            }
        }
    }
    for e in fs::read_dir(data).unwrap() {
        let e = e.unwrap();
        let n = e.file_name().to_string_lossy().into_owned();
        if e.file_type().unwrap().is_file() && n != "MAKE.txt" && !listed.contains(&n) {
            v.push(format!("data file {} is not listed in MAKE.txt", n));
        }
    }
    for f in fs::read_to_string(data.join("FOLDERS.txt")).unwrap_or_default().split_whitespace() {
        if !data.join(f).is_dir() {
            v.push(format!("data folder {} is missing", f));
        }
    }
    v
}

/// PWCOCO_RESULTS_DIR: the folder for the result tables of docs/results (only with the whole
/// suite, not with PWCOCO_GOLDEN_ONLY).
fn results_dir() -> Option<PathBuf> {
    if std::env::var("PWCOCO_GOLDEN_ONLY").is_ok() {
        return None;
    }
    std::env::var("PWCOCO_RESULTS_DIR").ok().map(|d| {
        fs::create_dir_all(&d).unwrap();
        PathBuf::from(d)
    })
}

/// POSIX shell words (shlex.split).
fn shlex(s: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut cur = String::new();
    let mut have = false;
    let mut it = s.chars().peekable();
    while let Some(c) = it.next() {
        match c {
            ' ' | '\t' | '\n' => {
                if have {
                    out.push(std::mem::take(&mut cur));
                    have = false;
                }
            }
            '\'' => {
                have = true;
                for d in it.by_ref() {
                    if d == '\'' {
                        break;
                    }
                    cur.push(d);
                }
            }
            '"' => {
                have = true;
                while let Some(d) = it.next() {
                    if d == '"' {
                        break;
                    }
                    if d == '\\' {
                        if let Some(&e) = it.peek() {
                            if matches!(e, '"' | '\\' | '$' | '`' | '\n') {
                                cur.push(e);
                                it.next();
                                continue;
                            }
                        }
                    }
                    cur.push(d);
                }
            }
            '\\' => {
                have = true;
                if let Some(d) = it.next() {
                    cur.push(d);
                }
            }
            _ => {
                have = true;
                cur.push(c);
            }
        }
    }
    if have {
        out.push(cur);
    }
    out
}

fn fixed_mode(class: &str) -> bool { class == "failure" || class == "threads" }

fn build_command(args: &str, class: &str) -> Vec<String> {
    let mut t = shlex(args);
    if !fixed_mode(class) {
        let mut i = 0;
        while i < t.len() {
            if t[i] == "--threads" {
                let e = (i + 2).min(t.len());
                t.drain(i..e);
            } else {
                i += 1;
            }
        }
        if !t.iter().any(|x| x == "--out") {
            t.extend(["--out".to_string(), "res".to_string()]);
        }
        if !t.iter().any(|x| x == "--log") {
            t.extend(["--log".to_string(), "log".to_string()]);
        }
        t.extend(["--threads".to_string(), "1".to_string()]);
    }
    t
}

fn copytree(src: &Path, dst: &Path) {
    fs::create_dir_all(dst).unwrap();
    // shutil.copytree: in the order the source directory gives its entries (the order of the
    // copies decides the order in which folder mode meets the files)
    for e in fs::read_dir(src).unwrap().map(|e| e.unwrap()) {
        let p = e.path();
        let d = dst.join(e.file_name());
        if e.file_type().unwrap().is_dir() {
            copytree(&p, &d);
        } else {
            fs::copy(&p, &d).unwrap();
        }
    }
}

fn make_run_dir(data: &Path, folders: &BTreeSet<String>, prelude: &str, run: &Path) {
    fs::create_dir_all(run).unwrap();
    let mut names: Vec<String> = fs::read_dir(data).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    for n in names {
        let src = data.join(&n);
        if folders.contains(&n) {
            copytree(&src, &run.join(&n));
        } else if n != "MAKE.txt" && n != "FOLDERS.txt" {
            #[cfg(unix)]
            std::os::unix::fs::symlink(&src, run.join(&n)).unwrap();
        }
    }
    let keep = run.join("fold_empty_a").join("KEEP_DIRECTORY_EMPTY");
    if keep.exists() {
        fs::remove_file(keep).unwrap();
    }
    for item in prelude.split(',').filter(|x| !x.is_empty()) {
        let (s, d) = item.split_once(':').unwrap();
        fs::copy(data.join(s), run.join(d)).unwrap();
    }
}

fn normalise(b: &[u8], threads: bool) -> Vec<u8> {
    let mut out = Vec::with_capacity(b.len());
    for line in b.split_inclusive(|&c| c == b'\n') {
        let mut l: &[u8] = line;
        // "[YYYY-MM-DD HH:MM:SS.mmm] " at the start of a line
        if l.len() >= 26 && l[0] == b'[' && l[24] == b']' && l[25] == b' ' {
            let p = &l[1..24];
            let shape = b"dddd-dd-dd dd:dd:dd.ddd";
            if p.iter().zip(shape.iter()).all(|(&c, &s)| if s == b'd' { c.is_ascii_digit() } else { c == s }) {
                l = &l[26..];
            }
        }
        let mut s = l.to_vec();
        s = replace_runtime(&s);
        if threads {
            s = replace_threads(&s);
        }
        out.extend_from_slice(&s);
    }
    out
}

fn find(h: &[u8], n: &[u8], from: usize) -> Option<usize> {
    if n.len() > h.len() {
        return None;
    }
    (from..=h.len() - n.len()).find(|&i| &h[i..i + n.len()] == n)
}

fn replace_runtime(s: &[u8]) -> Vec<u8> {
    let pre = b"Computational time: ";
    let mut out = Vec::new();
    let mut i = 0;
    while let Some(p) = find(s, pre, i) {
        let a = p + pre.len();
        let mut e = a;
        while e < s.len() && (s[e].is_ascii_digit() || b".e+-".contains(&s[e])) {
            e += 1;
        }
        if e > a && s[e..].starts_with(b" secs") {
            out.extend_from_slice(&s[i..a]);
            out.extend_from_slice(b"<TIME>");
            i = e;
        } else {
            out.extend_from_slice(&s[i..a]);
            i = a;
        }
    }
    out.extend_from_slice(&s[i..]);
    out
}

fn replace_num(s: &[u8], pre: &[u8], post: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    let mut i = 0;
    while let Some(p) = find(s, pre, i) {
        let a = p + pre.len();
        let mut e = a;
        if e < s.len() && s[e] == b'-' {
            e += 1;
        }
        let d0 = e;
        while e < s.len() && s[e].is_ascii_digit() {
            e += 1;
        }
        if e > d0 && s[e..].starts_with(post) {
            out.extend_from_slice(&s[i..a]);
            out.extend_from_slice(b"<T>");
            i = e;
        } else {
            out.extend_from_slice(&s[i..a]);
            i = a;
        }
    }
    out.extend_from_slice(&s[i..]);
    out
}

fn replace_threads(s: &[u8]) -> Vec<u8> {
    let s = replace_num(s, b"--threads ", b".");
    replace_num(&s, b"OpenMP will attempt to use up to ", b" threads")
}

type Outputs = BTreeMap<String, Vec<u8>>;

fn run_case(exe: &Path, data: &Path, folders: &BTreeSet<String>, work: &Path, c: &Case, extra: &[String]) -> Outputs { run_mode(exe, data, folders, work, c, extra, true, "") }

/// One run of a case: with `--exact` or in the default mode (`extra` added), in `work/<id><tag>`.
#[allow(clippy::too_many_arguments)]
fn run_mode(exe: &Path, data: &Path, folders: &BTreeSet<String>, work: &Path, c: &Case, extra: &[String], exact: bool, tag: &str) -> Outputs {
    let run = work.join(format!("{}{}", c.id, tag));
    if run.exists() {
        fs::remove_dir_all(&run).unwrap();
    }
    make_run_dir(data, folders, &c.prelude, &run);
    let before: BTreeSet<String> = fs::read_dir(&run).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
    let mut args = build_command(&c.args, &c.class);
    args.extend(extra.iter().cloned());
    if exact {
        args.push("--exact".into());
    }
    let o = Command::new(exe).args(&args).current_dir(&run).stdin(Stdio::null()).output().unwrap();
    let status = match o.status.code() {
        Some(c) => c.to_string(),
        None => {
            #[cfg(unix)]
            {
                use std::os::unix::process::ExitStatusExt;
                (128 + o.status.signal().unwrap_or(0)).to_string()
            }
            #[cfg(not(unix))]
            "signal".to_string()
        }
    };
    let thr = !fixed_mode(&c.class);
    let mut res = Outputs::new();
    res.insert("exit".into(), status.into_bytes());
    res.insert("stdout".into(), normalise(&o.stdout, thr));
    let err = normalise(&o.stderr, thr);
    if exact {
        // pwcoco_fast's own lines (an output that cannot be written, two files of one name, an
        // option without effect) are not the original's: kept apart, checked against
        // tests/exact_warnings.tsv
        let (mut keep, mut ours) = (Vec::new(), Vec::new());
        for l in err.split_inclusive(|&c| c == b'\n') {
            if l.starts_with(b"pwcoco_fast --exact: warning: ") || l.starts_with(b"pwcoco_fast --exact: error: an output file could not be written") {
                ours.extend_from_slice(l);
            } else {
                keep.extend_from_slice(l);
            }
        }
        res.insert("stderr".into(), keep);
        res.insert("ours".into(), ours);
    } else {
        res.insert("stderr".into(), err);
    }
    let mut stack = vec![run.clone()];
    while let Some(d) = stack.pop() {
        for e in fs::read_dir(&d).unwrap() {
            let e = e.unwrap();
            let p = e.path();
            let ft = e.file_type().unwrap();
            if ft.is_symlink() {
                continue;
            }
            if ft.is_dir() {
                stack.push(p);
                continue;
            }
            let rel = p.strip_prefix(&run).unwrap().to_string_lossy().into_owned();
            let top = rel.split('/').next().unwrap().to_string();
            if folders.contains(&top) && before.contains(&top) && rel.contains('/') {
                continue;
            }
            res.insert(format!("file:{}", rel), normalise(&fs::read(&p).unwrap(), thr));
        }
    }
    fs::remove_dir_all(&run).unwrap();
    res
}

struct Key {
    /// case -> (kind:name -> sha, or the status for exit)
    rows: HashMap<String, BTreeMap<String, String>>,
    blobs: Vec<PathBuf>,
}

fn read_manifest(dir: &Path) -> HashMap<String, BTreeMap<String, String>> {
    let mut m: HashMap<String, BTreeMap<String, String>> = HashMap::new();
    let p = dir.join("manifest.tsv");
    for l in fs::read_to_string(&p).unwrap().lines().skip(1) {
        let f: Vec<&str> = l.split('\t').collect();
        if f.len() < 4 {
            continue;
        }
        let k = match f[1] {
            "exit" => "exit".to_string(),
            "file" => format!("file:{}", f[2]),
            k => k.to_string(),
        };
        m.entry(f[0].to_string()).or_default().insert(k, f[3].to_string());
    }
    m
}

fn blob(keys: &[Key], sha: &str) -> Option<Vec<u8>> {
    for k in keys {
        for d in &k.blobs {
            let p = d.join(format!("{}.gz", sha));
            if let Ok(f) = fs::File::open(&p) {
                let mut v = Vec::new();
                GzDecoder::new(f).read_to_end(&mut v).ok()?;
                return Some(v);
            }
            if let Ok(v) = fs::read(d.join(sha)) {
                return Some(v);
            }
        }
    }
    None
}

fn sha(b: &[u8]) -> String { Sha256::digest(b).iter().map(|x| format!("{:02x}", x)).collect() }

fn first_diff(a: &[u8], b: &[u8]) -> String {
    let la: Vec<&[u8]> = a.split(|&c| c == b'\n').collect();
    let lb: Vec<&[u8]> = b.split(|&c| c == b'\n').collect();
    for i in 0..la.len().max(lb.len()) {
        let x = la.get(i).copied().unwrap_or(b"<none>");
        let y = lb.get(i).copied().unwrap_or(b"<none>");
        if x != y {
            let t = |s: &[u8]| String::from_utf8_lossy(&s[..s.len().min(300)]).into_owned();
            return format!("line {}: expected {:?} got {:?}", i + 1, t(x), t(y));
        }
    }
    "same lines, different bytes".into()
}

/// Compare; returns the differing parts with a hint.
fn compare(keys: &[Key], want: &BTreeMap<String, String>, got: &Outputs) -> Vec<String> {
    let mut bad = Vec::new();
    let names: BTreeSet<&String> = want.keys().chain(got.keys()).collect();
    for n in names {
        match (want.get(n), got.get(n)) {
            (Some(w), Some(g)) => {
                if n == "exit" {
                    if w.as_bytes() != g.as_slice() {
                        bad.push(format!("exit: expected {} got {}", w, String::from_utf8_lossy(g)));
                    }
                } else if *w != sha(g) {
                    let hint = blob(keys, w).map(|e| first_diff(&e, g)).unwrap_or_else(|| "expected blob missing".into());
                    bad.push(format!("{}: {}", n, hint));
                }
            }
            (Some(_), None) => bad.push(format!("{}: not written", n)),
            (None, Some(g)) => {
                // an empty stream is stored too: a missing row is an extra output
                bad.push(format!("{}: not expected ({} bytes)", n, g.len()))
            }
            (None, None) => {}
        }
    }
    bad
}

fn read_cases(path: &Path) -> Vec<Vec<String>> {
    fs::read_to_string(path)
        .unwrap()
        .lines()
        .filter(|l| !l.starts_with('#') && !l.trim().is_empty())
        .map(|l| l.split('\t').map(|s| s.to_string()).collect())
        .collect()
}

#[test]
fn golden() {
    let exe = PathBuf::from(env!("CARGO_BIN_EXE_pwcoco_fast"));
    let t = here();
    let data = t.join("data");
    let folders: BTreeSet<String> = fs::read_to_string(data.join("FOLDERS.txt")).unwrap().split_whitespace().map(|s| s.to_string()).collect();
    let only = std::env::var("PWCOCO_GOLDEN_ONLY").ok();

    let mut keys = vec![Key { rows: read_manifest(&t.join("expected")), blobs: vec![t.join("expected").join("blobs")] }];
    let mut cases: Vec<Case> = Vec::new();
    let mut base: HashMap<String, Case> = HashMap::new();
    for f in read_cases(&t.join("cases.tsv")) {
        let g = |i: usize| f.get(i).cloned().unwrap_or_default();
        let c = Case { id: g(0), class: g(1), args: g(2), prelude: g(3), extra: vec![], expect: Expect::Key(0, g(0)) };
        base.insert(c.id.clone(), c.clone());
        cases.push(c);
    }
    let members = t.join("cases_members.tsv");
    if members.exists() && t.join("expected_members").join("manifest.tsv").exists() {
        keys.push(Key { rows: read_manifest(&t.join("expected_members")), blobs: vec![t.join("expected_members").join("blobs"), t.join("expected").join("blobs")] });
        let rows = read_cases(&members);
        let rows: Vec<Vec<String>> = rows.into_iter().skip_while(|r| r.first().map(|x| x == "id").unwrap_or(false)).collect();
        let same_of: HashMap<String, String> = rows.iter().map(|f| (f[0].clone(), f.get(6).cloned().unwrap_or_default())).collect();
        for f in &rows {
            let g = |i: usize| f.get(i).cloned().unwrap_or_default();
            let (id, b, mem, same) = (g(0), g(4), g(5), g(6));
            if same == "unstable" {
                continue;
            }
            let bc = &base[&b];
            let extra = vec!["--exact-members".to_string(), mem.clone()];
            // the original's stored output: the row's own, or that of the row (or build A's case)
            // it names; build A's output with --cond_ssize or --verbose is not stored, so those rows
            // are compared with the port's run of that setting and counted apart ("same_as_port")
            let mut target = id.clone();
            let mut guard = 0;
            while let Some(next) = same_of.get(&target).filter(|x| !x.is_empty() && !x.starts_with("A:")) {
                target = next.clone();
                guard += 1;
                assert!(guard < 100, "same_as of {} loops", id);
            }
            let tsame = same_of.get(&target).cloned().unwrap_or_default();
            let expect = if tsame.is_empty() {
                Expect::Key(1, target.clone())
            } else if tsame == "A:0000" {
                Expect::Key(0, b.clone())
            } else {
                let m: Vec<String> = tsame.trim_start_matches("A:").chars().map(|c| c.to_string()).collect();
                Expect::SameAsPort(vec!["--exact-members".into(), m.join(",")])
            };
            cases.push(Case { id: id.clone(), class: format!("members_{}", bc.class), args: bc.args.clone(), prelude: bc.prelude.clone(), extra, expect });
        }
    }
    if let Some(o) = &only {
        cases.retain(|c| c.id.contains(o.as_str()));
    }
    let stops: BTreeMap<String, String> = {
        let p = t.join("exact_stops.tsv");
        if p.exists() {
            read_cases(&p).into_iter().skip(1).map(|f| (f[0].clone(), f.get(1).cloned().unwrap_or_default())).collect()
        } else {
            BTreeMap::new()
        }
    };

    // cases where pwcoco_fast --exact adds its own warning to the original's output, and the exit
    // status it ends with (8: an output file could not be written)
    let warned: BTreeMap<String, (String, String)> = read_cases(&t.join("exact_warnings.tsv")).into_iter().skip(1).map(|f| (f[0].clone(), (f[1].clone(), f[2].clone()))).collect();
    let work = std::env::temp_dir().join(format!("pwcoco_golden_{}", std::process::id()));
    fs::create_dir_all(&work).unwrap();
    // cases whose runs of the original differ from run to run have no key entry (make_golden.py)
    let unstable: BTreeSet<String> = read_cases(&t.join("unstable.tsv")).into_iter().skip(1).map(|f| f[0].clone()).collect();
    let keys = Arc::new(keys);
    let queue = Arc::new(Mutex::new(cases.clone()));
    let results: Arc<Mutex<Vec<(String, String, String)>>> = Arc::new(Mutex::new(Vec::new()));
    let n = std::thread::available_parallelism().map(|x| x.get()).unwrap_or(2);
    let mut hs = Vec::new();
    for _ in 0..n {
        let (q, r, k, exe, data, folders, work, stops, unstable, warned) = (queue.clone(), results.clone(), keys.clone(), exe.clone(), data.clone(), folders.clone(), work.clone(), stops.clone(), unstable.clone(), warned.clone());
        hs.push(std::thread::spawn(move || loop {
            let c = match q.lock().unwrap().pop() {
                Some(c) => c,
                None => break,
            };
            let mut got = run_case(&exe, &data, &folders, &work, &c, &c.extra);
            let ours = String::from_utf8_lossy(&got.remove("ours").unwrap_or_default()).into_owned();
            // a member case (mem_<base case>_<members>) is listed by its base case
            let base_id = c.id.strip_prefix("mem_").and_then(|r| r.rsplit_once('_')).map(|(b, _)| b.to_string()).unwrap_or_default();
            let listed = warned.get(&c.id).or_else(|| warned.get(&base_id));
            let warn_bad = match listed {
                Some((exit, text)) => {
                    let st = String::from_utf8_lossy(&got["exit"]).into_owned();
                    if !ours.contains(text.as_str()) || st != *exit {
                        Some(format!("exact_warnings.tsv: want exit {} and a line with {:?}, got exit {} and {:?}", exit, text, st, ours.trim()))
                    } else {
                        // compared with the original's status from here on
                        got.insert("exit".into(), b"ORIGINAL".to_vec());
                        None
                    }
                }
                None if !ours.is_empty() => Some(format!("pwcoco_fast's own lines, not listed in exact_warnings.tsv: {:?}", ours.trim())),
                None => None,
            };
            let want: BTreeMap<String, String> = match &c.expect {
                Expect::Key(i, id) => match k[*i].rows.get(id) {
                    Some(w) => w.clone(),
                    None if stops.contains_key(&c.id) && unstable.contains(&c.id) => {
                        // the original's output varies from run to run: --exact must stop
                        let st = String::from_utf8_lossy(&got["exit"]).into_owned();
                        let line = if st == STOP_STATUS {
                            ("stop".to_string(), format!("no key (the original's runs differ) | {}", String::from_utf8_lossy(&got["stderr"]).trim()))
                        } else {
                            ("FAIL".to_string(), format!("listed in exact_stops.tsv and unstable.tsv, but exit {}", st))
                        };
                        r.lock().unwrap().push((c.id.clone(), line.0, line.1));
                        continue;
                    }
                    None => {
                        r.lock().unwrap().push((c.id.clone(), "nokey".into(), "no expected output in the key".into()));
                        continue;
                    }
                },
                Expect::SameAsPort(extra) => {
                    let mut c2 = c.clone();
                    c2.id = format!("{}__ref", c.id);
                    let mut o = run_case(&exe, &data, &folders, &work, &c2, extra);
                    o.remove("ours");
                    o.iter().map(|(n, b)| (n.clone(), if n == "exit" { String::from_utf8_lossy(b).into_owned() } else { sha(b) })).collect()
                }
            };
            if got.get("exit").map(|e| e.as_slice()) == Some(b"ORIGINAL".as_slice()) {
                let w = want.get("exit").cloned().unwrap_or_default();
                got.insert("exit".into(), w.into_bytes());
            }
            let mut bad = compare(&k, &want, &got);
            bad.extend(warn_bad);
            let status = String::from_utf8_lossy(&got["exit"]).into_owned();
            let line = if bad.is_empty() {
                let kind = if matches!(c.expect, Expect::SameAsPort(_)) {
                    "same_as_port"
                } else if listed.is_some() {
                    "identical_warned"
                } else {
                    "identical"
                };
                (kind.to_string(), String::new())
            } else if stops.contains_key(&c.id) && status == STOP_STATUS {
                // what the original wrote before it crashed is compared too, for the report only:
                // some crashes print values read out of bounds first
                let before: Vec<&String> = bad.iter().filter(|b| !b.starts_with("exit:") && !b.starts_with("stderr:")).collect();
                let note = if before.is_empty() { "outputs before the stop identical".to_string() } else { format!("outputs before the stop differ: {}", before.iter().map(|s| s.as_str()).collect::<Vec<_>>().join(" ; ")) };
                ("stop".to_string(), format!("{} | {}", note, String::from_utf8_lossy(&got["stderr"]).trim()))
            } else {
                ("FAIL".to_string(), format!("{} | stderr: {}", bad.join(" ; "), String::from_utf8_lossy(&got["stderr"][..got["stderr"].len().min(300)]).trim()))
            };
            r.lock().unwrap().push((c.id.clone(), line.0, line.1));
        }));
    }
    for h in hs {
        h.join().unwrap();
    }
    let _ = fs::remove_dir_all(&work);
    let mut res = results.lock().unwrap().clone();
    res.sort();
    let count = |s: &str| res.iter().filter(|r| r.1 == s).count();
    let mut report = String::new();
    for r in &res {
        report.push_str(&format!("{}\t{}\t{}\n", r.0, r.1, r.2.replace('\n', " / ")));
    }
    if let Ok(p) = std::env::var("PWCOCO_GOLDEN_REPORT") {
        fs::write(p, &report).unwrap();
    }
    if let Some(dir) = results_dir() {
        // docs/results/golden_exact.tsv: every key and member case, its result in --exact and,
        // for a stop, the reason tests/exact_stops.tsv gives
        let of: HashMap<&String, &Case> = cases.iter().map(|c| (&c.id, c)).collect();
        let mut t = String::from("case\tcases_file\texact_members\tresult\treason\n");
        for r in &res {
            let c = of[&r.0];
            let members = if c.extra.is_empty() { "" } else { c.extra[1].as_str() };
            let file = if c.extra.is_empty() { "cases.tsv" } else { "cases_members.tsv" };
            let reason = if r.1 == "stop" { stops.get(&r.0).map(|s| s.as_str()).unwrap_or("") } else { "" };
            t.push_str(&format!("{}\t{}\t{}\t{}\t{}\n", r.0, file, members, r.1, reason));
        }
        fs::write(dir.join("golden_exact.tsv"), t).unwrap();
    }
    let unused: Vec<&String> = stops.keys().filter(|k| res.iter().any(|r| &r.0 == *k && r.1 == "identical")).collect();
    eprintln!(
        "{} cases: {} identical to the original's stored output, {} identical with a warning of pwcoco_fast's own (tests/exact_warnings.tsv), {} identical to the port's run of a build A setting (member rows not stored), {} stopped as listed in exact_stops.tsv, {} failing, {} without key",
        res.len(),
        count("identical"),
        count("identical_warned"),
        count("same_as_port"),
        count("stop"),
        count("FAIL"),
        count("nokey")
    );
    // the key and the case lists must match: a case without key entry, a key entry no case
    // uses, a data file missing or changed, are failures
    let mut problems: Vec<String> = res.iter().filter(|r| r.1 == "nokey").map(|r| format!("case {} has no key entry", r.0)).collect();
    if only.is_none() {
        let mut used: Vec<BTreeSet<String>> = vec![BTreeSet::new(); keys.len()];
        for c in &cases {
            if let Expect::Key(i, id) = &c.expect {
                used[*i].insert(id.clone());
            }
        }
        for (i, k) in keys.iter().enumerate() {
            for id in k.rows.keys() {
                if !used[i].contains(id) {
                    problems.push(format!("key entry {} ({}) is used by no case", id, if i == 0 { "tests/expected" } else { "tests/expected_members" }));
                }
            }
        }
        for c in &cases {
            if let Expect::Key(0, id) = &c.expect {
                if unstable.contains(id) {
                    problems.push(format!("case {} is listed as unstable but has a key entry", id));
                }
            }
        }
    }
    problems.extend(data_problems(&data));
    for p in problems.iter().take(40) {
        eprintln!("KEY {}", p);
    }
    assert!(problems.is_empty(), "{} problems of the key and the case lists", problems.len());
    if !unused.is_empty() {
        eprintln!("listed in exact_stops.tsv but identical: {:?}", unused);
    }
    let fails: Vec<&(String, String, String)> = res.iter().filter(|r| r.1 == "FAIL").collect();
    for f in fails.iter().take(40) {
        eprintln!("FAIL {}: {}", f.0, f.2);
    }
    assert!(fails.is_empty(), "{} cases differ from the key", fails.len());
}

/// The result files of a run (`.coloc`, `.included`, `.cojo`, `.badfreq`, and the default mode's
/// `.badsnps` and `.freq.badsnps`).
fn result_files(o: &Outputs) -> BTreeMap<String, Vec<u8>> {
    o.iter()
        .filter(|(k, _)| k.starts_with("file:") && [".coloc", ".included", ".cojo", ".badfreq", ".badsnps"].iter().any(|e| k.ends_with(e)))
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect()
}

/// The numbers of the corrections that the run's Notes name.
fn notes_of(stderr: &[u8]) -> BTreeSet<u32> {
    let mut v = BTreeSet::new();
    for l in String::from_utf8_lossy(stderr).lines() {
        if let Some(r) = l.strip_prefix("Note: correction ") {
            if let Some(n) = r.split(' ').next().and_then(|x| x.parse().ok()) {
                v.insert(n);
            }
        }
    }
    v
}

/// The names of the Notes where the default mode's method differs from PWCoCo's
/// (`Note: default method (NAME): ...`).
fn method_notes(stderr: &[u8]) -> BTreeSet<String> {
    let mut v = BTreeSet::new();
    for l in String::from_utf8_lossy(stderr).lines() {
        if let Some(r) = l.strip_prefix("Note: default method (") {
            if let Some(k) = r.find("): ") {
                v.insert(r[..k].to_string());
            }
        }
    }
    v
}

/// The corrections that are switches (`--no-fix`): turning them off can give `--exact`'s reading,
/// options, folder mode and errors back. Corrections 3, 4 and 6 are part of the default mode's
/// methods and are judged by `same_result` instead.
const SWITCHES: [u32; 6] = [7, 8, 9, 11, 16, 23];

/// Are two numbers of a `.coloc` row the same, up to the last printed digits? coloc_fast's sums
/// (in R's long double) and PWCoCo's (in double) can differ in the last bits.
fn close(a: &str, b: &str) -> bool {
    if a == b {
        return true;
    }
    match (a.parse::<f64>(), b.parse::<f64>()) {
        (Ok(x), Ok(y)) => (x - y).abs() <= 1e-5 * x.abs().max(y.abs()) || (x - y).abs() < 1e-300,
        _ => false,
    }
}

/// A row of `.coloc` that is a colocalisation's result: nsnps a whole number of 1 or more, H0 to H4
/// each between 0 and 1 and summing to 1 (up to the 6 printed digits), log_abf_all a finite number.
/// Every row the default mode writes differently from `--exact` must be one (whatever the class
/// that explains the difference).
fn valid_row(y: &[String]) -> bool {
    if y.len() != 11 || !y[4].parse::<u64>().map(|n| n >= 1).unwrap_or(false) {
        return false;
    }
    let h: Vec<f64> = (5..10).filter_map(|i| y[i].parse::<f64>().ok()).collect();
    h.len() == 5 && h.iter().all(|v| v.is_finite() && (-1e-12..=1.0 + 1e-12).contains(v)) && (h.iter().sum::<f64>() - 1.0).abs() <= 1e-4 && y[10].parse::<f64>().map(|v| v.is_finite()).unwrap_or(false)
}

/// The bound of the class "conditional estimates": on the same rows and variants, cojo_fast's
/// conditional estimates (GCTA's computation) against PWCoCo's may move each posterior H0 to H4 by
/// at most this much (the largest difference over the key's cases is printed by default_vs_exact,
/// and documented in docs/CORRECTIONS.md, "What the tests compare").
const CONDITIONAL_BOUND: f64 = 1e-6;

/// The bound of the class "conditional estimates" where the variants differ: cojo_fast gives no
/// estimate for a variant collinear with the signals conditioned on (and PWCoCo one for every
/// variant of its list), so the conditioned data sets may differ by at most this share of the
/// variants; the posteriors may then differ by any amount (a valid row). The largest share over
/// the key's cases is 0.0146 (3 of 206 variants; the default mode never has more variants).
const OTHER_NSNPS_BOUND: f64 = 0.02;

/// The largest difference of a posterior seen per class (default_vs_exact prints it).
static LARGEST: Mutex<BTreeMap<String, f64>> = Mutex::new(BTreeMap::new());

fn largest_h(x: &[String], y: &[String]) -> f64 { (5..10).map(|i| (x[i].parse::<f64>().unwrap_or(f64::NAN) - y[i].parse::<f64>().unwrap_or(f64::NAN)).abs()).fold(0.0, |a: f64, b| if b.is_nan() { f64::INFINITY } else { a.max(b) }) }

fn record(class: &str, d: f64) {
    let mut m = LARGEST.lock().unwrap();
    let e = m.entry(class.to_string()).or_insert(0.0);
    *e = e.max(d);
}

/// The default mode against `--exact` on one case, with the rules that make them comparable: the
/// default mode's methods are cojo_fast's and coloc_fast's. Same exit status; the same `.coloc`
/// rows (names, nsnps) with the same numbers up to the last printed digits, except: rows with
/// SNP1 = unconditioned and a conditioned SNP2 when correction 4 is named (H1 and H2 exchanged; any
/// value if p1 and p2 differ), rows that coloc's prior rule changed (its Note names them), and every
/// row when the selection differs for a reason a Note names (corrections 3 and 6, the selection
/// above p = 1e-3); the same `.included` variants; the same `.cojo` file names (the layout is
/// cojo_fast's: Note `.cojo files`); `.badfreq` against `.badsnps` and `.freq.badsnps` only by the
/// Note `.badfreq files`. Returns the rules that were needed, or what differs.
fn same_result(ex: &Outputs, de: &Outputs) -> Result<BTreeSet<String>, String> {
    let mut used = BTreeSet::new();
    let notes = notes_of(&de["stderr"]);
    let mnotes = method_notes(&de["stderr"]);
    let err = String::from_utf8_lossy(&de["stderr"]).into_owned();
    if ex["exit"] != de["exit"] {
        let (xe, de_) = (String::from_utf8_lossy(&ex["exit"]).into_owned(), String::from_utf8_lossy(&de["exit"]).into_owned());
        if xe != "0" && de_ != "0" {
            // both stop, with their own exit statuses (the default mode's are documented)
            used.insert("both stop".to_string());
            return Ok(used);
        }
        if de_ != "0" && err.contains("the error that follows") {
            // an error exit that a Note names: correction 11 (the original goes on, or crashes) or a
            // stop of cojo_fast's method
            used.insert(if mnotes.contains("stops") {
                "stops".to_string()
            } else if mnotes.contains("panel chromosomes") {
                "panel chromosomes".to_string()
            } else if mnotes.contains("case share outside 0 to 1") {
                "case share outside 0 to 1".to_string()
            } else {
                "11".to_string()
            });
            return Ok(used);
        }
        return Err(format!("exit {} against {}", xe, de_));
    }
    let prior_rows: Vec<String> = err
        .lines()
        .filter_map(|l| l.strip_prefix("Note: default method (prior rule): "))
        .map(|r| r.split(" (").next().unwrap_or("").to_string())
        .collect();
    let lost_rows: Vec<String> = err
        .lines()
        .filter_map(|l| l.strip_prefix("Note: default method (posteriors lost precision): "))
        .map(|r| r.split(" (").next().unwrap_or("").to_string())
        .collect();
    let input_changed = ["missing allele", "panel columns", "non-finite values", "colocalisation refused"].iter().any(|x| mnotes.contains(*x));
    // rows of the data sets that coloc treats otherwise than PWCoCo: the colocalisations differ in
    // their variants (nsnps) and so in every value
    let rows_changed: Vec<&str> = ["rows coloc refuses", "b = 0 kept"].into_iter().filter(|x| mnotes.contains(*x)).collect();
    let selection_changed_ok = notes.contains(&3) || notes.contains(&6) || mnotes.contains("selection above p = 1e-3") || input_changed;
    let (a, b) = (result_files(ex), result_files(de));
    let kind = |k: &str| -> &'static str {
        if k.ends_with(".coloc") {
            "coloc"
        } else if k.ends_with(".included") {
            "included"
        } else if k.ends_with(".cojo") {
            "cojo"
        } else {
            "bad"
        }
    };
    let names = |m: &BTreeMap<String, Vec<u8>>, kd: &str| -> BTreeSet<String> { m.keys().filter(|k| kind(k) == kd).cloned().collect() };
    // .badfreq / .badsnps / .freq.badsnps
    if names(&a, "bad") != names(&b, "bad") || names(&a, "bad").iter().any(|k| a[k] != b[k]) {
        if !mnotes.contains(".badfreq files") || names(&a, "bad").is_empty() {
            return Err(format!("allele-check files {:?} against {:?}", names(&a, "bad"), names(&b, "bad")));
        }
        used.insert(".badfreq files".to_string());
    }
    // .cojo: the same files
    if names(&a, "cojo") != names(&b, "cojo") {
        if !selection_changed_ok {
            return Err(format!(".cojo files {:?} against {:?}", names(&a, "cojo"), names(&b, "cojo")));
        }
        used.insert("selection".to_string());
    } else if names(&a, "cojo").iter().any(|k| a[k] != b[k]) {
        if !mnotes.contains(".cojo files") {
            return Err(".cojo contents without the Note".into());
        }
        used.insert(".cojo files".to_string());
    }
    // .included: the same variants
    if names(&a, "included") != names(&b, "included") {
        return Err(format!(".included files {:?} against {:?}", names(&a, "included"), names(&b, "included")));
    }
    for k in names(&a, "included") {
        if a[&k] != b[&k] {
            let snps = |v: &[u8]| -> BTreeSet<String> { String::from_utf8_lossy(v).lines().skip(1).map(|l| l.split('\t').next().unwrap_or("").to_string()).collect() };
            if snps(&a[&k]) != snps(&b[&k]) {
                if !input_changed {
                    return Err(format!("{}: other variants", k));
                }
                for x in ["missing allele", "panel columns", "non-finite values", "colocalisation refused"] {
                    if mnotes.contains(x) {
                        used.insert(x.to_string());
                    }
                }
                continue;
            }
            used.insert("included values".to_string());
        }
    }
    // .coloc rows
    if names(&a, "coloc") != names(&b, "coloc") {
        return Err(format!(".coloc files {:?} against {:?}", names(&a, "coloc"), names(&b, "coloc")));
    }
    for k in names(&a, "coloc") {
        if a[&k] == b[&k] {
            continue;
        }
        let ra: Vec<Vec<String>> = String::from_utf8_lossy(&a[&k]).lines().map(|l| l.split('\t').map(|x| x.to_string()).collect()).collect();
        let rb: Vec<Vec<String>> = String::from_utf8_lossy(&b[&k]).lines().map(|l| l.split('\t').map(|x| x.to_string()).collect()).collect();
        let keys = |r: &Vec<Vec<String>>| -> Vec<String> { r.iter().map(|x| x.iter().take(4).cloned().collect::<Vec<_>>().join(" ")).collect() };
        if ra.len() != rb.len() || keys(&ra) != keys(&rb) {
            if selection_changed_ok {
                if let Some(bad) = rb.iter().skip(1).find(|y| !valid_row(y)) {
                    return Err(format!("{}: a row that is not a colocalisation's result: {:?}", k, bad));
                }
                used.insert("selection".to_string());
                continue;
            }
            return Err(format!("{}: other rows ({} against {})", k, ra.len(), rb.len()));
        }
        for (x, y) in ra.iter().zip(&rb) {
            if x == y {
                continue;
            }
            if x.len() != 11 || y.len() != 11 {
                return Err(format!("{}: a row of {} against {} fields", k, x.len(), y.len()));
            }
            let row = format!("{} and {}, SNP1 {}, SNP2 {}", x[0], x[1], x[2], x[3]);
            if x[0] != "Dataset1" && !valid_row(y) {
                if lost_rows.contains(&row) {
                    // coloc's arithmetic at Bayes factors near the largest double: said by its Note
                    used.insert("posteriors lost precision".to_string());
                    continue;
                }
                return Err(format!("{}: {}: not a colocalisation's result: {:?}", k, row, &y[4..]));
            }
            if prior_rows.contains(&row) {
                used.insert("prior rule".to_string());
                continue;
            }
            if !rows_changed.is_empty() {
                if !(5..11).all(|i| close(&x[i], &y[i])) || x[4] != y[4] {
                    for r in &rows_changed {
                        used.insert(r.to_string());
                    }
                    continue;
                }
            }
            let conditioned = x[2] != "unconditioned" || x[3] != "unconditioned";
            if conditioned && mnotes.contains("collinear variants conditioned") && (x[4] != y[4] || !(5..11).all(|i| close(&x[i], &y[i]))) {
                // the conditioned data sets hold the variants the selection set aside (GCTA's --cojo-cond)
                used.insert("collinear variants conditioned".to_string());
                continue;
            }
            if x[4] != y[4] {
                if selection_changed_ok {
                    used.insert("selection".to_string());
                    continue;
                }
                if conditioned {
                    // the variants of a conditioned data set: those cojo_fast gives an estimate for
                    // (a variant collinear with the signals gets none); the posteriors within the bound
                    let d = largest_h(x, y);
                    record("conditional estimates (other nsnps)", d);
                    let (nx, ny) = (x[4].parse::<f64>().unwrap_or(0.0), y[4].parse::<f64>().unwrap_or(0.0));
                    record("conditional estimates (other nsnps): default minus exact nsnps, most", ny - nx);
                    record("conditional estimates (other nsnps): exact minus default nsnps, most", nx - ny);
                    record("conditional estimates (other nsnps): share of the variants that differ, most", (nx - ny).abs() / nx.max(1.0));
                    if (nx - ny).abs() > OTHER_NSNPS_BOUND * nx.max(1.0) {
                        return Err(format!("{}: {}: conditional estimates on {} variants against {} (bound: a share of {})", k, row, ny, nx, OTHER_NSNPS_BOUND));
                    }
                    used.insert("conditional estimates".to_string());
                    continue;
                }
                return Err(format!("{}: nsnps {} against {} in {}", k, x[4], y[4], row));
            }
            let all_close = |p: &[usize]| (5..11).all(|i| close(&x[p[i - 5]], &y[i]));
            if all_close(&[5, 6, 7, 8, 9, 10]) {
                used.insert("last digits".to_string());
                continue;
            }
            if x[2] == "unconditioned" && x[3] != "unconditioned" && notes.contains(&4) {
                // correction 4: the original computes the row with the data sets exchanged
                used.insert("4".to_string());
                continue;
            }
            if selection_changed_ok {
                used.insert("selection".to_string());
                continue;
            }
            if conditioned {
                // cojo_fast's conditional estimates (GCTA's computation) against PWCoCo's: the same
                // variants, the posteriors within the bound
                let d = largest_h(x, y);
                record("conditional estimates", d);
                if d > CONDITIONAL_BOUND {
                    return Err(format!("{}: {}: conditional estimates move a posterior by {} (bound {})", k, row, d, CONDITIONAL_BOUND));
                }
                used.insert("conditional estimates".to_string());
                continue;
            }
            return Err(format!("{}: {} differs: {:?} against {:?}", k, row, &x[5..], &y[5..]));
        }
    }
    if used.contains("selection") && input_changed {
        // the input differs for a reason a Note names, and so the selection may
        used.remove("selection");
        for x in ["missing allele", "panel columns", "non-finite values", "colocalisation refused"] {
            if mnotes.contains(x) {
                used.insert(x.to_string());
            }
        }
    }
    Ok(used)
}

/// The default mode on every case of the key, against `--exact`. The default mode's methods are
/// cojo_fast's and coloc_fast's (src/combined.rs), so its files are compared by `same_result`, and
/// a case that differs beyond it must be explained by the corrections that are switches: with the
/// switches the run names in its Notes turned off (`--no-fix`), `same_result` holds. Where `--exact`
/// stops, the default mode's exit status and Notes are reported. Environment: PWCOCO_GOLDEN_ONLY,
/// PWCOCO_DEFAULT_REPORT.
#[test]
fn default_vs_exact() {
    let exe = PathBuf::from(env!("CARGO_BIN_EXE_pwcoco_fast"));
    let t = here();
    let data = t.join("data");
    let folders: BTreeSet<String> = fs::read_to_string(data.join("FOLDERS.txt")).unwrap().split_whitespace().map(|s| s.to_string()).collect();
    let only = std::env::var("PWCOCO_GOLDEN_ONLY").ok();
    let mut cases: Vec<Case> = Vec::new();
    for f in read_cases(&t.join("cases.tsv")) {
        let g = |i: usize| f.get(i).cloned().unwrap_or_default();
        cases.push(Case { id: g(0), class: g(1), args: g(2), prelude: g(3), extra: vec![], expect: Expect::Key(0, g(0)) });
    }
    if let Some(o) = &only {
        cases.retain(|c| c.id.contains(o.as_str()));
    }
    let work = std::env::temp_dir().join(format!("pwcoco_default_{}", std::process::id()));
    fs::create_dir_all(&work).unwrap();
    let queue = Arc::new(Mutex::new(cases.clone()));
    let results: Arc<Mutex<Vec<(String, String, String, String)>>> = Arc::new(Mutex::new(Vec::new()));
    let n = std::thread::available_parallelism().map(|x| x.get()).unwrap_or(2);
    let mut hs = Vec::new();
    for _ in 0..n {
        let (q, r, exe, data, folders, work) = (queue.clone(), results.clone(), exe.clone(), data.clone(), folders.clone(), work.clone());
        hs.push(std::thread::spawn(move || loop {
            let c = match q.lock().unwrap().pop() {
                Some(c) => c,
                None => break,
            };
            let ex = run_mode(&exe, &data, &folders, &work, &c, &[], true, "__x");
            let de = run_mode(&exe, &data, &folders, &work, &c, &[], false, "__d");
            let ex_status = String::from_utf8_lossy(&ex["exit"]).into_owned();
            let de_status = String::from_utf8_lossy(&de["exit"]).into_owned();
            let notes = notes_of(&de["stderr"]);
            let mnotes = method_notes(&de["stderr"]);
            let note_s = notes.iter().map(|x| x.to_string()).chain(mnotes.iter().cloned()).collect::<Vec<_>>().join(",");
            let err = String::from_utf8_lossy(&de["stderr"]).lines().filter(|l| l.starts_with("pwcoco_fast: error")).collect::<Vec<_>>().join(" ");
            let row = if ex_status == STOP_STATUS {
                ("exact_stops".to_string(), String::new(), format!("default exit {}; notes {}; {}", de_status, note_s, err))
            } else if result_files(&ex) == result_files(&de) && ex["exit"] == de["exit"] {
                ("identical".to_string(), String::new(), format!("default exit {} (exact {}); notes {}", de_status, ex_status, note_s))
            } else {
                match same_result(&ex, &de) {
                    Ok(used) => ("differs".to_string(), used.into_iter().collect::<Vec<_>>().join(","), format!("default exit {}; notes {}", de_status, note_s)),
                    Err(why) => {
                        // the switches the Notes name, turned off (--no-fix); if the result still
                        // differs, the Notes of that run name the switches that now act
                        let mut set: BTreeSet<u32> = notes.iter().copied().filter(|n| SWITCHES.contains(n)).collect();
                        let mut found = None;
                        for _ in 0..20 {
                            if set.is_empty() {
                                break;
                            }
                            let list = set.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(",");
                            let o = run_mode(&exe, &data, &folders, &work, &c, &["--no-fix".into(), list], false, "__n");
                            if let Ok(used) = same_result(&ex, &o) {
                                let mut all: Vec<String> = set.iter().map(|x| x.to_string()).collect();
                                all.extend(used);
                                found = Some(all.join(","));
                                break;
                            }
                            let more: BTreeSet<u32> = notes_of(&o["stderr"]).into_iter().filter(|n| SWITCHES.contains(n) && !set.contains(n)).collect();
                            if more.is_empty() {
                                break;
                            }
                            set.extend(more);
                        }
                        match found {
                            Some(l) => ("differs".to_string(), l, format!("default exit {}; notes {}; {}", de_status, note_s, err)),
                            None => ("UNEXPLAINED".to_string(), String::new(), format!("{}; default exit {} (exact {}); notes {}; {}", why, de_status, ex_status, note_s, err)),
                        }
                    }
                }
            };
            r.lock().unwrap().push((c.id.clone(), row.0, row.1, row.2));
        }));
    }
    for h in hs {
        h.join().unwrap();
    }
    let _ = fs::remove_dir_all(&work);
    let mut res = results.lock().unwrap().clone();
    res.sort();
    let mut report = String::new();
    for r in &res {
        report.push_str(&format!("{}\t{}\t{}\t{}\n", r.0, r.1, r.2, r.3.replace('\n', " / ")));
    }
    if let Ok(p) = std::env::var("PWCOCO_DEFAULT_REPORT") {
        fs::write(p, &report).unwrap();
    }
    if let Some(dir) = results_dir() {
        // docs/results/default_vs_exact.tsv: every case --exact reproduces, "identical" or "differs"
        // with what explains it (corrections by number, the default method's differences by name);
        // and the counts
        let mut t = String::from("case\tresult\texplained_by\n");
        let mut by_one: BTreeMap<String, usize> = BTreeMap::new();
        let mut by_set: BTreeMap<String, usize> = BTreeMap::new();
        let (mut n, mut same) = (0, 0);
        for r in res.iter().filter(|r| r.1 != "exact_stops") {
            n += 1;
            if r.1 == "identical" {
                same += 1;
            }
            for k in r.2.split(',').filter(|x| !x.is_empty()) {
                *by_one.entry(k.to_string()).or_default() += 1;
            }
            if !r.2.is_empty() {
                *by_set.entry(r.2.clone()).or_default() += 1;
            }
            t.push_str(&format!("{}\t{}\t{}\n", r.0, r.1, r.2));
        }
        fs::write(dir.join("default_vs_exact.tsv"), t).unwrap();
        let mut s = String::from("table\texplained_by\tcases\n");
        s.push_str(&format!("total\t\t{}\nidentical\t\t{}\ndiffers\t\t{}\n", n, same, n - same));
        let mut ones: Vec<(String, usize)> = by_one.into_iter().collect();
        ones.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
        for (k, c) in ones {
            s.push_str(&format!("by_reason\t{}\t{}\n", k, c));
        }
        let mut sets: Vec<(String, usize)> = by_set.into_iter().collect();
        sets.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
        for (k, c) in sets {
            s.push_str(&format!("by_combination\t{}\t{}\n", k, c));
        }
        fs::write(dir.join("default_vs_exact_summary.tsv"), s).unwrap();
    }
    let mut counts: BTreeMap<String, usize> = BTreeMap::new();
    for r in &res {
        *counts.entry(r.1.clone()).or_default() += 1;
    }
    eprintln!("default mode on {} key cases: {:?}", res.len(), counts);
    eprintln!("largest difference of a posterior (H0 to H4) per class: {:?}", LARGEST.lock().unwrap());
    let bad: Vec<&(String, String, String, String)> = res.iter().filter(|r| r.1 == "UNEXPLAINED").collect();
    for b in bad.iter().take(60) {
        eprintln!("UNEXPLAINED {}: {}", b.0, b.3);
    }
    assert!(bad.is_empty(), "{} key cases differ from --exact without an explanation", bad.len());
}

/// The default mode of this build against the default mode of an earlier release on every case of
/// the key (`PWCOCO_PREVIOUS_BIN`: its binary; skipped when unset). For the release notes: what
/// changed for a user of that release, with `same_result`'s rules and the same --no-fix search.
/// PWCOCO_PREVIOUS_REPORT: the table (case, result, explained_by, detail).
#[test]
fn default_vs_previous() {
    let prev = match std::env::var("PWCOCO_PREVIOUS_BIN") {
        Ok(p) => PathBuf::from(p),
        Err(_) => return,
    };
    let exe = PathBuf::from(env!("CARGO_BIN_EXE_pwcoco_fast"));
    let t = here();
    let data = t.join("data");
    let folders: BTreeSet<String> = fs::read_to_string(data.join("FOLDERS.txt")).unwrap().split_whitespace().map(|s| s.to_string()).collect();
    let mut cases: Vec<Case> = Vec::new();
    for f in read_cases(&t.join("cases.tsv")) {
        let g = |i: usize| f.get(i).cloned().unwrap_or_default();
        cases.push(Case { id: g(0), class: g(1), args: g(2), prelude: g(3), extra: vec![], expect: Expect::Key(0, g(0)) });
    }
    let work = std::env::temp_dir().join(format!("pwcoco_previous_{}", std::process::id()));
    fs::create_dir_all(&work).unwrap();
    let queue = Arc::new(Mutex::new(cases.clone()));
    let results: Arc<Mutex<Vec<String>>> = Arc::new(Mutex::new(Vec::new()));
    let n = std::thread::available_parallelism().map(|x| x.get()).unwrap_or(2);
    let mut hs = Vec::new();
    for _ in 0..n {
        let (q, r, exe, prev, data, folders, work) = (queue.clone(), results.clone(), exe.clone(), prev.clone(), data.clone(), folders.clone(), work.clone());
        hs.push(std::thread::spawn(move || loop {
            let c = match q.lock().unwrap().pop() {
                Some(c) => c,
                None => break,
            };
            let old = run_mode(&prev, &data, &folders, &work, &c, &[], false, "__p");
            let new = run_mode(&exe, &data, &folders, &work, &c, &[], false, "__d");
            let mut new_notes = method_notes(&new["stderr"]).into_iter().collect::<Vec<_>>().join(",");
            if new_notes.is_empty() {
                new_notes = "-".into();
            }
            let line = if result_files(&old) == result_files(&new) && old["exit"] == new["exit"] {
                format!("{}\tidentical\t\tnew notes {}\n", c.id, new_notes)
            } else {
                // 0.1.0's default mode had corrections 2, 3, 4, 6 inside its methods: the rows of
                // correction 4 are already in data set order there, so judge with --exact's rules
                // on the old files as "exact" and the new as "default"
                match same_result(&old, &new) {
                    Ok(used) => format!("{}\tdiffers\t{}\tnew notes {}\n", c.id, used.into_iter().collect::<Vec<_>>().join(","), new_notes),
                    Err(why) => format!("{}\tother\t\t{}; old exit {} new exit {}; new notes {}\n", c.id, why, String::from_utf8_lossy(&old["exit"]), String::from_utf8_lossy(&new["exit"]), new_notes),
                }
            };
            r.lock().unwrap().push(line);
        }));
    }
    for h in hs {
        h.join().unwrap();
    }
    let _ = fs::remove_dir_all(&work);
    let mut res = results.lock().unwrap().clone();
    res.sort();
    let mut counts: BTreeMap<String, usize> = BTreeMap::new();
    for l in &res {
        *counts.entry(l.split('\t').nth(1).unwrap_or("").to_string()).or_default() += 1;
    }
    eprintln!("default mode against the earlier release on {} key cases: {:?}", res.len(), counts);
    if let Ok(p) = std::env::var("PWCOCO_PREVIOUS_REPORT") {
        fs::write(p, format!("case\tresult\texplained_by\tdetail\n{}", res.concat())).unwrap();
    }
}
