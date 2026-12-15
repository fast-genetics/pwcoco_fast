// SPDX-License-Identifier: GPL-3.0-or-later
//! The corrections of the default mode. Each error of PWCoCo 1.1.1 that the default mode corrects
//! has a number, as in docs/CORRECTIONS.md.
//!
//! * Corrections of the reading, the options, folder mode, the errors and the messages (7, 8, 9, 11,
//!   16, 23) are switches here; the code tests each at the one place (`QUIRK(bug N)`) where the
//!   original makes the error. `--exact` turns every switch off; `--no-fix N,N,...` turns single
//!   ones off in the default mode (for tests and comparisons).
//! * Corrections 3, 4 and 6 are part of the default mode's methods (cojo_fast and coloc_fast,
//!   `combined.rs`): they have a number for their `Note:` lines but no switch. Corrections 2, 5 and
//!   13 belonged to this crate's port of PWCoCo's selection, which the default mode no longer runs.
//!
//! Every value of a result that a correction changes is named in a `Note:` line, on standard error
//! and in the log (`note`).
use std::sync::atomic::{AtomicU32, Ordering};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Fix {
    /// 3: every candidate of a round rejected for collinearity ends the selection (Note only)
    RestoreInverse = 3,
    /// 4: H1 belongs to data set 1 and H2 to data set 2 in every row of `.coloc` (Note only)
    HypothesisOrder = 4,
    /// 6: ties of conditional p-values (p = 0 after underflow): the largest chi-square (Note only)
    ZeroPTies = 6,
    /// 7: b or se of exactly 1 are values; NA, ".", empty or non-numeric values drop the row
    MissingValues = 7,
    /// 8: the header is the first line; its delimiter is the file's; the 9th column by the header
    Header = 8,
    /// 9 and 10: folder mode in name order, sub-folders skipped, each pair as a run of one pair
    FolderMode = 9,
    /// 11, 12, 14, 15, 17 and the crashes: errors with a message and a non-zero status
    Errors = 11,
    /// 16: values outside an option's range are an error, or a Note says what was used
    Ranges = 16,
    /// 23: spelling of messages
    Spelling = 23,
}

/// The corrections that are switches (`--no-fix`).
pub const ALL: [Fix; 6] = [Fix::MissingValues, Fix::Header, Fix::FolderMode, Fix::Errors, Fix::Ranges, Fix::Spelling];

/// Numbers that `--no-fix` takes without a switch: the correction is part of the default mode's
/// methods (3, 4, 6), holds by construction (1, 2), or no longer applies (5, 13). A Note says so.
pub const NOT_SWITCHES: [u32; 7] = [1, 2, 3, 4, 5, 6, 13];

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
        Fix::RestoreInverse => "collinear round",
        Fix::HypothesisOrder => "H1/H2 order",
        Fix::ZeroPTies => "zero-p ties",
        Fix::MissingValues => "missing values",
        Fix::Header => "header",
        Fix::FolderMode => "folder mode",
        Fix::Errors => "errors",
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

/// A `Note:` line where the default mode's method (cojo_fast, coloc_fast) gives another result than
/// PWCoCo's and than release 0.1.0's default mode, for a reason that is not an error of PWCoCo
/// (docs/CORRECTIONS.md, "Where the default method differs").
pub fn method_note(what: &str, text: impl AsRef<[u8]>) {
    let mut m = format!("Note: default method ({}): ", what).into_bytes();
    m.extend_from_slice(text.as_ref());
    crate::out::note_line(&m);
}

/// `--no-fix` value: numbers separated by commas. The switches, and the numbers without one.
pub fn parse_list(v: &[u8]) -> Option<(Vec<Fix>, Vec<u32>)> {
    let s = std::str::from_utf8(v).ok()?;
    let (mut f, mut other) = (Vec::new(), Vec::new());
    for x in s.split(',') {
        let n = x.trim().parse::<u32>().ok()?;
        match by_number(n) {
            Some(fx) => f.push(fx),
            None if NOT_SWITCHES.contains(&n) => other.push(n),
            None => return None,
        }
    }
    Some((f, other))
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
