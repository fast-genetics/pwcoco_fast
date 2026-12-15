//! cojo_fast 2.2.1 as a library, without changing it: its source files, unmodified, from a clone
//! of the release tag in `deps/cojo_fast` (not part of this repository; see docs/COMBINED.md),
//! mounted as the modules of the same names that its `main.rs` declares. Only the modules that
//! one run needs are mounted (`batch.rs` and `cli.rs`, the batch command and the command line,
//! are not). Nothing of `main.rs` is needed by these modules.
#![allow(dead_code)]
#[path = "../../../deps/cojo_fast/src/cojo.rs"]
pub mod cojo;
#[path = "../../../deps/cojo_fast/src/fmtg.rs"]
pub mod fmtg;
#[path = "../../../deps/cojo_fast/src/kernels.rs"]
pub mod kernels;
#[path = "../../../deps/cojo_fast/src/panel.rs"]
pub mod panel;
#[path = "../../../deps/cojo_fast/src/prof.rs"]
pub mod prof;
#[path = "../../../deps/cojo_fast/src/run.rs"]
pub mod run;
#[path = "../../../deps/cojo_fast/src/sparse.rs"]
pub mod sparse;
