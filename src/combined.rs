// SPDX-License-Identifier: GPL-3.0-or-later
//! The combined engine (`--engine combined`, default mode only): PWCoCo's flow with the two
//! methods taken from the organisation's tools instead of this crate's own ports of PWCoCo's code.
//!
//! * reading the summary statistics: this crate's (`pheno.rs`, the default mode's rules, `--n1`,
//!   `--n1_case`, `--pve1`); each data set is then handed to cojo_fast as the `.ma` text GCTA reads
//!   (the 9th column, cases, is not part of GCTA's format and is not used by either method);
//! * matching to the panel, allele and frequency checks, the MAF filter, the phenotypic variance,
//!   the effective N, the stepwise selection and the conditional estimates: cojo_fast's
//!   (`run::read_and_match`, `cojo::Engine::stepwise_slct`, `cojo::Engine::massoc_cond`, in
//!   cojo_fast's default mode);
//! * every colocalisation: coloc_fast's `coloc.abf` (`abf::coloc_abf_ordered`, its default mode:
//!   joined rows in the order of data set 1);
//! * the flow (initial colocalisation, its `--init_h4` stop, which data sets are conditioned on
//!   what, which pairs of them are colocalised) and the output files: PWCoCo's.
//!
//! What the glue decides itself, where neither tool has a rule (each as PWCoCo does it):
//! a signal's conditioned data set is the data set conditioned on every other signal (on the one
//! signal when there is only one); coloc is given, from each side, the variants both sides have;
//! the frequency given to coloc for a conditioned variant is the panel's (cojo_fast's `freq_geno`)
//! and the sample size the stated N (`--cond_ssize`: cojo_fast's effective N); a conditioned
//! variant whose estimate cojo_fast reports as missing (`NA` in a `.cma.cojo` file: collinear with
//! the signals, or no variance) is left out; rows coloc refuses (a frequency not strictly between 0
//! and 1, a name given twice: the first row is kept) are left out and counted in the log.
use crate::coloc::COLOC_HEADER;
use crate::out::{critical, info, warn, G};
use crate::pheno::{CType, Pheno};
use crate::run::Opts;
use crate::util::{fail, B, EXIT_INPUT, EXIT_NO_ANALYSIS, EXIT_NUMERIC, EXIT_PANEL, R};
use cojo_fast::cojo::{Engine, Params};
use cojo_fast::run::{cond_output, read_and_match, Log as CojoLog, Opts as CojoOpts, Panel, PanelBase};
use coloc_fast::abf::{adjust_prior, checked_pair, prepare as coloc_prepare, prepare_numeric, summary_of, Dataset, Numeric, Prepared};
use fast_base::Frame;
use fast_base::Value;
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicBool, Ordering};

static ON: AtomicBool = AtomicBool::new(false);

/// `--engine combined` was given.
pub fn on() -> bool { ON.load(Ordering::Relaxed) }
pub fn set(v: bool) { ON.store(v, Ordering::Relaxed) }

/// cojo_fast's loops run on rayon's pool: as many threads as `--threads`.
pub fn init_threads(n: i32) { let _ = rayon::ThreadPoolBuilder::new().num_threads(n.max(1) as usize).build_global(); }

fn s(b: &[u8]) -> String { String::from_utf8_lossy(b).into_owned() }

/// One data set as coloc takes it (`beta`, `varbeta`, `MAF`, `N`, `type`), with the row of each
/// name. Made once per data set (once per batch for a data set as read) and only read afterwards.
#[derive(Clone, Default)]
pub struct Side {
    pub snp: Vec<B>,
    pub beta: Vec<f64>,
    pub varbeta: Vec<f64>,
    pub maf: Vec<f64>,
    pub n: Vec<f64>,
    pub cc: bool,
    index: HashMap<B, usize>,
}

impl Side {
    /// Adds a row coloc can take (a frequency strictly between 0 and 1, finite numbers, a name not
    /// seen before); false if it is left out.
    fn add(&mut self, snp: &[u8], beta: f64, varbeta: f64, maf: f64, n: f64) -> bool {
        if !(maf > 0.0 && maf < 1.0 && beta.is_finite() && varbeta.is_finite() && varbeta > 0.0 && !n.is_nan()) || self.index.contains_key(snp) {
            return false;
        }
        self.index.insert(snp.to_vec(), self.snp.len());
        self.snp.push(snp.to_vec());
        self.beta.push(beta);
        self.varbeta.push(varbeta);
        self.maf.push(maf);
        self.n.push(n);
        true
    }

    /// coloc_fast's `check_dataset` and `process.dataset` on the rows `rows` (in that order). With
    /// one N for all of them: `prepare_numeric`, its entry point for numbers without names (the
    /// same checks, messages and numbers); otherwise `prepare` on the named dataset.
    fn prepare(&self, rows: &[usize], k: &str) -> Prepared {
        let tg = crate::stages::t(crate::stages::St::ColocIn);
        let take = |v: &[f64]| -> Vec<f64> { rows.iter().map(|&i| v[i]).collect() };
        let (beta, varbeta, maf) = (take(&self.beta), take(&self.varbeta), take(&self.maf));
        let n0 = rows.first().map(|&i| self.n[i]).unwrap_or(f64::NAN);
        let one_n = !rows.is_empty() && rows.iter().all(|&i| self.n[i] == n0);
        drop(tg);
        let _tp = crate::stages::t(crate::stages::St::ColocPrepare);
        if one_n {
            return prepare_numeric(&Numeric { beta: &beta, varbeta: &varbeta, maf: &maf, n: n0, quant: !self.cc }, k);
        }
        let mut d = Dataset::default();
        d.set("snp", Value::str(rows.iter().map(|&i| s(&self.snp[i])).collect::<Vec<String>>()));
        d.set("beta", Value::dbl(beta));
        d.set("varbeta", Value::dbl(varbeta));
        d.set("MAF", Value::dbl(maf));
        d.set("N", Value::dbl(take(&self.n)));
        d.set("type", Value::str(vec![if self.cc { "cc" } else { "quant" }]));
        coloc_prepare(&d, k)
    }
}

/// The data set as read, for coloc; the number of rows left out.
pub fn side_of_pheno(ph: &Pheno) -> (Side, usize) {
    let _t = crate::stages::t(crate::stages::St::ColocIn);
    let mut o = Side { cc: ph.ctype == CType::Cc, ..Default::default() };
    let mut dropped = 0;
    for i in 0..ph.snp_name.len() {
        if !o.add(&ph.snp_name[i], ph.beta[i], ph.se[i] * ph.se[i], ph.freq[i], ph.n[i]) {
            dropped += 1;
        }
    }
    (o, dropped)
}

/// The data set as read, for coloc, with the rows coloc refuses counted in the log.
pub fn uncond(ph: &Pheno) -> Side {
    let (side, d) = side_of_pheno(ph);
    if d > 0 {
        info(msg!("[", &ph.name, "] ", d, " rows left out of the colocalisations (a frequency not strictly between 0 and 1, or a name given before): coloc refuses them."));
    }
    side
}

fn labf(df: &Frame, name: &str) -> Result<Vec<f64>, String> {
    match df.get(name) {
        Some(Value::Dbl(v, _)) => Ok(v.clone()),
        _ => Err(format!("coloc_fast returned no {name}")),
    }
}

/// coloc_fast's `coloc.abf` on the variants both sides have: (nsnps, H0, ..., H4). The steps of its
/// `coloc_abf_ordered` (without `--exact`'s order), from its public parts: each dataset checked and
/// processed on its own rows (in its own order), the priors adjusted, the joined rows in the order
/// of dataset 1, the posteriors (`summary_of`). The rows are joined here by the index of names, so
/// no table of names is made or merged.
fn coloc(a: &Side, b: &Side, o: &Opts) -> Result<[f64; 6], String> {
    let tin = crate::stages::t(crate::stages::St::ColocIn);
    let mut ka = Vec::new();
    let mut jb = Vec::new();
    for (i, nm) in a.snp.iter().enumerate() {
        if let Some(&j) = b.index.get(nm.as_slice()) {
            ka.push(i);
            jb.push(j);
        }
    }
    let mut kb = jb.clone();
    kb.sort_unstable();
    let at: Vec<usize> = jb.iter().map(|j| kb.binary_search(j).unwrap()).collect();
    drop(tin);
    if ka.is_empty() {
        return Err("no variant in common".into());
    }
    let (c1, c2) = (a.prepare(&ka, "1"), b.prepare(&kb, "2"));
    let mut w = Vec::new();
    let tf = crate::stages::t(crate::stages::St::ColocFinish);
    let (df1, df2) = checked_pair(&c1, &c2, &mut w)?;
    let p1 = adjust_prior(o.p1, ka.len(), "1", &mut w);
    let p2 = adjust_prior(o.p2, kb.len(), "2", &mut w);
    let l1 = labf(df1, "lABF.df1")?;
    let l2all = labf(df2, "lABF.df2")?;
    let l2: Vec<f64> = at.iter().map(|&j| l2all[j]).collect();
    let (r, _) = summary_of(&l1, &l2, p1, p2, o.p3, &mut w)?;
    drop(tf);
    for m in w {
        if !m.starts_with("estimating sdY") && !m.starts_with("minimum p value") {
            info(msg!("coloc_fast: ", m.as_str()));
        }
    }
    Ok(r)
}

/// A row of `<out>.coloc`. coloc returns no `log_abf_all` (the log of the normalising sum): NA.
fn row(n1: &[u8], n2: &[u8], s1: &[u8], s2: &[u8], r: &[f64; 6]) -> B {
    msg!(n1, "\t", n2, "\t", s1, "\t", s2, "\t", r[0] as usize, "\t", G(r[1]), "\t", G(r[2]), "\t", G(r[3]), "\t", G(r[4]), "\t", G(r[5]), "\tNA\n")
}

fn log_pp(r: &[f64; 6]) {
    info(msg!("H0: ", G(r[1]), "; H1: ", G(r[2]), "; H2: ", G(r[3]), "; H3: ", G(r[4]), "; H4: ", G(r[5]), " (coloc_fast, ", r[0] as usize, " SNPs)."));
}

/// The outcome of the initial colocalisation.
pub enum Init {
    Go,
    Stop,
    NoCommon,
}

/// The initial (unconditioned) colocalisation; its row goes to `rows`.
pub fn initial(ph1: &Pheno, ph2: &Pheno, a: &Side, b: &Side, o: &Opts, rows: &mut Vec<B>) -> R<Init> {
    if !a.snp.iter().any(|n| b.index.contains_key(n)) {
        info(msg!("Stopping algorithm as no SNPs included in initial colocalisation analysis."));
        return Ok(Init::NoCommon);
    }
    let r = match coloc(a, b, o) {
        Ok(r) => r,
        Err(e) => return fail(EXIT_NO_ANALYSIS, format!("the initial colocalisation failed (coloc_fast: {})", e.replace('\n', " "))),
    };
    info(msg!("Unconditioned colocalisation results."));
    log_pp(&r);
    rows.push(row(&ph1.name, &ph2.name, b"unconditioned", b"unconditioned", &r));
    if r[5] > o.init_h4 / 100.0 {
        info(msg!("Stopping algorithm as H4 for initial colocalisation analysis is already at or above threshold (", crate::out::D(o.init_h4), "%)."));
        return Ok(Init::Stop);
    }
    Ok(Init::Go)
}

/// cojo_fast's options for PWCoCo's: the same controls where cojo_fast has them.
fn cojo_opts(o: &Opts) -> CojoOpts {
    let mut c = CojoOpts::default();
    c.bfile = s(&o.bfile);
    c.out = String::new();
    c.chr = o.chr.max(0);
    c.maf = o.maf;
    c.diff_freq = o.freq_threshold;
    c.collinear = o.collinear;
    c.wind = o.ld_window as i32;
    c.slct = true;
    c.want_cma = false;
    c.quiet = true;
    c
}

/// The panel (cojo_fast's), with the variants named in `names`.
pub fn load_panel(bfile: &[u8], names: &HashSet<B>) -> R<PanelBase> {
    match PanelBase::load_for(&s(bfile), names) {
        Ok(p) => Ok(p),
        Err(e) => fail(EXIT_PANEL, format!("cojo_fast: {}", e)),
    }
}

/// A data set after matching, selection and conditioning: what its pairs need.
pub struct CPrep {
    pub name: B,
    /// the `.included` file (none when no variant matched)
    pub included: Option<B>,
    /// cojo_fast's `.badsnps` and `.freq.badsnps` (written with `--verbose`)
    pub badsnps: Option<String>,
    pub freq_badsnps: Option<String>,
    /// the signals, named as in `<out>.coloc` (a `*` after the only one)
    pub signals: Vec<B>,
    /// each signal's data set conditioned on the others
    pub cond: Vec<Side>,
    /// `.cojo` files (`--out_cond`, two signals or more): (name after `<out>`, contents)
    pub cojo: Vec<(B, B)>,
}

impl CPrep {
    pub fn n(&self) -> usize { self.signals.len() }

    /// Every file of this data set: (name after `<out>`, contents).
    pub fn files(&self, out_cond: bool, verbose: bool) -> Vec<(B, B)> {
        let mut v = Vec::new();
        if verbose {
            if let Some(b) = &self.badsnps {
                v.push((msg!(".", &self.name, ".badsnps"), b.clone().into_bytes()));
            }
            if let Some(b) = &self.freq_badsnps {
                v.push((msg!(".", &self.name, ".freq.badsnps"), b.clone().into_bytes()));
            }
        }
        if let Some(inc) = &self.included {
            v.push((msg!(".", &self.name, ".included"), inc.clone()));
        }
        if out_cond {
            v.extend(self.cojo.iter().cloned());
        }
        v
    }
}

/// The data set as the `.ma` text GCTA reads: `SNP A1 A2 freq b se p N`, one row per row read.
fn ma_text(ph: &Pheno) -> B {
    let mut t = b"SNP\tA1\tA2\tfreq\tb\tse\tp\tN\n".to_vec();
    for i in 0..ph.snp_name.len() {
        t.extend(msg!(&ph.snp_name[i], "\t", &ph.allele1[i], "\t", &ph.allele2[i], "\t"));
        t.extend(format!("{:e}\t{:e}\t{:e}\t{:e}\t{:e}\n", ph.freq[i], ph.beta[i], ph.se[i], ph.pval[i], ph.n[i]).into_bytes());
    }
    t
}

/// Matching, selection and conditioning of one data set with cojo_fast.
pub fn prepare(ph: &Pheno, base: &PanelBase, o: &Opts, p_cutoff: f64) -> R<CPrep> {
    let co = cojo_opts(o);
    let mut log = CojoLog { lines: Vec::new(), quiet: true };
    let name = ph.name.clone();
    let mut prep = CPrep { name: name.clone(), included: None, badsnps: None, freq_badsnps: None, signals: Vec::new(), cond: Vec::new(), cojo: Vec::new() };
    let flush = |log: &mut CojoLog| {
        for l in log.lines.drain(..) {
            if !l.is_empty() {
                info(msg!("[", &name, "] cojo_fast: ", l.trim_start_matches('\n')));
            }
        }
    };
    let tmatch = crate::stages::t(crate::stages::St::Match);
    let panel = match Panel::new(base, &co, &mut log) {
        Ok(p) => p,
        Err(e) => {
            flush(&mut log);
            return fail(EXIT_PANEL, format!("cojo_fast: {}", e));
        }
    };
    let tt = crate::stages::t(crate::stages::St::MatchText);
    let ma = ma_text(ph);
    drop(tt);
    let mut mt = match read_and_match(&panel, &co, &ma, &s(&ph.name), &mut log) {
        Ok(m) => m,
        Err(e) => {
            flush(&mut log);
            prep.badsnps = e.badsnps;
            prep.freq_badsnps = e.freq_badsnps;
            if e.msg.starts_with("none of the SNPs") {
                warn(msg!("[", &ph.name, "] no variant left after matching to the panel (cojo_fast: ", e.msg.as_str(), "): the data set has no signal"));
                return Ok(prep);
            }
            return fail(EXIT_INPUT, format!("[{}] cojo_fast: {}", s(&ph.name), e.msg.replace('\n', " ")));
        }
    };
    drop(ma);
    prep.badsnps = mt.badsnps.take();
    prep.freq_badsnps = mt.freq_badsnps.take();
    // --pve1/--pve2/--pve_file: the variance given replaces cojo_fast's estimate, and the effective
    // N of every variant is made again from it with the formula of `read_and_match`
    if ph.variance > 0.0 && ph.variance != mt.data.vp {
        info(msg!("[", &ph.name, "] the phenotypic variance given (", G(ph.variance), ") replaces cojo_fast's estimate (", G(mt.data.vp), ")"));
        let d = &mut mt.data;
        d.vp = ph.variance;
        for j in 0..d.m() {
            d.nd[j] = (d.vp - d.msx[j] * d.beta[j] * d.beta[j]) / (d.msx[j] * d.se[j] * d.se[j]) + 1.0;
        }
    }
    drop(tmatch);
    let tw = crate::stages::t(crate::stages::St::Write);
    let bim = &base.bim;
    let d = &mt.data;
    let vname = |j: usize| -> B { bim.name.get(mt.idx[j] as usize).to_vec() };
    // the .included file, PWCoCo's columns (in cojo_fast's order of variants: the panel's)
    let mut inc = msg!("SNP\tBP\tChisq\tB\tSE\tPval\tFreq\n");
    for j in 0..d.m() {
        inc.extend(msg!(vname(j), "\t", d.bp[j], "\t", G(d.chisq[j]), "\t", G(d.beta[j]), "\t", G(d.se[j]), "\t", G(d.pval[j]), "\t", G(d.freq[j]), "\n"));
    }
    prep.included = Some(inc);
    drop(tw);
    let top: u64 = if o.top_snp >= 1e10 || !(o.top_snp > 0.0) { 10_000_000_000 } else { o.top_snp as u64 };
    let par = || Params { wind: o.ld_window as i32, p_cutoff, collinear: o.collinear };
    let mut eng = Engine::new(d, par());
    eng.compute_cma = false;
    eng.rank_by_chisq = true;
    let tsel = crate::stages::t(crate::stages::St::Select);
    let sel = eng.stepwise_slct(0, top);
    drop(tsel);
    for l in eng.log.drain(..) {
        log.say(l);
    }
    if eng.zero_ties_changed > 0 {
        log.say(format!("{} round(s) with conditional p-values tied at 0: the largest conditional chi-square was taken (cojo_fast's default)", eng.zero_ties));
    }
    flush(&mut log);
    let sel = match sel {
        Ok(s) => s,
        Err(e) => return fail(EXIT_NUMERIC, format!("[{}] cojo_fast's selection stops: {}", s(&ph.name), e.replace('\n', " "))),
    };
    let k = sel.slct.len();
    if k == 0 {
        warn(msg!("[", &ph.name, "] No SNPs have been selected by the step-wise selection algorithm. Using the unconditioned dataset."));
        return Ok(prep);
    }
    info(msg!("[", &ph.name, "] ", k, " signals selected by cojo_fast (", eng.snpnum_backward, " SNPs eliminated by backward selection)."));
    drop(eng);
    // the stated N of a variant: its first row
    let mut first: HashMap<&[u8], usize> = HashMap::with_capacity(ph.snp_name.len());
    for (i, n) in ph.snp_name.iter().enumerate() {
        first.entry(n.as_slice()).or_insert(i);
    }
    for i in 0..k {
        let (given, rem): (Vec<usize>, Vec<usize>) = if k == 1 {
            (sel.slct.clone(), sel.remain.clone())
        } else {
            let mut r = sel.remain.clone();
            r.push(sel.slct[i]);
            (sel.slct.iter().copied().filter(|&x| x != sel.slct[i]).collect(), r)
        };
        let tc = crate::stages::t(crate::stages::St::CondTool);
        let mut e = Engine::new(d, par());
        e.compute_cma = false;
        let vals = match e.massoc_cond(&given, &rem) {
            Ok(v) => v,
            Err(m) => return fail(EXIT_NUMERIC, format!("[{}] cojo_fast's conditional analysis stops: {}", s(&ph.name), m.replace('\n', " "))),
        };
        drop(tc);
        let tg = crate::stages::t(crate::stages::St::CondGlue);
        let mut side = Side { cc: ph.ctype == CType::Cc, ..Default::default() };
        for (t, &j) in rem.iter().enumerate() {
            let (bc, se, pc) = (vals.0[t], vals.1[t], vals.2[t]);
            if pc > 1.5 {
                continue; // NA in cojo_fast's .cma.cojo
            }
            let nm = vname(j);
            let n = if o.cond_ssize { d.nd[j] } else { first.get(nm.as_slice()).map(|&r| ph.n[r]).unwrap_or(f64::NAN) };
            let maf = 0.5 * d.mu[j];
            side.add(&nm, bc, se * se, maf, n);
        }
        drop(tg);
        let sig = vname(sel.slct[i]);
        let _tw = crate::stages::t(crate::stages::St::Write);
        if o.out_cond && k > 1 {
            let text = cond_output(bim, &mt, &rem, &vals, -1.0, 6);
            prep.cojo.push((msg!(".", &ph.name, ".", &sig, ".cojo"), text.into_bytes()));
        }
        let mut shown = sig.clone();
        if k == 1 {
            shown.push(b'*');
        }
        prep.signals.push(shown);
        prep.cond.push(side);
    }
    Ok(prep)
}

/// Every colocalisation of a pair past the initial one, in PWCoCo's order (each signal of data set 1
/// and "unconditioned", each of data set 2 and "unconditioned", without the first row again).
pub fn pair_rows(ph1: &Pheno, ph2: &Pheno, u1: &Side, u2: &Side, p1: &CPrep, p2: &CPrep, o: &Opts) -> Vec<B> {
    let (ne, no) = (p1.n(), p2.n());
    info(msg!("There are ", ne, " selected SNPs in the exposure dataset and ", no, " in the outcome dataset."));
    let mut rows = Vec::new();
    for i in 0..=ne {
        for j in 0..=no {
            if i == ne && j == no {
                continue;
            }
            let (a, s1): (&Side, &[u8]) = if i < ne { (&p1.cond[i], &p1.signals[i]) } else { (u1, b"unconditioned") };
            let (b, s2): (&Side, &[u8]) = if j < no { (&p2.cond[j], &p2.signals[j]) } else { (u2, b"unconditioned") };
            match coloc(a, b, o) {
                Ok(r) => {
                    info(msg!("Conditioned results for SNP1: ", s1, ", SNP2: ", s2));
                    log_pp(&r);
                    rows.push(row(&ph1.name, &ph2.name, s1, s2, &r));
                }
                Err(e) => critical(msg!("Could not colocalise ", s1, " and ", s2, ": coloc_fast: ", e.replace('\n', " "))),
            }
        }
    }
    rows
}

/// The variant names a data set's file can give (for loading the panel).
pub fn names_of(files: &[&[u8]]) -> HashSet<B> {
    let mut h = HashSet::new();
    for f in files {
        h.extend(crate::pheno::candidate_names(f));
    }
    h
}

fn append(out: &[u8], rows: &[B]) {
    let _t = crate::stages::t(crate::stages::St::Write);
    for r in rows {
        crate::coloc::append_row(out, r);
    }
}

/// A two-file run with the combined engine (after the log is open and the files are checked).
pub fn run_two_file(o: &Opts, begin: std::time::Instant) -> R<i32> {
    let _ = COLOC_HEADER;
    init_threads(o.threads);
    info(msg!("Engine: combined (cojo_fast for matching, selection and conditioning; coloc_fast for colocalisation)."));
    let tr = crate::stages::t(crate::stages::St::Read);
    let ph1 = crate::pheno::init_pheno(&o.phen1_file, &crate::util::filename(&o.phen1_file), o.n1, o.n1_case, o.pve1, &o.pve_file1)?;
    let ph2 = crate::pheno::init_pheno(&o.phen2_file, &crate::util::filename(&o.phen2_file), o.n2, o.n2_case, o.pve2, &o.pve_file2)?;
    drop(tr);
    if ph1.failed || ph2.failed {
        return fail(EXIT_INPUT, "a summary-statistics file could not be read (see the log)");
    }
    let (u1, u2) = (uncond(&ph1), uncond(&ph2));
    let mut rows = Vec::new();
    match initial(&ph1, &ph2, &u1, &u2, o, &mut rows)? {
        Init::Stop => {
            append(&o.out, &rows);
            return Ok(0);
        }
        Init::NoCommon => return fail(EXIT_NO_ANALYSIS, "no variant common to both data sets"),
        Init::Go => {}
    }
    let tp = crate::stages::t(crate::stages::St::Panel);
    let base = load_panel(&o.bfile, &names_of(&[&o.phen1_file, &o.phen2_file]))?;
    drop(tp);
    append(&o.out, &rows);
    let p1 = prepare(&ph1, &base, o, o.p_cutoff1)?;
    let p2 = prepare(&ph2, &base, o, o.p_cutoff2)?;
    for p in [&p1, &p2] {
        for (suffix, bytes) in p.files(o.out_cond, o.verbose) {
            let _t = crate::stages::t(crate::stages::St::Write);
            crate::cond::write_file_or_warn(&msg!(&o.out, &suffix), &bytes);
        }
    }
    if p1.n() == 0 && p2.n() == 0 {
        warn(msg!("Both conditional analyses failed to run or find any conditionally independent signals, and so no colocalisation will be run."));
        return Ok(0);
    }
    let rows = pair_rows(&ph1, &ph2, &u1, &u2, &p1, &p2, o);
    append(&o.out, &rows);
    let secs = begin.elapsed().as_micros() as f64 / 1000000.0;
    info(msg!("Analysis finished. Computational time: ", crate::out::D(secs), " secs"));
    Ok(0)
}
