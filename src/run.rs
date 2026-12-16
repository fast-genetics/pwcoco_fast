// SPDX-License-Identifier: GPL-3.0-or-later
//! PWCoCo's `main` (original `src/options.cpp`): the options, the two modes of input (two files,
//! two folders), the initial colocalisation, and the work of a pair.
use crate::coloc::{append_row, Coloc, MData, H4};
use crate::cond::{write_cojo, write_file, CondAnalysis, CondData, CondResult};
use crate::fix::{self, Fix};
use crate::out::{self, critical, error, info, warn, D};
use crate::panel::Reference;
use crate::pheno::{init_pheno, CType, Pheno};
use crate::util::{bytes_of_os, filename, path_of, stop, B, EXIT_INPUT, EXIT_NO_ANALYSIS, EXIT_PANEL, EXIT_USAGE, R};

/// The values of the four members that the original never sets (bug 1; see AGENTS.md):
/// `cond_ssize` and `verbose` of the object of data set 1 and of data set 2.
#[derive(Clone, Copy, Debug)]
pub struct Members {
    pub cs1: bool,
    pub cs2: bool,
    pub v1: bool,
    pub v2: bool,
}

/// Everything the option loop of the original sets (`options.cpp:29-312`).
#[derive(Clone)]
pub struct Opts {
    pub chr: i32,
    pub threads: i32,
    pub p_cutoff1: f64,
    pub p_cutoff2: f64,
    pub collinear: f64,
    pub maf: f64,
    pub ld_window: f64,
    pub freq_threshold: f64,
    pub init_h4: f64,
    pub top_snp: f64,
    pub p1: f64,
    pub p2: f64,
    pub p3: f64,
    pub n1: f64,
    pub n2: f64,
    pub n1_case: f64,
    pub n2_case: f64,
    pub pve1: f64,
    pub pve2: f64,
    pub bfile: B,
    pub bim_file: B,
    pub fam_file: B,
    pub bed_file: B,
    pub phen1_file: B,
    pub phen2_file: B,
    pub out: B,
    pub log: B,
    pub pve_file1: B,
    pub pve_file2: B,
    pub out_cond: bool,
    pub cond_ssize: bool,
    pub verbose: bool,
    pub pairwise: bool,
    /// `--threads` was given (the default mode otherwise uses every core it may)
    pub threads_given: bool,
}

impl Default for Opts {
    fn default() -> Self {
        Opts {
            chr: 0,
            threads: 8,
            p_cutoff1: 5e-8,
            p_cutoff2: 5e-8,
            collinear: 0.9,
            maf: 0.1,
            ld_window: 1.0e7,
            freq_threshold: 0.2,
            init_h4: 80.0,
            top_snp: 1e10,
            p1: 1e-4,
            p2: 1e-4,
            p3: 1e-5,
            n1: 0.0,
            n2: 0.0,
            n1_case: 0.0,
            n2_case: 0.0,
            pve1: -1.0,
            pve2: -1.0,
            bfile: B::new(),
            bim_file: B::new(),
            fam_file: B::new(),
            bed_file: B::new(),
            phen1_file: B::new(),
            phen2_file: B::new(),
            out: b"pwcoco_out".to_vec(),
            log: b"pwcoco_log".to_vec(),
            pve_file1: B::new(),
            pve_file2: B::new(),
            out_cond: false,
            cond_ssize: false,
            verbose: false,
            pairwise: false,
            threads_given: false,
        }
    }
}

const BANNER: &[&str] = &[
    " ****************************************",
    " *______ _    _ _____       _____       *",
    " *| ___ \\ |  | /  __ \\     /  __ \\      *",
    " *| |_/ / |  | | /  \\/ ___ | /  \\/ ___  *",
    " *|  __/| |/\\| | |    / _ \\| |    / _ \\ *",
    " *| |   \\  /\\  / \\__/\\ (_) | \\__/\\ (_) |*",
    " *\\_|    \\/  \\/ \\____/\\___/ \\____/\\___/ *",
    " *                                      *",
    " ****************************************",
];

const HELP: &[&str] = &[
    "Usage: pwcoco [options]",
    "",
    "Please remember to periodically check for new updates using git pull!",
    "More information about these flags and how to use PWCoCo can be found on GitHub:",
    "https://github.com/jwr-git/pwcoco",
    "",
    "Required flags:",
    "\t--bfile                    Location to the reference data in Plink (bed/bim/fam) format.",
    "\t                           Do not include the file ending name.",
    "\t                           Each file requires the same name and be in the same directory.",
    "",
    "\t--sum_stats1, sum_stats2   Location to the first file or folder containing summary statistics.",
    "",
    "Optional flags:",
    "\t--pve_file1, pve_file2     Files from which to calculate the phenotypic variance for the summary statistics.",
    "",
    "\t--pve1, pve2               If the phenotypic variance has already been calculated, you can specify it directly here.",
    "",
    "\t--log                      Specify log name; default is 'pwcoco_log.txt' and will save in the current directory.",
    "",
    "\t--out                      Prefix for all output files for this analysis.",
    "",
    "\t--p_cutoff                 P value cutoff for SNPs to be selected by the stepwise selection process; default is 5e-8.",
    "\t                           Alternatively, --p_cutoff1 and --p_cutoff2 can specify dataset-specific P value cutoffs.",
    "",
    "\t--chr                      Limit the reference data to reading only this chromosome.",
    "",
    "\t--top_snp                  Maximum number of SNPs that can be selected by the stepwise selection process; default 1e10.",
    "",
    "\t--ld_window                Distance in kb that is assumed for SNPs to be in total linkage equilibrium; default is 1e7.",
    "",
    "\t--collinear                Threshold that determines if SNPs are collinear; default is 0.9.",
    "",
    "\t--maf                      Filters SNPs from the reference dataset according to this threshold; default is 0.1.",
    "",
    "\t--freq_threshold           Exclude SNPs with an allele frequency difference between the sum stats and the reference data",
    "\t                           greater than this threshold; default is 0.2.",
    "",
    "\t--init_h4                  Treshold to termine the program early if the initial colocalisation H4 is higher than this; default 80.",
    "",
    "\t--out_cond                 Flag to turn on extra files to be output corresponding to the conditioned data.",
    "",
    "\t--coloc_pp                 Specify the three prior probabilities; default 1e-4, 1e-4 and 1e-5.",
    "",
    "\t--n1, n2                   Specify the sample size for summary statistics.",
    "",
    "\t--n1_case, n2_case         Specific the number of cases for summary statistics.",
    "",
    "\t--threads                  Number of threads available for OpenMP multi-threaded functions; default is 8.",
    "",
    "\t--verbose                  Output extra files and messages for debugging purposes.",
    "",
    "\t--pairwise                 If using folders as input, will run PWCoCo on the pairwise combination of files.",
    "\t                           Without this flag, the files must match based on name.",
];

/// `argv[++i]`: past the last argument the original reads `argv[argc]`, a null pointer.
fn next<'a>(args: &'a [B], i: &mut usize, assign: bool) -> R<&'a B> {
    *i += 1;
    if *i >= args.len() {
        return if assign {
            stop("src/options.cpp:112-305", "an option without its value: std::string is assigned from argv[argc], a null pointer (segmentation fault)")
        } else {
            stop("src/options.cpp:145-302", "an option without its value: std::string is constructed from argv[argc], a null pointer (std::logic_error, uncaught)")
        };
    }
    Ok(&args[*i])
}

fn stod(s: &[u8]) -> R<f64> {
    match fast_cxx::libstdcxx::stod(s) {
        Ok(v) => Ok(v),
        Err(e) => stop("src/options.cpp:145-302", format!("std::stod throws {:?} on {:?}, uncaught", e, String::from_utf8_lossy(s))),
    }
}

fn stoi(s: &[u8]) -> R<i32> {
    match fast_cxx::libstdcxx::stoi(s) {
        Ok(v) => Ok(v),
        Err(e) => stop("src/options.cpp:202-287", format!("std::stoi throws {:?} on {:?}, uncaught", e, String::from_utf8_lossy(s))),
    }
}

/// The option loop (`options.cpp:47-312`), with its messages on the default logger. In the default
/// mode `parse_checked` is used instead.
pub fn parse(args: &[B]) -> R<Opts> {
    if fix::on(Fix::Errors) {
        return parse_checked(args);
    }
    for l in BANNER {
        info(msg!(*l));
    }
    info(msg!("Version: 1.1.1"));
    info(msg!("!! Remember to periodically 'git pull' in your PWCoCo directory to obtain the latest updates and bug fixes !!"));
    let mut o = Opts::default();
    let mut i = 1usize;
    while i < args.len() {
        let opt = args[i].as_slice();
        if opt == b"--version" {
            info(msg!("Version: 1.1.1"));
        }
        if opt == b"--help" {
            for l in HELP {
                info(msg!(*l));
            }
        }
        match opt {
            b"--bfile" => {
                let v = next(args, &mut i, true)?.clone();
                if v.len() < 5 {
                    return stop("src/options.cpp:114", "--bfile shorter than 5 characters: std::string::substr throws std::out_of_range, uncaught");
                }
                // QUIRK(bug 14): compares 5 characters with ".bfile" (6): never equal
                o.bfile = v;
                o.bim_file = msg!(&o.bfile, ".bim");
                o.fam_file = msg!(&o.bfile, ".fam");
                o.bed_file = msg!(&o.bfile, ".bed");
                info(msg!("Using ", &o.bfile, " as reference files."));
            }
            b"--phen1_file" | b"--sum_stats1" => {
                o.phen1_file = next(args, &mut i, true)?.clone();
                info(msg!("Using ", &o.phen1_file, " summary statistic 1 files or folders."));
            }
            b"--phen2_file" | b"--sum_stats2" => {
                o.phen2_file = next(args, &mut i, true)?.clone();
                info(msg!("Using ", &o.phen2_file, " summary statistic 2 files or folders."));
            }
            b"--pve_file1" => {
                o.pve_file1 = next(args, &mut i, true)?.clone();
                info(msg!("Calculating phenotypic variance from ", &o.pve_file1, "."));
            }
            b"--pve_file2" => {
                o.pve_file2 = next(args, &mut i, true)?.clone();
                info(msg!("Calculating phenotypic variance from ", &o.pve_file2, "."));
            }
            b"--n1" | b"--n2" | b"--n1_case" | b"--n2_case" => {
                let mut v = stod(next(args, &mut i, false)?)?;
                if v <= 0.0 {
                    v = 0.0;
                }
                match opt {
                    b"--n1" => o.n1 = v,
                    b"--n2" => o.n2 = v,
                    b"--n1_case" => o.n1_case = v,
                    _ => o.n2_case = v,
                }
                info(msg!(opt, " ", D(v), "."));
            }
            b"--log" => {
                o.log = next(args, &mut i, true)?.clone();
                info(msg!("--log ", &o.log, "."));
            }
            b"--p_cutoff" => {
                let v = stod(next(args, &mut i, false)?)?;
                o.p_cutoff1 = v;
                o.p_cutoff2 = v;
                info(msg!("--p_cutoff ", D(v), "."));
            }
            b"--p_cutoff1" => {
                o.p_cutoff1 = stod(next(args, &mut i, false)?)?;
                info(msg!("--p_cutoff1 ", D(o.p_cutoff1), "."));
            }
            b"--p_cutoff2" => {
                o.p_cutoff2 = stod(next(args, &mut i, false)?)?;
                info(msg!("--p_cutoff2 ", D(o.p_cutoff2), "."));
            }
            b"--out" => {
                o.out = next(args, &mut i, true)?.clone();
                info(msg!("--out ", &o.out, "."));
            }
            b"--chr" => {
                // QUIRK(bug 16): clamped to 1-23 after the cast to unsigned short
                let mut c = stoi(next(args, &mut i, false)?)? as u16;
                if !(1..=23).contains(&c) {
                    c = if c < 1 { 1 } else { 23 };
                }
                o.chr = c as i32;
                info(msg!("--chr ", c, "."));
            }
            b"--top_snp" => {
                let mut v = stod(next(args, &mut i, false)?)?;
                if v < 1.0 || v > 10000.0 {
                    v = if v <= 1.0 {
                        1.0
                    } else if v >= 10000.0 {
                        10000.0
                    } else {
                        v
                    };
                }
                o.top_snp = v;
                info(msg!("--top_snp ", D(v), "."));
            }
            b"--ld_window" => {
                let mut v = stoi(next(args, &mut i, false)?)? as f64;
                if v > 10000.0 {
                    v = 10000.0;
                }
                v *= 1000.0;
                o.ld_window = v;
                info(msg!("--ld_window ", D(v), "."));
            }
            b"--collinear" => {
                let mut v = stod(next(args, &mut i, false)?)?;
                if v < 0.01 || v > 0.99 {
                    v = if v <= 0.01 {
                        0.01
                    } else if v >= 0.99 {
                        0.99
                    } else {
                        v
                    };
                }
                o.collinear = v;
                info(msg!("--collinear ", D(v), "."));
            }
            b"--maf" => {
                let mut v = stod(next(args, &mut i, false)?)?;
                if v < 0.0 || v > 0.5 {
                    v = if v < 0.0 {
                        0.0
                    } else if v > 0.5 {
                        0.5
                    } else {
                        v
                    };
                }
                o.maf = v;
                info(msg!("--maf ", D(v), "."));
            }
            b"--freq_threshold" => {
                let mut v = stod(next(args, &mut i, false)?)?;
                if v < 0.0 || v > 1.0 {
                    v = if v < 0.0 {
                        0.0
                    } else if v > 1.0 {
                        1.0
                    } else {
                        v
                    };
                }
                o.freq_threshold = v;
                info(msg!("--freq_threshold ", D(v), "."));
            }
            b"--init_h4" => {
                let mut v = stod(next(args, &mut i, false)?)?;
                if v < 0.0 || v > 100.0 {
                    v = if v < 0.0 {
                        0.0
                    } else if v > 100.0 {
                        100.0
                    } else {
                        v
                    };
                }
                o.init_h4 = v;
                info(msg!("--init_h4 ", D(v), "."));
            }
            b"--out_cond" => {
                o.out_cond = true;
                info(msg!("--out_cond."));
            }
            b"--coloc_pp" => {
                let clamp = |p: f64| if p > 1.0 { 1.0 } else if p < 1e-50 { 1e-50 } else { p };
                o.p1 = stod(next(args, &mut i, false)?)?;
                o.p2 = stod(next(args, &mut i, false)?)?;
                o.p3 = stod(next(args, &mut i, false)?)?;
                o.p1 = clamp(o.p1);
                o.p2 = clamp(o.p2);
                o.p3 = clamp(o.p3);
                info(msg!("--coloc_pp p1 ", D(o.p1), " p2 ", D(o.p2), " p3 ", D(o.p3), "."));
            }
            b"--cond_ssize" => {
                o.cond_ssize = true;
                info(msg!("--cond_ssize."));
            }
            b"--threads" => {
                o.threads = stoi(next(args, &mut i, false)?)?;
                info(msg!("--threads ", o.threads, "."));
            }
            b"--verbose" => {
                o.verbose = true;
                o.out_cond = true;
                info(msg!("--verbose."));
            }
            b"--pve1" => {
                o.pve1 = stod(next(args, &mut i, false)?)?;
                info(msg!("--pve1 ", D(o.pve1), "."));
            }
            b"--pve2" => {
                o.pve2 = stod(next(args, &mut i, false)?)?;
                info(msg!("--pve2 ", D(o.pve2), "."));
            }
            b"--pairwise" => {
                o.pairwise = true;
                info(msg!("--pairwise."));
            }
            _ => {} // the original ignores what it does not know
        }
        i += 1;
    }
    Ok(o)
}

/// The options of the original that take a value (`--phen1_file` and `--phen2_file` are
/// `--sum_stats1` and `--sum_stats2`).
pub const VALUE_OPTIONS: [&[u8]; 25] = [
    b"--bfile", b"--sum_stats1", b"--sum_stats2", b"--pve_file1", b"--pve_file2", b"--n1", b"--n2", b"--n1_case", b"--n2_case",
    b"--log", b"--p_cutoff", b"--p_cutoff1", b"--p_cutoff2", b"--out", b"--chr", b"--top_snp", b"--ld_window", b"--collinear",
    b"--maf", b"--freq_threshold", b"--init_h4", b"--coloc_pp", b"--threads", b"--pve1", b"--pve2",
];

/// A number as the default mode's command line reads it (`stod`, and the whole text a number that
/// is not NaN).
fn number(v: &[u8]) -> Option<f64> {
    let s = String::from_utf8_lossy(v);
    let ok = s.trim().parse::<f64>().map(|x| !x.is_nan()).unwrap_or(false);
    match fast_cxx::libstdcxx::stod(v) {
        Ok(x) if ok && !x.is_nan() => Some(x),
        _ => None,
    }
}

/// The default mode's check of a value of `--n1`, `--n2`, `--n1_case`, `--n2_case`, `--pve1`,
/// `--pve2`, `--p_cutoff`, `--p_cutoff1`, `--p_cutoff2` or `--chr` (`opt` without the dashes):
/// the one check of the command line and of the batch table's cells. The value (for `--chr` its
/// code), or the correction whose rule refuses it and the message.
pub fn checked_value(opt: &str, v: &[u8]) -> Result<f64, (Fix, String)> {
    let text = String::from_utf8_lossy(v);
    if opt == "chr" {
        return match crate::panel::chr_code(v).or_else(|| text.trim().parse::<i32>().ok()) {
            Some(c) if c >= 1 => Ok(c as f64),
            _ => Err((Fix::Ranges, format!("--chr: {:?} is not a chromosome (a number from 1, or X, Y, XY, MT)", text))),
        };
    }
    let x = match number(v) {
        Some(x) => x,
        None => return Err((Fix::Errors, format!("--{}: {:?} is not a number", opt, text))),
    };
    let ok = match opt {
        "n1" | "n2" | "n1_case" | "n2_case" => x >= 0.0 && x.is_finite(),
        "pve1" | "pve2" => x >= 0.0 && x.is_finite(),
        _ => x > 0.0 && x <= 1.0,
    };
    if ok {
        return Ok(x);
    }
    Err((
        Fix::Ranges,
        match opt {
            "n1" | "n2" | "n1_case" | "n2_case" => format!("--{} must be a number of 0 or more (0: from the file)", opt),
            "pve1" | "pve2" => format!("--{} must be a number of 0 or more (0: estimated)", opt),
            _ => format!("--{} must be above 0 and at most 1", opt),
        },
    ))
}

/// The option loop of the default mode (corrections 11 to 16): the same options, messages and
/// defaults; an option without its value, a value that is not a number, an unknown option and a
/// value no analysis can use are errors (exit status 2); a value outside an option's range that the
/// original clamps is clamped and a Note says what was used.
pub fn parse_checked(args: &[B]) -> R<Opts> {
    for l in BANNER {
        info(msg!(*l));
    }
    info(msg!("Version: 1.1.1"));
    info(msg!("!! Remember to periodically 'git pull' in your PWCoCo directory to obtain the latest updates and bug fixes !!"));
    let mut o = Opts::default();
    let mut i = 1usize;
    fn name(opt: &[u8]) -> String { String::from_utf8_lossy(opt).into_owned() }
    fn val<'a>(args: &'a [B], i: &mut usize, opt: &[u8]) -> R<&'a B> {
        *i += 1;
        match args.get(*i) {
            Some(v) if !(v.starts_with(b"--") && v.len() > 2 && !v[2].is_ascii_digit() && v[2] != b'.') => Ok(v),
            _ => fix::fail(Fix::Errors, EXIT_USAGE, format!("{} needs a value", name(opt))),
        }
    }
    fn num(args: &[B], i: &mut usize, opt: &[u8]) -> R<f64> {
        let v = val(args, i, opt)?;
        match number(v) {
            Some(x) => Ok(x),
            None => fix::fail(Fix::Errors, EXIT_USAGE, format!("{}: {:?} is not a number", name(opt), String::from_utf8_lossy(v))),
        }
    }
    // the value of a checked option (`checked_value`)
    fn checked(args: &[B], i: &mut usize, opt: &[u8]) -> R<f64> {
        let v = val(args, i, opt)?;
        match checked_value(&name(opt)[2..], v) {
            Ok(x) => Ok(x),
            Err((f, m)) => fix::fail(f, EXIT_USAGE, m),
        }
    }
    fn int(args: &[B], i: &mut usize, opt: &[u8]) -> R<i64> {
        let v = val(args, i, opt)?;
        let s = String::from_utf8_lossy(v);
        match s.trim().parse::<i64>() {
            Ok(x) => Ok(x),
            Err(_) => fix::fail(Fix::Errors, EXIT_USAGE, format!("{}: {:?} is not an integer", name(opt), s)),
        }
    }
    let ranges = fix::on(Fix::Ranges);
    // clamp to [lo, hi] as the original does, with a Note if the value changed
    let clamp = |opt: &[u8], v: f64, lo: f64, hi: f64| -> f64 {
        let c = if v < lo {
            lo
        } else if v > hi {
            hi
        } else {
            v
        };
        if c != v && ranges {
            fix::note(Fix::Ranges, format!("{} {} is outside {} to {}: {} is used (as the original does, without saying so)", name(opt), fast_cxx::fmt703::shortest(v), fast_cxx::fmt703::shortest(lo), fast_cxx::fmt703::shortest(hi), fast_cxx::fmt703::shortest(c)));
        }
        c
    };
    // an option that takes a value, given twice: the original takes the last value silently.
    // Checked over the whole command line first, as the original's loop reads it (an option
    // that takes a value takes the next word), so that the repeat is the error reported even
    // when a word between the two is not an option (`--sum_stats2 B C --sum_stats2 D`).
    let mut seen: Vec<&[u8]> = Vec::new();
    let mut j = i;
    while j < args.len() {
        let canon: &[u8] = match args[j].as_slice() {
            b"--phen1_file" => b"--sum_stats1",
            b"--phen2_file" => b"--sum_stats2",
            o => o,
        };
        if VALUE_OPTIONS.contains(&canon) {
            if seen.contains(&canon) {
                let hint = if canon == b"--sum_stats1" || canon == b"--sum_stats2" {
                    format!(" (for several files: {} A B, or {}_list FILE, runs them as a batch)", name(canon), name(canon))
                } else {
                    String::new()
                };
                return fix::fail(Fix::Errors, EXIT_USAGE, format!("{} is given more than once: give each option once{}", name(canon), hint));
            }
            seen.push(canon);
            let takes = matches!(args.get(j + 1), Some(v) if !(v.starts_with(b"--") && v.len() > 2 && !v[2].is_ascii_digit() && v[2] != b'.'));
            j += if takes { 2 } else { 1 };
        } else {
            j += 1;
        }
    }
    while i < args.len() {
        let opt = args[i].as_slice();
        match opt {
            b"--version" => info(msg!("Version: 1.1.1")),
            b"--help" => {
                for l in HELP {
                    let l = if fix::on(Fix::Spelling) && l.contains("Treshold to termine") { l.replace("Treshold to termine", "Threshold to end") } else { l.to_string() };
                    info(msg!(l.as_str()));
                }
            }
            b"--bfile" => {
                let v = val(args, &mut i, opt)?.clone();
                o.bfile = v;
                o.bim_file = msg!(&o.bfile, ".bim");
                o.fam_file = msg!(&o.bfile, ".fam");
                o.bed_file = msg!(&o.bfile, ".bed");
                info(msg!("Using ", &o.bfile, " as reference files."));
            }
            b"--phen1_file" | b"--sum_stats1" => {
                o.phen1_file = val(args, &mut i, opt)?.clone();
                info(msg!("Using ", &o.phen1_file, " summary statistic 1 files or folders."));
            }
            b"--phen2_file" | b"--sum_stats2" => {
                o.phen2_file = val(args, &mut i, opt)?.clone();
                info(msg!("Using ", &o.phen2_file, " summary statistic 2 files or folders."));
            }
            b"--pve_file1" => {
                o.pve_file1 = val(args, &mut i, opt)?.clone();
                info(msg!("Calculating phenotypic variance from ", &o.pve_file1, "."));
            }
            b"--pve_file2" => {
                o.pve_file2 = val(args, &mut i, opt)?.clone();
                info(msg!("Calculating phenotypic variance from ", &o.pve_file2, "."));
            }
            b"--n1" | b"--n2" | b"--n1_case" | b"--n2_case" => {
                let v = if ranges {
                    checked(args, &mut i, opt)?
                } else {
                    // the original's rule
                    let v = num(args, &mut i, opt)?;
                    if v <= 0.0 {
                        0.0
                    } else {
                        v
                    }
                };
                match opt {
                    b"--n1" => o.n1 = v,
                    b"--n2" => o.n2 = v,
                    b"--n1_case" => o.n1_case = v,
                    _ => o.n2_case = v,
                }
                info(msg!(opt, " ", D(v), "."));
            }
            b"--log" => {
                o.log = val(args, &mut i, opt)?.clone();
                info(msg!("--log ", &o.log, "."));
            }
            b"--p_cutoff" | b"--p_cutoff1" | b"--p_cutoff2" => {
                let v = if ranges { checked(args, &mut i, opt)? } else { num(args, &mut i, opt)? };
                if opt != b"--p_cutoff2" {
                    o.p_cutoff1 = v;
                }
                if opt != b"--p_cutoff1" {
                    o.p_cutoff2 = v;
                }
                info(msg!(opt, " ", D(v), "."));
            }
            b"--out" => {
                o.out = val(args, &mut i, opt)?.clone();
                info(msg!("--out ", &o.out, "."));
            }
            b"--chr" => {
                let v = val(args, &mut i, opt)?.clone();
                let c = if !ranges {
                    // the original's rule: std::stoi, cast to unsigned short, clamped to 1-23
                    match fast_cxx::libstdcxx::stoi(&v) {
                        Ok(x) => {
                            let c = x as u16;
                            if c < 1 {
                                1
                            } else if c > 23 {
                                23
                            } else {
                                c as i32
                            }
                        }
                        Err(_) => return fix::fail(Fix::Errors, EXIT_USAGE, format!("--chr: {:?} is not a number", String::from_utf8_lossy(&v))),
                    }
                } else {
                    match checked_value("chr", &v) {
                        Ok(c) => c as i32,
                        Err((f, m)) => return fix::fail(f, EXIT_USAGE, m),
                    }
                };
                o.chr = c;
                info(msg!("--chr ", c, "."));
            }
            b"--top_snp" => {
                let v = num(args, &mut i, opt)?;
                let v = clamp(opt, v, 1.0, 10000.0);
                o.top_snp = v;
                info(msg!("--top_snp ", D(v), "."));
            }
            b"--ld_window" => {
                let v = int(args, &mut i, opt)?;
                if ranges && v < 0 {
                    return fix::fail(Fix::Ranges, EXIT_USAGE, "--ld_window must be 0 or more (kb)");
                }
                let v = if ranges { clamp(opt, v as f64, 0.0, 10000.0) } else { (v as f64).min(10000.0) } * 1000.0;
                o.ld_window = v;
                info(msg!("--ld_window ", D(v), "."));
            }
            b"--collinear" => {
                let v = num(args, &mut i, opt)?;
                o.collinear = clamp(opt, v, 0.01, 0.99);
                info(msg!("--collinear ", D(o.collinear), "."));
            }
            b"--maf" => {
                let v = num(args, &mut i, opt)?;
                o.maf = clamp(opt, v, 0.0, 0.5);
                info(msg!("--maf ", D(o.maf), "."));
            }
            b"--freq_threshold" => {
                let v = num(args, &mut i, opt)?;
                o.freq_threshold = clamp(opt, v, 0.0, 1.0);
                info(msg!("--freq_threshold ", D(o.freq_threshold), "."));
            }
            b"--init_h4" => {
                let v = num(args, &mut i, opt)?;
                o.init_h4 = clamp(opt, v, 0.0, 100.0);
                info(msg!("--init_h4 ", D(o.init_h4), "."));
            }
            b"--out_cond" => {
                o.out_cond = true;
                info(msg!("--out_cond."));
            }
            b"--coloc_pp" => {
                o.p1 = num(args, &mut i, opt)?;
                o.p2 = num(args, &mut i, opt)?;
                o.p3 = num(args, &mut i, opt)?;
                o.p1 = clamp(b"--coloc_pp p1", o.p1, 1e-50, 1.0);
                o.p2 = clamp(b"--coloc_pp p2", o.p2, 1e-50, 1.0);
                o.p3 = clamp(b"--coloc_pp p3", o.p3, 1e-50, 1.0);
                info(msg!("--coloc_pp p1 ", D(o.p1), " p2 ", D(o.p2), " p3 ", D(o.p3), "."));
            }
            b"--cond_ssize" => {
                o.cond_ssize = true;
                info(msg!("--cond_ssize."));
            }
            b"--threads" => {
                let v = int(args, &mut i, opt)?;
                if ranges && (v < 1 || v > 4096) {
                    return fix::fail(Fix::Ranges, EXIT_USAGE, "--threads must be from 1 to 4096");
                }
                o.threads = v as i32;
                o.threads_given = true;
                info(msg!("--threads ", o.threads, "."));
            }
            b"--verbose" => {
                o.verbose = true;
                o.out_cond = true;
                info(msg!("--verbose."));
            }
            b"--pve1" | b"--pve2" => {
                let v = if ranges { checked(args, &mut i, opt)? } else { num(args, &mut i, opt)? };
                if opt == b"--pve1" {
                    o.pve1 = v;
                } else {
                    o.pve2 = v;
                }
                info(msg!(opt, " ", D(v), "."));
            }
            b"--pairwise" => {
                o.pairwise = true;
                info(msg!("--pairwise."));
            }
            _ => {
                if fix::on(Fix::Errors) {
                    return fix::fail(Fix::Errors, EXIT_USAGE, format!("unknown option {:?} (pwcoco_fast --help lists the options)", String::from_utf8_lossy(opt)));
                }
            }
        }
        i += 1;
    }
    if o.threads_given {
        // the default mode uses --threads; otherwise every core the process may use
    } else {
        o.threads = std::thread::available_parallelism().map(|n| n.get() as i32).unwrap_or(1);
    }
    Ok(o)
}

fn is_dir(p: &[u8]) -> bool { !p.is_empty() && std::fs::metadata(path_of(p)).map(|m| m.is_dir()).unwrap_or(false) }
fn is_file(p: &[u8]) -> bool { !p.is_empty() && std::fs::metadata(path_of(p)).map(|m| m.is_file()).unwrap_or(false) }

/// `recursive_directory_iterator(dir)`: entries in the order the directory gives them (readdir),
/// a folder's own entries right after it (pre-order); links to folders are not followed.
fn walk(dir: &[u8]) -> R<Vec<(B, B)>> {
    fn rec(dir: &std::path::Path, out: &mut Vec<(B, B)>) -> R<()> {
        let rd = match std::fs::read_dir(dir) {
            Ok(r) => r,
            Err(e) => return stop("src/options.cpp:411", format!("recursive_directory_iterator throws filesystem_error ({}), uncaught", e)),
        };
        for e in rd {
            let e = match e {
                Ok(e) => e,
                Err(e) => return stop("src/options.cpp:411", format!("recursive_directory_iterator throws filesystem_error ({}), uncaught", e)),
            };
            let p = e.path();
            out.push((bytes_of_os(p.as_os_str()), bytes_of_os(&e.file_name())));
            if e.file_type().map(|t| t.is_dir()).unwrap_or(false) {
                rec(&p, out)?;
            }
        }
        Ok(())
    }
    let mut out = Vec::new();
    rec(&path_of(dir), &mut out)?;
    Ok(out)
}

fn spell(right: &'static str, original: &'static str) -> &'static str {
    if fix::on(Fix::Spelling) {
        right
    } else {
        original
    }
}

/// The outcome of the initial colocalisation of a pair.
pub enum Initial {
    /// go on to the conditional analyses; the rows of each data set the colocalisation matched
    Go(Vec<usize>, Vec<usize>),
    /// the original stops here (H4 above `--init_h4`): the unconditioned row is written
    Stop,
    /// no variant common to both data sets (a failure in the default mode)
    NoCommon,
}

/// `initial_coloc` (`options.cpp:540-560`). The unconditioned row (if any) goes to `rows`.
pub fn initial_coloc(exposure: &Pheno, outcome: &Pheno, o: &Opts, init_h4: f64, rows: &mut Vec<B>) -> R<Initial> {
    let tin = crate::stages::t(crate::stages::St::ColocIn);
    let (md, m1, m2) = MData::from_phenos(exposure, outcome);
    drop(tin);
    let _tc = crate::stages::t(crate::stages::St::Coloc);
    let mut c = Coloc::new(md, &o.out, o.p1, o.p2, o.p3);
    if c.num_snps() == 0 {
        info(msg!(spell("Stopping algorithm as no SNPs included in initial colocalisation analysis.", "Stopping algorthim as no SNPs included in initial colocalisation analysis.")));
        return Ok(Initial::NoCommon);
    }
    match c.unconditioned_row(&exposure.name, &outcome.name) {
        Ok(Some(row)) => rows.push(row),
        Ok(None) => {}
        Err(()) => {
            if fix::on(Fix::Errors) {
                return fix::fail(Fix::Errors, EXIT_NO_ANALYSIS, "the initial colocalisation failed (sdY < 0, see the log)");
            }
            return stop("src/coloc.cpp:140", "the initial colocalisation failed (sdY < 0) and the original reads its empty result (pp_abf[H0])");
        }
    }
    if c.pp_abf[H4] > init_h4 {
        info(msg!(spell("Stopping algorithm as H4 for initial colocalisation analysis is above the threshold (", "Stopping algorthim as H4 for initial colocalisation analysis is already at or above threshold ("), D(init_h4 * 100.0), "%)."));
        return Ok(Initial::Stop);
    }
    Ok(Initial::Go(m1, m2))
}

/// A data set's analysis after function (b), with its matrices.
pub struct Prepared {
    pub an: CondAnalysis,
    pub cdat: CondData,
}

impl Prepared {
    pub fn new(p_cutoff: f64, o: &Opts, ph: &Pheno, cs: bool, v: bool) -> Prepared {
        Prepared { an: CondAnalysis::new(p_cutoff, o.collinear, o.ld_window, &o.out, o.top_snp, o.freq_threshold, &ph.name, cs, v), cdat: CondData::new() }
    }

    /// The estimates conditioned on every signal but one, for each signal (the original's call:
    /// position -1 when there is one signal).
    pub fn condition_all(&self, r: &Reference) -> R<Vec<CondResult>> {
        let n = self.an.get_num_ind();
        let mut v = Vec::with_capacity(n);
        for i in 0..n {
            let mut c = self.cdat.clone();
            v.push(self.an.pw_conditional(if n > 1 { i as isize } else { -1 }, &mut c, r)?);
        }
        Ok(v)
    }

    pub fn ctype(&self) -> CType { self.an.ctype }
}

/// The reference allele of every included variant of `an` for its `.cojo` file: `ref_A` as both
/// matchings left it (QUIRK(bug 2): the data set matched last wrote the shared alleles).
pub fn cojo_refs(an: &CondAnalysis, ref_a: &dyn Fn(usize) -> B) -> Vec<B> { (0..an.n_included()).map(|j| ref_a(an.included_variant(j))).collect() }

/// Function (b) for the two-file and folder runs: the matching, its writes into the panel's `ref_A`,
/// the `.badfreq` and `.included` files, then the stepwise selection.
fn prepare_classic(p: &mut Prepared, ph: &Pheno, r: &mut Reference) -> R<()> {
    {
        let _t = crate::stages::t(crate::stages::St::Match);
        p.an.init_conditional(ph, r)?;
    }
    for (t, a) in &p.an.ref_writes {
        r.ref_a[*t] = a.clone();
    }
    if let Some(name) = p.an.badfreq_name() {
        let ra = &r.ref_a;
        let b = p.an.badfreq_bytes(r, &|t| ra[t].clone());
        wrote(write_file(&name, &b));
    }
    if let Some(inc) = &p.an.included {
        wrote(write_file(&p.an.included_name(), inc));
    }
    let _t = crate::stages::t(crate::stages::St::Select);
    p.an.find_independent_snps(&mut p.cdat, r)
}

/// `pwcoco_sub` (`options.cpp:565-655`): both conditional analyses (function (b), once per data
/// set), then the pair (function (c)). True where the original returns 1.
pub fn pwcoco_sub(exposure: &Pheno, outcome: &Pheno, m1: &[usize], m2: &[usize], r: &mut Reference, o: &Opts, mem: Members) -> R<bool> {
    let mut exp = Prepared::new(o.p_cutoff1, o, exposure, mem.cs1, mem.v1);
    prepare_classic(&mut exp, exposure, r)?;
    let mut out = Prepared::new(o.p_cutoff2, o, outcome, mem.cs2, mem.v2);
    prepare_classic(&mut out, outcome, r)?;
    let (ne, no) = (exp.an.get_num_ind(), out.an.get_num_ind());
    if ne == 0 && no == 0 {
        warn(msg!(spell(
            "Both conditional analyses failed to run or find any conditionally independent signals, and so no colocalisation will be run.",
            "Both conditional analyses failed to run or find any conditionally independednt signals, and so no colocalisation will be run."
        )));
        return Ok(true);
    }
    info(msg!("There are ", ne, " selected SNPs in the exposure dataset and ", no, " in the outcome dataset."));
    info(msg!("Performing ", (if ne == 0 { 1 } else { ne }) * (if no == 0 { 1 } else { no }), " conditional and colocalisation analyses."));
    let tc = crate::stages::t(crate::stages::St::Cond);
    let exp_res = exp.condition_all(r)?;
    let out_res = out.condition_all(r)?;
    drop(tc);
    let exp_refs = cojo_refs(&exp.an, &|t| r.ref_a[t].clone());
    let out_refs = cojo_refs(&out.an, &|t| r.ref_a[t].clone());
    let mut sink = |w: Write| match w {
        Write::Cojo(name, bytes) => wrote(write_cojo(&name, &bytes)),
        Write::Row(row) => {
            let _t = crate::stages::t(crate::stages::St::Write);
            wrote(append_row(&o.out, &row))
        }
    };
    pair_work(exposure, outcome, m1, m2, r, o, &exp, &exp_res, &exp_refs, &out, &out_res, &out_refs, &mut sink)?;
    Ok(false)
}

/// What the work of a pair writes, in the original's order.
pub enum Write {
    Cojo(B, B),
    Row(B),
}

/// Function (c), the work of a pair (`options.cpp:600-652`): for every signal of data set 1 and
/// "unconditioned", every signal of data set 2 and "unconditioned", the colocalisation of the two
/// conditioned (or unconditioned) data sets, and its row of `<out>.coloc`. Depends on the two
/// prepared analyses and their conditioned estimates, the two data sets as read (the rows matched by
/// the initial colocalisation) and the panel; `refs1`, `refs2` are the reference alleles of the
/// `.cojo` files (bug 2). The original conditions data set 2 again for every signal of data set 1
/// and writes its `.cojo` files each time; the estimates are the same each time, so they are made
/// once (`res2`) and the files written in the original's order.
#[allow(clippy::too_many_arguments)]
pub fn pair_work(
    exposure: &Pheno,
    outcome: &Pheno,
    m1: &[usize],
    m2: &[usize],
    r: &Reference,
    o: &Opts,
    p1: &Prepared,
    res1: &[CondResult],
    refs1: &[B],
    p2: &Prepared,
    res2: &[CondResult],
    refs2: &[B],
    sink: &mut dyn FnMut(Write),
) -> R<usize> {
    let (ne, no) = (p1.an.get_num_ind(), p2.an.get_num_ind());
    let mut cojo2: Vec<Option<B>> = vec![None; no];
    let rows1 = if o.out_cond && ne > 1 { Some(p1.an.cojo_rows(r, refs1)) } else { None };
    let mut rows2: Option<crate::cond::CojoRows> = None;
    let mut rows = 0usize;
    for i in 0..ne + 1 {
        let exp_snp_name: B = if i < ne {
            if o.out_cond && ne > 1 {
                let b = p1.an.cojo_bytes(&res1[i], rows1.as_ref().unwrap())?;
                sink(Write::Cojo(p1.an.cojo_name(i, r), b));
            }
            p1.an.get_ind_snp_name(i)
        } else {
            b"unconditioned".to_vec()
        };
        for j in 0..no + 1 {
            let out_snp_name: B = if j < no {
                if o.out_cond && no > 1 {
                    if cojo2[j].is_none() {
                        if rows2.is_none() {
                            rows2 = Some(p2.an.cojo_rows(r, refs2));
                        }
                        cojo2[j] = Some(p2.an.cojo_bytes(&res2[j], rows2.as_ref().unwrap())?);
                    }
                    sink(Write::Cojo(p2.an.cojo_name(j, r), cojo2[j].clone().unwrap()));
                }
                p2.an.get_ind_snp_name(j)
            } else {
                b"unconditioned".to_vec()
            };
            if exp_snp_name == b"unconditioned" && out_snp_name == b"unconditioned" {
                continue;
            }
            let tin = crate::stages::t(crate::stages::St::ColocIn);
            let md = if exp_snp_name == b"unconditioned" {
                // QUIRK(bug 4, options.cpp:640): data set 2 goes first, so H1 and H2 of this row
                // belong to the other data set than the names say
                MData::from_cond_pheno(&res2[j], p2.ctype(), exposure, m1)
            } else if out_snp_name == b"unconditioned" {
                MData::from_cond_pheno(&res1[i], p1.ctype(), outcome, m2)
            } else {
                MData::from_conds(&res1[i], p1.ctype(), &res2[j], p2.ctype())
            };
            drop(tin);
            let tco = crate::stages::t(crate::stages::St::Coloc);
            let mut c = Coloc::new(md, &o.out, o.p1, o.p2, o.p3);
            let made = c.init_conditioned(&exp_snp_name, &out_snp_name, &p1.an.cname, &p2.an.cname);
            drop(tco);
            if let Some(row) = made {
                sink(Write::Row(row));
                rows += 1;
            }
        }
    }
    Ok(rows)
}

/// Everything after the option loop (`options.cpp:314-528`). Returns the exit status.
/// The logger (`options.cpp:318-330`): `<log>.txt`, else `pwcoco_log.txt`.
pub fn open_log(o: &Opts) -> R<()> {
    let logname = msg!(&o.log, ".txt");
    match out::open_log_file(&logname) {
        Ok(f) => out::setup(f, &logname),
        Err(what) => {
            out::cout(&msg!("Log setup failed: ", what, " - attempting to create default log \"pwcoco_log.txt\".\n"));
            match out::open_log_file(b"pwcoco_log.txt") {
                Ok(f) => out::setup(f, b"pwcoco_log.txt"),
                Err(_) => {
                    if fix::on(Fix::Errors) {
                        return fix::fail(Fix::Errors, EXIT_USAGE, "no log file can be opened");
                    }
                    return stop("src/options.cpp:328", "the default log pwcoco_log.txt cannot be opened either: spdlog_ex, uncaught");
                }
            }
        }
    }
    Ok(())
}

pub fn run(o: &Opts, members_of_pair: &dyn Fn(usize) -> Members, exact: bool) -> R<i32> {
    open_log(o)?;
    let begin = std::time::Instant::now();
    let errors = fix::on(Fix::Errors);
    // an output folder that does not exist: an error before any work in the default mode; with
    // --exact the run goes on as the original's (whose writes then fail) and ends with status 8
    if let Some(m) = missing_out_folder(&o.out) {
        if crate::fix::exact() {
            eprintln!("pwcoco_fast --exact: warning: {}: the output files cannot be written; the run goes on as PWCoCo 1.1.1's does and ends with exit status 8", m);
        } else {
            return crate::util::fail(crate::util::EXIT_WRITE, format!("{}: no output file can be written there", m));
        }
    }

    if o.bim_file.is_empty() {
        critical(msg!("No .bim file found; a .bim file MUST be supplied!"));
        return if errors { fix::fail(Fix::Errors, EXIT_USAGE, "--bfile is required") } else { Ok(0) };
    }
    if o.fam_file.is_empty() {
        critical(msg!("No .fam file found; a .fam file MUST be supplied!"));
        return if errors { fix::fail(Fix::Errors, EXIT_USAGE, "--bfile is required") } else { Ok(0) };
    }
    let mut data_folder = false;
    if is_dir(&o.phen1_file) {
        data_folder = true;
        info(msg!("Summary stats 1 is treated as a folder."));
        warn(msg!("Passing folders as the summary statistics arguments is a beta feature and may be buggy. Please do not use this feature to inform on active analyses!"));
    } else if is_file(&o.phen1_file) {
        info(msg!("Summary stats 1 is treated as a file."));
    }
    if data_folder && is_dir(&o.phen2_file) {
        info(msg!("Summary stats 2 is treated as a folder."));
    } else if data_folder {
        info(msg!("Summary stats 2 expected to be a folder but is not. Please fix this before continuing."));
        return if errors { fix::fail(Fix::Errors, EXIT_USAGE, "--sum_stats1 is a folder, so --sum_stats2 must be one too") } else { Ok(0) };
    } else if is_file(&o.phen2_file) {
        info(msg!("Summary stats 2 is treated as a file."));
    } else {
        info(msg!("Summary stats 2 expected to be a file but is not. Please fix this before continuing."));
        return if errors { fix::fail(Fix::Errors, EXIT_INPUT, format!("--sum_stats2 {:?} is not a file", String::from_utf8_lossy(&o.phen2_file))) } else { Ok(0) };
    }
    info(msg!("OpenMP will attempt to use up to ", o.threads, " threads."));

    if !data_folder && filename(&o.phen1_file) == filename(&o.phen2_file) && crate::batch::canon(&o.phen1_file) != crate::batch::canon(&o.phen2_file) {
        same_name(&o.phen1_file, &o.phen2_file, &o.out, "")?;
    }
    if data_folder && fix::on(Fix::FolderMode) {
        return crate::batch::folder_mode(o, begin);
    }

    if crate::combined::on() && !data_folder {
        return crate::combined::run_two_file(o, begin);
    }

    let mut r = Reference::new(o.chr);
    let init_h4 = o.init_h4 / 100.0;
    let mut rows = Vec::new();

    if data_folder {
        let mut panel_matched = false;
        let mut pair = 0usize;
        for (path1, name1) in walk(&o.phen1_file)? {
            for (path2, name2) in walk(&o.phen2_file)? {
                // QUIRK(bug 10): the "same file" test compares full paths
                if !o.pairwise && path1 == path2 {
                    continue;
                }
                let mem = members_of_pair(pair);
                pair += 1;
                let n1 = if o.pairwise { name1.clone() } else { msg!(&name1, ".exp") };
                let n2 = if o.pairwise { name2.clone() } else { msg!(&name2, ".out") };
                if n1 == n2 && crate::batch::canon(&path1) != crate::batch::canon(&path2) {
                    same_name(&path1, &path2, &o.out, "")?;
                }
                let exposure = init_pheno(&path1, &n1, o.n1, o.n1_case, o.pve1, &o.pve_file1)?;
                let outcome = init_pheno(&path2, &n2, o.n2, o.n2_case, o.pve2, &o.pve_file2)?;
                if exposure.failed || outcome.failed {
                    error(msg!("Reading of either summary statistic files has failed; have these been moved or altered?"));
                    error(msg!("File 1: ", &path1));
                    error(msg!("File 2: ", &path2));
                    continue;
                }
                let (m1, m2) = match initial_coloc(&exposure, &outcome, o, init_h4, &mut rows)? {
                    Initial::Go(a, b) => (a, b),
                    _ => {
                        flush_rows(o, &mut rows);
                        continue;
                    }
                };
                flush_rows(o, &mut rows);
                if panel_matched && exact {
                    // QUIRK(bug 9, data.cpp:499 and 608-618): the panel was matched for an earlier
                    // pair; reset_vectors does not reset bim_og_pos (nor, with --maf 0, the read
                    // positions), so the original indexes the previous subset with positions of the
                    // whole panel (AGENTS.md, folder mode).
                    return stop(
                        "src/data.cpp:499 (reset_vectors, data.cpp:608-618)",
                        "folder mode, a second pair that reaches the panel: the original reads bim_og_pos (the previous pair's subset) with indices of the whole panel",
                    );
                }
                if !r.is_ready() {
                    if !r.read_bimfile(&o.bim_file)? {
                        return Ok(0);
                    }
                    r.whole_bim()?;
                    r.sanitise_list()?;
                    if !r.read_famfile(&o.fam_file)? {
                        return Ok(0);
                    }
                    if !r.read_bedfile(&o.bed_file)? {
                        return Ok(0);
                    }
                } else {
                    r.reset_vectors();
                }
                r.match_bim(&exposure.snp_name, &outcome.snp_name, true)?;
                panel_matched = true;
                r.sanitise_list()?;
                if o.maf > 0.0 && !r.filter_snp_maf(o.maf) {
                    return Ok(0);
                }
                if pwcoco_sub(&exposure, &outcome, &m1, &m2, &mut r, o, mem)? {
                    continue;
                }
            }
        }
    } else {
        let mem = members_of_pair(0);
        let tr = crate::stages::t(crate::stages::St::Read);
        let exposure = init_pheno(&o.phen1_file, &filename(&o.phen1_file), o.n1, o.n1_case, o.pve1, &o.pve_file1)?;
        let outcome = init_pheno(&o.phen2_file, &filename(&o.phen2_file), o.n2, o.n2_case, o.pve2, &o.pve_file2)?;
        drop(tr);
        if exposure.failed || outcome.failed {
            critical(msg!("Reading of either summary statistic files has failed; have these been moved or altered?"));
            return if errors { fix::fail(Fix::Errors, EXIT_INPUT, "a summary-statistics file could not be read (see the log)") } else { Ok(1) };
        }
        let (m1, m2) = match initial_coloc(&exposure, &outcome, o, init_h4, &mut rows)? {
            Initial::Go(a, b) => (a, b),
            Initial::Stop => {
                flush_rows(o, &mut rows);
                return Ok(0);
            }
            Initial::NoCommon => {
                return if errors { fix::fail(Fix::Errors, EXIT_NO_ANALYSIS, "no variant common to both data sets (with b not 0 and b, se finite)") } else { Ok(0) };
            }
        };
        // default mode: the panel is read before the unconditioned row is written, so that a
        // panel that cannot be read ends the run with its error and no result file
        if !errors {
            flush_rows(o, &mut rows);
        }
        let tp = crate::stages::t(crate::stages::St::Panel);
        if !r.read_bimfile(&o.bim_file)? {
            return if errors { fix::fail(Fix::Errors, EXIT_PANEL, format!("{}: cannot be opened", String::from_utf8_lossy(&o.bim_file))) } else { Ok(0) };
        }
        r.match_bim(&exposure.snp_name, &outcome.snp_name, false)?;
        r.sanitise_list()?;
        if !r.read_famfile(&o.fam_file)? {
            return if errors { fix::fail(Fix::Errors, EXIT_PANEL, format!("{}: cannot be opened", String::from_utf8_lossy(&o.fam_file))) } else { Ok(0) };
        }
        if !r.read_bedfile(&o.bed_file)? {
            return Ok(0);
        }
        flush_rows(o, &mut rows);
        if o.maf > 0.0 && !r.filter_snp_maf(o.maf) {
            return if errors { fix::fail(Fix::Errors, EXIT_NO_ANALYSIS, "no variant of the panel is left after the MAF filter") } else { Ok(0) };
        }
        drop(tp);
        if pwcoco_sub(&exposure, &outcome, &m1, &m2, &mut r, o, mem)? {
            return Ok(0);
        }
    }
    let secs = begin.elapsed().as_micros() as f64 / 1000000.0;
    info(msg!("Analysis finished. Computational time: ", D(secs), " secs"));
    Ok(0)
}

fn flush_rows(o: &Opts, rows: &mut Vec<B>) {
    for row in rows.drain(..) {
        wrote(append_row(&o.out, &row));
    }
}

/// A write of the path that goes on as the original does: a failure is said now and ends the run
/// with exit status 8 (`out::write_failed`).
fn wrote(r: Result<(), String>) {
    if let Err(e) = r {
        out::write_failed(e);
    }
}

/// Two different files of the same name in one pair: every file named after the data set
/// (`<out>.<name>.included`, `.badfreq`, `.cojo`) is the same for both, and data set 2's replaces
/// data set 1's (the original does it without a word). Correction 11: an error before any work;
/// `--exact` reproduces the replacement with a warning on standard error.
pub fn same_name(s1: &[u8], s2: &[u8], out: &[u8], origin: &str) -> R<()> {
    let n = filename(s1);
    let lead = if origin.is_empty() { String::new() } else { format!("{}: ", origin) };
    let (a, b, nn, o) = (String::from_utf8_lossy(s1), String::from_utf8_lossy(s2), String::from_utf8_lossy(&n), String::from_utf8_lossy(out));
    if fix::on(Fix::Errors) {
        return fix::fail(Fix::Errors, EXIT_USAGE, format!("{}two different files have the same name {} ({} and {}): their output files ({}.{}.included and the like) would be the same, data set 2's replacing data set 1's; rename one", lead, nn, a, b, o, nn));
    }
    let prefix = if fix::exact() { "pwcoco_fast --exact" } else { "pwcoco_fast" };
    eprintln!("{}: warning: {}two different files have the same name {} ({} and {}): data set 2's {}.{}.* files replace data set 1's, as in PWCoCo 1.1.1", prefix, lead, nn, a, b, o, nn);
    Ok(())
}

/// The folder of an output name (`--out`), if it does not exist or is not a folder.
pub fn missing_out_folder(out: &[u8]) -> Option<String> {
    let dir = crate::util::parent_on(out, crate::util::WINDOWS);
    if dir.is_empty() {
        return None;
    }
    match std::fs::metadata(path_of(&dir)) {
        Ok(m) if m.is_dir() => None,
        Ok(_) => Some(format!("the folder {} of the output name {} is not a folder", String::from_utf8_lossy(&dir), String::from_utf8_lossy(out))),
        Err(e) => Some(format!("the folder {} of the output name {} cannot be used: {}", String::from_utf8_lossy(&dir), String::from_utf8_lossy(out), out::strerror(&e))),
    }
}
