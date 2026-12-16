// SPDX-License-Identifier: GPL-3.0-or-later
//! The batch mode: many pairs in one call (one data set against many, many against many, a table of
//! jobs), and the default mode's folder mode. Each pair's files are those of a two-file run of the
//! same mode; the work that does not depend on the partner is done once:
//!
//! * the panel once per (`bfile`, `--chr`), with every variant any data set of its jobs can name
//!   (`pheno::candidate_names`; every per-variant value is the same whatever subset is loaded, and
//!   the subset is in name order as in a two-file run);
//! * a data set's reading once per (file, its role's `--n`, `--n_case`, `--pve`, `--pve_file`);
//! * its matching and stepwise selection once per (data set, its role's p cut-off and members,
//!   panel), and only if a pair gets past the initial colocalisation; its conditioned estimates once;
//! * per pair: the initial colocalisation, the colocalisations, and in `--exact` the `.cojo` files of
//!   data set 1, whose reference alleles depend on the partner (bug 2).
//!
//! Each of these is made by the first job that needs it and dropped after the last job that uses it
//! (planned from the job list); the jobs run panel by panel and data set 1 by data set 1, so memory
//! follows the jobs in progress, not the size of the batch.
//!
//! Output: `<out>.coloc` per `out`, rows in the order of the jobs, written to `<out>.coloc.part` and
//! renamed at the end (an existing `<out>.coloc` is copied in first, so appending works); the other
//! files as a two-file run names them, each written to `<file>.part` and renamed at the end;
//! `<out>.batch.tsv` (the command line's `--out`), one row per pair.
use crate::coloc::COLOC_HEADER;
use crate::fix::{self, Fix};
use crate::out::{self, info, warn, Held};
use crate::panel::Reference;
use crate::pheno::{init_pheno, Pheno};
use crate::run::{cojo_refs, initial_coloc, pair_work, Initial, Members, Opts, Prepared, Write};
use crate::util::{bytes_of_os, fail, filename, path_of, Stop, B, EXIT_USAGE, R};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::io::Write as _;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::time::Instant;

/// One pair of the batch.
#[derive(Clone, Debug)]
pub struct Job {
    /// where it comes from, for messages ("row 3 of jobs.tsv", "pair 2")
    pub origin: String,
    pub s1: B,
    pub s2: B,
    pub name1: B,
    pub name2: B,
    pub out: B,
    pub bfile: B,
    pub chr: i32,
    pub n1: f64,
    pub n2: f64,
    pub n1_case: f64,
    pub n2_case: f64,
    pub pve1: f64,
    pub pve2: f64,
    pub p_cutoff1: f64,
    pub p_cutoff2: f64,
}

impl Job {
    pub fn from_opts(o: &Opts, s1: B, s2: B, origin: String) -> Job {
        Job {
            origin,
            name1: filename(&s1),
            name2: filename(&s2),
            s1,
            s2,
            out: o.out.clone(),
            bfile: o.bfile.clone(),
            chr: o.chr,
            n1: o.n1,
            n2: o.n2,
            n1_case: o.n1_case,
            n2_case: o.n2_case,
            pve1: o.pve1,
            pve2: o.pve2,
            p_cutoff1: o.p_cutoff1,
            p_cutoff2: o.p_cutoff2,
        }
    }

    /// The options of a two-file run of this pair.
    fn opts(&self, o: &Opts) -> Opts {
        let mut p = o.clone();
        p.out = self.out.clone();
        p.bfile = self.bfile.clone();
        p.bim_file = msg!(&self.bfile, ".bim");
        p.fam_file = msg!(&self.bfile, ".fam");
        p.bed_file = msg!(&self.bfile, ".bed");
        p.chr = self.chr;
        p.n1 = self.n1;
        p.n2 = self.n2;
        p.n1_case = self.n1_case;
        p.n2_case = self.n2_case;
        p.pve1 = self.pve1;
        p.pve2 = self.pve2;
        p.p_cutoff1 = self.p_cutoff1;
        p.p_cutoff2 = self.p_cutoff2;
        p
    }
}

fn s(b: &[u8]) -> String { String::from_utf8_lossy(b).into_owned() }

/// The identity of a file: its canonical path if it exists.
pub(crate) fn canon(p: &[u8]) -> B { std::fs::canonicalize(path_of(p)).map(|c| bytes_of_os(c.as_os_str())).unwrap_or_else(|_| p.to_vec()) }

// ---------------------------------------------------------------- threads

/// Run `f(i)` for the jobs i in the order `exec` on `threads` threads, each with its messages held
/// back; `consume(i, r, held)` is called on this thread for i = 0, 1, 2, ... (the order of the
/// jobs, whatever the order of `exec`) as soon as job i is done. Stops when `consume` returns false.
fn par_ordered<T: Send>(exec: &[usize], threads: usize, f: &(dyn Fn(usize) -> T + Sync), consume: &mut dyn FnMut(usize, T, Vec<Held>) -> bool) {
    let n = exec.len();
    let threads = threads.max(1).min(n.max(1));
    let next = AtomicUsize::new(0);
    let stop = AtomicBool::new(false);
    let done: Mutex<BTreeMap<usize, (T, Vec<Held>)>> = Mutex::new(BTreeMap::new());
    let cv = Condvar::new();
    if threads == 1 {
        // on this thread, with its allocator arena (see `allocator_for_threads`)
        let mut done: BTreeMap<usize, (T, Vec<Held>)> = BTreeMap::new();
        let mut want = 0usize;
        for &i in exec {
            done.insert(i, out::capture(|| f(i)));
            while let Some(v) = done.remove(&want) {
                if !consume(want, v.0, v.1) {
                    return;
                }
                want += 1;
            }
        }
        return;
    }
    std::thread::scope(|sc| {
        for _ in 0..threads {
            sc.spawn(|| loop {
                if stop.load(Ordering::Relaxed) {
                    break;
                }
                let k = next.fetch_add(1, Ordering::Relaxed);
                if k >= n {
                    break;
                }
                let i = exec[k];
                let (r, h) = out::capture(|| f(i));
                done.lock().unwrap().insert(i, (r, h));
                cv.notify_one();
            });
        }
        let mut want = 0usize;
        while want < n {
            let mut g = done.lock().unwrap();
            loop {
                if let Some(v) = g.remove(&want) {
                    drop(g);
                    if !consume(want, v.0, v.1) {
                        stop.store(true, Ordering::Relaxed);
                        return;
                    }
                    want += 1;
                    break;
                }
                g = cv.wait(g).unwrap();
            }
        }
    });
}

// ---------------------------------------------------------------- shared work

#[derive(Clone, PartialEq, Eq, Hash, PartialOrd, Ord)]
struct DataKey {
    file: B,
    name: B,
    n: u64,
    nc: u64,
    pve: u64,
    pve_file: B,
}

#[derive(Clone, PartialEq, Eq, Hash, PartialOrd, Ord)]
struct PanelKey {
    bfile: B,
    chr: i32,
}

#[derive(Clone, PartialEq, Eq, Hash, PartialOrd, Ord)]
struct PrepKey {
    data: usize,
    panel: usize,
    p_cutoff: u64,
    cs: bool,
    v: bool,
}

struct Prep {
    p: Prepared,
    res: Vec<crate::cond::CondResult>,
}

/// The result of one pair (its files are written by the worker; see `Parts`).
struct PairOut {
    status: i32,
    message: String,
    signals: (Option<usize>, Option<usize>),
    rows: Vec<B>,
    /// what each file of the pair holds, for the clash check: (path, fingerprint)
    prints: Vec<(B, u64)>,
    seconds: f64,
}

/// Errors are kept per item and reported per pair.
type Res<T> = Result<T, Stop>;

fn err_text(e: &Stop) -> String {
    if e.at.is_empty() {
        e.cause.clone()
    } else {
        format!("--exact stops where PWCoCo 1.1.1 crashes or is undefined ({}): {}", e.at, e.cause)
    }
}

/// How many shared objects of a kind are held at once (`PWCOCO_FAST_TEST_LIVE` prints the most).
struct Live {
    now: AtomicUsize,
    most: AtomicUsize,
}

impl Live {
    const fn new() -> Live { Live { now: AtomicUsize::new(0), most: AtomicUsize::new(0) } }
    fn add(&self) {
        let v = self.now.fetch_add(1, Ordering::Relaxed) + 1;
        self.most.fetch_max(v, Ordering::Relaxed);
    }
    fn sub(&self) { self.now.fetch_sub(1, Ordering::Relaxed); }
}

static LIVE_DATA: Live = Live::new();
static LIVE_PANEL: Live = Live::new();
static LIVE_PREP: Live = Live::new();
static LIVE_SIDE: Live = Live::new();

/// Something the jobs share (a data set's reading, a panel, a preparation): made by the first job
/// that needs it (the others wait), dropped when the last job that uses it is done. Errors are
/// kept like results.
struct Slot<T> {
    state: Mutex<Option<Res<Arc<T>>>>,
    /// jobs that use it and are not done
    left: AtomicUsize,
    live: &'static Live,
}

impl<T> Slot<T> {
    fn new(live: &'static Live) -> Slot<T> { Slot { state: Mutex::new(None), left: AtomicUsize::new(0), live } }

    fn get(&self, make: impl FnOnce() -> Res<T>) -> Res<Arc<T>> {
        let mut g = self.state.lock().unwrap();
        if let Some(r) = g.as_ref() {
            return r.clone();
        }
        let r = make().map(Arc::new);
        if r.is_ok() {
            self.live.add();
        }
        *g = Some(r.clone());
        r
    }

    /// One job that uses it is done.
    fn release(&self) {
        if self.left.fetch_sub(1, Ordering::AcqRel) == 1 {
            let old = self.state.lock().unwrap().take();
            if matches!(old, Some(Ok(_))) {
                self.live.sub();
            }
        }
    }
}

/// The files of the batch other than `.coloc`: each is written to `<path>.part` by the first job
/// that makes it, and renamed to `<path>` at the end, so that a batch refused for a clash (two jobs
/// that would write different contents to one file) leaves no file. A job that writes one name
/// twice (data set 1 and 2 of the same name) replaces its own first write, as a two-file run does.
/// path -> (hash of the contents, the first job in the order of the jobs that makes it, the part
/// file was created, the job that wrote it, the error if it could not be written completely).
type Parts = Mutex<HashMap<B, (u64, usize, bool, usize, Option<String>)>>;

fn part_name(path: &[u8]) -> B { msg!(path, ".part") }

/// Write a file of job `i` (see `Parts`). A `.cojo` file that cannot be created is warned about as
/// a two-file run warns. A file that cannot be written completely is kept as an error: the jobs
/// that make it fail with exit status 8 (`file_errors`) and its part file is not renamed.
fn emit(parts: &Parts, i: usize, path: B, bytes: &[u8]) {
    let _t = crate::stages::t(crate::stages::St::Write);
    let h = hash(bytes);
    {
        let mut m = parts.lock().unwrap();
        match m.get_mut(&path) {
            Some(e) if e.0 == h => {
                e.1 = e.1.min(i);
                return;
            }
            Some(e) if e.3 == i => {
                e.0 = h;
            }
            // another job's different contents: the clash check refuses the batch
            Some(_) => return,
            None => {
                m.insert(path.clone(), (h, i, false, i, None));
            }
        }
    }
    let part = part_name(&path);
    let what = |e: &std::io::Error| format!("cannot write {}: {}", s(&part), out::strerror(e));
    let (ok, err) = match std::fs::File::create(path_of(&part)) {
        Ok(mut f) => {
            let r = f.write_all(bytes).map_err(|e| what(&e)).and_then(|_| crate::util::close_checked(f).map_err(|e| what(&e)));
            (true, r.err())
        }
        Err(e) => {
            if path.ends_with(b".cojo") {
                warn(msg!("Cannot open file ", &path, " for writing."));
            }
            (false, Some(what(&e)))
        }
    };
    if let Some(e) = parts.lock().unwrap().get_mut(&path) {
        e.2 = ok;
        e.4 = err;
    }
}

/// The first file of a job (its `prints`) that could not be written.
fn file_errors(parts: &Parts, prints: &[(B, u64)]) -> Option<String> {
    let m = parts.lock().unwrap();
    prints.iter().find_map(|(p, _)| m.get(p).and_then(|e| e.4.clone()))
}

/// Rename the part files of the jobs up to `last` (in the order of the jobs) to their names; remove
/// the others (all of them when `last` is None), and those that could not be written completely
/// (an existing file of that name is left as it was). Returns the files that could not be renamed,
/// with the error.
fn finish_parts(parts: Parts, last: Option<usize>) -> HashMap<B, String> {
    let mut bad = HashMap::new();
    for (path, (_, first, ok, _, err)) in parts.into_inner().unwrap() {
        if !ok {
            continue;
        }
        let part = path_of(&part_name(&path));
        if err.is_none() && last.is_some_and(|l| first <= l) {
            if let Err(e) = std::fs::rename(&part, path_of(&path)) {
                bad.insert(path.clone(), format!("cannot rename {} to {}: {}", s(&part_name(&path)), s(&path), out::strerror(&e)));
                let _ = std::fs::remove_file(&part);
            }
        } else {
            let _ = std::fs::remove_file(&part);
        }
    }
    bad
}

/// glibc's allocator gives each further thread an arena of its own, which returns freed memory to
/// the system eagerly (a large vector freed and allocated again is a new mapping, its pages
/// faulted in again): on a whole-chromosome panel that doubled the CPU time of a batch of one, and
/// with 16 threads it was a quarter of the time. Larger thresholds keep freed memory for reuse.
/// No effect on results; elsewhere nothing to do.
fn allocator_for_threads() {
    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    {
        extern "C" {
            fn mallopt(param: i32, value: i32) -> i32;
        }
        const M_TRIM_THRESHOLD: i32 = -1;
        const M_TOP_PAD: i32 = -2;
        const M_MMAP_THRESHOLD: i32 = -3;
        // SAFETY: mallopt only sets the allocator's parameters
        unsafe {
            mallopt(M_TRIM_THRESHOLD, 256 << 20);
            mallopt(M_TOP_PAD, 64 << 20);
            mallopt(M_MMAP_THRESHOLD, 256 << 20);
        }
    }
}

/// The batch: every job, as two-file runs would give them. Returns the exit status.
///
/// What the jobs share is planned from the job list before anything runs: each data set's reading,
/// each panel and each preparation knows how many jobs use it, is made by the first of them and
/// dropped after the last. The jobs run panel by panel (in the order of the panels' first jobs) and,
/// within a panel, data set 1 by data set 1, so that a panel and a data set 1 are held only while
/// their jobs run; the rows of `.coloc` and the batch table are written in the order of the jobs.
pub fn run_batch(o: &Opts, jobs: Vec<Job>, members: Members, stop_on_error: bool, begin: Instant) -> R<i32> {
    let threads = o.threads.max(1) as usize;
    if jobs.is_empty() {
        return fail(EXIT_USAGE, "the batch has no pair to run");
    }
    validate(o, &jobs)?;
    allocator_for_threads();
    info(msg!("Batch of ", jobs.len(), " pairs on ", threads, " threads."));
    let mut outs: Vec<B> = Vec::new();
    for j in &jobs {
        if !outs.contains(&j.out) {
            outs.push(j.out.clone());
        }
    }
    let mut colocs: HashMap<B, Coloc> = HashMap::new();
    for out in &outs {
        match Coloc::open(out) {
            Ok(c) => {
                colocs.insert(out.clone(), c);
            }
            Err(e) => {
                for (_, c) in colocs.drain() {
                    c.abandon();
                }
                return Err(e);
            }
        }
    }

    // the plan: data sets (one reading per file and role options), panels, preparations
    fn id<K: Clone + Eq + std::hash::Hash>(keys: &mut Vec<K>, index: &mut HashMap<K, usize>, k: K) -> usize {
        if let Some(&i) = index.get(&k) {
            return i;
        }
        keys.push(k.clone());
        index.insert(k, keys.len() - 1);
        keys.len() - 1
    }
    let (mut dkeys, mut dindex) = (Vec::new(), HashMap::new());
    let (mut pkeys, mut pindex) = (Vec::new(), HashMap::new());
    let (mut qkeys, mut qindex) = (Vec::new(), HashMap::new());
    let mut job_data: Vec<(usize, usize)> = Vec::new();
    let mut job_panel: Vec<usize> = Vec::new();
    let mut job_prep: Vec<(usize, usize)> = Vec::new();
    for j in &jobs {
        let k1 = DataKey { file: j.s1.clone(), name: j.name1.clone(), n: j.n1.to_bits(), nc: j.n1_case.to_bits(), pve: j.pve1.to_bits(), pve_file: o.pve_file1.clone() };
        let k2 = DataKey { file: j.s2.clone(), name: j.name2.clone(), n: j.n2.to_bits(), nc: j.n2_case.to_bits(), pve: j.pve2.to_bits(), pve_file: o.pve_file2.clone() };
        let a = id(&mut dkeys, &mut dindex, k1);
        let b = id(&mut dkeys, &mut dindex, k2);
        let p = id(&mut pkeys, &mut pindex, PanelKey { bfile: j.bfile.clone(), chr: j.chr });
        let x = id(&mut qkeys, &mut qindex, PrepKey { data: a, panel: p, p_cutoff: j.p_cutoff1.to_bits(), cs: members.cs1, v: members.v1 });
        let y = id(&mut qkeys, &mut qindex, PrepKey { data: b, panel: p, p_cutoff: j.p_cutoff2.to_bits(), cs: members.cs2, v: members.v2 });
        job_data.push((a, b));
        job_panel.push(p);
        job_prep.push((x, y));
    }
    let data: Vec<Slot<Pheno>> = dkeys.iter().map(|_| Slot::new(&LIVE_DATA)).collect();
    let panels: Vec<Slot<Reference>> = pkeys.iter().map(|_| Slot::new(&LIVE_PANEL)).collect();
    let preps: Vec<Slot<Prep>> = qkeys.iter().map(|_| Slot::new(&LIVE_PREP)).collect();
    // the default mode (docs/CORRECTIONS.md): cojo_fast's panel and preparations in their place
    let comb = crate::combined::on();
    if comb {
        crate::combined::init_threads(o.threads);
    }
    let cpanels: Vec<Slot<cojo_fast::PanelBase>> = pkeys.iter().map(|_| Slot::new(&LIVE_PANEL)).collect();
    let cpreps: Vec<Slot<crate::combined::CPrep>> = qkeys.iter().map(|_| Slot::new(&LIVE_PREP)).collect();
    let csides: Vec<Slot<crate::combined::Side>> = dkeys.iter().map(|_| Slot::new(&LIVE_SIDE)).collect();
    let distinct = |a: usize, b: usize| if a == b { vec![a] } else { vec![a, b] };
    let mut panel_data: Vec<Vec<usize>> = vec![Vec::new(); pkeys.len()];
    for i in 0..jobs.len() {
        for d in distinct(job_data[i].0, job_data[i].1) {
            data[d].left.fetch_add(1, Ordering::Relaxed);
            csides[d].left.fetch_add(1, Ordering::Relaxed);
            if !panel_data[job_panel[i]].contains(&d) {
                panel_data[job_panel[i]].push(d);
            }
        }
        panels[job_panel[i]].left.fetch_add(1, Ordering::Relaxed);
        cpanels[job_panel[i]].left.fetch_add(1, Ordering::Relaxed);
        for q in distinct(job_prep[i].0, job_prep[i].1) {
            preps[q].left.fetch_add(1, Ordering::Relaxed);
            cpreps[q].left.fetch_add(1, Ordering::Relaxed);
        }
    }
    // the order of the work: panel by panel, data set 1 by data set 1 (each in the order of its
    // first job), then the order of the jobs
    let mut exec: Vec<usize> = (0..jobs.len()).collect();
    exec.sort_by_key(|&i| (job_panel[i], job_data[i].0, i));

    let read_data = |d: usize| -> Res<Arc<Pheno>> {
        data[d].get(|| {
            let k = &dkeys[d];
            let _t = crate::stages::t(crate::stages::St::Read);
            let p = init_pheno(&k.file, &k.name, f64::from_bits(k.n), f64::from_bits(k.nc), f64::from_bits(k.pve), &k.pve_file)?;
            if p.failed {
                let code = if fix::on(Fix::Errors) { crate::util::EXIT_INPUT } else { 1 };
                return Err(Stop { cause: format!("{}: the summary statistics could not be read (see the log)", s(&k.file)), at: "", code });
            }
            Ok(p)
        })
    };
    // a panel with the variants any data set of its jobs can name (every per-variant value is the
    // same whatever subset is loaded, and the subset is in name order as in a two-file run)
    let load = |p: usize| -> Res<Arc<Reference>> {
        panels[p].get(|| {
            let mut names: HashSet<B> = HashSet::new();
            for &d in &panel_data[p] {
                names.extend(crate::pheno::candidate_names(&dkeys[d].file));
            }
            let names: Vec<B> = names.into_iter().collect();
            let _t = crate::stages::t(crate::stages::St::Panel);
            load_panel(o, &pkeys[p].bfile, pkeys[p].chr, &names)
        })
    };
    let prepare = |q: usize, r: &Arc<Reference>, ph: &Arc<Pheno>| -> Res<Arc<Prep>> {
        preps[q].get(|| {
            let k = &qkeys[q];
            // the out of a prepared analysis only names its files: the files are named per job
            let mut po = o.clone();
            po.out = B::new();
            let mut p = Prepared::new(f64::from_bits(k.p_cutoff), &po, ph, k.cs, k.v);
            {
                let _t = crate::stages::t(crate::stages::St::Match);
                p.an.init_conditional(ph, r)?;
            }
            {
                let _t = crate::stages::t(crate::stages::St::Select);
                p.an.find_independent_snps(&mut p.cdat, r)?;
            }
            let res = {
                let _t = crate::stages::t(crate::stages::St::Cond);
                p.condition_all(r)?
            };
            Ok(Prep { p, res })
        })
    };

    let parts: Parts = Mutex::new(HashMap::new());
    let cload = |p: usize| -> Res<Arc<cojo_fast::PanelBase>> {
        cpanels[p].get(|| {
            let files: Vec<&[u8]> = panel_data[p].iter().map(|&d| dkeys[d].file.as_slice()).collect();
            let _t = crate::stages::t(crate::stages::St::Panel);
            crate::combined::load_panel(&pkeys[p].bfile, &crate::combined::names_of(&files))
        })
    };
    let cprepare = |q: usize, base: &Arc<cojo_fast::PanelBase>, ph: &Pheno| -> Res<Arc<crate::combined::CPrep>> {
        cpreps[q].get(|| {
            let k = &qkeys[q];
            let mut po = o.clone();
            po.chr = pkeys[k.panel].chr;
            po.cond_ssize = k.cs;
            crate::combined::prepare(ph, base, &po, f64::from_bits(k.p_cutoff))
        })
    };
    // one pair with the combined engine, after its data sets are read
    let cpair = |i: usize, po: &mut PairOut, pha: &Pheno, phb: &Pheno, jo: &Opts| {
        let j = &jobs[i];
        let fail_with = |po: &mut PairOut, e: &Stop| {
            po.status = e.code;
            po.message = err_text(e);
        };
        let side = |d: usize, ph: &Pheno| csides[d].get(|| crate::combined::uncond(ph));
        let (ua, ub) = match (side(job_data[i].0, pha), side(job_data[i].1, phb)) {
            (Ok(a), Ok(b)) => (a, b),
            (Err(e), _) | (_, Err(e)) => return fail_with(po, &e),
        };
        match crate::combined::initial(pha, phb, &ua, &ub, jo, &mut po.rows) {
            Err(e) => {
                po.rows.clear();
                fail_with(po, &e);
                return;
            }
            Ok(crate::combined::Init::Stop) => {
                po.message = "H4 of the initial colocalisation above --init_h4: stopped there".into();
                return;
            }
            Ok(crate::combined::Init::NoCommon) => {
                po.status = crate::util::EXIT_NO_ANALYSIS;
                po.message = "no variant common to both data sets".into();
                return;
            }
            Ok(crate::combined::Init::Go) => {}
        }
        let base = match cload(job_panel[i]) {
            Ok(b) => b,
            Err(e) => return fail_with(po, &e),
        };
        let (x, y) = job_prep[i];
        let (pa, pb) = match (cprepare(x, &base, pha), cprepare(y, &base, phb)) {
            (Ok(a), Ok(b)) => (a, b),
            (Err(e), _) | (_, Err(e)) => return fail_with(po, &e),
        };
        let mut files: Vec<(B, B)> = Vec::new();
        for q in [&pa, &pb] {
            for (suffix, bytes) in q.files(o.out_cond, o.verbose) {
                let path = msg!(&j.out, &suffix);
                files.retain(|(p, _)| *p != path);
                files.push((path, bytes));
            }
        }
        po.prints = files.iter().map(|(p, b)| (p.clone(), hash(b))).collect();
        for (path, b) in files {
            emit(&parts, i, path, &b);
        }
        po.signals = (Some(pa.n()), Some(pb.n()));
        if pa.n() == 0 && pb.n() == 0 {
            warn(msg!("Both conditional analyses failed to run or find any conditionally independent signals, and so no colocalisation will be run."));
            po.message = "no signal in either data set".into();
            return;
        }
        po.rows.extend(crate::combined::pair_rows(pha, phb, &ua, &ub, &pa, &pb, jo));
    };

    // in --exact a data set's .cojo files depend on the partner (bug 2)
    let exact_refs = !comb;
    let kill_after: Option<usize> = std::env::var("PWCOCO_FAST_TEST_ABORT_AFTER").ok().and_then(|v| v.parse().ok());
    let claimed: Mutex<HashSet<(u64, usize, usize, u64)>> = Mutex::new(HashSet::new());

    // one job: everything it uses is released when it is done, whatever way it ends
    struct Done<'a> {
        data: &'a [Slot<Pheno>],
        panels: &'a [Slot<Reference>],
        preps: &'a [Slot<Prep>],
        cpanels: &'a [Slot<cojo_fast::PanelBase>],
        cpreps: &'a [Slot<crate::combined::CPrep>],
        csides: &'a [Slot<crate::combined::Side>],
        d: Vec<usize>,
        p: usize,
        q: Vec<usize>,
    }
    impl Drop for Done<'_> {
        fn drop(&mut self) {
            for &q in &self.q {
                self.preps[q].release();
                self.cpreps[q].release();
            }
            for &d in &self.d {
                self.csides[d].release();
            }
            self.panels[self.p].release();
            self.cpanels[self.p].release();
            for &d in &self.d {
                self.data[d].release();
            }
        }
    }
    let pair = |i: usize| -> PairOut {
        let mut po = PairOut { status: 0, message: String::new(), signals: (None, None), rows: Vec::new(), prints: Vec::new(), seconds: 0.0 };
        let j = &jobs[i];
        let fail_with = |po: &mut PairOut, e: &Stop| {
            po.status = e.code;
            po.message = err_text(e);
        };
        let (a, b) = job_data[i];
        let (pha, phb) = match (read_data(a), read_data(b)) {
            (Ok(x), Ok(y)) => (x, y),
            (Err(e), _) | (_, Err(e)) => {
                fail_with(&mut po, &e);
                return po;
            }
        };
        let jo = j.opts(o);
        if comb {
            cpair(i, &mut po, &pha, &phb, &jo);
            return po;
        }
        let (m1, m2) = match initial_coloc(&pha, &phb, &jo, jo.init_h4 / 100.0, &mut po.rows) {
            Err(e) => {
                po.rows.clear();
                fail_with(&mut po, &e);
                return po;
            }
            Ok(Initial::Go(m1, m2)) => (m1, m2),
            Ok(Initial::Stop) => {
                po.message = "H4 of the initial colocalisation above --init_h4: stopped there".into();
                return po;
            }
            Ok(Initial::NoCommon) => {
                if fix::on(Fix::Errors) {
                    po.status = crate::util::EXIT_NO_ANALYSIS;
                }
                po.message = "no variant common to both data sets".into();
                return po;
            }
        };
        let r = match load(job_panel[i]) {
            Ok(r) => r,
            Err(e) => {
                fail_with(&mut po, &e);
                return po;
            }
        };
        let (x, y) = job_prep[i];
        let (pa, pb) = match prepare(x, &r, &pha) {
            Err(e) => {
                fail_with(&mut po, &e);
                return po;
            }
            Ok(pa) => match prepare(y, &r, &phb) {
                Err(e) => {
                    fail_with(&mut po, &e);
                    return po;
                }
                Ok(pb) => (pa, pb),
            },
        };
        // .badfreq and .included as the two-file run writes them, in its order, and what every file
        // of the pair holds (for the clash check)
        let mut prints: Vec<(B, u64)> = Vec::new();
        let mut print = |path: B, fp: u64| {
            prints.retain(|(p, _)| *p != path);
            prints.push((path, fp));
        };
        let mut files: Vec<(B, B)> = Vec::new();
        for (q, role) in [(&pa, 1u8), (&pb, 2u8)] {
            if let Some(name) = q.p.an.badfreq_name() {
                let path = msg!(&j.out, &name);
                // in --exact ref_A after this data set's matching (and, data set 2, data set 1's)
                let b = badfreq_exact(&r, q, if role == 2 { Some(&pa) } else { None });
                print(path.clone(), hash(&b));
                files.push((path, b));
            }
            if let Some(inc) = &q.p.an.included {
                let path = msg!(&j.out, &q.p.an.included_name());
                print(path.clone(), hash(inc));
                files.push((path, inc.clone()));
            }
        }
        let (ne, no) = (pa.p.an.get_num_ind(), pb.p.an.get_num_ind());
        let ov = overlay(&r, &pa, &pb);
        let refs1 = if ne > 0 || no > 0 { cojo_refs(&pa.p.an, &|t| ov(t)) } else { Vec::new() };
        if o.out_cond && (ne > 0 || no > 0) {
            let fp = |q: usize, s: usize, refs: Option<&[B]>| {
                use std::hash::Hash;
                let mut h = std::collections::hash_map::DefaultHasher::new();
                (q, s).hash(&mut h);
                if let Some(refs) = refs {
                    refs.hash(&mut h);
                }
                std::hash::Hasher::finish(&h)
            };
            if ne > 1 {
                for s in 0..ne {
                    print(msg!(&j.out, &pa.p.an.cojo_name(s, &r)), fp(x, s, if exact_refs { Some(&refs1) } else { None }));
                }
            }
            if no > 1 {
                for s in 0..no {
                    print(msg!(&j.out, &pb.p.an.cojo_name(s, &r)), fp(y, s, None));
                }
            }
        }
        po.prints = prints;
        for (path, b) in files {
            emit(&parts, i, path, &b);
        }
        po.signals = (Some(ne), Some(no));
        if ne == 0 && no == 0 {
            warn(msg!("Both conditional analyses failed to run or find any conditionally independent signals, and so no colocalisation will be run."));
            po.message = "no signal in either data set".into();
            return po;
        }
        let refs2 = cojo_refs(&pb.p.an, &|t| ov(t));
        let same_name = j.name1 == j.name2;
        let mut rows: Vec<B> = Vec::new();
        let res = {
            let mut sink = |w: Write| match w {
                Write::Row(row) => rows.push(row),
                Write::Cojo(name, bytes) => emit(&parts, i, name, &bytes),
            };
            pair_work_shared(&pha, &phb, &m1, &m2, &r, &jo, &(&pa.p, &j.out), &pa.res, &refs1, &(&pb.p, &j.out), &pb.res, &refs2, &mut sink, &claimed, (x, y), same_name)
        };
        if let Err(e) = res {
            fail_with(&mut po, &e);
            return po;
        }
        po.rows.extend(rows);
        po
    };
    let work = |i: usize| -> PairOut {
        let t0 = Instant::now();
        let _done = Done { data: &data, panels: &panels, preps: &preps, cpanels: &cpanels, cpreps: &cpreps, csides: &csides, d: distinct(job_data[i].0, job_data[i].1), p: job_panel[i], q: distinct(job_prep[i].0, job_prep[i].1) };
        let mut po = pair(i);
        po.seconds = t0.elapsed().as_secs_f64();
        po
    };

    let mut summary: Vec<(usize, PairOut)> = Vec::new();
    let mut first_error: Option<(i32, String)> = None;
    let mut owner: HashMap<B, (u64, usize)> = HashMap::new();
    let mut clash: Option<String> = None;
    let mut last: Option<usize> = None;
    par_ordered(&exec, threads, &work, &mut |i, po, held| {
        // two jobs that would write different contents to one file: refused, nothing is written
        for (path, fp) in &po.prints {
            match owner.get(path) {
                Some(&(f, k)) if f != *fp => {
                    clash = Some(format!(
                        "{} and {} would write different contents to {}{}: give them different out (a column of --batch)",
                        jobs[k].origin,
                        jobs[i].origin,
                        s(path),
                        if exact_refs { " (in --exact a data set's .cojo files depend on the partner: bug 2)" } else { "" }
                    ));
                    return false;
                }
                Some(_) => {}
                None => {
                    owner.insert(path.clone(), (*fp, i));
                }
            }
        }
        out::replay(&held);
        let j = &jobs[i];
        let _t = crate::stages::t(crate::stages::St::Write);
        let mut po = po;
        // a file of the pair that could not be written: the pair fails (exit status 8)
        if let Some(e) = file_errors(&parts, &po.prints) {
            if po.status == 0 {
                po.status = crate::util::EXIT_WRITE;
                po.message = e;
            }
        }
        let c = colocs.get_mut(&j.out).unwrap();
        for row in &po.rows {
            c.add(row);
        }
        if let Some(e) = &c.err {
            if po.status == 0 && !po.rows.is_empty() {
                po.status = crate::util::EXIT_WRITE;
                po.message = e.clone();
            }
        }
        if po.status != 0 {
            warn(msg!("Pair ", &j.name1, " / ", &j.name2, " (", j.origin.as_str(), ") failed: ", po.message.as_str()));
            if first_error.is_none() {
                first_error = Some((po.status, po.message.clone()));
            }
        }
        let failed = po.status != 0;
        summary.push((i, po));
        last = Some(i);
        if let Some(k) = kill_after {
            if summary.len() >= k {
                out::flush();
                std::process::abort();
            }
        }
        !(failed && stop_on_error)
    });
    if std::env::var_os("PWCOCO_FAST_TEST_LIVE").is_some() {
        eprintln!(
            "pwcoco_fast: most held at once: {} data sets, {} panels, {} preparations",
            LIVE_DATA.most.load(Ordering::Relaxed),
            LIVE_PANEL.most.load(Ordering::Relaxed),
            LIVE_PREP.most.load(Ordering::Relaxed)
        );
    }
    if let Some(m) = clash {
        finish_parts(parts, None);
        for (_, c) in colocs.drain() {
            c.abandon();
        }
        return fail(EXIT_USAGE, m);
    }
    // files that could not be renamed: their pairs fail (exit status 8)
    let unrenamed = finish_parts(parts, last);
    // a .coloc that could not be written: its pairs with rows fail, the batch ends with status 8
    let mut shared: Option<String> = None;
    let mut coloc_err: HashMap<B, String> = HashMap::new();
    for out in &outs {
        if let Err(e) = colocs.remove(out).unwrap().finish() {
            shared.get_or_insert_with(|| e.cause.clone());
            coloc_err.insert(out.clone(), e.cause);
        }
    }
    for (i, p) in summary.iter_mut() {
        if p.status != 0 {
            continue;
        }
        let e = p.prints.iter().find_map(|(f, _)| unrenamed.get(f).cloned()).or_else(|| if p.rows.is_empty() { None } else { coloc_err.get(&jobs[*i].out).cloned() });
        if let Some(e) = e {
            warn(msg!("Pair ", &jobs[*i].name1, " / ", &jobs[*i].name2, " (", jobs[*i].origin.as_str(), ") failed: ", e.as_str()));
            p.status = crate::util::EXIT_WRITE;
            p.message = e.clone();
            if first_error.is_none() {
                first_error = Some((p.status, e));
            }
        }
    }
    if let Err(e) = write_summary(&o.out, &jobs, &summary) {
        shared.get_or_insert(e.cause);
    }
    if let Some(e) = shared {
        return fail(crate::util::EXIT_WRITE, e);
    }
    let secs = begin.elapsed().as_micros() as f64 / 1000000.0;
    info(msg!("Analysis finished. Computational time: ", crate::out::D(secs), " secs"));
    let failed = summary.iter().filter(|(_, p)| p.status != 0).count();
    if failed > 0 {
        warn(msg!("", failed, " of ", jobs.len(), " pairs failed: see ", &o.out, ".batch.tsv"));
        if stop_on_error {
            let (code, m) = first_error.unwrap();
            return Err(Stop { cause: m, at: "", code });
        }
        return Ok(1);
    }
    Ok(0)
}

/// The `.badfreq` of the original (bug 2): `ref_A` after the partner's (data set 1's, for data set
/// 2) and this data set's writes.
fn badfreq_exact(r: &Reference, a: &Prep, partner: Option<&Prep>) -> B {
    let mut prior: HashMap<usize, B> = HashMap::new();
    if let Some(p) = partner {
        for (t, al) in &p.p.an.ref_writes {
            prior.insert(*t, al.clone());
        }
    }
    for (t, al) in &a.p.an.ref_writes {
        prior.insert(*t, al.clone());
    }
    a.p.an.badfreq_bytes(r, &|t| prior.get(&t).cloned().unwrap_or_else(|| r.bim_allele1[t].clone()))
}

/// `ref_A` after both matchings of a two-file run: the panel's allele 1, then data set 1's writes,
/// then data set 2's.
fn overlay<'a>(r: &'a Reference, a: &Prep, b: &Prep) -> impl Fn(usize) -> B + 'a {
    let mut m: HashMap<usize, B> = HashMap::new();
    for (t, al) in a.p.an.ref_writes.iter().chain(b.p.an.ref_writes.iter()) {
        m.insert(*t, al.clone());
    }
    move |t| m.get(&t).cloned().unwrap_or_else(|| r.bim_allele1[t].clone())
}

/// `pair_work` with the `.cojo` files named under the pair's `out`, each made once per batch where it
/// cannot differ (`claimed`).
#[allow(clippy::too_many_arguments)]
fn pair_work_shared(
    pha: &Pheno,
    phb: &Pheno,
    m1: &[usize],
    m2: &[usize],
    r: &Reference,
    jo: &Opts,
    pa: &(&Prepared, &B),
    res1: &[crate::cond::CondResult],
    refs1: &[B],
    pb: &(&Prepared, &B),
    res2: &[crate::cond::CondResult],
    refs2: &[B],
    sink: &mut dyn FnMut(Write),
    claimed: &Mutex<HashSet<(u64, usize, usize, u64)>>,
    ids: (usize, usize),
    same_name: bool,
) -> R<()> {
    let out = pa.1;
    let mut o2 = jo.clone();
    o2.out_cond = false;
    let mut rows = Vec::new();
    {
        let mut s2 = |w: Write| {
            if let Write::Row(row) = w {
                rows.push(row)
            }
        };
        pair_work(pha, phb, m1, m2, r, &o2, pa.0, res1, refs1, pb.0, res2, refs2, &mut s2)?;
    }
    if jo.out_cond {
        let (ne, no) = (pa.0.an.get_num_ind(), pb.0.an.get_num_ind());
        // the order of a two-file run: data set 1's file of signal i, then data set 2's of every
        // signal; only the last write of a name counts, so data set 2's are written after all of
        // data set 1's
        // (a file is made once per out, prepared analysis, signal and reference alleles)
        let ho = hash(out);
        let claim = |k: (u64, usize, usize, u64)| same_name || claimed.lock().unwrap().insert(k);
        let (h1, h2) = (hash_refs(refs1), hash_refs(refs2));
        let mut rows1: Option<crate::cond::CojoRows> = None;
        let mut rows2: Option<crate::cond::CojoRows> = None;
        if ne > 1 {
            for i in 0..ne {
                if claim((ho, ids.0, i, h1)) {
                    let rows = rows1.get_or_insert_with(|| pa.0.an.cojo_rows(r, refs1));
                    let b = pa.0.an.cojo_bytes(&res1[i], rows)?;
                    sink(Write::Cojo(msg!(out, &pa.0.an.cojo_name(i, r)), b));
                }
            }
        }
        if no > 1 {
            for j in 0..no {
                if claim((ho, ids.1, j, h2)) {
                    let rows = rows2.get_or_insert_with(|| pb.0.an.cojo_rows(r, refs2));
                    let b = pb.0.an.cojo_bytes(&res2[j], rows)?;
                    sink(Write::Cojo(msg!(out, &pb.0.an.cojo_name(j, r)), b));
                }
            }
        }
    }
    for row in rows {
        sink(Write::Row(row));
    }
    Ok(())
}

fn hash_refs(v: &[B]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    v.hash(&mut h);
    h.finish()
}

fn hash(b: &[u8]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    b.hash(&mut h);
    h.finish()
}

/// The panel of a batch: as a two-file run loads it, with the variants named in `names`.
fn load_panel(o: &Opts, bfile: &[u8], chr: i32, names: &[B]) -> R<Reference> {
    let mut r = Reference::new(chr);
    let errors = fix::on(Fix::Errors);
    let panel_err = |what: String| -> R<Reference> {
        if errors {
            fix::fail(Fix::Errors, crate::util::EXIT_PANEL, what)
        } else {
            Err(Stop { cause: what, at: "", code: 0 })
        }
    };
    let bim = msg!(bfile, ".bim");
    if !r.read_bimfile(&bim)? {
        return panel_err(format!("{}: cannot be opened", s(&bim)));
    }
    r.match_bim(names, &[], false)?;
    r.sanitise_list()?;
    let fam = msg!(bfile, ".fam");
    if !r.read_famfile(&fam)? {
        return panel_err(format!("{}: cannot be opened", s(&fam)));
    }
    if !r.read_bedfile(&msg!(bfile, ".bed"))? {
        return panel_err(format!("{}: cannot be read", s(bfile)));
    }
    if o.maf > 0.0 && !r.filter_snp_maf(o.maf) {
        return if errors { fix::fail(Fix::Errors, crate::util::EXIT_NO_ANALYSIS, "no variant of the panel is left after the MAF filter") } else { Err(Stop { cause: "no variant of the panel is left after the MAF filter".into(), at: "", code: 0 }) };
    }
    Ok(r)
}

/// The place an output name stands for: the canonical path of its folder and its last part, so
/// that `res`, `./res` and `sub/../res` are the same place.
fn out_place(out: &[u8]) -> B {
    let dir = parent(out);
    let dir = if dir.is_empty() { b".".to_vec() } else { dir };
    let base = &out[crate::util::parent_on(out, crate::util::WINDOWS).len()..];
    msg!(canon(&dir), "/", base)
}

/// Checks before anything runs: the output folders, two spellings of one output name, duplicate
/// pairs, two files under one output name.
fn validate(o: &Opts, jobs: &[Job]) -> R<()> {
    // every output folder must exist (the batch table's too): nothing is run otherwise
    let mut places: HashMap<B, &[u8]> = HashMap::new();
    for out in std::iter::once(o.out.as_slice()).chain(jobs.iter().map(|j| j.out.as_slice())) {
        if let Some(m) = crate::run::missing_out_folder(out) {
            return fail(crate::util::EXIT_WRITE, format!("{}: no output file can be written there", m));
        }
    }
    for j in jobs {
        let p = out_place(&j.out);
        match places.get(&p) {
            Some(other) if *other != j.out.as_slice() => {
                return fail(
                    EXIT_USAGE,
                    format!("{}: out {} and out {} of another job are the same place: write it the same way in every job (the rows of both would go to one {}.coloc)", j.origin, s(&j.out), s(other), s(other)),
                );
            }
            Some(_) => {}
            None => {
                places.insert(p, &j.out);
            }
        }
    }
    let mut seen: HashMap<(B, B, B), &Job> = HashMap::new();
    let mut names: HashMap<(B, B), (B, &Job)> = HashMap::new();
    for j in jobs {
        if j.bfile.is_empty() {
            return fail(EXIT_USAGE, format!("{}: no reference panel (--bfile, or a bfile column)", j.origin));
        }
        let (c1, c2) = (canon(&j.s1), canon(&j.s2));
        if j.name1 == j.name2 && c1 != c2 {
            crate::run::same_name(&j.s1, &j.s2, &j.out, &j.origin)?;
        }
        if let Some(k) = seen.get(&(c1.clone(), c2.clone(), j.out.clone())) {
            return fail(EXIT_USAGE, format!("{} and {} are the same pair ({} and {}) with the same out", k.origin, j.origin, s(&j.s1), s(&j.s2)));
        }
        seen.insert((c1.clone(), c2.clone(), j.out.clone()), j);
        let mut sides = vec![(&c1, &j.name1), (&c2, &j.name2)];
        if j.name1 == j.name2 {
            // as in a two-file run, data set 2's files are written last
            sides.remove(0);
        }
        for (c, n) in sides {
            match names.get(&(j.out.clone(), n.clone())) {
                Some((other, k)) if other != c => {
                    return fail(
                        EXIT_USAGE,
                        format!(
                            "{} and {}: two different files are named {} ({} and {}), so their output files ({}.{}.included ...) would be the same: rename one, or give them different out",
                            k.origin,
                            j.origin,
                            s(n),
                            s(other),
                            s(c),
                            s(&j.out),
                            s(n)
                        ),
                    );
                }
                Some(_) => {}
                None => {
                    names.insert((j.out.clone(), n.clone()), (c.clone(), j));
                }
            }
        }
    }
    Ok(())
}

/// `<out>.coloc` of a batch: the rows go to `<out>.coloc.part` (with the existing file's contents
/// first), renamed to `<out>.coloc` at the end.
struct Coloc {
    target: B,
    part: B,
    f: std::fs::File,
    rows: usize,
    /// the first write that failed: the part file is not renamed (`<out>.coloc` stays as it was)
    err: Option<String>,
}

impl Coloc {
    fn open(out: &[u8]) -> R<Coloc> {
        let target = msg!(out, ".coloc");
        let part = msg!(out, ".coloc.part");
        // an existing file is copied in first (appending); only a regular file can be
        let existing = match std::fs::metadata(path_of(&target)) {
            Err(_) => Vec::new(),
            Ok(m) if !m.is_file() => return fail(crate::util::EXIT_WRITE, format!("{} exists and is not a regular file: the batch cannot append to it", s(&target))),
            Ok(_) => match std::fs::read(path_of(&target)) {
                Ok(b) => b,
                Err(e) => return fail(crate::util::EXIT_WRITE, format!("cannot read {} to append to it: {}", s(&target), out::strerror(&e))),
            },
        };
        let mut f = match std::fs::File::create(path_of(&part)) {
            Ok(f) => f,
            Err(e) => return fail(crate::util::EXIT_WRITE, format!("cannot write {}: {}", s(&part), out::strerror(&e))),
        };
        let mut head = existing;
        if head.is_empty() {
            head.extend_from_slice(COLOC_HEADER);
        }
        if let Err(e) = f.write_all(&head) {
            drop(f);
            let _ = std::fs::remove_file(path_of(&part));
            return fail(crate::util::EXIT_WRITE, format!("cannot write {}: {}", s(&part), out::strerror(&e)));
        }
        Ok(Coloc { target, part, f, rows: 0, err: None })
    }

    /// Remove the part file (an error before any pair ran).
    fn abandon(self) {
        drop(self.f);
        let _ = std::fs::remove_file(path_of(&self.part));
    }

    fn add(&mut self, row: &[u8]) {
        if self.err.is_none() {
            if let Err(e) = self.f.write_all(row) {
                self.err = Some(format!("cannot write {}: {}", s(&self.part), out::strerror(&e)));
            }
        }
        self.rows += 1;
    }

    fn finish(self) -> R<()> {
        let mut err = self.err;
        if err.is_none() {
            if let Err(e) = crate::util::close_checked(self.f) {
                err = Some(format!("cannot write {}: {}", s(&self.part), out::strerror(&e)));
            }
        } else {
            drop(self.f);
        }
        if let Some(e) = err {
            // incomplete: removed, the existing <out>.coloc is left as it was
            let _ = std::fs::remove_file(path_of(&self.part));
            return fail(crate::util::EXIT_WRITE, format!("{} ({} is left as it was)", e, s(&self.target)));
        }
        if self.rows == 0 {
            // as a two-file run that writes no row: the file is left as it was
            let _ = std::fs::remove_file(path_of(&self.part));
            return Ok(());
        }
        if let Err(e) = std::fs::rename(path_of(&self.part), path_of(&self.target)) {
            return fail(crate::util::EXIT_WRITE, format!("cannot rename {} to {}: {}", s(&self.part), s(&self.target), out::strerror(&e)));
        }
        Ok(())
    }
}

fn tsv(s: &str) -> String { s.replace(['\t', '\n', '\r'], " ") }

fn write_summary(out: &[u8], jobs: &[Job], summary: &[(usize, PairOut)]) -> R<()> {
    let name = msg!(out, ".batch.tsv");
    let tmp = msg!(out, ".batch.tsv.part");
    let mut o = String::from("job\torigin\tsum_stats1\tsum_stats2\tdataset1\tdataset2\tout\tstatus\texit\tsignals1\tsignals2\trows\tseconds\tmessage\n");
    let mut by: Vec<&(usize, PairOut)> = summary.iter().collect();
    by.sort_by_key(|x| x.0);
    let mut done = HashSet::new();
    for (i, p) in by {
        done.insert(*i);
        let j = &jobs[*i];
        let st = if p.status != 0 { "failed" } else { "ok" };
        let sg = |x: Option<usize>| x.map(|v| v.to_string()).unwrap_or_default();
        o.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{:.3}\t{}\n",
            i + 1,
            tsv(&j.origin),
            tsv(&s(&j.s1)),
            tsv(&s(&j.s2)),
            tsv(&s(&j.name1)),
            tsv(&s(&j.name2)),
            tsv(&s(&j.out)),
            st,
            p.status,
            sg(p.signals.0),
            sg(p.signals.1),
            p.rows.len(),
            p.seconds,
            tsv(&p.message)
        ));
    }
    for (i, j) in jobs.iter().enumerate() {
        if !done.contains(&i) {
            o.push_str(&format!("{}\t{}\t{}\t{}\t{}\t{}\t{}\tnot_run\t\t\t\t0\t0.000\tnot run: an earlier pair failed (--batch-stop-on-error)\n", i + 1, tsv(&j.origin), tsv(&s(&j.s1)), tsv(&s(&j.s2)), tsv(&s(&j.name1)), tsv(&s(&j.name2)), tsv(&s(&j.out))));
        }
    }
    if let Err(e) = crate::util::write_checked(&tmp, o.as_bytes(), false) {
        let _ = std::fs::remove_file(path_of(&tmp));
        return fail(crate::util::EXIT_WRITE, e);
    }
    if let Err(e) = std::fs::rename(path_of(&tmp), path_of(&name)) {
        return fail(crate::util::EXIT_WRITE, format!("cannot rename {} to {}: {}", s(&tmp), s(&name), out::strerror(&e)));
    }
    Ok(())
}

// ---------------------------------------------------------------- building the jobs

/// Lines of a list file: one path per line; blank lines skipped, CRLF and a byte-order mark accepted,
/// relative paths relative to the list's folder.
pub fn read_list(file: &[u8]) -> R<Vec<B>> {
    let data = match std::fs::read(path_of(file)) {
        Ok(d) => d,
        Err(e) => return fail(EXIT_USAGE, format!("{}: {}", s(file), out::strerror(&e))),
    };
    let dir = parent(file);
    let mut v = Vec::new();
    for l in text_lines(&data) {
        let t = trim(l);
        if t.is_empty() {
            continue;
        }
        v.push(rel(&dir, t));
    }
    if v.is_empty() {
        return fail(EXIT_USAGE, format!("{}: no path in the list", s(file)));
    }
    Ok(v)
}

fn trim(b: &[u8]) -> &[u8] {
    let mut a = 0;
    let mut e = b.len();
    while a < e && (b[a] == b' ' || b[a] == b'\t') {
        a += 1;
    }
    while e > a && (b[e - 1] == b' ' || b[e - 1] == b'\t') {
        e -= 1;
    }
    &b[a..e]
}

fn text_lines(d: &[u8]) -> Vec<&[u8]> {
    let d = d.strip_prefix(b"\xef\xbb\xbf").unwrap_or(d);
    d.split(|&c| c == b'\n').map(|l| l.strip_suffix(b"\r").unwrap_or(l)).collect()
}

fn parent(p: &[u8]) -> B { crate::util::parent_on(p, crate::util::WINDOWS) }

fn rel(dir: &[u8], p: &[u8]) -> B {
    if crate::util::is_absolute_on(p, crate::util::WINDOWS) || dir.is_empty() {
        p.to_vec()
    } else {
        msg!(dir, p)
    }
}

/// The jobs of the command line: every file of `--sum_stats1` (and `--sum_stats1_list`) against
/// every file of `--sum_stats2` (and `--sum_stats2_list`), in the order given.
pub fn jobs_of_lists(o: &Opts, s1: &[B], s2: &[B]) -> Vec<Job> {
    let mut v = Vec::new();
    for a in s1 {
        for b in s2 {
            v.push(Job::from_opts(o, a.clone(), b.clone(), format!("pair {}", v.len() + 1)));
        }
    }
    v
}

const TABLE_COLS: [&str; 13] = ["sum_stats1", "sum_stats2", "bfile", "chr", "out", "n1", "n2", "n1_case", "n2_case", "pve1", "pve2", "p_cutoff1", "p_cutoff2"];

/// The jobs of `--batch TABLE`.
pub fn jobs_of_table(o: &Opts, table: &[u8], s1_cli: &[B], s2_cli: &[B]) -> R<Vec<Job>> {
    let data = match std::fs::read(path_of(table)) {
        Ok(d) => d,
        Err(e) => return fail(EXIT_USAGE, format!("--batch {}: {}", s(table), out::strerror(&e))),
    };
    let dir = parent(table);
    let lines = text_lines(&data);
    let mut it = lines.iter().enumerate().filter(|(_, l)| !trim(l).is_empty());
    let (_, head) = match it.next() {
        Some(h) => h,
        None => return fail(EXIT_USAGE, format!("--batch {}: the table is empty (it needs a header line and one row per job)", s(table))),
    };
    let cols: Vec<String> = head.split(|&c| c == b'\t').map(|c| s(trim(c))).collect();
    for (k, c) in cols.iter().enumerate() {
        if !TABLE_COLS.contains(&c.as_str()) {
            return fail(EXIT_USAGE, format!("--batch {}: unknown column {:?} (the columns are {})", s(table), c, TABLE_COLS.join(", ")));
        }
        if cols[..k].contains(c) {
            return fail(EXIT_USAGE, format!("--batch {}: the column {} is in the header twice", s(table), c));
        }
    }
    // every column is optional: an absent column, or an empty cell, takes the command line's value
    let mut jobs = Vec::new();
    let mut rows = 0;
    for (li, l) in it {
        rows += 1;
        let cells: Vec<&[u8]> = l.split(|&c| c == b'\t').map(trim).collect();
        if cells.len() != cols.len() {
            return fail(EXIT_USAGE, format!("--batch {} line {}: {} cells, the header has {} (one cell per column, separated by tabs; an empty cell takes the command line's value)", s(table), li + 1, cells.len(), cols.len()));
        }
        let cell = |name: &str| -> Option<&[u8]> { cols.iter().position(|c| c == name).and_then(|k| cells.get(k).copied()).filter(|c| !c.is_empty()) };
        let origin = format!("line {} of {}", li + 1, s(&filename(table)));
        let paths = |name: &str, cli: &[B]| -> R<Vec<B>> {
            match cell(name) {
                None => {
                    if cli.is_empty() {
                        fail(EXIT_USAGE, format!("{}: no {} (neither in the table nor --{} on the command line)", origin, name, name))
                    } else {
                        Ok(cli.to_vec())
                    }
                }
                Some(c) => {
                    if let Some(f) = c.strip_prefix(b"@") {
                        read_list(&rel(&dir, f))
                    } else {
                        let items: Vec<&[u8]> = c.split(|&x| x == b',').map(trim).collect();
                        if items.iter().any(|x| x.is_empty()) {
                            return fail(EXIT_USAGE, format!("{}, column {}: {:?} has an empty item (files are separated by single commas)", origin, name, s(c)));
                        }
                        Ok(items.into_iter().map(|x| rel(&dir, x)).collect())
                    }
                }
            }
        };
        let a = paths("sum_stats1", s1_cli)?;
        let b = paths("sum_stats2", s2_cli)?;
        // the command line's check of the same option (run::checked_value), in both modes
        let num = |name: &str, dflt: f64| -> R<f64> {
            match cell(name) {
                None => Ok(dflt),
                Some(c) => match crate::run::checked_value(name, c) {
                    Ok(v) => Ok(v),
                    Err((_, m)) => fail(EXIT_USAGE, format!("{}, column {}: {}", origin, name, m)),
                },
            }
        };
        let n1 = num("n1", o.n1)?;
        let n2 = num("n2", o.n2)?;
        let n1c = num("n1_case", o.n1_case)?;
        let n2c = num("n2_case", o.n2_case)?;
        let pve1 = num("pve1", o.pve1)?;
        let pve2 = num("pve2", o.pve2)?;
        let p1 = num("p_cutoff1", o.p_cutoff1)?;
        let p2 = num("p_cutoff2", o.p_cutoff2)?;
        let bfile = cell("bfile").map(|c| rel(&dir, c)).unwrap_or_else(|| o.bfile.clone());
        if bfile.is_empty() {
            return fail(EXIT_USAGE, format!("{}: no bfile (neither in the table nor --bfile)", origin));
        }
        let chr = num("chr", o.chr as f64)? as i32;
        let out = cell("out").map(|c| rel(&dir, c)).unwrap_or_else(|| o.out.clone());
        for x in &a {
            for y in &b {
                let mut j = Job::from_opts(o, x.clone(), y.clone(), origin.clone());
                j.bfile = bfile.clone();
                j.chr = chr;
                j.out = out.clone();
                j.n1 = n1;
                j.n2 = n2;
                j.n1_case = n1c;
                j.n2_case = n2c;
                j.pve1 = pve1;
                j.pve2 = pve2;
                j.p_cutoff1 = p1;
                j.p_cutoff2 = p2;
                jobs.push(j);
            }
        }
    }
    if rows == 0 {
        return fail(EXIT_USAGE, format!("--batch {}: the table has a header but no job", s(table)));
    }
    Ok(jobs)
}

/// The default mode's folder mode (corrections 9 and 10): the files of each folder in name order
/// (bytes), sub-folders skipped; without `--pairwise` the files of the same name in both folders
/// (as the help text and the wiki describe it), named `<file>.exp` and `<file>.out`; with it every
/// pair, names as they are. Each pair is run as a two-file run would run it.
pub fn folder_mode(o: &Opts, begin: Instant) -> R<i32> {
    let list = |dir: &[u8]| -> R<Vec<(B, B)>> {
        let rd = match std::fs::read_dir(path_of(dir)) {
            Ok(r) => r,
            Err(e) => return fail(crate::util::EXIT_INPUT, format!("{}: {}", s(dir), out::strerror(&e))),
        };
        let mut v = Vec::new();
        let mut subs = 0usize;
        for e in rd.flatten() {
            let p = e.path();
            if p.is_dir() {
                subs += 1;
                continue;
            }
            v.push((bytes_of_os(p.as_os_str()), bytes_of_os(&e.file_name())));
        }
        v.sort_by(|a, b| a.1.cmp(&b.1));
        if subs > 0 {
            fix::note(Fix::FolderMode, format!("{}: {} sub-folders skipped (the original reads a sub-folder as an empty file and crashes, and reads the files inside it too)", s(dir), subs));
        }
        Ok(v)
    };
    let f1 = list(&o.phen1_file)?;
    let f2 = list(&o.phen2_file)?;
    let mut jobs = Vec::new();
    for (p1, n1) in &f1 {
        for (p2, n2) in &f2 {
            if !o.pairwise && n1 != n2 {
                continue;
            }
            let mut j = Job::from_opts(o, p1.clone(), p2.clone(), format!("pair {}", jobs.len() + 1));
            if !o.pairwise {
                j.name1 = msg!(n1, ".exp");
                j.name2 = msg!(n2, ".out");
            }
            jobs.push(j);
        }
    }
    fix::note(
        Fix::FolderMode,
        format!(
            "folder mode: {} pairs, files in name order{}, each pair run on its own (the original takes the folders' directory order, {}, and reads every pair after the first out of bounds)",
            jobs.len(),
            if o.pairwise { "" } else { ", files of the same name paired" },
            if o.pairwise { "every pair" } else { "every pair whatever the names" }
        ),
    );
    if jobs.is_empty() {
        return fail(crate::util::EXIT_INPUT, if o.pairwise { "folder mode: no pair of files" } else { "folder mode: no file name is in both folders (use --pairwise for every pair)" });
    }
    let mem = Members { cs1: o.cond_ssize, cs2: o.cond_ssize, v1: o.verbose, v2: o.verbose };
    run_batch(o, jobs, mem, false, begin)
}
