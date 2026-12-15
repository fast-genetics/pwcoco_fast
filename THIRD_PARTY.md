# Third-party work this program is built on

pwcoco_fast is distributed under the GNU General Public License, version 3 or later (see
`LICENSE`). It follows the code of other projects closely. Their notices are below.

## PWCoCo 1.1.1 (GPL-3.0, Jamie W Robinson and colleagues)

`src/` reimplements, function for function, PWCoCo 1.1.1 (https://github.com/jwr-git/pwcoco):
`src/options.cpp` (`run.rs`), `src/data.cpp` (`pheno.rs`, `panel.rs`, `coloc.rs`),
`src/conditional.cpp` (`cond.rs`), `src/coloc.cpp` and `src/helper_funcs.cpp` (`coloc.rs`,
`util.rs`). Its log lines, warnings and help text are PWCoCo's, so that a run reads as a
PWCoCo run does. PWCoCo is published under the GNU General Public License, version 3. Its
conditional analysis is that of GCTA-COJO (GPL-3.0, Jian Yang and colleagues), its
colocalisation that of the coloc R package (GPL-3.0-or-later, Chris Wallace).
`container/original/` holds the recipe that builds the original for the answer key, and two
patches of it; the original's source is not in this repository.

Please cite:

* Robinson JW, Hemani G, Babaei MS, et al. (2022). An efficient and robust tool for
  colocalisation: Pair-wise Conditional and Colocalisation (PWCoCo). bioRxiv
  2022.08.08.503158.
* Zheng J, Haberland V, Baird D, et al. (2020). Phenome-wide Mendelian randomization mapping
  the influence of the plasma proteome on complex diseases. *Nature Genetics* 52:1122-1131.
* Yang J, Ferreira T, Morris AP, et al. (2012). Conditional and joint multiple-SNP analysis of
  GWAS summary statistics identifies additional variants influencing complex traits.
  *Nature Genetics* 44:369-375.
* Giambartolomei C, Vukcevic D, Schadt EE, et al. (2014). Bayesian test for colocalisation
  between pairs of genetic association studies using summary statistics. *PLoS Genetics*
  10:e1004383.

## cojo_fast and coloc_fast (GPL-3.0-or-later, fast-genetics)

The default mode (not `--exact`) does its selection, conditioning and colocalisation with two
other tools of this organisation, used as Rust libraries and built into the program
(`src/combined.rs` is the glue):

* [cojo_fast](https://github.com/fast-genetics/cojo_fast) 2.3.0 (tag `v2.3.0`, pinned in `Cargo.toml`), a rewrite of the COJO module of
  GCTA 1.95.4 (GPL-3.0, Jian Yang and colleagues): matching to the panel, allele and frequency
  checks, the stepwise selection and the conditional estimates. Licence: GPL-3.0-or-later.
* [coloc_fast](https://github.com/fast-genetics/coloc_fast) 0.1.3 (tag `v0.1.3`), a rewrite of `coloc.abf` of
  the coloc R package 5.2.3 (GPL-3.0-or-later, Chris Wallace and colleagues), including its rule
  for priors. Licence: GPL-3.0-or-later.

Their own third-party notices (GCTA, coloc, Eigen, R and the C library) are in their
repositories' `THIRD_PARTY.md`, and apply to the copies built into this program.

## Eigen 3.3.90 (MPL-2.0, Gael Guennebaud, Benoit Jacob and the Eigen contributors)

The sparse factorisation, inverse and the reductions come from `fast_eigen` of fast_core
(module `v3390`), which repeats the Eigen that PWCoCo 1.1.1 bundles. `src/sparse.rs` here builds
the sparse matrices as `Eigen/src/SparseCore/SparseMatrix.h` does (`startVec`, `insertBack`,
`finalize`, `coeff`):

    Copyright (C) 2008-2014 Gael Guennebaud <gael.guennebaud@inria.fr>

    This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a
    copy of the MPL was not distributed with this file, You can obtain one at
    http://mozilla.org/MPL/2.0/.

The MPL 2.0 allows its code to be combined with and distributed under the GNU GPL version 3 or
later (section 3.3, a "Larger Work" under a Secondary License).

## fmt 7.0.3 and spdlog 1.8.1 (MIT)

The numbers of the log lines are formatted by `fast_cxx::fmt703` of fast_core, which follows
fmt 7.0.3 as spdlog 1.8.1 bundles it. `src/out.rs` writes the log lines as spdlog's pattern
formatter, `stdout_sink` and `basic_file_sink` (with `details::file_helper`) do:

    Copyright (c) 2012 - present, Victor Zverovich
    Copyright(c) 2015-present, Gabi Melman & spdlog contributors.

    Permission is hereby granted, free of charge, to any person obtaining a copy of this
    software and associated documentation files (the "Software"), to deal in the Software
    without restriction, including without limitation the rights to use, copy, modify, merge,
    publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
    to whom the Software is furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all copies or
    substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
    INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
    PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
    FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
    DEALINGS IN THE SOFTWARE.

## DCDFLIB (public domain; Barry Brown, James Lovato, Kathy Russell, University of Texas)

The chi-squared tail probabilities come from `fast_dcdflib::o0` of fast_core: the functions of
DCDFLIB as PWCoCo 1.1.1 carries them (`src/dcdflib.cpp`), built without optimisation.

## glibc 2.39 (LGPL-2.1-or-later) and libstdc++ of GCC 13 and 14 (GPL-3.0-or-later with the GCC Runtime Library Exception)

`fast_cxx` of fast_core computes the results that libstdc++'s `std::stod`, `std::stoi`, the
`istream` extractors and `ostream << double` (glibc's `printf("%g")`) give, and `fast_libm` the
results of glibc's `exp`, `log` and `pow`. `src/util.rs` follows libstdc++'s `std::stable_sort`
(`bits/stl_algo.h`, the merge sort with a buffer, `__insertion_sort`, `__merge_adaptive`) and
`std::max_element` / `std::min_element`, (C) the Free Software Foundation. Both are free
software whose licences allow their logic to be followed in GPL-3.0-or-later code.
