// SPDX-License-Identifier: GPL-3.0-or-later
//! The matched data of a pair (`mdata`, original `src/data.cpp:977-1031`,
//! `src/conditional.cpp:1000-1108`) and the colocalisation (`coloc_analysis`, `src/coloc.cpp`,
//! `src/helper_funcs.cpp`): Wakefield's approximate Bayes factors, as the coloc R package's
//! `coloc.abf`.
use crate::cond::CondResult;
use crate::out::{critical, info, warn, F2, G};
use crate::pheno::{CType, Pheno};
use crate::util::{max_element, path_of, B};
use fast_libm::{exp, log};
use std::collections::{BTreeMap, HashMap};
use std::io::Write;

#[derive(Clone)]
pub struct MData {
    pub snps1: Vec<B>,
    pub betas1: Vec<f64>,
    pub ses1: Vec<f64>,
    pub mafs1: Vec<f64>,
    pub ns1: Vec<f64>,
    pub snps2: Vec<B>,
    pub betas2: Vec<f64>,
    pub ses2: Vec<f64>,
    pub mafs2: Vec<f64>,
    pub ns2: Vec<f64>,
    pub type1: CType,
    pub type2: CType,
}

impl MData {
    fn empty() -> MData {
        MData {
            snps1: Vec::new(),
            betas1: Vec::new(),
            ses1: Vec::new(),
            mafs1: Vec::new(),
            ns1: Vec::new(),
            snps2: Vec::new(),
            betas2: Vec::new(),
            ses2: Vec::new(),
            mafs2: Vec::new(),
            ns2: Vec::new(),
            type1: CType::None,
            type2: CType::None,
        }
    }

    /// The first index of every name (`std::find` from the start).
    fn first_index(names: &[B]) -> HashMap<&[u8], usize> {
        let mut h = HashMap::with_capacity(names.len());
        for (i, n) in names.iter().enumerate() {
            h.entry(n.as_slice()).or_insert(i);
        }
        h
    }

    /// `mdata(ph1, ph2)`: the rows of data set 1 in their order, each with the first row of data
    /// set 2 of the same name; a beta of 0 or a beta or se that is not finite drops the row. Also
    /// returns the matched rows of each data set (the original records them in `matched_idx`).
    pub fn from_phenos(ph1: &Pheno, ph2: &Pheno) -> (MData, Vec<usize>, Vec<usize>) {
        let (mut m1, mut m2) = (Vec::new(), Vec::new());
        let mut md = MData::empty();
        let bad = |b: f64, s: f64| b == 0.0 || !b.is_finite() || !s.is_finite();
        let first2 = MData::first_index(&ph2.snp_name);
        let mut pairs: Vec<(usize, usize)> = Vec::new();
        for d1 in 0..ph1.snp_name.len() {
            if bad(ph1.beta[d1], ph1.se[d1]) {
                continue;
            }
            if let Some(&d2) = first2.get(ph1.snp_name[d1].as_slice()) {
                if bad(ph2.beta[d2], ph2.se[d2]) {
                    continue;
                }
                pairs.push((d1, d2));
                m1.push(d1);
                m2.push(d2);
            }
        }
        for (a, b) in pairs {
            md.snps1.push(ph1.snp_name[a].clone());
            md.betas1.push(ph1.beta[a]);
            md.ses1.push(ph1.se[a]);
            md.mafs1.push(ph1.freq[a]);
            md.ns1.push(ph1.n[a]);
            md.snps2.push(ph2.snp_name[b].clone());
            md.betas2.push(ph2.beta[b]);
            md.ses2.push(ph2.se[b]);
            md.mafs2.push(ph2.freq[b]);
            md.ns2.push(ph2.n[b]);
        }
        md.type1 = ph1.ctype;
        md.type2 = ph2.ctype;
        (md, m1, m2)
    }

    /// Data set 1 and 2 exchanged (correction 4).
    pub fn swapped(self) -> MData {
        MData {
            snps1: self.snps2,
            betas1: self.betas2,
            ses1: self.ses2,
            mafs1: self.mafs2,
            ns1: self.ns2,
            snps2: self.snps1,
            betas2: self.betas1,
            ses2: self.ses1,
            mafs2: self.mafs1,
            ns2: self.ns1,
            type1: self.type2,
            type2: self.type1,
        }
    }

    /// `mdata(ca1, ca2)`: both data sets conditioned.
    pub fn from_conds(ca1: &CondResult, t1: CType, ca2: &CondResult, t2: CType) -> MData {
        let mut md = MData::empty();
        if !ca1.coloc_ready() || !ca2.coloc_ready() {
            return md;
        }
        let first2 = MData::first_index(&ca2.snps_cond);
        for d1 in 0..ca1.snps_cond.len() {
            if let Some(&d2) = first2.get(ca1.snps_cond[d1].as_slice()) {
                if ca1.b_cond[d1] == 0.0 || ca2.b_cond[d2] == 0.0 {
                    continue;
                }
                md.snps1.push(ca1.snps_cond[d1].clone());
                md.betas1.push(ca1.b_cond[d1]);
                md.ses1.push(ca1.se_cond[d1]);
                md.mafs1.push(ca1.maf_cond[d1]);
                md.ns1.push(ca1.n_cond[d1]);
                md.snps2.push(ca2.snps_cond[d2].clone());
                md.betas2.push(ca2.b_cond[d2]);
                md.ses2.push(ca2.se_cond[d2]);
                md.mafs2.push(ca2.maf_cond[d2]);
                md.ns2.push(ca2.n_cond[d2]);
            }
        }
        md.type1 = t1;
        md.type2 = t2;
        md
    }

    /// `mdata(ca, ph)`: one data set conditioned, the other as read, over the rows of `ph` that
    /// the initial colocalisation matched (`matched`); in the order of the conditioned data.
    pub fn from_cond_pheno(ca: &CondResult, t: CType, ph: &Pheno, matched: &[usize]) -> MData {
        let mut md = MData::empty();
        if !ca.coloc_ready() {
            return md;
        }
        let first = MData::first_index(&ca.snps_cond);
        let mut map: BTreeMap<usize, usize> = BTreeMap::new();
        for &i in matched {
            if let Some(&dist) = first.get(ph.snp_name[i].as_slice()) {
                if ca.b_cond[dist] == 0.0 {
                    continue;
                }
                map.entry(dist).or_insert(i);
            }
        }
        for (&a, &b) in &map {
            md.snps1.push(ca.snps_cond[a].clone());
            md.betas1.push(ca.b_cond[a]);
            md.ses1.push(ca.se_cond[a]);
            md.mafs1.push(ca.maf_cond[a]);
            md.ns1.push(ca.n_cond[a]);
            md.snps2.push(ph.snp_name[b].clone());
            md.betas2.push(ph.beta[b]);
            md.ses2.push(ph.se[b]);
            md.mafs2.push(ph.freq[b]);
            md.ns2.push(ph.n[b]);
        }
        md.type1 = t;
        md.type2 = ph.ctype;
        md
    }
}

/// `logsum` (`helper_funcs.cpp:366-375`): max + log(sum of exp(x - max)).
fn logsum(x: &[f64]) -> f64 {
    let m = x[max_element(x)];
    let mut sum = 0.0f64;
    for &v in x {
        sum += exp(v - m);
    }
    m + log(sum)
}

/// `logdiff` (`helper_funcs.cpp:377-381`).
fn logdiff(x: f64, y: f64) -> f64 {
    let m = if x < y { y } else { x };
    m + log(exp(x - m) - exp(y - m))
}

/// `lm_fixed` (`helper_funcs.cpp:410-424`): sum(x y) / sum(x x).
fn lm_fixed(x: &[f64], y: &[f64]) -> f64 {
    if x.len() != y.len() {
        critical(msg!("Cannot compute regression for colocalisation due to differing sizes of vectors."));
    }
    let (mut sxy, mut sxx) = (0.0f64, 0.0f64);
    for i in 0..x.len() {
        sxy += x[i] * y[i];
        sxx += x[i] * x[i];
    }
    sxy / sxx
}

/// `estimate_bf` (`coloc.cpp:52-103`): the log ABF of every variant, or None where sdY < 0.
fn estimate_bf(beta: &[f64], se: &[f64], freq: &[f64], n: &[f64], ty: CType) -> Option<Vec<f64>> {
    let varbeta: Vec<f64> = se.iter().map(|&x| x * x).collect();
    let mut nvx: Vec<f64> = freq.iter().map(|&x| if x > 0.5 { 1.0 - x } else { x }).collect();
    let mut sdy = 0.0f64;
    if ty == CType::Quant {
        let invbeta: Vec<f64> = varbeta.iter().map(|&x| 1.0 / x).collect();
        nvx = nvx.iter().zip(n).map(|(&x, &n_)| 2.0 * n_ * x * (1.0 - x)).collect();
        sdy = lm_fixed(&invbeta, &nvx);
        if sdy < 0.0 {
            critical(msg!("sdY estimation is negative (sdY = ", F2(sdy), ") which may be caused by small datasets or those with errors. Cannot continue with colocalisation analysis."));
            return None;
        }
        sdy = sdy.sqrt();
    }
    let sd_prior = if ty == CType::Quant { 0.15 * sdy } else { 0.2 };
    let z: Vec<f64> = beta.iter().zip(se).map(|(&b, &s)| b / s).collect();
    let r: Vec<f64> = varbeta.iter().map(|&v| (sd_prior * sd_prior) / (sd_prior * sd_prior + v)).collect();
    Some((0..varbeta.len()).map(|i| 0.5 * (log(1.0 - r[i]) + (r[i] * z[i] * z[i]))).collect())
}

pub struct Coloc {
    pub m: MData,
    p1: f64,
    p2: f64,
    p3: f64,
    pub pp_abf: Vec<f64>,
    log_abf_all: f64,
    outfile: B,
}

/// Index of H4 in `pp_abf`.
pub const H4: usize = 4;

impl Coloc {
    /// `coloc_analysis(mdat, out, p1, p2, p3)`
    pub fn new(m: MData, out: &[u8], p1: f64, p2: f64, p3: f64) -> Coloc {
        info(msg!("Colocalisation analysis initialised with ", m.snps1.len(), " SNPs."));
        Coloc { m, p1, p2, p3, pp_abf: Vec::new(), log_abf_all: 0.0, outfile: out.to_vec() }
    }

    pub fn num_snps(&self) -> usize { self.m.snps1.len() }

    /// `perform_coloc` (`coloc.cpp:166-196`) with `combine_abf` (`110-125`).
    fn perform(&mut self) -> bool {
        let a1 = match estimate_bf(&self.m.betas1, &self.m.ses1, &self.m.mafs1, &self.m.ns1, self.m.type1) {
            Some(v) => v,
            None => return false,
        };
        let a2 = match estimate_bf(&self.m.betas2, &self.m.ses2, &self.m.mafs2, &self.m.ns2, self.m.type2) {
            Some(v) => v,
            None => return false,
        };
        let sum: Vec<f64> = (0..a1.len()).map(|i| a1[i] + a2[i]).collect();
        let log_abf_sum = logsum(&sum);
        let l1 = logsum(&a1);
        let l2 = logsum(&a2);
        let h0 = 0.0;
        let h1 = log(self.p1) + l1;
        let h2 = log(self.p2) + l2;
        let h3 = log(self.p1) + log(self.p2) + logdiff(l1 + l2, log_abf_sum);
        let h4 = log(self.p3) + log_abf_sum;
        let h = [h0, h1, h2, h3, h4];
        self.log_abf_all = logsum(&h);
        self.pp_abf = h.iter().map(|&x| exp(x - self.log_abf_all)).collect();
        true
    }

    fn log_results(&self) {
        let p = &self.pp_abf;
        info(msg!("H0: ", F2(p[0]), "; H1: ", F2(p[1]), "; H2: ", F2(p[2]), "; H3: ", F2(p[3]), "; H4: ", F2(p[4]), "; abf_all: ", F2(self.log_abf_all), "."));
    }

    /// `init_coloc(exp, out)` (`coloc.cpp:131-142`): the initial, unconditioned colocalisation.
    /// Returns false where the original reads `pp_abf` of a failed analysis (an empty vector).
    pub fn init_unconditioned(&mut self, exp: &[u8], out: &[u8]) -> bool {
        if self.m.snps1.is_empty() || self.m.snps2.is_empty() {
            warn(msg!("Could not conduct colocalisation analysis for ", exp, " and ", out, " as no SNPs were included in the analysis."));
            return true;
        }
        if !self.perform() {
            return false;
        }
        info(msg!("Unconditioned colocalisation results."));
        self.log_results();
        self.results_to_file(b"unconditioned", b"unconditioned", exp, out);
        true
    }

    /// `init_coloc(snp1, snp2, exp, out)` (`coloc.cpp:148-160`); the row of `.coloc`, if any.
    pub fn init_conditioned(&mut self, s1: &[u8], s2: &[u8], exp: &[u8], out: &[u8]) -> Option<B> {
        if self.m.snps1.is_empty() || self.m.snps2.is_empty() {
            warn(msg!("Could not conduct colocalisation analysis for ", exp, " and ", out, " as no SNPs were included in the analysis."));
            return None;
        }
        if !self.perform() {
            return None;
        }
        info(msg!("Conditioned results for SNP1: ", s1, ", SNP2: ", s2));
        self.log_results();
        Some(self.row(s1, s2, exp, out))
    }

    /// The unconditioned colocalisation as a row, without the log (batch).
    pub fn unconditioned_row(&mut self, exp: &[u8], out: &[u8]) -> Result<Option<B>, ()> {
        if self.m.snps1.is_empty() || self.m.snps2.is_empty() {
            warn(msg!("Could not conduct colocalisation analysis for ", exp, " and ", out, " as no SNPs were included in the analysis."));
            return Ok(None);
        }
        if !self.perform() {
            return Err(());
        }
        info(msg!("Unconditioned colocalisation results."));
        self.log_results();
        Ok(Some(self.row(b"unconditioned", b"unconditioned", exp, out)))
    }

    pub fn row(&self, s1: &[u8], s2: &[u8], exp: &[u8], out: &[u8]) -> B {
        let p = &self.pp_abf;
        msg!(exp, "\t", out, "\t", s1, "\t", s2, "\t", self.num_snps(), "\t", G(p[0]), "\t", G(p[1]), "\t", G(p[2]), "\t", G(p[3]), "\t", G(p[4]), "\t", G(self.log_abf_all), "\n")
    }

    /// `results_to_file` (`coloc.cpp:202-220`): appends to `<out>.coloc`, with the header if the
    /// file is empty or absent.
    fn results_to_file(&self, s1: &[u8], s2: &[u8], exp: &[u8], out: &[u8]) { append_row(&self.outfile, &self.row(s1, s2, exp, out)) }
}

pub const COLOC_HEADER: &[u8] = b"Dataset1\tDataset2\tSNP1\tSNP2\tnsnps\tH0\tH1\tH2\tH3\tH4\tlog_abf_all\n";

/// Append a row to `<out>.coloc` as `results_to_file` does.
pub fn append_row(outfile: &[u8], row: &[u8]) {
    {
        let name = msg!(outfile, ".coloc");
        let path = path_of(&name);
        let write_header = match std::fs::File::open(&path) {
            Err(_) => true,
            Ok(mut f) => {
                let mut b = [0u8; 1];
                !matches!(std::io::Read::read(&mut f, &mut b), Ok(1))
            }
        };
        let mut f = match std::fs::OpenOptions::new().append(true).create(true).open(&path) {
            Ok(f) => f,
            Err(_) => {
                warn(msg!("Could not write colocalisation results to file ", &name, ". Please check permissions for this folder."));
                return;
            }
        };
        let mut o = Vec::new();
        if write_header {
            o.extend_from_slice(COLOC_HEADER);
        }
        o.extend_from_slice(row);
        let _ = f.write_all(&o);
    }
}
