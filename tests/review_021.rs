// SPDX-License-Identifier: GPL-3.0-or-later
//! The findings of the external review of release 0.2.0 (docs/releases/v0.2.1.md), each in both
//! modes where both apply:
//!
//! * F3: an output file that cannot be written (a full device, `/dev/full`; a file-size limit; a
//!   folder that does not exist) ends the run with exit status 8 and a message naming the file and
//!   the system's error, for a pair and for a batch;
//! * F4: two different files of one name in a pair, two spellings of one `out` in a batch;
//! * F7: a batch table with a duplicated column, a wrong number of cells, an empty list item, or a
//!   value the command line refuses;
//! * F9: a negative standard error, N of 0 or less, se 0, p outside 0 to 1;
//! * F2: `--n1_case` for a file without a case column;
//! * F10: Notes said before the log file is open are in the log.
//!
//! `PWCOCO_FAST_BIN` runs the checks with another binary (to show that 0.2.0 fails them).
#![cfg(unix)]
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

fn here() -> PathBuf { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests") }
fn exe() -> PathBuf { std::env::var_os("PWCOCO_FAST_BIN").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(env!("CARGO_BIN_EXE_pwcoco_fast"))) }
fn w(s: &str) -> Vec<String> { s.split_whitespace().map(|x| x.to_string()).collect() }

/// A fresh folder with the bundled data files linked in (not the sub-folders).
fn folder(name: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("pwcoco_review021_{}_{}", std::process::id(), name));
    let _ = fs::remove_dir_all(&d);
    fs::create_dir_all(&d).unwrap();
    for e in fs::read_dir(here().join("data")).unwrap() {
        let e = e.unwrap();
        if e.file_type().unwrap().is_file() {
            #[cfg(unix)]
            std::os::unix::fs::symlink(e.path(), d.join(e.file_name())).unwrap();
        }
    }
    d
}

fn run_in(dir: &Path, args: &[String], exact: bool) -> Output {
    let mut a = args.to_vec();
    a.extend(w("--threads 2 --log log"));
    if exact {
        a.push("--exact".into());
    }
    Command::new(exe()).args(&a).current_dir(dir).stdin(Stdio::null()).output().unwrap()
}

/// The same run with a file-size limit of `kb` KiB (bash's `ulimit -f`, SIGXFSZ ignored so that a
/// write past the limit fails with EFBIG).
#[cfg(unix)]
fn run_limited(dir: &Path, args: &[String], exact: bool, kb: u32) -> Output {
    let mut a = args.to_vec();
    a.extend(w("--threads 2 --log log"));
    if exact {
        a.push("--exact".into());
    }
    let cmd = format!("trap '' XFSZ; ulimit -f {}; exec \"$0\" \"$@\"", kb);
    Command::new("bash").arg("-c").arg(cmd).arg(exe()).args(&a).current_dir(dir).stdin(Stdio::null()).output().unwrap()
}

fn code(o: &Output) -> i32 { o.status.code().unwrap_or(-1) }
fn err(o: &Output) -> String { String::from_utf8_lossy(&o.stderr).into_owned() }

struct Check(Vec<String>);
impl Check {
    fn new() -> Check { Check(Vec::new()) }
    fn exit(&mut self, what: &str, o: &Output, want: i32) {
        if code(o) != want {
            self.0.push(format!("{}: exit {} (want {}): {}", what, code(o), want, err(o).lines().rev().take(4).collect::<Vec<_>>().join(" | ")));
        }
    }
    fn says(&mut self, what: &str, o: &Output, text: &str) {
        if !err(o).contains(text) {
            self.0.push(format!("{}: standard error lacks {:?}: {}", what, text, err(o).lines().rev().take(4).collect::<Vec<_>>().join(" | ")));
        }
    }
    fn not_says(&mut self, what: &str, o: &Output, text: &str) {
        if err(o).contains(text) {
            self.0.push(format!("{}: standard error has {:?}", what, text));
        }
    }
    fn holds(&mut self, what: &str, ok: bool) {
        if !ok {
            self.0.push(what.to_string());
        }
    }
    fn done(self, name: &str) {
        for b in &self.0 {
            eprintln!("FAIL {}", b);
        }
        assert!(self.0.is_empty(), "{}: {} problems", name, self.0.len());
    }
}

/// Result files written in `dir` (regular files only).
fn results(dir: &Path) -> Vec<String> {
    let mut v: Vec<String> = fs::read_dir(dir)
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().map(|t| t.is_file()).unwrap_or(false))
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .filter(|n| [".coloc", ".included", ".cojo", ".badfreq", ".badsnps", ".part"].iter().any(|x| n.ends_with(x)))
        .collect();
    v.sort();
    v
}

const PAIR: &str = "--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res";
const BATCH: &str = "--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt gwas_t0.txt --init_h4 100 --out res";

#[cfg(unix)]
#[test]
fn f3_output_errors() {
    let mut c = Check::new();
    for exact in [false, true] {
        let m = if exact { "exact" } else { "default" };
        // a pair: <out>.coloc on a full device
        let d = folder(&format!("full_coloc_{}", m));
        std::os::unix::fs::symlink("/dev/full", d.join("res.coloc")).unwrap();
        let o = run_in(&d, &w(PAIR), exact);
        c.exit(&format!("{} pair, res.coloc full", m), &o, 8);
        c.says(&format!("{} pair, res.coloc full", m), &o, "cannot write res.coloc: No space left on device");
        let _ = fs::remove_dir_all(&d);
        // a pair: a data set's .included on a full device
        let d = folder(&format!("full_included_{}", m));
        std::os::unix::fs::symlink("/dev/full", d.join("res.gwas_t3b.txt.included")).unwrap();
        let o = run_in(&d, &w(PAIR), exact);
        c.exit(&format!("{} pair, .included full", m), &o, 8);
        c.says(&format!("{} pair, .included full", m), &o, "cannot write res.gwas_t3b.txt.included: No space left on device");
        let _ = fs::remove_dir_all(&d);
        // a pair: a file-size limit of 2 KiB (the .included files and the log are larger)
        let d = folder(&format!("limit_{}", m));
        let o = run_limited(&d, &w(PAIR), exact, 2);
        c.exit(&format!("{} pair, size limit", m), &o, 8);
        c.says(&format!("{} pair, size limit", m), &o, "File too large");
        let _ = fs::remove_dir_all(&d);
        // a pair: the folder of --out does not exist
        let d = folder(&format!("nofolder_{}", m));
        let o = run_in(&d, &w(&PAIR.replace("--out res", "--out nope/res")), exact);
        c.exit(&format!("{} pair, no folder", m), &o, 8);
        c.says(&format!("{} pair, no folder", m), &o, "nope/");
        if !exact {
            // before any work: no line of the analysis in the log
            let log = fs::read_to_string(d.join("log.txt")).unwrap_or_default();
            c.holds(&format!("{} pair, no folder: work was done before the error", m), !log.contains("Unconditioned colocalisation") && !log.contains("Reading data from phenotype file"));
        }
        let _ = fs::remove_dir_all(&d);

        // a batch: one pair's .included on a full device: that pair fails (8), the other is written
        let d = folder(&format!("batch_full_{}", m));
        std::os::unix::fs::symlink("/dev/full", d.join("res.gwas_t0.txt.included.part")).unwrap();
        let o = run_in(&d, &w(BATCH), exact);
        c.exit(&format!("{} batch, one .included full", m), &o, 1);
        let tsv = fs::read_to_string(d.join("res.batch.tsv")).unwrap_or_default();
        c.holds(&format!("{} batch, one .included full: the batch table does not name the error: {:?}", m, tsv), tsv.contains("cannot write res.gwas_t0.txt.included.part: No space left on device"));
        let rows: Vec<Vec<&str>> = tsv.lines().skip(1).map(|l| l.split('\t').collect()).collect();
        c.holds(&format!("{} batch, one .included full: batch table {:?}", m, tsv), rows.len() == 2 && rows[0][7] == "ok" && rows[1][7] == "failed" && rows[1][8] == "8");
        c.holds(&format!("{} batch, one .included full: res.gwas_t0.txt.included written", m), !d.join("res.gwas_t0.txt.included").exists());
        c.holds(&format!("{} batch, one .included full: res.gwas_t3b.txt.included not written", m), d.join("res.gwas_t3b.txt.included").is_file());
        let _ = fs::remove_dir_all(&d);
        // a batch: an existing <out>.coloc that is not a regular file
        let d = folder(&format!("batch_dev_{}", m));
        std::os::unix::fs::symlink("/dev/full", d.join("res.coloc")).unwrap();
        let o = run_in(&d, &w(BATCH), exact);
        c.exit(&format!("{} batch, res.coloc a device", m), &o, 8);
        c.says(&format!("{} batch, res.coloc a device", m), &o, "is not a regular file");
        let _ = fs::remove_dir_all(&d);
        // a batch: a file-size limit
        let d = folder(&format!("batch_limit_{}", m));
        let o = run_limited(&d, &w(BATCH), exact, 2);
        c.holds(&format!("{} batch, size limit: exit {} (want 1 or 8): {}", m, code(&o), err(&o)), code(&o) == 8 || code(&o) == 1);
        c.says(&format!("{} batch, size limit", m), &o, "File too large");
        c.holds(&format!("{} batch, size limit: a .part file left", m), !results(&d).iter().any(|n| n.ends_with(".part")));
        let _ = fs::remove_dir_all(&d);
        // a batch: the folder of out does not exist: nothing is run
        let d = folder(&format!("batch_nofolder_{}", m));
        let o = run_in(&d, &w(&BATCH.replace("--out res", "--out nope/res")), exact);
        c.exit(&format!("{} batch, no folder", m), &o, 8);
        c.says(&format!("{} batch, no folder", m), &o, "nope/");
        let _ = fs::remove_dir_all(&d);
    }
    c.done("f3_output_errors");
}

#[cfg(unix)]
#[test]
fn f4_name_collisions() {
    let mut c = Check::new();
    for exact in [false, true] {
        let m = if exact { "exact" } else { "default" };
        // two different files of one name in a pair
        let d = folder(&format!("same_name_{}", m));
        for (sub, f) in [("a", "gwas_t3a.txt"), ("b", "gwas_t3b.txt")] {
            fs::create_dir_all(d.join(sub)).unwrap();
            fs::copy(here().join("data").join(f), d.join(sub).join("x.txt")).unwrap();
        }
        let o = run_in(&d, &w("--bfile panel --sum_stats1 a/x.txt --sum_stats2 b/x.txt --init_h4 100 --out res"), exact);
        if exact {
            // the original's run: data set 2's files replace data set 1's, with a warning
            c.exit("exact same name", &o, 0);
            c.says("exact same name", &o, "pwcoco_fast --exact: warning: two different files have the same name x.txt");
            c.holds("exact same name: res.x.txt.included", d.join("res.x.txt.included").is_file());
        } else {
            c.exit("default same name", &o, 2);
            c.says("default same name", &o, "two different files have the same name x.txt");
            c.holds(&format!("default same name: files written {:?}", results(&d)), results(&d).is_empty());
        }
        // the same in a batch (another out for the other pair: a clash between pairs is refused in
        // both modes, as before)
        fs::write(d.join("t.tsv"), "sum_stats1\tsum_stats2\tout\na/x.txt\tb/x.txt\tr1\ngwas_t3a.txt\tgwas_t0.txt\tr2\n").unwrap();
        let o = run_in(&d, &w("--bfile panel --init_h4 100 --batch t.tsv"), exact);
        if exact {
            c.exit("exact batch same name", &o, 0);
            c.says("exact batch same name", &o, "the same name x.txt");
        } else {
            c.exit("default batch same name", &o, 2);
            c.says("default batch same name", &o, "the same name x.txt");
        }
        let _ = fs::remove_dir_all(&d);
        // a batch table: out res and ./res are one place
        let d = folder(&format!("alias_{}", m));
        fs::write(d.join("t.tsv"), "sum_stats1\tsum_stats2\tout\ngwas_t3a.txt\tgwas_t3b.txt\tres\ngwas_t2a.txt\tgwas_t2b.txt\t./res\n").unwrap();
        let o = run_in(&d, &w("--bfile panel --init_h4 100 --batch t.tsv"), exact);
        c.exit(&format!("{} out aliases", m), &o, 2);
        c.says(&format!("{} out aliases", m), &o, "are the same place");
        c.holds(&format!("{} out aliases: files written {:?}", m, results(&d)), results(&d).is_empty());
        // and sub/../res against res
        fs::create_dir_all(d.join("sub")).unwrap();
        fs::write(d.join("t2.tsv"), "sum_stats1\tsum_stats2\tout\ngwas_t3a.txt\tgwas_t3b.txt\tres\ngwas_t2a.txt\tgwas_t2b.txt\tsub/../res\n").unwrap();
        let o = run_in(&d, &w("--bfile panel --init_h4 100 --batch t2.tsv"), exact);
        c.exit(&format!("{} out aliases (..)", m), &o, 2);
        let _ = fs::remove_dir_all(&d);
    }
    c.done("f4_name_collisions");
}

#[cfg(unix)]
#[test]
fn f7_batch_table() {
    let mut c = Check::new();
    let tables: [(&str, &str, &str); 7] = [
        ("pve1 -3", "sum_stats1\tsum_stats2\tpve1\ngwas_t3a.txt\tgwas_t3b.txt\t-3\n", "line 2 of t.tsv, column pve1: --pve1 must be a number of 0 or more"),
        ("n1 text", "sum_stats1\tsum_stats2\tn1\ngwas_t3a.txt\tgwas_t3b.txt\tabc\n", "line 2 of t.tsv, column n1: --n1: \"abc\" is not a number"),
        ("p_cutoff2 2", "sum_stats1\tsum_stats2\tp_cutoff2\ngwas_t3a.txt\tgwas_t3b.txt\t2\n", "column p_cutoff2: --p_cutoff2 must be above 0 and at most 1"),
        ("chr 0", "sum_stats1\tsum_stats2\tchr\ngwas_t3a.txt\tgwas_t3b.txt\t0\n", "column chr: --chr: \"0\" is not a chromosome"),
        ("column twice", "sum_stats1\tsum_stats2\tsum_stats1\ngwas_t3a.txt\tgwas_t3b.txt\tgwas_t2a.txt\n", "the column sum_stats1 is in the header twice"),
        ("cells", "sum_stats1\tsum_stats2\tout\ngwas_t3a.txt\tgwas_t3b.txt\n", "2 cells, the header has 3"),
        ("empty item", "sum_stats1\tsum_stats2\tout\ngwas_t3a.txt\tgwas_t3b.txt\tres\n,,\tgwas_t0.txt\tres2\n", "line 3 of t.tsv, column sum_stats1: \",,\" has an empty item"),
    ];
    for exact in [false, true] {
        let m = if exact { "exact" } else { "default" };
        for (name, t, msg) in tables {
            let d = folder(&format!("table_{}_{}", m, name.replace(' ', "_")));
            fs::write(d.join("t.tsv"), t).unwrap();
            let o = run_in(&d, &w("--bfile panel --init_h4 100 --batch t.tsv --out res"), exact);
            c.exit(&format!("{} table {}", m, name), &o, 2);
            c.says(&format!("{} table {}", m, name), &o, msg);
            c.holds(&format!("{} table {}: files written {:?}", m, name, results(&d)), results(&d).is_empty());
            let _ = fs::remove_dir_all(&d);
        }
        // an empty cell takes the command line's value (documented)
        let d = folder(&format!("table_empty_cell_{}", m));
        fs::write(d.join("t.tsv"), "sum_stats1\tsum_stats2\tpve1\ngwas_t3a.txt\tgwas_t3b.txt\t\n").unwrap();
        let o = run_in(&d, &w("--bfile panel --init_h4 100 --batch t.tsv --out res"), exact);
        c.exit(&format!("{} table, an empty cell", m), &o, 0);
        let _ = fs::remove_dir_all(&d);
    }
    c.done("f7_batch_table");
}

/// `gwas_t3a.txt` with column `col` (0-based) of the data rows in `rows` set to `v`.
fn edited(col: usize, rows: &[usize], v: &str) -> String {
    let t = fs::read_to_string(here().join("data/gwas_t3a.txt")).unwrap();
    t.lines()
        .enumerate()
        .map(|(i, l)| {
            if i > 0 && rows.contains(&i) {
                let mut f: Vec<&str> = l.split('\t').collect();
                f[col] = v;
                f.join("\t") + "\n"
            } else {
                format!("{}\n", l)
            }
        })
        .collect()
}

#[cfg(unix)]
#[test]
fn f9_values() {
    let mut c = Check::new();
    let d = folder("values");
    // se negative in 3 rows: the default mode drops them (Note), --exact keeps the original's run
    let t = fs::read_to_string(here().join("data/gwas_t3a.txt")).unwrap();
    let neg: String = t
        .lines()
        .enumerate()
        .map(|(i, l)| {
            if (1..=3).contains(&i) {
                let mut f: Vec<String> = l.split('\t').map(|x| x.to_string()).collect();
                f[5] = format!("-{}", f[5]);
                f.join("\t") + "\n"
            } else {
                format!("{}\n", l)
            }
        })
        .collect();
    fs::write(d.join("neg_se.txt"), neg).unwrap();
    let args = w("--bfile panel --sum_stats1 neg_se.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res");
    let o = run_in(&d, &args, false);
    c.exit("default negative se", &o, 0);
    c.says("default negative se", &o, "Note: correction 7 (missing values): neg_se.txt: 3 rows dropped because se is negative");
    let o = run_in(&d, &args, true);
    c.exit("exact negative se", &o, 0);
    c.not_says("exact negative se", &o, "Note:");
    // N of 0 or less: the default mode stops (exit 4)
    fs::write(d.join("n0.txt"), edited(7, &[5], "0")).unwrap();
    let o = run_in(&d, &w("--bfile panel --sum_stats1 n0.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res2"), false);
    c.exit("default N 0", &o, 4);
    c.says("default N 0", &o, "n0.txt line 6: N is 0: a sample size must be above 0");
    fs::write(d.join("nneg.txt"), edited(7, &[5], "-100")).unwrap();
    let o = run_in(&d, &w("--bfile panel --sum_stats1 nneg.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res3"), false);
    c.exit("default N negative", &o, 4);
    // se 0 and p outside 0 to 1: said
    fs::write(d.join("se0.txt"), edited(5, &[7, 8], "0")).unwrap();
    let o = run_in(&d, &w("--bfile panel --sum_stats1 se0.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res4"), false);
    c.exit("default se 0", &o, 0);
    c.says("default se 0", &o, "Note: se0.txt: 2 rows with se 0 dropped");
    fs::write(d.join("p2.txt"), edited(6, &[9], "1.5")).unwrap();
    let o = run_in(&d, &w("--bfile panel --sum_stats1 p2.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res5"), false);
    c.exit("default p 1.5", &o, 0);
    c.says("default p 1.5", &o, "Note: p2.txt: 1 rows with a p-value outside 0 to 1");
    // a frequency outside 0 to 1: coloc refuses the row (Note) or the variance estimate stops
    fs::write(d.join("f2.txt"), edited(3, &[9], "1.5")).unwrap();
    let o = run_in(&d, &w("--bfile panel --sum_stats1 f2.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out res6"), false);
    c.holds(&format!("default freq 1.5: neither a Note nor an error: exit {}, {}", code(&o), err(&o)), (code(&o) == 0 && err(&o).contains("rows coloc refuses")) || code(&o) != 0);
    let _ = fs::remove_dir_all(&d);
    c.done("f9_values");
}

#[cfg(unix)]
#[test]
fn f2_case_count_option() {
    let mut c = Check::new();
    let d = folder("ncase");
    let o = run_in(&d, &w("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out quant"), false);
    c.exit("default without --n1_case", &o, 0);
    let o = run_in(&d, &w("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --n1_case 1000 --out cc"), false);
    c.exit("default --n1_case", &o, 0);
    c.says("default --n1_case", &o, "Note: correction 8 (header): gwas_t3a.txt: no case column, and --n1_case/--n2_case gives 1000 cases: the data set is case-control");
    let (q, cc) = (fs::read_to_string(d.join("quant.coloc")).unwrap_or_default(), fs::read_to_string(d.join("cc.coloc")).unwrap_or_default());
    let first = |s: &str| s.lines().nth(1).map(|l| l.split('\t').skip(5).collect::<Vec<_>>().join(" ")).unwrap_or_default();
    c.holds(&format!("default --n1_case: the initial colocalisation is the quantitative one ({})", first(&cc)), !first(&cc).is_empty() && first(&q) != first(&cc));
    let o = run_in(&d, &w("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --n1_case 1000 --out x"), true);
    c.exit("exact --n1_case", &o, 0);
    c.says("exact --n1_case", &o, "pwcoco_fast --exact: warning: --n1_case/--n2_case (1000) has no effect on gwas_t3a.txt");
    let xq = fs::read_to_string(d.join("x.coloc")).unwrap_or_default();
    let o = run_in(&d, &w("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --out xq"), true);
    c.exit("exact without --n1_case", &o, 0);
    c.holds("exact --n1_case changes the result", fs::read_to_string(d.join("xq.coloc")).unwrap_or_default() == xq);
    let _ = fs::remove_dir_all(&d);
    c.done("f2_case_count_option");
}

#[cfg(unix)]
#[test]
fn f10_early_notes_in_log() {
    let mut c = Check::new();
    let d = folder("early");
    // --top_snp 0 is clamped before the log is open; its Note is written at the top of the log
    let o = run_in(&d, &w("--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt --init_h4 100 --top_snp 0 --out res"), false);
    c.exit("default --top_snp 0", &o, 0);
    c.says("default --top_snp 0", &o, "Note: correction 16 (ranges): --top_snp 0.0 is outside 1.0 to 10000.0");
    let log = fs::read_to_string(d.join("log.txt")).unwrap_or_default();
    c.holds(&format!("default --top_snp 0: the Note is not the log's first line: {:?}", log.lines().next()), log.lines().next().map(|l| l.contains("Note: correction 16 (ranges): --top_snp 0")).unwrap_or(false));
    let _ = fs::remove_dir_all(&d);
    c.done("f10_early_notes_in_log");
}
