// SPDX-License-Identifier: GPL-3.0-or-later
//! pwcoco_fast: PWCoCo 1.1.1 (pair-wise conditional and colocalisation analysis) in Rust, giving
//! the original's bytes. See AGENTS.md for what is ported and how to call it.
pub mod fix;
#[macro_use]
pub mod out;
pub mod util;
pub mod pheno;
pub mod panel;
pub mod sparse;
pub mod cond;
pub mod coloc;
pub mod run;
pub mod batch;
pub mod combined;
pub mod stages;
