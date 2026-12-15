// SPDX-License-Identifier: GPL-3.0-or-later
//! `Eigen::SparseMatrix<double, ColMajor, long long>` as PWCoCo builds it: column by column with
//! `startVec` / `insertBack` / `finalize`, an entry stored even when its value is 0 (the pattern
//! decides the AMD ordering of the factorisation). The factorisation and the inverse are fast_core's
//! (`fast_eigen::v3390`).
use crate::util::{stop, R};
use fast_eigen::v3390::{ColMat, Ldlt, LowerMat};

#[derive(Clone, Debug)]
pub struct SpMat {
    pub rows: usize,
    pub cols: usize,
    pub colptr: Vec<usize>,
    pub row: Vec<usize>,
    pub val: Vec<f64>,
}

impl Default for SpMat {
    fn default() -> Self { SpMat::new(0, 0) }
}

impl SpMat {
    /// An empty, finalised matrix of the given size (`resize`).
    pub fn new(rows: usize, cols: usize) -> SpMat { SpMat { rows, cols, colptr: vec![0; cols + 1], row: Vec::new(), val: Vec::new() } }

    /// Start building (after `resize`): columns are started in order.
    pub fn begin(rows: usize, cols: usize) -> SpMat {
        SpMat { rows, cols, colptr: vec![0], row: Vec::new(), val: Vec::new() }
    }

    /// `startVec(j)`: columns before j that were not started stay empty.
    pub fn start_vec(&mut self, j: usize) {
        while self.colptr.len() <= j {
            self.colptr.push(self.row.len());
        }
    }

    /// `insertBack(i, j) = v` in the column started last (rows ascending).
    pub fn insert_back(&mut self, i: usize, v: f64) {
        self.row.push(i);
        self.val.push(v);
    }

    /// `finalize()`
    pub fn finalize(&mut self) {
        while self.colptr.len() <= self.cols {
            self.colptr.push(self.row.len());
        }
    }

    /// `coeff(i, j)`: 0 where nothing is stored. Eigen asserts the indices (the README build keeps
    /// assertions).
    pub fn coeff(&self, i: usize, j: usize) -> R<f64> {
        if i >= self.rows || j >= self.cols {
            return stop("Eigen/src/SparseCore/SparseCompressedBase.h", "Eigen assertion: coeff() index out of range");
        }
        let (a, b) = (self.colptr[j], self.colptr[j + 1]);
        Ok(match self.row[a..b].binary_search(&i) {
            Ok(p) => self.val[a + p],
            Err(_) => 0.0,
        })
    }

    pub fn col(&self, j: usize) -> (&[usize], &[f64]) {
        let (a, b) = (self.colptr[j], self.colptr[j + 1]);
        (&self.row[a..b], &self.val[a..b])
    }

    fn lower(&self) -> LowerMat {
        LowerMat { n: self.cols, colptr: self.colptr.clone(), row: self.row.clone(), val: self.val.clone() }
    }
}

/// `SimplicialLDLT(m)`. A factorisation that meets a zero pivot leaves the rest of `vectorD()`
/// unset, and `solve` then returns without writing (`info() != Success`): the callers check `ok`.
pub fn ldlt(m: &SpMat, at: &'static str) -> R<Ldlt> {
    if m.cols == 0 {
        // the backward step erased the last selected variant
        return stop(at, "SimplicialLDLT of a 0 x 0 matrix (the backward step erased the last selected SNP): the original's AMD ordering of an empty matrix faults");
    }
    let f = Ldlt::compute(&m.lower());
    if !f.ok && f.n_diag_defined < f.n {
        return stop(at, "SimplicialLDLT meets a zero pivot before the last column: vectorD() is then partly uninitialised memory");
    }
    Ok(f)
}

/// `B_i.resize(n, n); B_i.setIdentity(); B_i = ldlt.solve(B_i).eval();`
pub fn inverse(f: &Ldlt) -> ColMat { f.inverse() }

/// The 0 x 0 matrix of `conditional_dat`'s constructor.
pub fn empty_colmat() -> ColMat { ColMat { n: 0, colptr: vec![0], row: Vec::new(), val: Vec::new() } }
