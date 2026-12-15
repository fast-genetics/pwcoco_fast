// SPDX-License-Identifier: GPL-3.0-or-later
//! The conditional analysis of one data set (`cond_analysis`, original `src/conditional.cpp`):
//! matching to the panel, the stepwise selection of signals (GCTA-COJO's, as PWCoCo changed it),
//! and the estimates conditioned on all signals but one.
//!
//! Function (b) of the batch structure is `CondAnalysis::prepare` (`init_conditional` and
//! `find_independent_snps`): it depends on the data set, the panel (genotypes, `mu`, the name map
//! after the MAF filter), `--freq_threshold`, the data set's p cut-off, `--collinear`,
//! `--ld_window`, `--top_snp`, and on `ref_a` only for the data set's own variants, which its own
//! matching has just written. `pw_conditional` (part of (c)) depends in exact mode on the partner
//! too: the `.cojo` file's `refA` column and its LD r read `ref_a` as the data set matched second
//! left it (bug 2, `QUIRK(bug 2)`).
use crate::fix::{self, Fix};
use crate::out::{critical, info, warn, D, E2, F2, G};
use crate::panel::Reference;
use crate::pheno::{CType, Pheno};
use crate::sparse::{empty_colmat, inverse, ldlt, SpMat};
use crate::util::{is_float_equal, max_element, min_element, stop, B, R};
use fast_eigen::v3390::{collinearity_max, cwise_dot, dot, sparse_dot, sparse_row_times, squared_norm, times_diagonal_times, ColMat, SparseVec};
use std::collections::BTreeMap;
use std::io::Write;

/// The estimates of a data set conditioned on all its signals but one (`pw_conditional`): what the
/// colocalisation and the `.cojo` file read. Depends on the data set's analysis and the panel only.
#[derive(Clone, Default)]
pub struct CondResult {
    pub remain: Vec<usize>,
    pub bc: Vec<f64>,
    pub bc_se: Vec<f64>,
    pub pc: Vec<f64>,
    pub snps_cond: Vec<B>,
    pub b_cond: Vec<f64>,
    pub se_cond: Vec<f64>,
    pub maf_cond: Vec<f64>,
    pub p_cond: Vec<f64>,
    pub n_cond: Vec<f64>,
    pub passed: bool,
}

impl CondResult {
    pub fn coloc_ready(&self) -> bool { self.passed }
}

/// `conditional_dat`
#[derive(Clone)]
pub struct CondData {
    pub b: SpMat,
    pub b_i: ColMat,
    /// `B_i` holds what a failed `solve` left (uninitialised memory)
    b_i_unset: bool,
    /// `B_i` was restored after this candidate was rejected (correction 3); the original keeps the
    /// rejected candidate's inverse until it is made again
    b_i_restored: Option<B>,
    pub b_n: SpMat,
    pub b_n_i: ColMat,
    pub d_n: Vec<f64>,
    pub z: SpMat,
    pub z_n: SpMat,
}

impl CondData {
    pub fn new() -> CondData {
        CondData { b: SpMat::default(), b_i: empty_colmat(), b_i_unset: false, b_i_restored: None, b_n: SpMat::default(), b_n_i: empty_colmat(), d_n: Vec::new(), z: SpMat::default(), z_n: SpMat::default() }
    }
}

impl Default for CondData {
    fn default() -> Self { CondData::new() }
}

fn pchisq(x: f64) -> f64 { fast_dcdflib::o0::pchisq1(x) }

/// `std::min(a, b)`: `(b < a) ? b : a`.
fn cmin(a: f64, b: f64) -> f64 {
    if b < a {
        b
    } else {
        a
    }
}

fn diag(m: &ColMat) -> Vec<f64> { (0..m.n).map(|i| m.coeff(i, i)).collect() }

fn eigen_assert(ok: bool, what: &str) -> R<()> {
    if ok {
        Ok(())
    } else {
        stop("Eigen (assertions on in the README build)", format!("Eigen assertion: {}", what))
    }
}

pub struct CondAnalysis {
    pub cname: B,
    a_out: B,
    a_p_cutoff: f64,
    a_collinear: f64,
    a_ld_window: f64,
    a_freq_threshold: f64,
    a_top_snp: f64,
    /// the two members the original never sets (`conditional.cpp:18-19`, bug 1)
    cond_ssize: bool,
    verbose: bool,
    num_ind_snps: usize,
    ind_snps: Vec<usize>,
    remain_snps: Vec<usize>,
    jma_snpnum_backward: i32,
    ja_snp_name: Vec<B>,
    ja_freq: Vec<f64>,
    ja_beta: Vec<f64>,
    ja_beta_se: Vec<f64>,
    ja_pval: Vec<f64>,
    ja_chisq: Vec<f64>,
    ja_n_cases: Vec<f64>,
    msx: Vec<f64>,
    msx_b: Vec<f64>,
    nd: Vec<f64>,
    nsample: Vec<f64>,
    ncases: Vec<f64>,
    to_include: Vec<usize>,
    fam_ids_inc: Vec<usize>,
    jma_ve: f64,
    jma_vp: f64,
    mu: Vec<f64>,
    pub ctype: CType,
    /// allele 1 of the data set's row of each included variant (the reference allele its own
    /// matching writes into the panel's `ref_A`)
    ja_a1: Vec<B>,
    /// the writes of the matching into `ref_A`, in order: (variant, allele)
    pub ref_writes: Vec<(usize, B)>,
    /// the variants of the `.badfreq` file and the data set's frequency of each (-1 if none)
    bad: Vec<(usize, f64)>,
    unmatched: u32,
    /// the bytes of the `.included` file (none when nothing matched)
    pub included: Option<B>,
}

#[allow(clippy::too_many_arguments)]
impl CondAnalysis {
    pub fn new(p_cutoff: f64, collinear: f64, ld_window: f64, out: &[u8], top_snp: f64, freq_thres: f64, name: &[u8], cond_ssize: bool, verbose: bool) -> CondAnalysis {
        CondAnalysis {
            cname: name.to_vec(),
            a_out: out.to_vec(),
            a_p_cutoff: p_cutoff,
            a_collinear: collinear,
            a_ld_window: ld_window,
            a_freq_threshold: freq_thres,
            a_top_snp: top_snp,
            cond_ssize,
            verbose,
            num_ind_snps: 0,
            ind_snps: Vec::new(),
            remain_snps: Vec::new(),
            jma_snpnum_backward: 0,
            ja_snp_name: Vec::new(),
            ja_freq: Vec::new(),
            ja_beta: Vec::new(),
            ja_beta_se: Vec::new(),
            ja_pval: Vec::new(),
            ja_chisq: Vec::new(),
            ja_n_cases: Vec::new(),
            msx: Vec::new(),
            msx_b: Vec::new(),
            nd: Vec::new(),
            nsample: Vec::new(),
            ncases: Vec::new(),
            to_include: Vec::new(),
            fam_ids_inc: Vec::new(),
            jma_ve: 0.0,
            jma_vp: 0.0,
            mu: Vec::new(),
            ctype: CType::None,
            ja_a1: Vec::new(),
            ref_writes: Vec::new(),
            bad: Vec::new(),
            unmatched: 0,
            included: None,
        }
    }

    pub fn get_num_ind(&self) -> usize { self.num_ind_snps }

    pub fn get_ind_snp_name(&self, pos: usize) -> B {
        let mut s = self.ja_snp_name[self.ind_snps[pos]].clone();
        if self.num_ind_snps == 1 {
            s.push(b'*');
        }
        s
    }

    /// Function (b): matching to the panel and the stepwise selection. `cdat` receives the
    /// matrices of the selected signals. The panel is not changed: the writes of the matching into
    /// `ref_A` are in `ref_writes`, and the files in `included` and `badfreq_bytes`.
    pub fn prepare(&mut self, pheno: &Pheno, r: &Reference, cdat: &mut CondData) -> R<()> {
        self.init_conditional(pheno, r)?;
        self.find_independent_snps(cdat, r)
    }

    pub fn verbose(&self) -> bool { self.verbose }

    /// Name of the `.badfreq` file, if the original writes one.
    pub fn badfreq_name(&self) -> Option<B> {
        if self.unmatched > 0 && self.verbose {
            Some(msg!(&self.a_out, ".", &self.cname, ".badfreq"))
        } else {
            None
        }
    }

    pub fn included_name(&self) -> B { msg!(&self.a_out, ".", &self.cname, ".included") }

    /// The `.badfreq` file; `refa(t)` is `ref_A` of variant t after this data set's matching (bug 2:
    /// in the original it holds the other data set's allele where that one wrote last).
    pub fn badfreq_bytes(&self, r: &Reference, refa: &dyn Fn(usize) -> B) -> B {
        let mut o = msg!("SNP\tAllele1\tAllele2\tRefA\tfreq_ref\tfreq_pheno\n");
        for &(bi, freq) in &self.bad {
            o.extend(msg!(&r.bim_snp_name[bi], "\t", &r.bim_allele1[bi], "\t", &r.bim_allele2[bi], "\t", refa(bi), "\t", G(self.mu[bi] / 2.0), "\t", G(freq), "\n"));
        }
        o
    }

    /// The centred genotypes of variant j (an index into `to_include`), oriented by the data set's
    /// own allele (what `ref_A` holds while its own matrices are made).
    fn makex(&self, j: usize, r: &Reference, x: &mut [f64]) {
        let t = self.to_include[j];
        r.makex(t, self.mu[t], r.bim_allele1[t] == self.ja_a1[j], x);
    }

    fn near(&self, r: &Reference, a: usize, b: usize) -> bool {
        let (ta, tb) = (self.to_include[a], self.to_include[b]);
        r.bim_chr[ta] == r.bim_chr[tb] && (r.bim_bp[ta].wrapping_sub(r.bim_bp[tb]).wrapping_abs() as f64) < self.a_ld_window
    }

    /// `init_conditional` (`conditional.cpp:46-73`).
    pub fn init_conditional(&mut self, pheno: &Pheno, r: &Reference) -> R<()> {
        self.match_gwas_phenotype(pheno, r)?;
        self.jma_vp = pheno.variance;
        self.jma_ve = pheno.variance;
        let n = self.to_include.len();
        let m = self.fam_ids_inc.len();
        self.msx_b = vec![0.0; n];
        let mut x = vec![0.0f64; m];
        for i in 0..n {
            self.makex(i, r, &mut x);
            self.msx_b[i] = squared_norm(&x) / m as f64;
        }
        self.msx = fast_eigen::v3390::msx(&self.ja_freq);
        if self.msx.len() < n || self.ja_beta.len() < n {
            return stop("src/conditional.cpp:71", "the per-variant vectors are shorter than the inclusion list");
        }
        self.nd = (0..n)
            .map(|i| (self.jma_vp - self.msx[i] * self.ja_beta[i] * self.ja_beta[i]) / (self.msx[i] * self.ja_beta_se[i] * self.ja_beta_se[i]) + 1.0)
            .collect();
        Ok(())
    }

    /// `match_gwas_phenotype` (`conditional.cpp:79-215`).
    fn match_gwas_phenotype(&mut self, pheno: &Pheno, r: &Reference) -> R<()> {
        let mut id_map: BTreeMap<&B, usize> = BTreeMap::new();
        let mut snps: Vec<&B> = Vec::new();
        let mut bad_idx: Vec<usize> = Vec::new();
        let mut unmatched = 0u32;
        self.to_include.clear();
        self.ref_writes.clear();
        self.included = None;
        for i in 0..pheno.snp_name.len() {
            let k = match r.snp_map.get(&pheno.snp_name[i]) {
                None => continue,
                Some(&k) => k,
            };
            if pheno.allele1[i] != r.bim_allele1[k] && pheno.allele1[i] != r.bim_allele2[k] {
                unmatched += 1;
                bad_idx.push(k);
                continue;
            }
            id_map.entry(&pheno.snp_name[i]).or_insert(i);
            snps.push(&pheno.snp_name[i]);
        }
        let r_to_include = r.inclusion(&snps);
        snps.clear();
        let mut idx: Vec<usize> = Vec::new();

        // allele matching and flipping
        self.mu = r.mu.clone();
        for i in 0..r_to_include.len() {
            let t = r_to_include[i];
            let p = match id_map.get(&r.bim_snp_name[t]) {
                None => continue,
                Some(&p) => p,
            };
            // QUIRK(bug 2, conditional.cpp:121): the panel's reference allele, shared by both data
            // sets, is overwritten with this data set's allele 1.
            self.ref_writes.push((t, pheno.allele1[p].clone()));
            if !r.mu.is_empty() && pheno.allele1[p] == r.bim_allele2[t] {
                self.mu[t] = 2.0 - r.mu[t];
            } else {
                self.mu[t] = r.mu[t];
            }
            let cur_freq = self.mu[t] / 2.0;
            let freq_diff = (cur_freq - pheno.freq[p]).abs();
            if freq_diff < self.a_freq_threshold {
                snps.push(&pheno.snp_name[p]);
                idx.push(p);
            } else {
                unmatched += 1;
                bad_idx.push(t);
            }
        }

        self.unmatched = unmatched;
        self.bad.clear();
        if unmatched > 0 && self.verbose {
            info(msg!("[", &pheno.name, "] There were ", unmatched as usize, " SNPs that had a large difference in the allele frequency to that of the reference sample."));
            for &bi in &bad_idx {
                let freq = match id_map.get(&r.bim_snp_name[bi]) {
                    None => -1.0,
                    Some(&p) => pheno.freq[p],
                };
                self.bad.push((bi, freq));
            }
        }

        self.to_include = r.inclusion(&snps);
        self.fam_ids_inc = r.fam_ids_inc.clone();

        if self.to_include.is_empty() {
            critical(msg!("Included list of SNPs is empty - could not match SNPs from phenotype file with reference SNPs."));
            return Ok(());
        }
        info(msg!("[", &self.cname, "] Total amount of SNPs matched from phenotype file with reference SNPs are: ", self.to_include.len(), "."));
        self.ctype = pheno.ctype;
        let n = self.to_include.len();
        if idx.len() != n {
            return stop("src/conditional.cpp:190", "the matched rows and the inclusion list differ in length");
        }
        self.ja_snp_name = idx.iter().map(|&p| pheno.snp_name[p].clone()).collect();
        self.ja_a1 = idx.iter().map(|&p| pheno.allele1[p].clone()).collect();
        self.ja_freq = idx.iter().map(|&p| pheno.freq[p]).collect();
        self.ja_beta = idx.iter().map(|&p| pheno.beta[p]).collect();
        self.ja_beta_se = idx.iter().map(|&p| pheno.se[p]).collect();
        self.ja_chisq = (0..n).map(|i| (self.ja_beta[i] / self.ja_beta_se[i]) * (self.ja_beta[i] / self.ja_beta_se[i])).collect();
        self.ja_pval = self.ja_chisq.iter().map(|&c| pchisq(c)).collect();
        self.nsample = idx.iter().map(|&p| pheno.n[p]).collect();
        self.ja_n_cases = vec![0.0; n];
        if self.ctype == CType::Cc {
            self.ja_n_cases = idx.iter().map(|&p| pheno.n_case[p]).collect();
            self.ncases = self.ja_n_cases.clone();
        }

        let mut o = msg!("SNP\tBP\tChisq\tB\tSE\tPval\tFreq\n");
        for j in 0..n {
            o.extend(msg!(
                &self.ja_snp_name[j],
                "\t",
                r.bim_bp[self.to_include[j]],
                "\t",
                G(self.ja_chisq[j]),
                "\t",
                G(self.ja_beta[j]),
                "\t",
                G(self.ja_beta_se[j]),
                "\t",
                G(self.ja_pval[j]),
                "\t",
                G(self.ja_freq[j]),
                "\n"
            ));
        }
        self.included = Some(o);
        Ok(())
    }

    /// `find_independent_snps` (`conditional.cpp:734-761`).
    pub fn find_independent_snps(&mut self, cdat: &mut CondData, r: &Reference) -> R<()> {
        let mut selected: Vec<usize> = Vec::new();
        let mut remain: Vec<usize> = Vec::new();
        let (mut bc, mut bc_se, mut pc) = (Vec::new(), Vec::new(), Vec::new());
        self.jma_snpnum_backward = 0;
        if self.a_top_snp <= 0.0 {
            self.a_top_snp = 1e10;
        }
        info(msg!(
            "[",
            &self.cname,
            "] Performing stepwise model selection on ",
            self.to_include.len(),
            " SNPs; p cutoff = ",
            D(self.a_p_cutoff),
            ", collinearity = ",
            D(self.a_collinear),
            " assuming complete LE between SNPs more than ",
            D(self.a_ld_window / 1e6),
            " Mb away)."
        ));
        self.stepwise_select(&mut selected, &mut remain, cdat, &mut bc, &mut bc_se, &mut pc, r)?;
        if selected.is_empty() {
            *cdat = CondData::new();
            warn(msg!("[", &self.cname, "] No SNPs have been selected by the step-wise selection algorithm. Using the unconditioned dataset."));
            self.num_ind_snps = 0;
            return Ok(());
        } else if selected.len() >= self.fam_ids_inc.len() {
            warn(msg!("[", &self.cname, "] Too many SNPs. The number of SNPs should not be larger than the sample size."));
        }
        info(msg!("[", &self.cname, "] (", self.jma_snpnum_backward, " SNPs eliminated by backward selection.)"));
        self.num_ind_snps = selected.len();
        self.ind_snps = selected;
        self.remain_snps = remain;
        Ok(())
    }

    /// `stepwise_select` (`conditional.cpp:217-262`).
    fn stepwise_select(&mut self, selected: &mut Vec<usize>, remain: &mut Vec<usize>, cdat: &mut CondData, bc: &mut Vec<f64>, bc_se: &mut Vec<f64>, pc: &mut Vec<f64>, r: &Reference) -> R<()> {
        if self.ja_chisq.is_empty() {
            if fix::on(Fix::Errors) {
                fix::note(Fix::Errors, msg!("[", &self.cname, "] no variant left after matching to the panel: the data set is treated as having no signal (the original dereferences an empty vector)"));
                return Ok(());
            }
            return stop("src/conditional.cpp:224-226", "no variant to select from: max_element of an empty vector is dereferenced");
        }
        let m = max_element(&self.ja_chisq);
        info(msg!("[", &self.cname, "] Selected SNP ", &self.ja_snp_name[m], " with chisq ", F2(self.ja_chisq[m]), " and pval ", E2(self.ja_pval[m]), "."));
        if self.ja_pval[m] >= self.a_p_cutoff {
            info(msg!("[", &self.cname, "] SNP did not meet threshold."));
            return Ok(());
        }
        selected.push(m);
        for i in 0..self.to_include.len() {
            if i != m {
                remain.push(i);
            }
        }
        // QUIRK(bug 5): "too low" for a cut-off that is too high, and the backward step is run
        // after every entry at any cut-off
        if self.a_p_cutoff > 1e-3 {
            warn(msg!(if fix::on(Fix::CutoffWarning) { "P value level is too high for stepwise model." } else { "P value level is too low for stepwise model." }));
        }
        let mut prev_num = 0usize;
        while !remain.is_empty() {
            if self.select_entry(selected, remain, cdat, bc, bc_se, pc, r)? {
                self.selected_stay(selected, cdat, bc, bc_se, pc, r)?;
                if selected.is_empty() {
                    // correction 11: the backward step removed the last signal
                    break;
                }
            } else {
                break;
            }
            if selected.len() % 5 == 0 && selected.len() > prev_num {
                info(msg!("[", &self.cname, "] ", selected.len(), " associated SNPs have been selected."));
            }
            if selected.len() > prev_num {
                prev_num = selected.len();
            }
            if selected.len() as f64 >= self.a_top_snp {
                break;
            }
        }
        if self.a_p_cutoff > 1e-3 && !(selected.is_empty() && fix::on(Fix::Errors)) {
            info(msg!("Performing backward elimination..."));
            self.selected_stay(selected, cdat, bc, bc_se, pc, r)?;
        }
        info(msg!("[", &self.cname, "] Finally, ", selected.len(), " associated SNPs have been selected."));
        Ok(())
    }

    /// `select_entry` (`conditional.cpp:470-497`).
    fn select_entry(&mut self, selected: &mut Vec<usize>, remain: &mut Vec<usize>, cdat: &mut CondData, bc: &mut Vec<f64>, bc_se: &mut Vec<f64>, pc: &mut Vec<f64>, r: &Reference) -> R<bool> {
        let mut chi = Vec::new();
        self.massoc_conditional(selected, remain, cdat, bc, bc_se, pc, &mut chi, r)?;
        let mut pc_temp = pc.clone();
        let mut chi_temp = chi;
        loop {
            if pc_temp.is_empty() {
                if fix::on(Fix::RestoreInverse) {
                    fix::note(Fix::RestoreInverse, msg!("[", &self.cname, "] every remaining candidate failed the collinearity test: the selection ends with ", selected.len(), " signals (the original dereferences an empty vector)"));
                    return Ok(false);
                }
                return stop("src/conditional.cpp:480-481", "every candidate failed the collinearity test (or none was left): min_element of an empty vector is dereferenced");
            }
            // QUIRK(bug 6): conditional p-values that underflow to 0 tie; the first in name order wins
            let mut m = min_element(&pc_temp);
            if fix::on(Fix::ZeroPTies) {
                let mut best = m;
                for i in m + 1..pc_temp.len() {
                    if pc_temp[i] == pc_temp[m] && chi_temp[i] > chi_temp[best] {
                        best = i;
                    }
                }
                if best != m {
                    let ties = pc_temp.iter().filter(|&&p| p == pc_temp[m]).count();
                    fix::note(
                        Fix::ZeroPTies,
                        msg!(
                            "[",
                            &self.cname,
                            "] ",
                            ties,
                            " candidates tie at conditional p = ",
                            D(pc_temp[m]),
                            ": ",
                            &self.ja_snp_name[remain[best]],
                            " (conditional chi-square ",
                            D(chi_temp[best]),
                            ") is taken; the original takes ",
                            &self.ja_snp_name[remain[m]],
                            " (chi-square ",
                            D(chi_temp[m]),
                            "), the first in name order"
                        ),
                    );
                    m = best;
                }
            }
            // QUIRK(bug 13): ja_snp_name[m] with m an index into `remain`, not a variant index
            let shown = if fix::on(Fix::LogNames) && m < remain.len() { &self.ja_snp_name[remain[m]] } else { &self.ja_snp_name[m] };
            info(msg!("[", &self.cname, "] Selected entry SNP ", shown, " with cpval ", E2(pc_temp[m]), "."));
            if pc_temp[m] >= self.a_p_cutoff {
                info(msg!("[", &self.cname, "] ", shown, " does not meet threshold"));
                return Ok(false);
            }
            if m >= remain.len() {
                return stop("src/conditional.cpp:487", "remain is read past its end");
            }
            if self.insert_b_z(selected, remain[m], cdat, r)? {
                selected.push(remain[m]);
                selected.sort();
                remain.remove(m);
                return Ok(true);
            }
            pc_temp.remove(m);
            chi_temp.remove(m);
            remain.remove(m);
        }
    }

    /// `selected_stay` (`conditional.cpp:499-523`): the backward step.
    fn selected_stay(&mut self, select: &mut Vec<usize>, cdat: &mut CondData, bj: &mut Vec<f64>, bj_se: &mut Vec<f64>, pj: &mut Vec<f64>, r: &Reference) -> R<()> {
        if cdat.b_n.cols < 1 && !self.init_b(select, cdat, r)? {
            critical(msg!("There is a collinearity problem with the given list of SNPs."));
            return Ok(());
        }
        while !select.is_empty() {
            self.massoc_joint(select, cdat, bj, bj_se, pj, r)?;
            if pj.is_empty() {
                return stop("src/conditional.cpp:512", "max_element of an empty vector is dereferenced");
            }
            let m = max_element(pj);
            if pj[m] > self.a_p_cutoff {
                self.jma_snpnum_backward += 1;
                if m >= select.len() {
                    return stop("src/conditional.cpp:515", "select is read past its end");
                }
                let e = select[m];
                if select.len() == 1 && fix::on(Fix::Errors) {
                    // the original factorises the 0 x 0 matrix left and faults (conditional.cpp:436)
                    fix::note(
                        Fix::Errors,
                        msg!("[", &self.cname, "] the backward step removes the last selected SNP ", &self.ja_snp_name[e], " (joint p = ", E2(pj[m]), "): no signal is left and the data set is treated as having none (the original faults)"),
                    );
                    info(msg!("[", &self.cname, "] Erasing SNP ", &self.ja_snp_name[e], "."));
                    select.clear();
                    *cdat = CondData::new();
                    return Ok(());
                }
                self.erase_b_and_z(select, e, cdat, r)?;
                select.remove(m);
                // QUIRK(bug 13): ja_snp_name[m] with m an index into `select`
                let shown = if fix::on(Fix::LogNames) { &self.ja_snp_name[e] } else { &self.ja_snp_name[m] };
                info(msg!("[", &self.cname, "] Erasing SNP ", shown, "."));
            } else {
                break;
            }
        }
        Ok(())
    }

    /// `massoc_conditional` (`conditional.cpp:525-569`).
    #[allow(clippy::too_many_arguments)]
    fn massoc_conditional(&self, selected: &[usize], remain: &[usize], cdat: &mut CondData, bc: &mut Vec<f64>, bc_se: &mut Vec<f64>, pc: &mut Vec<f64>, chi: &mut Vec<f64>, r: &Reference) -> R<()> {
        let m = remain.len();
        if cdat.b_n.cols < 1 && !self.init_b(selected, cdat, r)? {
            critical(msg!("There is a collinearity problem with the SNPs given."));
            return Ok(());
        }
        if cdat.z_n.cols < 1 {
            self.init_z(selected, cdat, r)?;
        }
        if let Some(c) = cdat.b_i_restored.take() {
            fix::note(
                Fix::RestoreInverse,
                msg!("[", &self.cname, "] candidate ", &c, " failed the collinearity test and no other entered; the conditional estimates use the restored inverse of the selected signals' matrix (the original uses the rejected candidate's, one row larger: it aborts or reads out of bounds)"),
            );
        }
        let b: Vec<f64> = selected.iter().map(|&s| self.ja_beta[s]).collect();
        *bc = vec![0.0; m];
        *bc_se = vec![0.0; m];
        *pc = vec![2.0; m];
        *chi = vec![0.0; m];
        for i in 0..m {
            let j = remain[i];
            let b2 = self.msx[j] * self.nd[j];
            if !is_float_equal(b2, 0.0) {
                // QUIRK(bug 3): B_i may be the inverse of a matrix that failed the collinearity test
                eigen_assert(j < cdat.z_n.cols && j < cdat.z.cols, "col() index out of range")?;
                eigen_assert(cdat.z_n.rows == cdat.b_n_i.n, "invalid matrix product (Z_N.col(j)' * B_N_i)")?;
                let (zr, zv) = cdat.z_n.col(j);
                let z_bi = sparse_row_times(SparseVec { rows: zr, vals: zv }, &cdat.b_n_i);
                eigen_assert(cdat.z.rows == cdat.b_i.n, "invalid matrix product (Z.col(j)' * B_i): B_i is one larger, left by a rejected candidate")?;
                if cdat.b_i_unset {
                    return stop("src/conditional.cpp:556", "B_i is what a failed solve left (uninitialised)");
                }
                let (zr, zv) = cdat.z.col(j);
                let z_bi_temp = sparse_row_times(SparseVec { rows: zr, vals: zv }, &cdat.b_i);
                if sparse_dot(SparseVec { rows: zr, vals: zv }, &z_bi_temp) / self.msx_b[j] < self.a_collinear {
                    eigen_assert(z_bi.len() == cdat.d_n.len() && cdat.d_n.len() == b.len(), "size mismatch in Z_Bi.cwiseProduct(D_N).dot(b)")?;
                    bc[i] = self.ja_beta[j] - cwise_dot(&z_bi, &cdat.d_n, &b) / b2;
                    bc_se[i] = 1.0 / b2;
                }
            }
            bc_se[i] *= self.jma_ve;
            if bc_se[i] > 1e-10 * self.jma_vp {
                bc_se[i] = bc_se[i].sqrt();
                let chisq = bc[i] / bc_se[i];
                pc[i] = pchisq(chisq * chisq);
                chi[i] = chisq * chisq;
            }
        }
        Ok(())
    }

    /// `massoc_joint` (`conditional.cpp:695-728`).
    fn massoc_joint(&self, idx: &[usize], cdat: &mut CondData, bj: &mut Vec<f64>, bj_se: &mut Vec<f64>, pj: &mut Vec<f64>, r: &Reference) -> R<()> {
        let n = idx.len();
        let b: Vec<f64> = idx.iter().map(|&s| self.ja_beta[s]).collect();
        if cdat.b_n.cols < 1 && !self.init_b(idx, cdat, r)? {
            critical(msg!("There is a collinearity problem with the given list of SNPs."));
            return Ok(());
        }
        eigen_assert(cdat.b_n_i.n == cdat.d_n.len() && cdat.d_n.len() == n, "invalid matrix product (B_N_i * D_N.asDiagonal() * b)")?;
        *bj = times_diagonal_times(&cdat.b_n_i, &cdat.d_n, &b);
        *bj_se = diag(&cdat.b_n_i);
        *pj = vec![1.0; n];
        for v in bj_se.iter_mut() {
            *v *= self.jma_ve;
        }
        for i in 0..n {
            if bj_se[i] > 1.0e-30 {
                bj_se[i] = bj_se[i].sqrt();
                let chisq = bj[i] / bj_se[i];
                pj[i] = pchisq(chisq * chisq);
            } else {
                bj[i] = 0.0;
                bj_se[i] = 0.0;
            }
        }
        Ok(())
    }

    fn b_n_entry(&self, d: f64, a: usize, b: usize) -> f64 {
        d * cmin(self.nd[a], self.nd[b]) * (self.msx[a] * self.msx[b] / (self.msx_b[a] * self.msx_b[b])).sqrt()
    }

    /// `insert_B_Z` (`conditional.cpp:264-390`).
    fn insert_b_z(&mut self, idx: &[usize], pos: usize, cdat: &mut CondData, r: &Reference) -> R<bool> {
        let n = self.fam_ids_inc.len();
        let m = self.to_include.len();
        let b_temp = cdat.b.clone();
        let b_n_temp = cdat.b_n.clone();
        let mut ix = idx.to_vec();
        ix.push(pos);
        ix.sort();
        let k = ix.len();
        let mut b = SpMat::begin(k, k);
        let mut bn = SpMat::begin(k, k);
        let mut diag_b = vec![0.0f64; k];
        // the genotypes of the new variant, made once (the original makes them again for every pair)
        let mut x_pos = vec![0.0f64; n];
        self.makex(pos, r, &mut x_pos);
        let mut x_o = vec![0.0f64; n];
        let mut get_ins_col = false;
        for j in 0..k {
            b.start_vec(j);
            bn.start_vec(j);
            b.insert_back(j, self.msx_b[ix[j]]);
            bn.insert_back(j, self.msx[ix[j]] * self.nd[ix[j]]);
            diag_b[j] = self.msx_b[ix[j]];
            if pos == ix[j] {
                get_ins_col = true;
            }
            let mut get_ins_row = get_ins_col;
            for i in j + 1..k {
                if pos == ix[i] {
                    get_ins_row = true;
                }
                if pos == ix[j] || pos == ix[i] {
                    if self.near(r, ix[i], ix[j]) {
                        let other = if pos == ix[j] { ix[i] } else { ix[j] };
                        self.makex(other, r, &mut x_o);
                        let d = dot(&x_o, &x_pos) / n as f64;
                        b.insert_back(i, d);
                        bn.insert_back(i, self.b_n_entry(d, ix[i], ix[j]));
                    }
                } else {
                    let (ri, ci) = (get_ins_row as usize, get_ins_col as usize);
                    let v = b_temp.coeff(i - ri, j - ci)?;
                    if v != 0.0 {
                        b.insert_back(i, v);
                        bn.insert_back(i, b_n_temp.coeff(i - ri, j - ci)?);
                    }
                }
            }
        }
        b.finalize();
        bn.finalize();
        cdat.b = b;
        cdat.b_n = bn;
        let f = ldlt(&cdat.b, "src/conditional.cpp:326")?;
        // QUIRK(bug 3, conditional.cpp:329): B_i is replaced before the test and not restored
        let saved_bi = if fix::on(Fix::RestoreInverse) { Some((cdat.b_i.clone(), cdat.b_i_unset)) } else { None };
        if f.ok {
            cdat.b_i = inverse(&f);
            cdat.b_i_unset = false;
        } else {
            cdat.b_i_unset = true;
        }
        let dmin = f.diag_min();
        let rejected = dmin < 0.0 || (f.diag_max() / dmin).sqrt() > 30.0 || {
            if cdat.b_i_unset {
                return stop("src/conditional.cpp:331", "the collinearity test reads B_i, which a failed solve left unset");
            }
            collinearity_max(&diag_b, &diag(&cdat.b_i)) > self.a_collinear
        };
        if rejected {
            cdat.b = b_temp;
            cdat.b_n = b_n_temp;
            if let Some((bi, unset)) = saved_bi {
                cdat.b_i = bi;
                cdat.b_i_unset = unset;
                cdat.b_i_restored = Some(self.ja_snp_name[pos].clone());
            }
            return Ok(false);
        }
        if !f.ok {
            return stop("src/conditional.cpp:329", "solve() after a zero pivot leaves B_i uninitialised");
        }
        cdat.b_i_restored = None;
        let fbn = ldlt(&cdat.b_n, "src/conditional.cpp:339")?;
        if !fbn.ok {
            return stop("src/conditional.cpp:342", "solve() after a zero pivot leaves B_N_i uninitialised");
        }
        cdat.b_n_i = inverse(&fbn);
        cdat.d_n = ix.iter().map(|&s| self.msx[s] * self.nd[s]).collect();
        if cdat.z_n.cols < 1 {
            return Ok(true);
        }
        let z_temp = cdat.z.clone();
        let z_n_temp = cdat.z_n.clone();
        let mut z = SpMat::begin(k, m);
        let mut zn = SpMat::begin(k, m);
        let ip = ix.iter().position(|&s| s == pos).unwrap();
        for j in 0..m {
            z.start_vec(j);
            zn.start_vec(j);
            let mut get_ins_row = false;
            for i in 0..k {
                if i == ip {
                    if ix[i] != j && self.near(r, ix[i], j) {
                        self.makex(j, r, &mut x_o);
                        let d = dot(&x_o, &x_pos) / n as f64;
                        z.insert_back(i, d);
                        zn.insert_back(i, d * cmin(self.nd[ix[i]], self.nd[j]) * (self.msx[ix[i]] * self.msx[j] / (self.msx_b[ix[i]] * self.msx_b[j])).sqrt());
                    }
                    get_ins_row = true;
                } else {
                    let ri = get_ins_row as usize;
                    let v = z_temp.coeff(i - ri, j)?;
                    if v != 0.0 {
                        z.insert_back(i, v);
                        zn.insert_back(i, z_n_temp.coeff(i - ri, j)?);
                    }
                }
            }
        }
        z.finalize();
        zn.finalize();
        cdat.z = z;
        cdat.z_n = zn;
        Ok(true)
    }

    /// `erase_B_and_Z` (`conditional.cpp:392-468`).
    fn erase_b_and_z(&self, idx: &[usize], erase: usize, cdat: &mut CondData, _r: &Reference) -> R<()> {
        let i_size = idx.len();
        let m = self.to_include.len();
        let b_dense = cdat.b.clone();
        let bn_dense = cdat.b_n.clone();
        let mut b = SpMat::begin(i_size - 1, i_size - 1);
        let mut bn = SpMat::begin(i_size - 1, i_size - 1);
        let mut d_n = vec![0.0f64; i_size - 1];
        let mut get_ins_col = false;
        for j in 0..i_size {
            if erase == idx[j] {
                get_ins_col = true;
                continue;
            }
            let c = get_ins_col as usize;
            b.start_vec(j - c);
            bn.start_vec(j - c);
            d_n[j - c] = self.msx[idx[j]] * self.nd[idx[j]];
            let mut get_ins_row = get_ins_col;
            for i in j..i_size {
                if erase == idx[i] {
                    get_ins_row = true;
                    continue;
                }
                let v = b_dense.coeff(i, j)?;
                if v != 0.0 {
                    let ri = get_ins_row as usize;
                    b.insert_back(i - ri, v);
                    bn.insert_back(i - ri, bn_dense.coeff(i, j)?);
                }
            }
        }
        b.finalize();
        bn.finalize();
        cdat.b = b;
        cdat.b_n = bn;
        cdat.d_n = d_n;
        if cdat.z_n.cols < 1 {
            return Ok(());
        }
        let f = ldlt(&cdat.b, "src/conditional.cpp:436")?;
        if !f.ok {
            return stop("src/conditional.cpp:440", "solve() after a zero pivot leaves B_i uninitialised");
        }
        cdat.b_i = inverse(&f);
        cdat.b_i_unset = false;
        cdat.b_i_restored = None;
        let fbn = ldlt(&cdat.b_n, "src/conditional.cpp:441")?;
        if !fbn.ok {
            return stop("src/conditional.cpp:444", "solve() after a zero pivot leaves B_N_i uninitialised");
        }
        cdat.b_n_i = inverse(&fbn);
        let z_temp = cdat.z.clone();
        let z_n_temp = cdat.z_n.clone();
        let mut z = SpMat::begin(i_size - 1, m);
        let mut zn = SpMat::begin(i_size - 1, m);
        for j in 0..m {
            z.start_vec(j);
            zn.start_vec(j);
            let mut get_ins_row = false;
            for i in 0..i_size {
                if erase == idx[i] {
                    get_ins_row = true;
                    continue;
                }
                let v = z_temp.coeff(i, j)?;
                if v != 0.0 {
                    let ri = get_ins_row as usize;
                    z.insert_back(i - ri, v);
                    zn.insert_back(i - ri, z_n_temp.coeff(i, j)?);
                }
            }
        }
        z.finalize();
        zn.finalize();
        cdat.z = z;
        cdat.z_n = zn;
        Ok(())
    }

    /// `init_b` (`conditional.cpp:597-655`).
    fn init_b(&self, idx: &[usize], cdat: &mut CondData, r: &Reference) -> R<bool> {
        let n = self.fam_ids_inc.len();
        let k = idx.len();
        let mut b = SpMat::begin(k, k);
        let mut bn = SpMat::begin(k, k);
        let mut d_n = vec![0.0f64; k];
        let mut diag_b = vec![0.0f64; k];
        let xs: Vec<Vec<f64>> = idx
            .iter()
            .map(|&s| {
                let mut x = vec![0.0f64; n];
                self.makex(s, r, &mut x);
                x
            })
            .collect();
        for i in 0..k {
            d_n[i] = self.msx[idx[i]] * self.nd[idx[i]];
            b.start_vec(i);
            b.insert_back(i, self.msx_b[idx[i]]);
            bn.start_vec(i);
            bn.insert_back(i, d_n[i]);
            diag_b[i] = self.msx_b[idx[i]];
            for j in i + 1..k {
                if self.near(r, idx[i], idx[j]) {
                    let d = dot(&xs[i], &xs[j]) / n as f64;
                    b.insert_back(j, d);
                    bn.insert_back(j, self.b_n_entry(d, idx[i], idx[j]));
                }
            }
        }
        b.finalize();
        bn.finalize();
        cdat.b = b;
        cdat.b_n = bn;
        cdat.d_n = d_n;
        let f = ldlt(&cdat.b, "src/conditional.cpp:641")?;
        let dmin = f.diag_min();
        if dmin < 0.0 || (f.diag_max() / dmin).sqrt() > 30.0 {
            return Ok(false);
        }
        if !f.ok {
            return stop("src/conditional.cpp:646", "solve() after a zero pivot leaves B_i uninitialised");
        }
        cdat.b_i = inverse(&f);
        cdat.b_i_unset = false;
        cdat.b_i_restored = None;
        if collinearity_max(&diag_b, &diag(&cdat.b_i)) > self.a_collinear {
            return Ok(false);
        }
        let fbn = ldlt(&cdat.b_n, "src/conditional.cpp:650")?;
        if !fbn.ok {
            return stop("src/conditional.cpp:653", "solve() after a zero pivot leaves B_N_i uninitialised");
        }
        cdat.b_n_i = inverse(&fbn);
        Ok(true)
    }

    /// `init_z` (`conditional.cpp:657-693`).
    fn init_z(&self, idx: &[usize], cdat: &mut CondData, r: &Reference) -> R<()> {
        let n = self.fam_ids_inc.len();
        let m = self.to_include.len();
        let k = idx.len();
        let mut z = SpMat::begin(k, m);
        let mut zn = SpMat::begin(k, m);
        let xs: Vec<Vec<f64>> = idx
            .iter()
            .map(|&s| {
                let mut x = vec![0.0f64; n];
                self.makex(s, r, &mut x);
                x
            })
            .collect();
        let mut x_j = vec![0.0f64; n];
        for j in 0..m {
            z.start_vec(j);
            zn.start_vec(j);
            let mut made = false;
            for i in 0..k {
                if idx[i] != j && self.near(r, idx[i], j) {
                    if !made {
                        self.makex(j, r, &mut x_j);
                        made = true;
                    }
                    let d = dot(&x_j, &xs[i]) / n as f64;
                    z.insert_back(i, d);
                    zn.insert_back(i, d * cmin(self.nd[idx[i]], self.nd[j]) * (self.msx[idx[i]] * self.msx[j] / (self.msx_b[idx[i]] * self.msx_b[j])).sqrt());
                }
            }
        }
        z.finalize();
        zn.finalize();
        cdat.z = z;
        cdat.z_n = zn;
        Ok(())
    }

    /// `pw_conditional` (`conditional.cpp:766-840`): conditioned on every signal but the one at
    /// `pos` (on all of them when `pos` is -1, the original's call when there is one signal). The
    /// analysis is not changed: the estimates are returned (`cdat` is a copy of the prepared
    /// matrices, changed here).
    pub fn pw_conditional(&self, pos: isize, cdat: &mut CondData, r: &Reference) -> R<CondResult> {
        let mut selected = self.ind_snps.clone();
        let mut remain = self.remain_snps.clone();
        let (mut bc, mut bc_se, mut pc, mut chi) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        // QUIRK(bug 12, conditional.cpp:770): the original reads selected[pos] before testing
        // pos >= 0; with pos = -1 that reads the 8 bytes before the vector (heap, no fault) and the
        // value is not used.
        if pos >= 0 {
            let compare = selected[pos as usize];
            for i in 0..selected.len() {
                if selected[i] == compare {
                    remain.push(selected[i]);
                    let e = selected[i];
                    self.erase_b_and_z(&selected, e, cdat, r)?;
                    selected.remove(i);
                    break;
                }
            }
        }
        self.massoc_conditional(&selected, &remain, cdat, &mut bc, &mut bc_se, &mut pc, &mut chi, r)?;
        let mut res = CondResult::default();
        eigen_assert(bc.len() >= remain.len(), "index out of range (bC[i]): the conditional estimates were not computed")?;
        for i in 0..remain.len() {
            let j = remain[i];
            let t = self.to_include[j];
            res.snps_cond.push(r.bim_snp_name[t].clone());
            res.b_cond.push(bc[i]);
            res.se_cond.push(bc_se[i]);
            res.maf_cond.push(0.5 * self.mu[t]);
            res.p_cond.push(pc[i]);
            // QUIRK(bug 1): which sample size goes to coloc is the member the original never sets
            if self.cond_ssize {
                res.n_cond.push(self.nd[j]);
            } else {
                res.n_cond.push(self.nsample[j]);
            }
        }
        res.passed = !bc.is_empty();
        res.remain = remain;
        res.bc = bc;
        res.bc_se = bc_se;
        res.pc = pc;
        Ok(res)
    }

    /// The name of the `.cojo` file of the signal at `pos`.
    pub fn cojo_name(&self, pos: usize, r: &Reference) -> B { msg!(&self.a_out, ".", &self.cname, ".", &r.bim_snp_name[self.to_include[self.ind_snps[pos]]], ".cojo") }

    /// The reference allele of each variant this data set includes, as its own matching left `ref_A`
    /// (what the original's `.cojo` shows for the data set matched last, and what correction 2 shows
    /// for both).
    pub fn own_ref_of(&self, j: usize) -> &B { &self.ja_a1[j] }

    pub fn included_variant(&self, j: usize) -> usize { self.to_include[j] }

    pub fn n_included(&self) -> usize { self.to_include.len() }

    /// `sanitise_output` and `LD_rval` (`conditional.cpp:867-953`): the bytes of the `.cojo` file of
    /// the signal at `pos`. `refa(j)` is the reference allele of included variant j: in the original
    /// `ref_A` as both matchings left it (bug 2), with correction 2 the data set's own.
    /// The parts of a `.cojo` row that do not depend on the signal left out: per variant `j`, the
    /// columns from `Chr` to `freq_geno` and the r2 columns with every selected signal. Made once per
    /// data set and pair (`refs`: the reference allele of each variant) and used by every `.cojo` file
    /// of the pair, so that each LD value is computed once instead of once per file; the values and
    /// their formatting are those of `LD_rval` and `sanitise_output`.
    pub fn cojo_rows(&self, r: &Reference, refs: &[B]) -> CojoRows {
        let selected = &self.ind_snps;
        let n = self.fam_ids_inc.len();
        let mk = |j: usize, x: &mut [f64]| {
            let t = self.to_include[j];
            // QUIRK(bug 2): makex orients by the reference allele given (the shared ref_a in --exact)
            r.makex(t, self.mu[t], r.bim_allele1[t] == refs[j], x);
        };
        let xs: Vec<Vec<f64>> = selected
            .iter()
            .map(|&s| {
                let mut x = vec![0.0f64; n];
                mk(s, &mut x);
                x
            })
            .collect();
        let sd2: Vec<f64> = selected.iter().map(|&s| self.msx_b[s].sqrt()).collect();
        let mut header = msg!("Chr\tSNP\tbp\trefA\tfreq\tb\tse\tp\tn\tfreq_geno\tbC\tbC_se\tpC");
        for &s in selected {
            header.extend(msg!("\t", &r.bim_snp_name[self.to_include[s]]));
        }
        header.push(b'\n');
        let mut x_i = vec![0.0f64; n];
        let mut rows = Vec::with_capacity(self.to_include.len());
        for j in 0..self.to_include.len() {
            let t = self.to_include[j];
            let mut pre = msg!(r.bim_chr[t], "\t", &r.bim_snp_name[t], "\t", r.bim_bp[t], "\t");
            pre.extend(msg!(&refs[j], "\t", G(self.ja_freq[j]), "\t", G(self.ja_beta[j]), "\t", G(self.ja_beta_se[j]), "\t"));
            pre.extend(msg!(G(self.ja_pval[j]), "\t", G(self.nd[j]), "\t", G(0.5 * self.mu[t]), "\t"));
            let mut ld = B::new();
            let mut made = false;
            let sd1 = self.msx_b[j].sqrt();
            for (k, &s) in selected.iter().enumerate() {
                let bld = if j == s {
                    self.msx_b[j]
                } else if self.near(r, j, s) {
                    if !made {
                        mk(j, &mut x_i);
                        made = true;
                    }
                    dot(&x_i, &xs[k]) / n as f64
                } else {
                    0.0
                };
                let rv = bld / sd1 / sd2[k];
                ld.extend(msg!("\t", G(rv * rv)));
            }
            ld.push(b'\n');
            rows.push((pre, ld));
        }
        CojoRows { header, rows }
    }

    /// `sanitise_output` (`conditional.cpp:915-953`): the `.cojo` file of the signal whose conditioned
    /// estimates are `res`, from the rows of `cojo_rows`.
    pub fn cojo_bytes(&self, res: &CondResult, rows: &CojoRows) -> R<B> {
        let remain = &res.remain;
        let (bj, bj_se, pj) = (&res.bc, &res.bc_se, &res.pc);
        let mut o = rows.header.clone();
        eigen_assert(bj.len() >= remain.len() && bj_se.len() >= remain.len() && pj.len() >= remain.len(), "index out of range (bJ[i])")?;
        for i in 0..remain.len() {
            let (pre, ld) = &rows.rows[remain[i]];
            o.extend_from_slice(pre);
            o.extend(msg!(G(bj[i]), "\t", G(bj_se[i]), "\t", G(pj[i])));
            o.extend_from_slice(ld);
        }
        Ok(o)
    }
}

/// The signal-independent parts of the `.cojo` rows of one data set in one pair (`cojo_rows`).
pub struct CojoRows {
    header: B,
    rows: Vec<(B, B)>,
}

/// Write a `.cojo` file as `sanitise_output` does: a file that cannot be opened is a warning.
pub fn write_cojo(name: &[u8], data: &[u8]) {
    match std::fs::File::create(crate::util::path_of(name)) {
        Ok(mut f) => {
            let _ = f.write_all(data);
        }
        Err(_) => warn(msg!("Cannot open file ", name, " for writing.")),
    }
}

/// `std::ofstream f(name); f << ...`: a file that cannot be opened is silently not written.
pub fn write_file(name: &[u8], data: &[u8]) {
    if let Ok(mut f) = std::fs::File::create(crate::util::path_of(name)) {
        let _ = f.write_all(data);
    }
}

/// A file of the batch: `.cojo` files as `sanitise_output` writes them (a warning if they cannot be
/// opened), the others as `std::ofstream` does (silently not written).
pub fn write_file_or_warn(name: &[u8], data: &[u8]) {
    if name.ends_with(b".cojo") {
        write_cojo(name, data)
    } else {
        write_file(name, data)
    }
}
