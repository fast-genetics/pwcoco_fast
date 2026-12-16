// SPDX-License-Identifier: GPL-3.0-or-later
//! Summary statistics (`phenotype`, original `src/data.cpp:1-355`).
use crate::fix::{self, Fix};
use crate::out::{critical, info, warn, D, F2};
use crate::util::{check_entry, getline_fields, getlines, read_file, upper, v_calc_median, B, EXIT_INPUT, R};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum CType {
    None,
    Quant,
    Cc,
}

pub struct Pheno {
    pub name: B,
    pub variance: f64,
    n_cmd: f64,
    nc_cmd: f64,
    pub failed: bool,
    pub ctype: CType,
    pub snp_name: Vec<B>,
    pub allele1: Vec<B>,
    pub allele2: Vec<B>,
    pub freq: Vec<f64>,
    pub beta: Vec<f64>,
    pub se: Vec<f64>,
    pub pval: Vec<f64>,
    pub n: Vec<f64>,
    pub n_case: Vec<f64>,
    /// rows whose case share N_case / N was outside [0, 1) and capped (row, N_case, N)
    pub case_capped: Vec<(usize, f64, f64)>,
    vp_v: Vec<f64>,
    /// rows matched by the initial colocalisation (`mdata(ph1, ph2)`), in the order it found them
    pub matched_idx: Vec<usize>,
}

/// The delimiter of a line (`data.cpp:126-137`): tab, else comma, else space; else the previous one.
fn line_sep(line: &[u8], sep: &mut u8, found: &mut bool) {
    if line.contains(&b'\t') {
        *sep = b'\t';
        *found = true;
    } else if line.contains(&b',') {
        *sep = b',';
        *found = true;
    } else if line.contains(&b' ') {
        *sep = b' ';
        *found = true;
    }
}

/// `init_pheno` (`data.cpp:74-79`): the constructor, then the file.
pub fn init_pheno(filename: &[u8], pheno_name: &[u8], n: f64, n_case: f64, pve: f64, pve_file: &[u8]) -> R<Pheno> {
    let mut p = Pheno {
        name: pheno_name.to_vec(),
        variance: pve,
        n_cmd: n,
        nc_cmd: n_case,
        failed: false,
        ctype: CType::None,
        snp_name: Vec::new(),
        allele1: Vec::new(),
        allele2: Vec::new(),
        freq: Vec::new(),
        beta: Vec::new(),
        se: Vec::new(),
        pval: Vec::new(),
        n: Vec::new(),
        n_case: Vec::new(),
        case_capped: Vec::new(),
        vp_v: Vec::new(),
        matched_idx: Vec::new(),
    };
    let default = fix::on(Fix::MissingValues) || fix::on(Fix::Header);
    if pve > 0.0 {
        p.variance = pve;
    } else if !pve_file.is_empty() {
        if default {
            p.calc_pheno_variance_default(pve_file)?;
        } else {
            p.calc_pheno_variance(pve_file)?;
        }
    } else {
        p.variance = -1.0;
    }
    if default {
        p.read_phenofile_default(filename)?;
    } else {
        p.read_phenofile(filename)?;
    }
    Ok(p)
}

/// Every name a summary-statistics file can give a row (a superset of the names `init_pheno` keeps:
/// the first field of every line, split as the reading splits it, before any row is dropped; and
/// the empty name). The batch loads a panel with these names before it reads the data sets in full,
/// so that a data set's reading is held only while its jobs run; which panel variants are loaded
/// beyond those a data set names changes no result.
pub fn candidate_names(filename: &[u8]) -> Vec<B> {
    let data = match read_file(filename) {
        Some(d) => d,
        None => return Vec::new(),
    };
    let mut out: Vec<B> = vec![B::new()];
    let default = fix::on(Fix::MissingValues) || fix::on(Fix::Header);
    if default && fix::on(Fix::Header) {
        // parse_default with correction 8: the header's delimiter for every line
        let d = data.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&data);
        let lines = getlines(d);
        let strip = |l: &[u8]| -> Vec<u8> { l.strip_suffix(b"\r").unwrap_or(l).to_vec() };
        let h = match lines.first() {
            Some(h) => strip(h),
            None => return out,
        };
        let sep = if h.contains(&b'\t') {
            b'\t'
        } else if h.contains(&b',') {
            b','
        } else if h.contains(&b' ') {
            b' '
        } else {
            return out;
        };
        for raw in lines.iter().skip(1) {
            if let Some(n) = split_fixed(&strip(raw), sep).first() {
                out.push(n.to_vec());
            }
        }
    } else {
        // read_phenofile, and parse_default without correction 8: each line's own delimiter
        let (mut sep, mut found) = (b'\t', false);
        for line in getlines(&data) {
            line_sep(line, &mut sep, &mut found);
            if !found {
                break;
            }
            if let Some(n) = getline_fields(line, sep).first() {
                out.push(n.to_vec());
            }
        }
    }
    out
}

/// One row of a summary-statistics file as the default mode reads it.
struct Row {
    name: B,
    a1: B,
    a2: B,
    freq: f64,
    beta: f64,
    se: f64,
    pval: f64,
    n: f64,
    nc: f64,
    /// the N field (when --n is given): for the original's warning
    n_field: f64,
    nc_field: f64,
}

struct Parsed {
    rows: Vec<Row>,
    cc: bool,
}

/// A number of the default mode (correction 7): None for NA, ".", empty, text that is not a number,
/// and values that are not finite. The value is C++'s `std::stod` of the text, as the original's.
fn num(t: &[u8]) -> Option<f64> {
    if t == b"." || t == b"NA" || t.is_empty() {
        return None;
    }
    let s = std::str::from_utf8(t).ok()?;
    let v: f64 = s.trim_matches(|c: char| c.is_ascii_whitespace()).parse().ok()?;
    if !v.is_finite() {
        return None;
    }
    fast_cxx::libstdcxx::stod(t).ok()
}

/// The fields of a line split by the header's delimiter (correction 8): a space-delimited file
/// splits at runs of spaces.
fn split_fixed(line: &[u8], sep: u8) -> Vec<&[u8]> {
    if sep == b' ' {
        line.split(|&c| c == b' ').filter(|f| !f.is_empty()).collect()
    } else {
        getline_fields(line, sep)
    }
}

/// The header's names of a number-of-cases column (the 9th), compared case-insensitively with
/// `-`, `.` and space read as `_`.
pub const CASE_NAMES: [&str; 8] = ["n_case", "ncase", "n_cases", "ncases", "n_cas", "ncas", "cases", "case"];

fn is_case_name(h: &[u8]) -> bool {
    let u: Vec<u8> = h.iter().map(|&c| if c == b'-' || c == b'.' || c == b' ' { b'_' } else { c.to_ascii_lowercase() }).collect();
    CASE_NAMES.iter().any(|n| n.as_bytes() == u.as_slice())
}

const COLS: [&str; 9] = ["SNP", "A1", "A2", "freq", "b", "se", "p", "N", "N_case"];

/// The default mode's reading of a summary-statistics file (corrections 7 and 8, each on its own
/// switch). With both off it is never called (the original's `read_phenofile` is). `what` names the
/// file in messages.
fn parse_default(data: &[u8], what: &[u8], n_cmd: f64, nc_cmd: f64, pve_only: bool) -> R<Parsed> {
    let f7 = fix::on(Fix::MissingValues);
    let f8 = fix::on(Fix::Header);
    let fname = String::from_utf8_lossy(what).into_owned();
    let mut data = data;
    if f8 && data.starts_with(b"\xef\xbb\xbf") {
        data = &data[3..];
    }
    let lines = getlines(data);
    fn strip_cr<'a>(l: &'a [u8], f8: bool) -> &'a [u8] {
        if f8 && l.last() == Some(&b'\r') {
            &l[..l.len() - 1]
        } else {
            l
        }
    }
    let mut sep = b'\t';
    let mut header_len = 0usize;
    let mut case_col = false;
    let mut start = 0usize;
    if f8 {
        let h = match lines.first() {
            Some(h) => strip_cr(h, f8),
            None => return fix::fail(Fix::Header, EXIT_INPUT, format!("{}: the file is empty (the first line must be the header)", fname)),
        };
        sep = if h.contains(&b'\t') {
            b'\t'
        } else if h.contains(&b',') {
            b','
        } else if h.contains(&b' ') {
            b' '
        } else {
            return fix::fail(Fix::Header, EXIT_INPUT, format!("{} line 1: the header has no tab, comma or space, so the delimiter cannot be determined", fname));
        };
        let hf = split_fixed(h, sep);
        header_len = hf.len();
        // the header decides the trait type: 8 columns quantitative, a 9th named as the number of
        // cases case-control, anything else an error (nothing is guessed)
        if hf.len() > 9 {
            return fix::fail(Fix::Header, 
                EXIT_INPUT,
                format!(
                    "{} line 1: the header has {} columns (from the 9th: {}); the columns are SNP, A1, A2, freq, b, se, p, N and optionally N_case: name the case column N_case or remove the extra columns",
                    fname,
                    hf.len(),
                    hf[8..].iter().map(|x| format!("{:?}", String::from_utf8_lossy(x))).collect::<Vec<_>>().join(", ")
                ),
            );
        }
        if hf.len() == 9 {
            if !is_case_name(hf[8]) {
                return fix::fail(Fix::Header, 
                    EXIT_INPUT,
                    format!(
                        "{} line 1: the 9th column is named {:?}, which is not a number-of-cases name: name the case column N_case (or one of {}) or remove it",
                        fname,
                        String::from_utf8_lossy(hf[8]),
                        CASE_NAMES.join(", ")
                    ),
                );
            }
            case_col = true;
        }
        if hf.len() >= 6 && num(hf[4]).is_some() && num(hf[5]).is_some() {
            return fix::fail(Fix::Header, EXIT_INPUT, format!("{} line 1: looks like a data row (b and se are numbers); the first line must be the header", fname));
        }
        let need = if n_cmd != 0.0 || pve_only { 7 } else { 8 };
        if hf.len() < need {
            return fix::fail(Fix::Header, 
                EXIT_INPUT,
                format!(
                    "{} line 1: the header has {} fields; the columns are read by position: SNP, A1, A2, freq, b, se, p, N (and N_case){}",
                    fname,
                    hf.len(),
                    if need == 8 { ", and N is needed unless --n1/--n2 gives it" } else { "" }
                ),
            );
        }
        start = 1;
    }
    let cc_by_header = f8 && case_col;
    let mut cc_by_rows = false;
    let mut rows = Vec::new();
    let (mut missing, mut kept_one) = ([0usize; 9], 0usize);
    let (mut dropped, mut other_delim, mut runs) = (0usize, 0usize, 0usize);
    // values no data set can have (correction 7): a negative se, N of 0 or less; and the counts
    // the default mode says (se 0, p outside 0 to 1)
    let (mut neg_se, mut zero_se, mut bad_p) = (0usize, 0usize, 0usize);
    let mut delim_found = false;
    for (li, raw) in lines.iter().enumerate().skip(start) {
        let line = strip_cr(raw, f8);
        let fields: Vec<&[u8]> = if f8 {
            let mut own = sep;
            let mut found = false;
            line_sep(line, &mut own, &mut found);
            if found && own != sep {
                other_delim += 1;
            }
            if sep == b' ' && line.windows(2).any(|w| w == b"  ") {
                runs += 1;
            }
            let f = split_fixed(line, sep);
            if f.is_empty() {
                continue;
            }
            if f.iter().any(|x| upper(x) == b"SNP") {
                return fix::fail(Fix::Header, EXIT_INPUT, format!("{} line {}: a field \"SNP\" in a data line (only the first line is the header)", fname, li + 1));
            }
            f
        } else {
            line_sep(line, &mut sep, &mut delim_found);
            if !delim_found {
                return fix::fail(Fix::Errors, EXIT_INPUT, format!("{} line {}: no tab, comma or space, so the delimiter cannot be determined", fname, li + 1));
            }
            let all = getline_fields(line, sep);
            match all.iter().position(|x| upper(x) == b"SNP") {
                Some(_) => continue, // a header line, as the original drops it
                None => all,
            }
        };
        let get = |k: usize| -> Option<&[u8]> { fields.get(k).copied() };
        if !f8 && fields.len() > 8 {
            cc_by_rows = true;
        }
        if f8 && fields.len() > header_len.max(8) {
            return fix::fail(Fix::Header, 
                EXIT_INPUT,
                format!("{} line {}: {} fields, but the header has {} columns", fname, li + 1, fields.len(), header_len),
            );
        }
        let name = get(0).unwrap_or(b"");
        let name_missing = name == b"." || name == b"NA" || name.is_empty();
        let al = |k: usize| -> B {
            match get(k) {
                Some(t) if !(t == b"." || t == b"NA") => upper(t),
                _ => B::new(),
            }
        };
        let (a1, a2) = (al(1), al(2));
        // values: correction 7 reads a missing value as missing; without it as the original's -1
        let val = |k: usize| -> Option<f64> {
            match get(k) {
                None => {
                    if f7 {
                        None
                    } else {
                        Some(if k == 3 { -1.0 } else { 0.0 })
                    }
                }
                Some(t) => {
                    if f7 {
                        num(t)
                    } else {
                        let mut v = 0.0;
                        check_entry(t, &mut v);
                        Some(v)
                    }
                }
            }
        };
        let (freq, beta, se) = (val(3), val(4), val(5));
        let pval = val(6).unwrap_or(-1.0);
        let n_field = val(7);
        let nc_field = if cc_by_header || (!f8 && fields.len() > 8) { val(8) } else { Some(0.0) };
        let n_needed = n_cmd == 0.0;
        let nc_needed = cc_by_header && nc_cmd == 0.0;
        let mut miss = false;
        if f7 {
            for (k, v) in [(3usize, freq), (4, beta), (5, se)] {
                if v.is_none() {
                    missing[k] += 1;
                    miss = true;
                }
            }
            if name_missing && !pve_only {
                missing[0] += 1;
                miss = true;
            }
            if n_needed && n_field.is_none() {
                missing[7] += 1;
                miss = true;
            }
            if nc_needed && nc_field.is_none() {
                missing[8] += 1;
                miss = true;
            }
            if miss {
                dropped += 1;
                continue;
            }
        }
        let (freq, beta, se) = (freq.unwrap_or(-1.0), beta.unwrap_or(-1.0), se.unwrap_or(-1.0));
        // QUIRK(bug 7, data.cpp:194-196): se 0 or 1, freq missing, beta exactly 1 drop the row
        if se == 0.0 {
            zero_se += 1;
            continue;
        }
        if f7 {
            if se < 0.0 {
                // PWCoCo, GCTA and coloc use only se squared and keep the row
                neg_se += 1;
                continue;
            }
            if n_needed {
                if let Some(n) = n_field {
                    if n <= 0.0 {
                        return fix::fail(
                            Fix::MissingValues,
                            EXIT_INPUT,
                            format!("{} line {}: N is {}: a sample size must be above 0 (GCTA-COJO stops on a sample size below 10; coloc on one of 0 or less)", fname, li + 1, n),
                        );
                    }
                }
            }
            if let Some(p) = val(6) {
                if !(0.0..=1.0).contains(&p) {
                    bad_p += 1;
                }
            }
        }
        if f7 {
            if se == 1.0 || beta == 1.0 {
                kept_one += 1;
            }
        } else if se == 1.0 || freq == -1.0 || beta == 1.0 {
            continue;
        }
        rows.push(Row {
            name: if name_missing && !f7 { B::new() } else { name.to_vec() },
            a1,
            a2,
            freq,
            beta,
            se,
            pval,
            n: n_field.unwrap_or(-1.0),
            nc: nc_field.unwrap_or(-1.0),
            n_field: n_field.unwrap_or(0.0),
            nc_field: nc_field.unwrap_or(0.0),
        });
    }
    let cc = if f8 { cc_by_header } else { cc_by_rows };
    if dropped > 0 {
        let cols: Vec<String> = (0..9).filter(|&k| missing[k] > 0).map(|k| format!("{} {}", COLS[k], missing[k])).collect();
        fix::note(
            Fix::MissingValues,
            format!("{}: {} rows dropped for a missing or non-numeric value ({}); the original reads such a value as -1 and keeps the row unless freq is missing", fname, dropped, cols.join(", ")),
        );
    }
    if kept_one > 0 {
        fix::note(Fix::MissingValues, format!("{}: {} rows with b or se exactly 1 kept as values (the original drops them)", fname, kept_one));
    }
    if neg_se > 0 {
        fix::note(
            Fix::MissingValues,
            format!("{}: {} rows dropped because se is negative (a standard error cannot be; often a sign of a wrong column); PWCoCo, GCTA-COJO and coloc use only its square and keep them", fname, neg_se),
        );
    }
    if f7 && zero_se > 0 {
        crate::out::note_line(format!("Note: {}: {} rows with se 0 dropped (no test is possible with them; PWCoCo drops them too)", fname, zero_se).as_bytes());
    }
    if bad_p > 0 {
        crate::out::note_line(format!("Note: {}: {} rows with a p-value outside 0 to 1: the p column is not used (the default mode, like GCTA-COJO and coloc, works from b and se)", fname, bad_p).as_bytes());
    }
    if other_delim > 0 {
        fix::note(Fix::Header, format!("{}: {} lines read with the header's delimiter (the original takes each line's own)", fname, other_delim));
    }
    if runs > 0 {
        fix::note(Fix::Header, format!("{}: {} lines with runs of spaces read as one delimiter (the original reads empty fields)", fname, runs));
    }
    Ok(Parsed { rows, cc })
}
impl Pheno {
    /// `phenotype::read_phenofile` (`data.cpp:92-253`).
    fn read_phenofile(&mut self, filename: &[u8]) -> R<()> {
        let data = match read_file(filename) {
            Some(d) => d,
            None => {
                critical(msg!("Phenotype file cannot be opened for reading: ", filename, "."));
                self.failed = true;
                return Ok(());
            }
        };
        info(msg!("Reading data from phenotype file: ", filename, "."));
        let mut count = 0usize;
        let (mut delim_found, mut n_warning, mut pve_warning) = (false, false, false);
        let mut sep = b'\t';
        for line in getlines(&data) {
            let (mut snp_name_buf, mut allele1_buf, mut allele2_buf): (B, B, B) = (B::new(), B::new(), B::new());
            let (mut beta_buf, mut se_buf, mut pval_buf, mut n_buf, mut nc_buf) = (0.0f64, 0.0f64, 0.0f64, 0.0f64, 0.0f64);
            let mut freq_buf = -1.0f64;
            line_sep(line, &mut sep, &mut delim_found);
            if !delim_found {
                critical(msg!("Cannot determine delimiter for phenotype file \"", filename, "\". Use either tab, comma or space-delimited."));
                self.failed = true;
                return Ok(());
            }
            // QUIRK(header, data.cpp:146): any field that upper-cases to SNP ends the line's fields
            for (tab, substr) in getline_fields(line, sep).into_iter().enumerate() {
                if upper(substr) == b"SNP" {
                    break;
                }
                match tab {
                    0 => {
                        if !(substr == b"." || substr == b"NA") {
                            snp_name_buf = substr.to_vec();
                        }
                    }
                    1 | 2 => {
                        if !(substr == b"." || substr == b"NA") {
                            if tab == 1 {
                                allele1_buf = upper(substr);
                            } else {
                                allele2_buf = upper(substr);
                            }
                        }
                    }
                    3 => check_entry(substr, &mut freq_buf),
                    4 => check_entry(substr, &mut beta_buf),
                    5 => check_entry(substr, &mut se_buf),
                    6 => check_entry(substr, &mut pval_buf),
                    7 => {
                        check_entry(substr, &mut n_buf);
                        if n_buf != 0.0 && self.n_cmd != 0.0 && !n_warning {
                            n_warning = true;
                            warn(msg!("N is given at command line (n = ", D(self.n_cmd), ") but the file also contains these values. Using values from command line instead."));
                        }
                    }
                    8 => {
                        check_entry(substr, &mut nc_buf);
                        if nc_buf != 0.0 && self.nc_cmd != 0.0 && !n_warning {
                            n_warning = true;
                            warn(msg!("N or n_case is given at command line (n_case = ", D(self.nc_cmd), ") but the file also contains these values. Using values from command line instead."));
                        }
                        self.ctype = CType::Cc;
                    }
                    _ => {}
                }
            }
            // QUIRK(filters, data.cpp:194-196): se 0 or 1, freq missing, beta exactly 1 drop the row
            if se_buf == 0.0 || se_buf == 1.0 || freq_buf == -1.0 || beta_buf == 1.0 {
                continue;
            }
            if self.n_cmd != 0.0 {
                n_buf = self.n_cmd;
            }
            if self.nc_cmd != 0.0 {
                nc_buf = self.nc_cmd;
            }
            self.snp_name.push(snp_name_buf.clone());
            self.allele1.push(allele1_buf);
            self.allele2.push(allele2_buf);
            self.freq.push(freq_buf);
            self.beta.push(beta_buf);
            self.se.push(se_buf);
            self.pval.push(pval_buf);
            self.n.push(n_buf);
            let mut s = if n_buf != 0.0 { nc_buf / n_buf } else { nc_buf };
            if s < 0.0 || s >= 1.0 {
                warn(msg!("SNP ", snp_name_buf, " in phenotype file ", D(s), " has case proportion outside of range [0, 1) - capping."));
                s = if s < 0.0 { 0.0 } else if s >= 1.0 { 1.0 - 1e-8 } else { s };
            }
            self.n_case.push(s);
            if self.variance < 0.0 {
                if !pve_warning {
                    warn(msg!("It is preferable to use the full summary statistics to estimate the phenotype variance; you can ignore this warning if the summary statistics file you have provided are the full summary statistics."));
                    warn(msg!("You can calculate the full phenotype variance by using either the '--pve' flag or '--pve_file' flag."));
                    pve_warning = true;
                }
                let f = self.freq[count];
                let h = 2.0 * f * (1.0 - f);
                let n = self.n[count];
                let se = self.se[count];
                let b = self.beta[count];
                let vp = h * n * se * se + h * b * b * n / (n - 1.0);
                if vp < 0.0 {
                    critical(msg!("Error in reading phenotype file ", filename, ": variance is less than zero (Vp = ", F2(vp), ")."));
                    self.failed = true;
                }
                self.vp_v.push(vp);
            }
            count += 1;
        }
        if self.ctype == CType::None {
            self.ctype = CType::Quant;
            if self.nc_cmd > 0.0 {
                // QUIRK: the original takes the trait type from a 9th column only (data.cpp:183-190)
                eprintln!(
                    "pwcoco_fast --exact: warning: --n1_case/--n2_case ({}) has no effect on {}: the file has no case column, so PWCoCo 1.1.1 treats the data set as quantitative (the default mode treats it as case-control)",
                    self.nc_cmd,
                    String::from_utf8_lossy(filename)
                );
            }
        }
        if self.variance < 0.0 {
            self.variance = v_calc_median(&self.vp_v)?;
        }
        info(msg!("Read a total of: ", self.snp_name.len(), " lines in phenotype file ", filename, "."));
        info(msg!("Phenotypic variance estimated from summary statistcs of all SNPs: ", F2(self.variance)));
        Ok(())
    }

    /// The default mode's `read_phenofile` (corrections 7 and 8): the rows of `parse_default`, then
    /// the same sample sizes, case proportions and variance as the original.
    fn read_phenofile_default(&mut self, filename: &[u8]) -> R<()> {
        let data = match read_file(filename) {
            Some(d) => d,
            None => {
                critical(msg!("Phenotype file cannot be opened for reading: ", filename, "."));
                self.failed = true;
                return Ok(());
            }
        };
        info(msg!("Reading data from phenotype file: ", filename, "."));
        let parsed = parse_default(&data, filename, self.n_cmd, self.nc_cmd, false)?;
        if parsed.rows.is_empty() && fix::on(Fix::Errors) {
            return fix::fail(Fix::Errors, EXIT_INPUT, format!("{}: no usable row of summary statistics", String::from_utf8_lossy(filename)));
        }
        if parsed.cc {
            self.ctype = CType::Cc;
        } else if self.nc_cmd > 0.0 && fix::on(Fix::Header) {
            // PWCoCo's README: the number of cases "may also be provided through the command line";
            // its code makes the data set case-control only for a 9th column
            self.ctype = CType::Cc;
            fix::note(
                Fix::Header,
                format!(
                    "{}: no case column, and --n1_case/--n2_case gives {} cases: the data set is case-control with that number of cases, as PWCoCo's README describes; PWCoCo 1.1.1 (and --exact) ignores the option and treats it as quantitative",
                    String::from_utf8_lossy(filename),
                    self.nc_cmd
                ),
            );
        }
        let (mut n_warning, mut pve_warning) = (false, false);
        for (count, row) in parsed.rows.into_iter().enumerate() {
            if row.n_field != 0.0 && self.n_cmd != 0.0 && !n_warning {
                n_warning = true;
                warn(msg!("N is given at command line (n = ", D(self.n_cmd), ") but the file also contains these values. Using values from command line instead."));
            }
            if parsed.cc && row.nc_field != 0.0 && self.nc_cmd != 0.0 && !n_warning {
                n_warning = true;
                warn(msg!("N or n_case is given at command line (n_case = ", D(self.nc_cmd), ") but the file also contains these values. Using values from command line instead."));
            }
            let n_buf = if self.n_cmd != 0.0 { self.n_cmd } else { row.n };
            let nc_buf = if self.nc_cmd != 0.0 { self.nc_cmd } else { row.nc };
            self.snp_name.push(row.name.clone());
            self.allele1.push(row.a1);
            self.allele2.push(row.a2);
            self.freq.push(row.freq);
            self.beta.push(row.beta);
            self.se.push(row.se);
            self.pval.push(row.pval);
            self.n.push(n_buf);
            let mut s = if n_buf != 0.0 { nc_buf / n_buf } else { nc_buf };
            if s < 0.0 || s >= 1.0 {
                self.case_capped.push((self.n.len() - 1, nc_buf, n_buf));
                warn(msg!("SNP ", &row.name, " in phenotype file ", D(s), " has case proportion outside of range [0, 1) - capping."));
                s = if s < 0.0 { 0.0 } else { 1.0 - 1e-8 };
            }
            self.n_case.push(s);
            if self.variance < 0.0 {
                if !pve_warning {
                    warn(msg!("It is preferable to use the full summary statistics to estimate the phenotype variance; you can ignore this warning if the summary statistics file you have provided are the full summary statistics."));
                    warn(msg!("You can calculate the full phenotype variance by using either the '--pve' flag or '--pve_file' flag."));
                    pve_warning = true;
                }
                let f = self.freq[count];
                let h = 2.0 * f * (1.0 - f);
                let n = self.n[count];
                let se = self.se[count];
                let b = self.beta[count];
                let vp = h * n * se * se + h * b * b * n / (n - 1.0);
                if vp < 0.0 {
                    critical(msg!("Error in reading phenotype file ", filename, ": variance is less than zero (Vp = ", F2(vp), ")."));
                    self.failed = true;
                }
                self.vp_v.push(vp);
            }
        }
        if self.ctype == CType::None {
            self.ctype = CType::Quant;
        }
        if self.variance < 0.0 {
            if self.vp_v.is_empty() && fix::on(Fix::Errors) {
                return fix::fail(Fix::Errors, EXIT_INPUT, format!("{}: no row to estimate the phenotypic variance from", String::from_utf8_lossy(filename)));
            }
            self.variance = v_calc_median(&self.vp_v)?;
        }
        info(msg!("Read a total of: ", self.snp_name.len(), " lines in phenotype file ", filename, "."));
        info(msg!(if fix::on(Fix::Spelling) { "Phenotypic variance estimated from summary statistics of all SNPs: " } else { "Phenotypic variance estimated from summary statistcs of all SNPs: " }, F2(self.variance)));
        Ok(())
    }

    /// The default mode's `calc_pheno_variance`.
    fn calc_pheno_variance_default(&mut self, pve_file: &[u8]) -> R<()> {
        let data = match read_file(pve_file) {
            Some(d) => d,
            None => {
                critical(msg!("File cannot be opened for reading: ", pve_file, "."));
                self.failed = true;
                return Ok(());
            }
        };
        info(msg!("Reading data and calculating phenotype variance from file: ", pve_file, "."));
        let parsed = parse_default(&data, pve_file, self.n_cmd, 0.0, true)?;
        let mut n_warning = false;
        for row in parsed.rows {
            if row.n_field != 0.0 && self.n_cmd != 0.0 && !n_warning {
                n_warning = true;
                warn(msg!("N is given at command line (n = ", D(self.n_cmd), ") but the file also contains these values. Using values from command line instead."));
            }
            let n_buf = if self.n_cmd != 0.0 { self.n_cmd } else { row.n };
            let h = 2.0 * row.freq * (1.0 - row.freq);
            let vp = h * n_buf * row.se * row.se + h * row.beta * row.beta * n_buf / (n_buf - 1.0);
            if vp < 0.0 {
                critical(msg!("Error in reading phenotype file ", pve_file, ": variance is less than zero (Vp = ", F2(vp), ")."));
                self.failed = true;
            }
            self.vp_v.push(vp);
        }
        if self.vp_v.is_empty() && fix::on(Fix::Errors) {
            return fix::fail(Fix::Errors, EXIT_INPUT, format!("{}: no row to estimate the phenotypic variance from", String::from_utf8_lossy(pve_file)));
        }
        self.variance = v_calc_median(&self.vp_v)?;
        info(msg!(if fix::on(Fix::Spelling) { "Phenotypic variance estimated from summary statistics of all SNPs: " } else { "Phenotypic variance estimated from summary statistcs of all SNPs: " }, F2(self.variance)));
        Ok(())
    }

    /// `phenotype::calc_pheno_variance` (`data.cpp:259-355`).
    fn calc_pheno_variance(&mut self, pve_file: &[u8]) -> R<()> {
        let data = match read_file(pve_file) {
            Some(d) => d,
            None => {
                critical(msg!("File cannot be opened for reading: ", pve_file, "."));
                self.failed = true;
                return Ok(());
            }
        };
        info(msg!("Reading data and calculating phenotype variance from file: ", pve_file, "."));
        let (mut delim_found, mut n_warning) = (false, false);
        let mut sep = b'\t';
        for line in getlines(&data) {
            let (mut beta_buf, mut se_buf, mut n_buf) = (0.0f64, 0.0f64, 0.0f64);
            let mut freq_buf = -1.0f64;
            line_sep(line, &mut sep, &mut delim_found);
            if !delim_found {
                critical(msg!("Cannot determine delimiter for file \"", pve_file, "\". Use either tab, comma or space-delimited."));
                self.failed = true;
                return Ok(());
            }
            for (tab, substr) in getline_fields(line, sep).into_iter().enumerate() {
                if upper(substr) == b"SNP" {
                    break;
                }
                match tab {
                    3 => check_entry(substr, &mut freq_buf),
                    4 => check_entry(substr, &mut beta_buf),
                    5 => check_entry(substr, &mut se_buf),
                    7 => {
                        check_entry(substr, &mut n_buf);
                        if n_buf != 0.0 && self.n_cmd != 0.0 && !n_warning {
                            n_warning = true;
                            warn(msg!("N is given at command line (n = ", D(self.n_cmd), ") but the file also contains these values. Using values from command line instead."));
                        }
                    }
                    _ => {}
                }
            }
            if se_buf == 0.0 || se_buf == 1.0 || freq_buf == -1.0 || beta_buf == 1.0 {
                continue;
            }
            if self.n_cmd != 0.0 {
                n_buf = self.n_cmd;
            }
            let h = 2.0 * freq_buf * (1.0 - freq_buf);
            let vp = h * n_buf * se_buf * se_buf + h * beta_buf * beta_buf * n_buf / (n_buf - 1.0);
            if vp < 0.0 {
                critical(msg!("Error in reading phenotype file ", pve_file, ": variance is less than zero (Vp = ", F2(vp), ")."));
                self.failed = true;
            }
            self.vp_v.push(vp);
        }
        self.variance = v_calc_median(&self.vp_v)?;
        info(msg!("Phenotypic variance estimated from summary statistcs of all SNPs: ", F2(self.variance)));
        Ok(())
    }
}
