// SPDX-License-Identifier: GPL-3.0-or-later
//! The default mode's methods: PWCoCo's flow with its two methods taken from the organisation's
//! tools, cojo_fast (GCTA-COJO) and coloc_fast (coloc), instead of this crate's port of PWCoCo's
//! code, which `--exact` runs (docs/CORRECTIONS.md, "The default mode").
//!
//! * reading the summary statistics: this crate's (`pheno.rs`, the default mode's rules, `--n1`,
//!   `--n1_case`, `--pve1`); each data set is then handed to cojo_fast as the `.ma` text GCTA reads
//!   (the 9th column, cases, is not part of GCTA's format and is not used by either method);
//! * matching to the panel, allele and frequency checks, the MAF filter, the phenotypic variance,
//!   the effective N, the stepwise selection and the conditional estimates: cojo_fast's library
//!   (`read_and_match`, `Engine::stepwise_slct`, `Engine::massoc_cond`, its default mode);
//! * every colocalisation: coloc_fast's `coloc.abf` (its public steps: `prepare_numeric`,
//!   `checked_pair`, `adjust_prior`, `summary_of`), including coloc's prior rule;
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
//! and 1, a name given twice: the first row is kept) are left out (Note).
//!
//! Two formulas are restated here because neither tool returns the value: the effective N after
//! `--pve1`/`--pve2` (cojo_fast's formula) and `log_abf_all` of `<out>.coloc` (the log of coloc's
//! normalising sum, from coloc_fast's `logsum` and `logdiff`).
use crate::coloc::COLOC_HEADER;
use crate::out::{critical, info, warn, G};
use crate::pheno::{CType, Pheno};
use crate::run::Opts;
use crate::util::{fail, B, EXIT_INPUT, EXIT_NO_ANALYSIS, EXIT_NUMERIC, EXIT_PANEL, R};
use crate::fix::{self, Fix};
use cojo_fast::{cond_output, read_and_match, Engine, Log as CojoLog, Opts as CojoOpts, Panel, PanelBase, Params};
use coloc_fast::abf::{adjust_prior, checked_pair, logdiff, logsum, prepare as coloc_prepare, prepare_numeric, summary_of, Dataset, Numeric, Prepared};
use coloc_libm::Glibc;
use fast_base::Frame;
use fast_base::Value;
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicBool, Ordering};

static ON: AtomicBool = AtomicBool::new(false);
static NOTED_COJO: AtomicBool = AtomicBool::new(false);
static NOTED_BADFREQ: AtomicBool = AtomicBool::new(false);

/// The default mode (not `--exact`): these methods run.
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

/// The data set as read, for coloc. Notes: rows coloc refuses, and rows with b = 0 that coloc keeps
/// (PWCoCo leaves them out of every colocalisation).
pub fn uncond(ph: &Pheno) -> R<Side> {
    // a share of cases outside [0, 1) (more cases than samples, or fewer than none): PWCoCo warns and
    // caps it; coloc refuses such a share ("s must be between 0 and 1"); the default mode stops
    if ph.ctype == CType::Cc {
        if let Some(&(i, nc, n)) = ph.case_capped.first() {
            fix::method_note(
                "case share outside 0 to 1",
                msg!("[", &ph.name, "] ", ph.case_capped.len(), " rows have a share of cases N_case / N outside [0, 1), which coloc refuses; the run ends with the error that follows; PWCoCo, and so --exact, warns, caps the share and goes on"),
            );
            return fail(
                EXIT_INPUT,
                s(&msg!("[", &ph.name, "] N_case (", G(nc), ") against N (", G(n), ") for ", &ph.snp_name[i], " (", ph.case_capped.len(), " rows in all): the share of cases must be at least 0 and below 1; correct N or N_case (or --n1_case/--n2_case)")),
            );
        }
    }
    let (side, d) = side_of_pheno(ph);
    if d > 0 {
        fix::method_note(
            "rows coloc refuses",
            msg!("[", &ph.name, "] ", d, " rows left out of the colocalisations: a frequency not strictly between 0 and 1, or a variant name given before (coloc refuses them; PWCoCo, and so --exact and 0.1.0's default mode, keeps them)"),
        );
    }
    let zero = side.beta.iter().filter(|&&b| b == 0.0).count();
    if zero > 0 {
        fix::method_note(
            "b = 0 kept",
            msg!("[", &ph.name, "] ", zero, " variants with b = 0 are kept in the colocalisations (coloc keeps them; PWCoCo, and so --exact and 0.1.0's default mode, leaves them out)"),
        );
    }
    Ok(side)
}

fn labf(df: &Frame, name: &str) -> Result<Vec<f64>, String> {
    match df.get(name) {
        Some(Value::Dbl(v, _)) => Ok(v.clone()),
        _ => Err(format!("coloc_fast returned no {name}")),
    }
}

/// What one colocalisation gives: (nsnps, H0, ..., H4), `log_abf_all`, and the priors used (after
/// coloc's rule).
pub struct Abf {
    pub r: [f64; 6],
    pub log_abf_all: f64,
    pub priors: [f64; 3],
}

/// coloc_fast's `coloc.abf` on the variants both sides have. The steps of its
/// `coloc_abf_ordered` (without `--exact`'s order), from its public parts: each dataset checked and
/// processed on its own rows (in its own order), the priors adjusted, the joined rows in the order
/// of dataset 1, the posteriors (`summary_of`). The rows are joined here by the index of names, so
/// no table of names is made or merged.
fn coloc(a: &Side, b: &Side, o: &Opts) -> Result<Abf, String> {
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
    let (r, p12) = summary_of(&l1, &l2, p1, p2, o.p3, &mut w)?;
    let log_abf_all = log_abf_all(&l1, &l2, p1, p2, p12);
    drop(tf);
    for m in w {
        if !m.starts_with("estimating sdY") && !m.starts_with("minimum p value") {
            info(msg!("coloc_fast: ", m.as_str()));
        }
    }
    Ok(Abf { r, log_abf_all, priors: [p1, p2, p12] })
}

/// `log_abf_all` of `<out>.coloc`: the log of the normalising sum of the five hypotheses, which coloc
/// computes (`combine.abf`) but does not return. Restated from coloc_fast's `combine_abf`, with its
/// `logsum` and `logdiff`, on the same values and in the same order, so it is the denominator of
/// the posteriors in the row.
fn log_abf_all(l1: &[f64], l2: &[f64], p1: f64, p2: f64, p12: f64) -> f64 {
    let lsum: Vec<f64> = l1.iter().zip(l2).map(|(a, b)| a + b).collect();
    let (s1, s2) = (logsum(l1), logsum(l2));
    let all = [0.0, p1.glibc_ln() + s1, p2.glibc_ln() + s2, p1.glibc_ln() + p2.glibc_ln() + logdiff(s1 + s2, logsum(&lsum)), p12.glibc_ln() + logsum(&lsum)];
    logsum(&all)
}

/// The Note of coloc's prior rule, where it changed a prior of this colocalisation.
fn prior_note(n1: &[u8], n2: &[u8], s1: &[u8], s2: &[u8], a: &Abf, o: &Opts) {
    let given = [o.p1, o.p2, o.p3];
    let names = ["p1", "p2", "p12"];
    let mut what = B::new();
    for k in 0..3 {
        if a.priors[k] != given[k] {
            if !what.is_empty() {
                what.extend_from_slice(b", ");
            }
            what.extend(msg!(names[k], " ", G(given[k]), " -> ", G(a.priors[k])));
        }
    }
    if what.is_empty() {
        return;
    }
    fix::method_note(
        "prior rule",
        msg!(
            n1, " and ", n2, ", SNP1 ", s1, ", SNP2 ", s2, " (", a.r[0] as usize, " variants): ", what,
            "; coloc lowers a prior p to 1/(nsnps + 1) when p x nsnps >= 1; PWCoCo does not, and --exact keeps its value"
        ),
    );
}

/// A row of `<out>.coloc`. Posteriors that do not sum to 1 (beyond the printed digits) are said:
/// at Bayes factors as large as a standard error near 0 gives, coloc's arithmetic (in R, and so in
/// coloc_fast) loses their precision; the row is written as coloc gives it.
fn row(n1: &[u8], n2: &[u8], s1: &[u8], s2: &[u8], a: &Abf) -> B {
    let r = &a.r;
    let sum: f64 = r[1..6].iter().sum();
    if !((sum - 1.0).abs() <= 1e-4) {
        fix::method_note(
            "posteriors lost precision",
            msg!(
                n1, " and ", n2, ", SNP1 ", s1, ", SNP2 ", s2, " (", r[0] as usize, " variants): H0 to H4 sum to ", G(sum), ", not 1: at Bayes factors this large (log_abf_all ", G(a.log_abf_all),
                ") coloc's arithmetic loses the posteriors' precision, as R's coloc does; a standard error near 0 can cause it; the row is written as coloc gives it"
            ),
        );
    }
    msg!(n1, "\t", n2, "\t", s1, "\t", s2, "\t", r[0] as usize, "\t", G(r[1]), "\t", G(r[2]), "\t", G(r[3]), "\t", G(r[4]), "\t", G(r[5]), "\t", G(a.log_abf_all), "\n")
}

fn log_pp(a: &Abf) {
    let r = &a.r;
    info(msg!("H0: ", G(r[1]), "; H1: ", G(r[2]), "; H2: ", G(r[3]), "; H3: ", G(r[4]), "; H4: ", G(r[5]), "; abf_all: ", G(a.log_abf_all), " (coloc_fast, ", r[0] as usize, " SNPs)."));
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
        Err(e) => {
            fix::method_note("stops", "the run ends with the error that follows, where coloc's method (coloc_fast) stops; PWCoCo goes on here, or crashes (--exact)");
            return fail(EXIT_NO_ANALYSIS, format!("the initial colocalisation failed (coloc_fast: {})", e.replace('\n', " ")));
        }
    };
    info(msg!("Unconditioned colocalisation results."));
    log_pp(&r);
    prior_note(&ph1.name, &ph2.name, b"unconditioned", b"unconditioned", &r, o);
    rows.push(row(&ph1.name, &ph2.name, b"unconditioned", b"unconditioned", &r));
    if r.r[5] > o.init_h4 / 100.0 {
        info(msg!("Stopping algorithm as H4 for initial colocalisation analysis is above the threshold (", crate::out::D(o.init_h4), "%)."));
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
    let p = match PanelBase::load_for(&s(bfile), names) {
        Ok(p) => p,
        Err(e) => return fix::fail(Fix::Errors, EXIT_PANEL, format!("cojo_fast: {}", e)),
    };
    // the first line of the variant file: PWCoCo reads six fields per variant across line ends, so
    // with more columns its names shift and nothing matches; cojo_fast reads the first six of a line
    let vf = msg!(bfile, ".bim");
    if let Ok(f) = std::fs::File::open(crate::util::path_of(&vf)) {
        let mut first = String::new();
        let _ = std::io::BufRead::read_line(&mut std::io::BufReader::new(f), &mut first);
        let cols = first.split_whitespace().count();
        if cols > 6 {
            fix::method_note(
                "panel columns",
                msg!(s(&vf), " has ", cols, " columns: cojo_fast reads the first six of each line, as GCTA and PLINK do; PWCoCo reads six fields per variant across the line ends, so its names shift and no variant matches (--exact)"),
            );
        }
    }
    if let Some(line) = p.bim.stopped_at_line {
        // cojo_fast (as GCTA) reads no further than the first line whose chromosome is not an
        // integer. When nothing after it is a variant the data sets name or an integer-coded
        // variant, nothing is lost (PWCoCo, and so --exact, skips X, Y, XY and MT too); otherwise
        // the run stops, naming the cause and the remedy.
        let (mut code, mut n_named, mut n_int) = (String::new(), 0usize, 0usize);
        if let Ok(f) = std::fs::File::open(crate::util::path_of(&vf)) {
            for (k, l) in std::io::BufRead::split(std::io::BufReader::new(f), b'\n').enumerate() {
                let l = match l {
                    Ok(l) => l,
                    Err(_) => break,
                };
                if k + 1 < line {
                    continue;
                }
                let mut it = l.split(|c| *c == b' ' || *c == b'\t' || *c == b'\r').filter(|x| !x.is_empty());
                let (c, nm) = (it.next().unwrap_or(b""), it.next().unwrap_or(b""));
                if k + 1 == line {
                    code = String::from_utf8_lossy(c).into_owned();
                }
                if names.contains(&nm.to_vec()) {
                    n_named += 1;
                } else if !c.is_empty() && c.iter().all(|x| x.is_ascii_digit()) {
                    n_int += 1;
                }
            }
        }
        if n_named > 0 || n_int > 0 {
            fix::method_note(
                "panel chromosomes",
                msg!(
                    s(&vf), ": chromosome code '", code, "' at line ", line,
                    " is not an integer; GCTA-COJO's method (cojo_fast) reads integer chromosome codes only and stops reading there, which would lose ",
                    n_named, " variants the data sets name and ", n_int, " other variants after that line, so the run ends with the error that follows; 0.1.0's default mode read X, Y, XY and MT as 23 to 26, and --exact skips them as PWCoCo does"
                ),
            );
            return crate::util::fail(
                EXIT_PANEL,
                s(&msg!(
                    s(&vf), " has the chromosome code '", code, "' at line ", line,
                    ", which the default mode cannot read (integer chromosome codes only, as GCTA). Recode the panel with integer codes (plink --bfile ",
                    s(bfile), " --make-bed --output-chr 26 --out <new prefix>), or run with --exact (which skips X, Y, XY and MT, as PWCoCo does)"
                )),
            );
        }
    }
    if p.bim.n_renamed > 0 {
        fix::method_note(
            "panel duplicate names",
            msg!(s(bfile), ".bim: ", p.bim.n_renamed, " variants whose name occurs before are renamed <name>_<line> (cojo_fast, as GCTA); a data set naming such a variant matches the first one"),
        );
    }
    Ok(p)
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
/// An empty allele is given as `.`: GCTA's allele check (both alleles against the panel's) then
/// leaves the row out (Note).
fn ma_text(ph: &Pheno) -> B {
    let mut t = b"SNP\tA1\tA2\tfreq\tb\tse\tp\tN\n".to_vec();
    let dot = |a: &B| -> B { if a.is_empty() { b".".to_vec() } else { a.clone() } };
    let empty = (0..ph.snp_name.len()).filter(|&i| ph.allele1[i].is_empty() || ph.allele2[i].is_empty()).count();
    if empty > 0 {
        fix::method_note(
            "missing allele",
            msg!("[", &ph.name, "] ", empty, " rows without A1 or A2 fail the allele check of GCTA-COJO's method (cojo_fast), which compares both alleles with the panel's, and are left out of the selection and conditioning; PWCoCo, and so --exact and 0.1.0's default mode, checks A1 only and keeps them"),
        );
    }
    let nonfinite = (0..ph.snp_name.len()).filter(|&i| ![ph.freq[i], ph.beta[i], ph.se[i], ph.n[i]].iter().all(|v| v.is_finite())).count();
    if nonfinite > 0 {
        fix::method_note(
            "non-finite values",
            msg!("[", &ph.name, "] ", nonfinite, " rows with a value that is not a finite number (nan, inf) are left out of the selection and conditioning (GCTA-COJO's method cannot use them); PWCoCo keeps them (--exact)"),
        );
    }
    for i in 0..ph.snp_name.len() {
        if ![ph.freq[i], ph.beta[i], ph.se[i], ph.n[i]].iter().all(|v| v.is_finite()) {
            continue;
        }
        t.extend(msg!(&ph.snp_name[i], "\t", &dot(&ph.allele1[i]), "\t", &dot(&ph.allele2[i]), "\t"));
        t.extend(format!("{:e}\t{:e}\t{:e}\t{:e}\t{:e}\n", ph.freq[i], ph.beta[i], ph.se[i], ph.pval[i], ph.n[i]).into_bytes());
    }
    t
}

/// An error exit where cojo_fast stops (GCTA-COJO's method refuses the input or the numbers):
/// PWCoCo goes on there, or crashes. A Note says so before the error.
fn stops<T>(code: i32, cause: String) -> R<T> {
    fix::method_note("stops", "the run ends with the error that follows, where GCTA-COJO's method (cojo_fast) stops; PWCoCo goes on here, or crashes (--exact)");
    fail(code, cause)
}

/// The variants selected at the end of a selection's trace (entries, removals).
fn selected_of(trace: &[(&'static str, usize, f64)]) -> Vec<usize> {
    let mut v = Vec::new();
    for &(what, j, _) in trace {
        match what {
            "FIRST" | "ENTER" => v.push(j),
            "REMOVE" => v.retain(|&x| x != j),
            _ => {}
        }
    }
    v
}

/// cojo_fast's stepwise selection, with correction 3: where every remaining candidate of a round is
/// rejected for collinearity, cojo_fast stops (GCTA reads past an empty vector there); the selection
/// then ends with the signals selected before that round, as 0.1.0's default mode did. The selection
/// is run again to stop after those signals, and its trace must equal the first run's up to that
/// round; otherwise the run ends with cojo_fast's error. Correction 6 (ties at p = 0) is cojo_fast's
/// own rule; its Note names how many rounds had such ties.
fn select<'a>(d: &'a cojo_fast::Data, par: impl Fn() -> Params, top: u64, name: &[u8], log: &mut CojoLog) -> R<(cojo_fast::SelectOutcome, Engine<'a>)> {
    let fresh = || {
        let mut e = Engine::new(d, par());
        e.compute_cma = false;
        e.rank_by_chisq = true;
        e
    };
    let mut eng = fresh();
    let tsel = crate::stages::t(crate::stages::St::Select);
    let first = eng.stepwise_slct(0, top);
    drop(tsel);
    let sel = match first {
        Ok(s) => s,
        Err(e) if e.starts_with("every remaining variant was dropped by the collinearity test") => {
            let kept: Vec<(&'static str, usize)> = eng.trace.iter().filter(|t| t.0 != "COLLINEAR").map(|t| (t.0, t.1)).collect();
            let slct = selected_of(&eng.trace);
            let k = slct.len();
            let again = if k == 1 {
                // the round that fails is the first after the first signal: nothing to run again
                let remain: Vec<usize> = (0..d.m()).filter(|&j| j != slct[0]).collect();
                Some(cojo_fast::SelectOutcome { slct: slct.clone(), remain, vecs: (Vec::new(), Vec::new(), Vec::new()), vecs_snps: None, vecs_slct_len: 0 })
            } else {
                let mut e2 = fresh();
                match e2.stepwise_slct(0, k as u64) {
                    Ok(s2) => {
                        let t2: Vec<(&'static str, usize)> = e2.trace.iter().filter(|t| t.0 != "COLLINEAR").map(|t| (t.0, t.1)).collect();
                        if t2 == kept {
                            eng = e2;
                            Some(s2)
                        } else {
                            None
                        }
                    }
                    Err(_) => None,
                }
            };
            match again {
                Some(s2) => {
                    fix::note(Fix::RestoreInverse, msg!("[", name, "] every remaining candidate failed the collinearity test: the selection ends with ", s2.slct.len(), " signals (cojo_fast stops here, and the original dereferences an empty vector)"));
                    s2
                }
                None => return stops(EXIT_NUMERIC, format!("[{}] cojo_fast's selection stops: {}", s(name), e.replace('\n', " "))),
            }
        }
        Err(e) => {
            for l in eng.log.drain(..) {
                log.say(l);
            }
            return stops(EXIT_NUMERIC, format!("[{}] cojo_fast's selection stops: {}", s(name), e.replace('\n', " ")));
        }
    };
    for l in eng.log.drain(..) {
        log.say(l);
    }
    if eng.zero_ties > 0 {
        fix::note(
            Fix::ZeroPTies,
            msg!("[", name, "] ", eng.zero_ties, " round(s) of the selection with conditional p-values tied at 0: the candidate with the largest conditional chi-square is taken (cojo_fast's default; GCTA 1.95.4 takes the first in panel order); the original takes the first in name order"),
        );
    }
    Ok((sel, eng))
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
            if e.to_string().contains("no SNP is retained") {
                // as 0.1.0's default mode (correction 11); the original goes on without a variant
                if fix::on(Fix::Errors) {
                    return fix::fail(Fix::Errors, EXIT_NO_ANALYSIS, "no variant of the panel is left after the filters (--chr, --maf)");
                }
                warn(msg!("[", &ph.name, "] no panel variant is left after the filters (cojo_fast: ", e.to_string().as_str(), "): the data set has no signal"));
                return Ok(prep);
            }
            return stops(EXIT_PANEL, format!("cojo_fast: {}", e));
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
            if e.msg.contains("no SNP is retained") && fix::on(Fix::Errors) {
                // as 0.1.0's default mode (correction 11); the original goes on without a variant
                return fix::fail(Fix::Errors, EXIT_NO_ANALYSIS, "no variant of the panel is left after the filters (--chr, --maf)");
            }
            if e.msg.starts_with("none of the SNPs") || e.msg.contains("no SNP is retained") {
                if fix::on(Fix::Errors) {
                    fix::note(Fix::Errors, msg!("[", &ph.name, "] no variant left after matching to the panel: the data set is treated as having no signal (the original dereferences an empty vector)"));
                }
                warn(msg!("[", &ph.name, "] no variant left after matching to the panel (cojo_fast: ", e.msg.as_str(), "): the data set has no signal"));
                return Ok(prep);
            }
            return stops(EXIT_INPUT, format!("[{}] cojo_fast: {}", s(&ph.name), e.msg.replace('\n', " ")));
        }
    };
    drop(ma);
    prep.badsnps = mt.badsnps.take();
    prep.freq_badsnps = mt.freq_badsnps.take();
    if o.verbose && (prep.badsnps.is_some() || prep.freq_badsnps.is_some()) && !NOTED_BADFREQ.swap(true, Ordering::Relaxed) {
        fix::method_note(
            ".badfreq files",
            msg!("the variants that fail the allele check are written to <out>.<name>.badsnps and those that fail the frequency check to <out>.<name>.freq.badsnps (cojo_fast's files, GCTA's columns), in place of PWCoCo's <out>.<name>.badfreq, which --exact writes"),
        );
    }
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
    // the .included file, PWCoCo's columns and order (by name: its inclusion list is a map of the
    // names; cojo_fast's order is the panel's)
    let mut inc = msg!("SNP\tBP\tChisq\tB\tSE\tPval\tFreq\n");
    let mut by_name: Vec<usize> = (0..d.m()).collect();
    by_name.sort_by_cached_key(|&j| vname(j));
    for j in by_name {
        inc.extend(msg!(vname(j), "\t", d.bp[j], "\t", G(d.chisq[j]), "\t", G(d.beta[j]), "\t", G(d.se[j]), "\t", G(d.pval[j]), "\t", G(d.freq[j]), "\n"));
    }
    prep.included = Some(inc);
    drop(tw);
    let top: u64 = if o.top_snp >= 1e10 || !(o.top_snp > 0.0) { 10_000_000_000 } else { o.top_snp.ceil() as u64 };
    if p_cutoff > 1e-3 {
        fix::method_note(
            "selection above p = 1e-3",
            msg!("[", &ph.name, "] the p cut-off ", G(p_cutoff), " is above 1e-3: GCTA-COJO's selection (cojo_fast) then adds signals forward only and runs one backward elimination at the end; PWCoCo, and so --exact and 0.1.0's default mode, runs a backward step after every entry, so the signals can differ"),
        );
    }
    let par = || Params { wind: o.ld_window as i32, p_cutoff, collinear: o.collinear };
    let (sel, eng) = select(d, &par, top, &ph.name, &mut log)?;
    flush(&mut log);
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
    // PWCoCo's order of the signals, and so of the rows of <out>.coloc: by name (its inclusion list
    // is a map of the names); cojo_fast's is the panel's order
    let mut ord: Vec<usize> = (0..k).collect();
    ord.sort_by(|&x, &y| vname(sel.slct[x]).cmp(&vname(sel.slct[y])));
    // GCTA's --cojo-cond conditions every variant that is not given (joint_meta.cpp:230, 290-316),
    // so variants that the selection's collinearity test set aside get conditional values too;
    // PWCoCo (and so --exact) conditions only the variants left in the selection's list
    let in_remain: HashSet<usize> = sel.remain.iter().copied().collect();
    let mut set_aside: HashSet<usize> = HashSet::new();
    for i in ord {
        let given: Vec<usize> = if k == 1 { sel.slct.clone() } else { sel.slct.iter().copied().filter(|&x| x != sel.slct[i]).collect() };
        let gset: HashSet<usize> = given.iter().copied().collect();
        let rem: Vec<usize> = (0..d.m()).filter(|j| !gset.contains(j)).collect();
        let tc = crate::stages::t(crate::stages::St::CondTool);
        let mut e = Engine::new(d, par());
        e.compute_cma = false;
        let vals = match e.massoc_cond(&given, &rem) {
            Ok(v) => v,
            Err(m) => return stops(EXIT_NUMERIC, format!("[{}] cojo_fast's conditional analysis stops: {}", s(&ph.name), m.replace('\n', " "))),
        };
        drop(tc);
        let tg = crate::stages::t(crate::stages::St::CondGlue);
        let mut side = Side { cc: ph.ctype == CType::Cc, ..Default::default() };
        for (t, &j) in rem.iter().enumerate() {
            let (bc, se, pc) = (vals.0[t], vals.1[t], vals.2[t]);
            if pc > 1.5 {
                continue; // NA in cojo_fast's .cma.cojo
            }
            if !in_remain.contains(&j) && !sel.slct.contains(&j) {
                set_aside.insert(j);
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
            if !NOTED_COJO.swap(true, Ordering::Relaxed) {
                fix::method_note(
                    ".cojo files",
                    msg!("the .cojo files are cojo_fast's conditional results (GCTA's .cma.cojo columns Chr SNP bp refA freq b se p n freq_geno bC bC_se pC, NA where a variant has no estimate, each data set with its own reference alleles), without PWCoCo's r2 column for each signal; --exact writes PWCoCo's files"),
                );
            }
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
    if !set_aside.is_empty() {
        fix::method_note(
            "collinear variants conditioned",
            msg!(
                "[", &ph.name, "] ", set_aside.len(),
                " variants that the stepwise selection set aside (collinear with the signals, or eliminated in a backward step) are in the conditioned data sets with their conditional estimates, as GCTA's --cojo-cond gives them; PWCoCo, and so --exact, leaves them out of the conditioned data sets and their colocalisations"
            ),
        );
    }
    Ok(prep)
}

/// Every colocalisation of a pair past the initial one, in PWCoCo's order (each signal of data set 1
/// and "unconditioned", each of data set 2 and "unconditioned", without the first row again).
pub fn pair_rows(ph1: &Pheno, ph2: &Pheno, u1: &Side, u2: &Side, p1: &CPrep, p2: &CPrep, o: &Opts) -> Vec<B> {
    let (ne, no) = (p1.n(), p2.n());
    info(msg!("There are ", ne, " selected SNPs in the exposure dataset and ", no, " in the outcome dataset."));
    let mut rows = Vec::new();
    let mut ordered = 0usize;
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
                    prior_note(&ph1.name, &ph2.name, s1, s2, &r, o);
                    rows.push(row(&ph1.name, &ph2.name, s1, s2, &r));
                    if i == ne && j < no {
                        ordered += 1;
                    }
                }
                Err(e) => {
                    critical(msg!("Could not colocalise ", s1, " and ", s2, ": coloc_fast: ", e.replace('\n', " ")));
                    fix::method_note(
                        "colocalisation refused",
                        msg!(&ph1.name, " and ", &ph2.name, ", SNP1 ", s1, ", SNP2 ", s2, ": coloc_fast refuses it (", e.replace('\n', " ").as_str(), "), so the row is not written; PWCoCo writes the row it computes (--exact)"),
                    );
                }
            }
        }
    }
    if ordered > 0 {
        fix::note(
            Fix::HypothesisOrder,
            msg!(
                "", ordered, " rows of ", &o.out, ".coloc with SNP1 = unconditioned (", &ph1.name, " not conditioned, ", &ph2.name, " conditioned): H1 is ", &ph1.name, "'s and H2 ", &ph2.name,
                "'s; the original computes these rows with the data sets exchanged (H1 and H2 swapped, other values too if --coloc_pp p1 and p2 differ)"
            ),
        );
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

/// The default mode stops at the first output file that cannot be written (exit status 8).
fn append(out: &[u8], rows: &[B]) -> R<()> {
    let _t = crate::stages::t(crate::stages::St::Write);
    for r in rows {
        crate::coloc::append_row(out, r).or_else(|e| crate::util::fail(crate::util::EXIT_WRITE, e))?;
    }
    Ok(())
}

/// A two-file run with the combined engine (after the log is open and the files are checked).
pub fn run_two_file(o: &Opts, begin: std::time::Instant) -> R<i32> {
    let _ = COLOC_HEADER;
    init_threads(o.threads);
    info(msg!("Default mode: cojo_fast for matching, selection and conditioning; coloc_fast for colocalisation."));
    let tr = crate::stages::t(crate::stages::St::Read);
    let ph1 = crate::pheno::init_pheno(&o.phen1_file, &crate::util::filename(&o.phen1_file), o.n1, o.n1_case, o.pve1, &o.pve_file1)?;
    let ph2 = crate::pheno::init_pheno(&o.phen2_file, &crate::util::filename(&o.phen2_file), o.n2, o.n2_case, o.pve2, &o.pve_file2)?;
    drop(tr);
    if ph1.failed || ph2.failed {
        critical(msg!("Reading of either summary statistic files has failed; have these been moved or altered?"));
        return if fix::on(Fix::Errors) { fix::fail(Fix::Errors, EXIT_INPUT, "a summary-statistics file could not be read (see the log)") } else { Ok(1) };
    }
    let (u1, u2) = (uncond(&ph1)?, uncond(&ph2)?);
    let mut rows = Vec::new();
    match initial(&ph1, &ph2, &u1, &u2, o, &mut rows)? {
        Init::Stop => {
            append(&o.out, &rows)?;
            return Ok(0);
        }
        Init::NoCommon => {
            return if fix::on(Fix::Errors) { fix::fail(Fix::Errors, EXIT_NO_ANALYSIS, "no variant common to both data sets") } else { Ok(0) };
        }
        Init::Go => {}
    }
    let tp = crate::stages::t(crate::stages::St::Panel);
    let base = load_panel(&o.bfile, &names_of(&[&o.phen1_file, &o.phen2_file]))?;
    drop(tp);
    append(&o.out, &rows)?;
    let p1 = prepare(&ph1, &base, o, o.p_cutoff1)?;
    let p2 = prepare(&ph2, &base, o, o.p_cutoff2)?;
    for p in [&p1, &p2] {
        for (suffix, bytes) in p.files(o.out_cond, o.verbose) {
            let _t = crate::stages::t(crate::stages::St::Write);
            crate::cond::write_file_or_warn(&msg!(&o.out, &suffix), &bytes).or_else(|e| crate::util::fail(crate::util::EXIT_WRITE, e))?;
        }
    }
    if p1.n() == 0 && p2.n() == 0 {
        warn(msg!("Both conditional analyses failed to run or find any conditionally independent signals, and so no colocalisation will be run."));
        return Ok(0);
    }
    let rows = pair_rows(&ph1, &ph2, &u1, &u2, &p1, &p2, o);
    append(&o.out, &rows)?;
    let secs = begin.elapsed().as_micros() as f64 / 1000000.0;
    info(msg!("Analysis finished. Computational time: ", crate::out::D(secs), " secs"));
    Ok(0)
}
