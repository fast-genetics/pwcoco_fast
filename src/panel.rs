// SPDX-License-Identifier: GPL-3.0-or-later
//! The reference panel (`reference`, original `src/data.cpp:357-972`): the PLINK .bim, .fam and
//! .bed files, the matching of variant names, the MAF filter.
//!
//! Function (a) of the batch structure: what is read here depends on the panel files, `--chr`,
//! `--maf` and (in two-file mode) on the union of the names of the two data sets, which decides
//! which variants are kept (`match_bim`). Everything computed per variant (allele counts `mu`,
//! genotypes) is the same whatever subset is kept. The one piece of state that the data sets
//! change later is `ref_a` (bug 2, see `cond.rs`).
use crate::fix::{self, Fix};
use crate::out::{critical, info, warn};
use crate::util::{is_number, read_file, stop, B, EXIT_PANEL, R};
use std::collections::{BTreeMap, HashMap};
use std::io::{Read, Seek, SeekFrom};

pub struct Reference {
    a_chr: i32,
    read: bool,
    // .bim, in the order of the current subset
    pub bim_snp_name: Vec<B>,
    pub ref_a: Vec<B>,
    pub bim_allele1: Vec<B>,
    pub bim_allele2: Vec<B>,
    pub bim_chr: Vec<u16>,
    pub bim_bp: Vec<i32>,
    bim_read_pos: Vec<usize>,
    bim_og_pos: Vec<usize>,
    num_snps_matched: usize,
    // the unaltered copies of folder mode
    bim_snp_name_m: Vec<B>,
    bim_allele1_m: Vec<B>,
    bim_allele2_m: Vec<B>,
    bim_chr_m: Vec<u16>,
    bim_bp_m: Vec<i32>,
    pub to_include: Vec<usize>,
    pub to_include_bim: Vec<usize>,
    pub snp_map: BTreeMap<B, usize>,
    // .fam
    fam_fid: Vec<B>,
    fam_iid: Vec<B>,
    individuals: usize,
    pub fam_ids_inc: Vec<usize>,
    // .bed: the packed bytes of each variant (PLINK's 2-bit codes; a variant that could not be
    // read is all 0b11, which is what the original's zeroed `vector<bool>`s mean)
    pub geno: Vec<B>,
    pub mu: Vec<f64>,
    geno_m: Vec<B>,
    mu_m: Vec<f64>,
    /// variants in the variant file (every record read, whatever its chromosome)
    pub n_bim_read: usize,
}

impl Reference {
    pub fn new(chr: i32) -> Reference {
        Reference {
            a_chr: chr,
            read: false,
            bim_snp_name: Vec::new(),
            ref_a: Vec::new(),
            bim_allele1: Vec::new(),
            bim_allele2: Vec::new(),
            bim_chr: Vec::new(),
            bim_bp: Vec::new(),
            bim_read_pos: Vec::new(),
            bim_og_pos: Vec::new(),
            num_snps_matched: 0,
            bim_snp_name_m: Vec::new(),
            bim_allele1_m: Vec::new(),
            bim_allele2_m: Vec::new(),
            bim_chr_m: Vec::new(),
            bim_bp_m: Vec::new(),
            to_include: Vec::new(),
            to_include_bim: Vec::new(),
            snp_map: BTreeMap::new(),
            fam_fid: Vec::new(),
            fam_iid: Vec::new(),
            individuals: 0,
            fam_ids_inc: Vec::new(),
            geno: Vec::new(),
            mu: Vec::new(),
            geno_m: Vec::new(),
            mu_m: Vec::new(),
            n_bim_read: 0,
        }
    }

    pub fn is_ready(&self) -> bool { self.read }

    /// Number of individuals (the length of a genotype vector).
    pub fn n_ind(&self) -> usize { self.fam_ids_inc.len() }

    /// `read_bimfile` (`data.cpp:392-460`): `>>` tokens, six per variant; a variant whose
    /// chromosome is not all digits, or not `--chr`, is skipped. Returns false where the original
    /// returns 0.
    pub fn read_bimfile(&mut self, bimfile: &[u8]) -> R<bool> {
        let data = match read_file(bimfile) {
            Some(d) => d,
            None => {
                critical(msg!("Bim file cannot be opened for reading: ", bimfile, "."));
                return Ok(false);
            }
        };
        info(msg!("Reading data from bim file: ", bimfile, "."));
        // bim_clear (bim_read_pos and bim_og_pos are not cleared: they only grow)
        self.bim_chr.clear();
        self.bim_snp_name.clear();
        self.bim_bp.clear();
        self.bim_allele1.clear();
        self.bim_allele2.clear();
        let mut s = fast_cxx::libstdcxx::Istream::new(&data);
        let (mut chr_buf, mut name_buf, mut a1_buf, mut a2_buf) = (B::new(), B::new(), B::new(), B::new());
        let mut dst_buf = 0.0f64;
        let mut bp_buf = 0i32;
        // the original's `int bim_bp_buf` starts uninitialised: set once an extraction got to it
        let mut bp_set = false;
        let (mut i, mut pos) = (0usize, 0usize);
        let (mut skipped_codes, mut named_codes) = (0usize, 0usize);
        while s.good() {
            s.read_string(&mut chr_buf);
            s.read_string(&mut name_buf);
            s.read_f64(&mut dst_buf);
            bp_set |= s.good();
            s.read_i32(&mut bp_buf);
            s.read_string(&mut a1_buf);
            s.read_string(&mut a2_buf);
            if s.eof() {
                break;
            }
            if !bp_set {
                if fix::on(Fix::Errors) {
                    return fix::fail(Fix::Errors, EXIT_PANEL, format!("{}: malformed (no position could be read)", String::from_utf8_lossy(bimfile)));
                }
                return stop("src/data.cpp:424", "the .bim file fails to read before the first position: the position kept is an uninitialised int");
            }
            // QUIRK(bug 16): chromosome codes that are not all digits are skipped; the default mode
            // reads X, Y, XY and MT as PLINK numbers them (23 to 26)
            let named = if fix::on(Fix::Ranges) && !is_number(&chr_buf) { chr_code(&chr_buf) } else { None };
            if !is_number(&chr_buf) && named.is_none() {
                pos += 1;
                if fix::on(Fix::Ranges) {
                    skipped_codes += 1;
                }
                continue;
            }
            let chr_i = match named.map(Ok).unwrap_or_else(|| fast_cxx::libstdcxx::stoi(&chr_buf)) {
                Ok(v) => v,
                Err(_) if fix::on(Fix::Errors) => return fix::fail(Fix::Errors, EXIT_PANEL, format!("{}: a chromosome code out of range", String::from_utf8_lossy(bimfile))),
                Err(_) => return stop("src/data.cpp:429", "std::stoi of the .bim chromosome throws (empty or out of range): uncaught exception"),
            };
            if self.a_chr > 0 && chr_i != self.a_chr {
                pos += 1;
                continue;
            }
            if named.is_some() {
                named_codes += 1;
            }
            self.bim_chr.push(chr_i as u16);
            self.bim_snp_name.push(name_buf.clone());
            self.bim_bp.push(bp_buf);
            self.bim_allele1.push(crate::util::upper(&a1_buf));
            self.bim_allele2.push(crate::util::upper(&a2_buf));
            self.bim_read_pos.push(i);
            i += 1;
            self.bim_og_pos.push(pos);
            pos += 1;
        }
        self.ref_a = self.bim_allele1.clone();
        self.n_bim_read = pos;
        if named_codes > 0 {
            fix::note(Fix::Ranges, format!("{} panel variants with chromosome X, Y, XY or MT read as 23 to 26 (the original skips them)", named_codes));
        }
        if skipped_codes > 0 {
            warn(msg!("Skipped ", skipped_codes, " panel variants whose chromosome code is not a number or X, Y, XY, MT."));
        }
        info(msg!("Number of SNPs read from .bim file: ", i, "."));
        Ok(true)
    }

    /// `match_bim` (`data.cpp:469-544`): keep the panel variants named in either data set, in the
    /// order of the sorted, de-duplicated names; a name found more than once in the panel takes its
    /// first variant. The original searches the panel with `std::find` for every name; a map from
    /// name to first index gives the same result.
    pub fn match_bim(&mut self, names: &[B], names2: &[B], keep_frequencies: bool) -> R<()> {
        let mut snp_names: Vec<&B> = names.iter().chain(names2.iter()).collect();
        snp_names.sort();
        snp_names.dedup();
        let mut first: HashMap<&[u8], usize> = HashMap::with_capacity(self.bim_snp_name.len());
        for (k, n) in self.bim_snp_name.iter().enumerate() {
            first.entry(n.as_slice()).or_insert(k);
        }
        let mut r_pos = Vec::new();
        let mut og_pos = Vec::new();
        for n in snp_names {
            if let Some(&k) = first.get(n.as_slice()) {
                r_pos.push(k);
                // QUIRK(folder bim_og_pos, data.cpp:499, bug 9): after the first pair of folder mode
                // bim_og_pos is the previous subset's; run.rs stops before this point then.
                if k >= self.bim_og_pos.len() {
                    return stop("src/data.cpp:499", "bim_og_pos is read past its end");
                }
                og_pos.push(self.bim_og_pos[k]);
            }
        }
        let pick = |v: &Vec<B>| r_pos.iter().map(|&k| v[k].clone()).collect::<Vec<B>>();
        let new_name = pick(&self.bim_snp_name);
        let new_a1 = pick(&self.bim_allele1);
        let new_a2 = pick(&self.bim_allele2);
        let new_chr: Vec<u16> = r_pos.iter().map(|&k| self.bim_chr[k]).collect();
        let new_bp: Vec<i32> = r_pos.iter().map(|&k| self.bim_bp[k]).collect();
        if keep_frequencies {
            self.geno = r_pos.iter().map(|&k| self.geno[k].clone()).collect();
            self.mu = r_pos.iter().map(|&k| self.mu[k]).collect();
        }
        self.bim_read_pos = r_pos;
        self.bim_og_pos = og_pos;
        self.bim_snp_name = new_name;
        self.bim_allele1 = new_a1;
        self.bim_allele2 = new_a2;
        self.bim_chr = new_chr;
        self.bim_bp = new_bp;
        self.num_snps_matched = self.bim_chr.len();
        self.ref_a = self.bim_allele1.clone();
        info(msg!("Number of SNPs matched from .bim file to the phenotype data: ", self.num_snps_matched, "."));
        Ok(())
    }

    /// `whole_bim` (`data.cpp:551-602`), folder mode: every variant read, and the unaltered copies.
    pub fn whole_bim(&mut self) -> R<()> {
        let n = self.bim_snp_name.len();
        if self.bim_read_pos.len() < n {
            return stop("src/data.cpp:566", "bim_read_pos is shorter than the variant list");
        }
        let mut m: BTreeMap<usize, ()> = BTreeMap::new();
        for i in 0..n {
            m.insert(self.bim_read_pos[i], ());
        }
        let keys: Vec<usize> = m.keys().copied().collect();
        if keys.iter().any(|&k| k >= n) {
            return stop("src/data.cpp:575", "a read position past the variant list");
        }
        self.bim_snp_name = keys.iter().map(|&k| self.bim_snp_name[k].clone()).collect();
        self.bim_allele1 = keys.iter().map(|&k| self.bim_allele1[k].clone()).collect();
        self.bim_allele2 = keys.iter().map(|&k| self.bim_allele2[k].clone()).collect();
        self.bim_chr = keys.iter().map(|&k| self.bim_chr[k]).collect();
        self.bim_bp = keys.iter().map(|&k| self.bim_bp[k]).collect();
        self.bim_snp_name_m = self.bim_snp_name.clone();
        self.bim_allele1_m = self.bim_allele1.clone();
        self.bim_allele2_m = self.bim_allele2.clone();
        self.bim_chr_m = self.bim_chr.clone();
        self.bim_bp_m = self.bim_bp.clone();
        self.num_snps_matched = self.bim_chr.len();
        self.ref_a = self.bim_allele1.clone();
        info(msg!("Number of SNPs included from .bim file: ", self.num_snps_matched, "."));
        Ok(())
    }

    /// `reset_vectors` (`data.cpp:608-618`).
    pub fn reset_vectors(&mut self) {
        self.bim_snp_name = self.bim_snp_name_m.clone();
        self.bim_allele1 = self.bim_allele1_m.clone();
        self.bim_allele2 = self.bim_allele2_m.clone();
        self.bim_chr = self.bim_chr_m.clone();
        self.bim_bp = self.bim_bp_m.clone();
        self.geno = self.geno_m.clone();
        self.mu = self.mu_m.clone();
    }

    /// `sanitise_list` (`data.cpp:638-666`): the inclusion list and the name map; a repeated name
    /// becomes `name_<i+1>`.
    pub fn sanitise_list(&mut self) -> R<()> {
        let n = self.num_snps_matched;
        self.to_include = (0..n).collect();
        self.to_include_bim = vec![0; n];
        self.snp_map.clear();
        for i in 0..n {
            if i >= self.bim_og_pos.len() {
                return stop("src/data.cpp:650", "bim_og_pos is read past its end");
            }
            self.to_include_bim[i] = self.bim_og_pos[i];
            let key = if self.snp_map.contains_key(&self.bim_snp_name[i]) {
                info(msg!("Duplicated SNP ID (pos = ", i, "), name: ", &self.bim_snp_name[i], "."));
                let mut s = self.bim_snp_name[i].clone();
                s.push(b'_');
                s.extend_from_slice((i + 1).to_string().as_bytes());
                self.bim_snp_name[i] = s.clone();
                info(msg!("This SNP has been changed to ", &self.bim_snp_name[i], "."));
                s
            } else {
                self.bim_snp_name[i].clone()
            };
            self.snp_map.entry(key).or_insert(i);
        }
        Ok(())
    }

    /// `read_famfile` (`data.cpp:676-716`): six `>>` per individual (sex and phenotype into
    /// `unsigned short`); the record during which the end of the file is reached is dropped.
    pub fn read_famfile(&mut self, famfile: &[u8]) -> R<bool> {
        let data = match read_file(famfile) {
            Some(d) => d,
            None => {
                critical(msg!("Fam file cannot be opened for reading: ", famfile, "."));
                return Ok(false);
            }
        };
        info(msg!("Reading data from fam file: ", famfile, "."));
        self.fam_fid.clear();
        self.fam_iid.clear();
        let mut s = fast_cxx::libstdcxx::Istream::new(&data);
        let (mut fid, mut iid, mut fa, mut ma) = (B::new(), B::new(), B::new(), B::new());
        let (mut sex, mut ph) = (0u16, 0u16);
        while !s.fail() {
            s.read_string(&mut fid);
            s.read_string(&mut iid);
            s.read_string(&mut fa);
            s.read_string(&mut ma);
            s.read_u16(&mut sex);
            s.read_u16(&mut ph);
            if s.eof() {
                break;
            }
            self.fam_fid.push(fid.clone());
            self.fam_iid.push(iid.clone());
        }
        // QUIRK(bug 17): a line whose sex or phenotype is not a number ends the reading there, and
        // the individuals read so far are the panel's
        if s.fail() && !s.eof() && fix::on(Fix::Errors) {
            return fix::fail(
                Fix::Errors,
                EXIT_PANEL,
                format!(
                    "{}: not a PLINK sample file: individual {} cannot be read (each line: family, individual, father, mother, sex and phenotype, the last two numbers)",
                    String::from_utf8_lossy(famfile),
                    self.fam_fid.len() + 1
                ),
            );
        }
        self.individuals = self.fam_fid.len();
        info(msg!("Successfully read ", self.individuals, " individuals from .fam file."));
        if self.individuals < 4000 {
            warn(msg!("Sample size for the reference panel is below the recommended size of 4000!"));
            warn(msg!("Continuing analysis, but please consider using a larger reference panel."));
        }
        // pair_fam
        self.fam_ids_inc = (0..self.individuals).collect();
        let mut fam_map: HashMap<B, usize> = HashMap::new();
        let mut size = 0usize;
        for i in 0..self.individuals {
            let mut k = self.fam_fid[i].clone();
            k.push(b':');
            k.extend_from_slice(&self.fam_iid[i]);
            fam_map.entry(k).or_insert(i);
            if size == fam_map.len() {
                warn(msg!("Duplicate individual in .fam file found: ", &self.fam_fid[i], ", ", &self.fam_iid[i], "."));
            }
            size = fam_map.len();
        }
        let _ = (fa, ma, sex, ph);
        Ok(true)
    }

    /// `read_bedfile` and `parse_bed_data` (`data.cpp:820-945`): for each variant of the inclusion
    /// list, its bytes at offset 3 + position x bytes per variant (no check of the magic bytes); a
    /// variant that cannot be read stays all 0b11 with `mu` 0. `mu` is the mean count of .bim
    /// allele 1 over the individuals with a genotype (allele 2 if the two alleles are the same).
    pub fn read_bedfile(&mut self, bedfile: &[u8]) -> R<bool> {
        let bim_size = self.to_include.len();
        let fam_size = self.fam_ids_inc.len();
        let sample_size = self.individuals.div_ceil(4);
        let mut geno = vec![vec![0xffu8; sample_size]; bim_size];
        self.mu = vec![0.0; bim_size];
        let mut f = match std::fs::File::open(crate::util::path_of(bedfile)) {
            Ok(f) => f,
            Err(e) if fix::on(Fix::Errors) => return fix::fail(Fix::Errors, EXIT_PANEL, format!("{}: cannot be opened ({})", String::from_utf8_lossy(bedfile), crate::out::strerror(&e))),
            Err(_) => return stop("src/data.cpp:894", "the .bed file cannot be opened: the original throws the file name (std::string), uncaught"),
        };
        // QUIRK(bug 17, data.cpp:871-945): the magic bytes and the length are not checked
        if fix::on(Fix::Errors) {
            let mut magic = [0u8; 3];
            let len = f.metadata().map(|m| m.len()).unwrap_or(0);
            if read_full(&mut f, &mut magic) != 3 || magic != [0x6c, 0x1b, 0x01] {
                return fix::fail(Fix::Errors, EXIT_PANEL, format!("{}: not a PLINK 1 variant-major genotype file (the first three bytes are not 6c 1b 01)", String::from_utf8_lossy(bedfile)));
            }
            let need = 3u64 + (self.n_bim_read as u64) * (sample_size as u64);
            if len != need {
                return fix::fail(Fix::Errors, 
                    EXIT_PANEL,
                    format!(
                        "{}: {} bytes, but {} variants and {} individuals need {}: truncated, or not the same fileset",
                        String::from_utf8_lossy(bedfile),
                        len,
                        self.n_bim_read,
                        self.individuals,
                        need
                    ),
                );
            }
        }
        let mut buf = vec![0u8; sample_size];
        for j in 0..self.to_include_bim.len() {
            let off = 3u64 + (self.to_include_bim[j] as u64) * (sample_size as u64);
            if f.seek(SeekFrom::Start(off)).is_err() {
                continue;
            }
            if read_full(&mut f, &mut buf) != sample_size {
                continue;
            }
            let idx = self.to_include[j];
            if idx >= bim_size {
                return stop("src/data.cpp:910", "a variant index past the genotype vectors");
            }
            geno[idx].copy_from_slice(&buf);
            // parse_bed_data: frequency
            let flip = self.bim_allele2[idx] == self.ref_a[idx];
            let mut mu = 0.0f64;
            let mut fcount = 0.0f64;
            for ind in 0..self.individuals {
                let c = (buf[ind / 4] >> (2 * (ind % 4))) & 3;
                if c == 1 {
                    continue; // missing
                }
                let mut fv = match c {
                    0 => 2.0,
                    2 => 1.0,
                    _ => 0.0,
                };
                if flip {
                    fv = 2.0 - fv;
                }
                mu += fv;
                fcount += 1.0;
            }
            if fcount > 0.0 {
                mu /= fcount;
            }
            self.mu[idx] = mu;
        }
        self.geno = geno;
        self.geno_m = self.geno.clone();
        self.mu_m = self.mu.clone();
        info(msg!("Finished reading .bed file. Genotype data for ", fam_size, " individuals and ", bim_size, " SNPs read."));
        Ok(true)
    }

    /// `filter_snp_maf` (`data.cpp:758-792`): drop f = mu / 2 with f <= maf or 1 - f <= maf.
    pub fn filter_snp_maf(&mut self, maf: f64) -> bool {
        let id_map = std::mem::take(&mut self.snp_map);
        let prev_size = self.to_include.len();
        info(msg!("Filtering SNPs with MAF <= ", crate::out::D(maf), "."));
        self.to_include.clear();
        for (k, &v) in id_map.iter() {
            let f = self.mu[v] * 0.5;
            if f <= maf || (1.0 - f) <= maf {
                continue;
            }
            self.snp_map.insert(k.clone(), v);
            self.to_include.push(v);
        }
        if self.to_include.is_empty() {
            critical(msg!("After MAF filtering, no SNPs are retained for the analysis."));
            return false;
        }
        info(msg!(
            "After filtering based on MAF, there are ",
            self.to_include.len(),
            " SNPs remaining in the analysis (amount removed: ",
            prev_size.wrapping_sub(self.to_include.len()),
            ")."
        ));
        self.read = true;
        true
    }

    /// `update_inclusion` (`data.cpp:953-972`): the variants of the name map whose names are in
    /// `snps`, in name order.
    pub fn inclusion(&self, snps: &[&B]) -> Vec<usize> {
        let set: std::collections::HashSet<&[u8]> = snps.iter().map(|s| s.as_slice()).collect();
        self.snp_map.iter().filter(|(k, _)| set.contains(k.as_slice())).map(|(_, &v)| v).collect()
    }

    /// The centred genotype of variant `j` (an index into the current subset) for each individual,
    /// as `makex_eigenVector` (`conditional.cpp:571-595`) makes it, with the data set's `mu`;
    /// `same`: the reference allele is allele 1 of the panel (`bim_allele1[j] == ref_A[j]`).
    pub fn makex(&self, j: usize, mu_j: f64, same: bool, x: &mut [f64]) {
        let g = &self.geno[j];
        for (i, xi) in x.iter_mut().enumerate() {
            let c = (g[i / 4] >> (2 * (i % 4))) & 3;
            let v = if c == 1 {
                mu_j
            } else {
                let cnt = match c {
                    0 => 2.0,
                    2 => 1.0,
                    _ => 0.0,
                };
                if same {
                    cnt
                } else {
                    2.0 - cnt
                }
            };
            *xi = v - mu_j;
        }
    }
}

fn read_full(f: &mut std::fs::File, buf: &mut [u8]) -> usize {
    let mut got = 0;
    while got < buf.len() {
        match f.read(&mut buf[got..]) {
            Ok(0) => break,
            Ok(n) => got += n,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(_) => break,
        }
    }
    got
}

/// PLINK's numbers of the named chromosomes (with or without a "chr" prefix).
pub fn chr_code(c: &[u8]) -> Option<i32> {
    let u = crate::util::upper(c);
    let u: &[u8] = u.strip_prefix(b"CHR").unwrap_or(&u);
    match u {
        b"X" => Some(23),
        b"Y" => Some(24),
        b"XY" => Some(25),
        b"MT" | b"M" => Some(26),
        _ if !u.is_empty() && u.iter().all(|c| c.is_ascii_digit()) && u != c => fast_cxx::libstdcxx::stoi(u).ok(),
        _ => None,
    }
}
