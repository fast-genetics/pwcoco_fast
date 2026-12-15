// SPDX-License-Identifier: GPL-3.0-or-later
//! The corrections of the default mode. Each error of PWCoCo 1.1.1 that the default mode corrects
//! is one switch here, numbered as in docs/CORRECTIONS.md; the code tests it at the one place
//! (`QUIRK(bug N)`) where the original makes the error. `--exact` turns every switch off;
//! `--no-fix N,N,...` turns single ones off in the default mode (for tests and comparisons).
//!
//! Every value of a result that a correction changes is named in a `Note:` line, on standard error
//! and in the log (`note`).
use std::sync::atomic::{AtomicU32, Ordering};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Fix {
    /// 1: `cond_ssize` and `verbose` of both data sets as the options say
    Members = 1,
    /// 2: each data set's `.cojo` (and `.badfreq`) with its own reference alleles
    OwnAlleles = 2,
    /// 3: the inverse restored after a rejected candidate; every candidate rejected ends the selection
    RestoreInverse = 3,
    /// 4: H1 belongs to data set 1 and H2 to data set 2 in every row of `.coloc`
    HypothesisOrder = 4,
    /// 5: the warning about the p cut-off says "too high"
    CutoffWarning = 5,
    /// 6: ties of conditional p-values (p = 0 after underflow): the largest chi-square is selected
    ZeroPTies = 6,
    /// 7: b or se of exactly 1 are values; NA, ".", empty or non-numeric values drop the row
    MissingValues = 7,
    /// 8: the header is the first line; its delimiter is the file's; the 9th column by the header
    Header = 8,
    /// 9 and 10: folder mode in name order, sub-folders skipped, each pair as a two-file run
    FolderMode = 9,
    /// 11, 12, 14, 15, 17 and the crashes: errors with a message and a non-zero status
    Errors = 11,
    /// 13: log lines name the right variant
    LogNames = 13,
    /// 16: values outside an option's range are an error, or a Note says what was used
    Ranges = 16,
    /// 23: spelling of messages
    Spelling = 23,
}

pub const ALL: [Fix; 13] = [
    Fix::Members,
    Fix::OwnAlleles,
    Fix::RestoreInverse,
    Fix::HypothesisOrder,
    Fix::CutoffWarning,
    Fix::ZeroPTies,
    Fix::MissingValues,
    Fix::Header,
    Fix::FolderMode,
    Fix::Errors,
    Fix::LogNames,
    Fix::Ranges,
    Fix::Spelling,
];

static ON: AtomicU32 = AtomicU32::new(u32::MAX);

fn bit(f: Fix) -> u32 { 1u32 << (f as u32) }

/// Is the correction on?
pub fn on(f: Fix) -> bool { ON.load(Ordering::Relaxed) & bit(f) != 0 }

/// Is every correction off (`--exact`)?
pub fn exact() -> bool { ALL.iter().all(|&f| !on(f)) }

pub fn set_exact() { ON.store(0, Ordering::Relaxed); }

pub fn turn_off(f: Fix) { ON.fetch_and(!bit(f), Ordering::Relaxed); }

pub fn by_number(n: u32) -> Option<Fix> {
    let n = if n == 10 { 9 } else if matches!(n, 12 | 14 | 15 | 17) { 11 } else { n };
    ALL.iter().copied().find(|&f| f as u32 == n)
}

pub fn name(f: Fix) -> &'static str {
    match f {
        Fix::Members => "members",
        Fix::OwnAlleles => "own alleles",
        Fix::RestoreInverse => "inverse restored",
        Fix::HypothesisOrder => "H1/H2 order",
        Fix::CutoffWarning => "cut-off warning",
        Fix::ZeroPTies => "zero-p ties",
        Fix::MissingValues => "missing values",
        Fix::Header => "header",
        Fix::FolderMode => "folder mode",
        Fix::Errors => "errors",
        Fix::LogNames => "log names",
        Fix::Ranges => "ranges",
        Fix::Spelling => "spelling",
    }
}

/// A `Note:` line: what a correction changed, on standard error and in the log.
pub fn note(f: Fix, text: impl AsRef<[u8]>) {
    let mut m = format!("Note: correction {} ({}): ", f as u32, name(f)).into_bytes();
    m.extend_from_slice(text.as_ref());
    crate::out::note_line(&m);
}

/// `--no-fix` value: numbers separated by commas.
pub fn parse_list(v: &[u8]) -> Option<Vec<Fix>> {
    let s = std::str::from_utf8(v).ok()?;
    s.split(',').map(|x| x.trim().parse::<u32>().ok().and_then(by_number)).collect()
}

/// An error exit that a correction makes (the original goes on, or crashes, there): a `Note:`
/// naming the correction, then the error. Every correction that changes how a run ends says so
/// this way, so that turning off the corrections the Notes name gives `--exact`'s files.
pub fn fail<T>(f: Fix, code: i32, cause: impl Into<String>) -> crate::util::R<T> {
    let cause = cause.into();
    let what = match f {
        Fix::Header => "the file is refused (the error that follows); the original reads it its own way",
        Fix::Ranges => "the value is refused (the error that follows); the original uses or clamps it",
        _ => "the run ends with the error that follows; the original goes on here, or crashes",
    };
    note(f, what);
    crate::util::fail(code, cause)
}
