// SPDX-License-Identifier: GPL-3.0-or-later
//! Time per stage of a run, for the comparison of the two engines of the default mode
//! (docs/BENCHMARKS.md). Off unless the environment variable `PWCOCO_FAST_STAGES` is set; then the
//! seconds spent in each stage (summed over threads) and the number of times it was entered go to
//! standard error at the end of the run. Nothing else changes.
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::OnceLock;
use std::time::Instant;

#[derive(Clone, Copy)]
pub enum St {
    /// reading a summary-statistics file
    Read,
    /// reading the panel
    Panel,
    /// matching a data set to the panel (frequencies, variance, effective N)
    Match,
    /// the stepwise selection
    Select,
    /// the conditional estimates of every signal
    Cond,
    /// making coloc's inputs: choosing the rows both sides have, building the tables
    ColocIn,
    /// the colocalisation (own engine)
    Coloc,
    /// coloc_fast: copying the datasets, `check_dataset` and `process.dataset`
    ColocPrepare,
    /// coloc_fast: joining the two tables by name (`merge_rows`)
    ColocMerge,
    /// coloc_fast: the posteriors and the joined table (`finish`)
    ColocFinish,
    /// writing files and rows
    Write,
    /// combined: a data set made into the `.ma` text cojo_fast reads
    MatchText,
    /// combined: cojo_fast's conditional estimates (`Engine::new`, `massoc_cond`)
    CondTool,
    /// combined: a signal's conditioned data set made into coloc's input
    CondGlue,
}

const NAMES: [&str; 14] = ["read", "panel", "match", "select", "cond", "coloc_inputs", "coloc", "coloc_fast_prepare", "coloc_fast_merge", "coloc_fast_finish", "write", "match_text", "cond_cojo_fast", "cond_glue"];
static NS: [AtomicU64; 14] = [const { AtomicU64::new(0) }; 14];
static CNT: [AtomicU64; 14] = [const { AtomicU64::new(0) }; 14];

pub fn on() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("PWCOCO_FAST_STAGES").is_some())
}

/// A stage that is timed until the value is dropped.
pub struct T(usize, Option<Instant>);

pub fn t(s: St) -> T { T(s as usize, if on() { Some(Instant::now()) } else { None }) }

impl Drop for T {
    fn drop(&mut self) {
        if let Some(t0) = self.1 {
            NS[self.0].fetch_add(t0.elapsed().as_nanos() as u64, Ordering::Relaxed);
            CNT[self.0].fetch_add(1, Ordering::Relaxed);
        }
    }
}

/// The table on standard error (`stage<TAB>seconds<TAB>times`).
pub fn report() {
    if !on() {
        return;
    }
    for i in 0..NAMES.len() {
        let c = CNT[i].load(Ordering::Relaxed);
        if c > 0 {
            eprintln!("stage\t{}\t{:.4}\t{}", NAMES[i], NS[i].load(Ordering::Relaxed) as f64 / 1e9, c);
        }
    }
}
