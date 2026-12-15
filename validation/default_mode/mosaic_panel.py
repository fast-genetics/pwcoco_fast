#!/usr/bin/env python3
"""A larger LD reference panel made as a mosaic of the phased haplotypes of a real one.

    mosaic_panel.py --pfile PHASED --panel PANEL --n N --out OUT [--segment-kb 200] [--seed 20261215] [--report OUT.json]

PHASED: the phased PLINK 2 fileset (.pgen/.pvar/.psam) the panel was made from (here the 1000 Genomes high-coverage
release, Europeans). PANEL: the real panel (.bed/.bim/.fam): its variants, in its order and with its alleles, are those
of the new panel. OUT.bed/.bim/.fam: N new people, not real ones.

Each new haplotype starts on a donor haplotype drawn at random from the 2 x 633 real ones and changes to another random
donor at break points that fall at a constant rate along the chromosome, one per --segment-kb on average (200 kb: about
five segments in a 1 Mb region); two such haplotypes make a person. The real variants, their frequencies and the LD
within a segment are kept; LD between variants further apart than a segment is weakened, as each break joins two
unrelated haplotypes. The report (printed, and written with --report) gives what is kept and what is lost: the
number of distinct people (by a genotype fingerprint), the correlation of allele frequencies with the real panel, and
LD in both panels (mean r2 at several distances, share of neighbouring pairs with r2 above 0.8), on the first 20,000
variants (of the mosaic, on its first 5,000 people). Before anything, the genotypes of the real panel are checked against those made from its haplotypes.

Needs numpy and pgenlib. Prints the SHA-256 of the three files written.
"""
import argparse
import hashlib
import json
import shutil

import numpy as np
import pgenlib

CHUNK = 4096
STATS_M = 20000
LD_PEOPLE = 5000  # LD of the mosaic is measured on its first 5,000 people
BINS_KB = [(0, 1), (1, 10), (10, 50), (50, 200), (200, 500)]
CODE = np.array([3, 2, 0], dtype=np.uint8)  # ALT count 0, 1, 2 -> PLINK 1 code (A1 = ALT, as plink2 --make-bed writes it)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def pack(g):
    """g: (k, n) uint8 PLINK codes -> (k, ceil(n/4)) bytes, SNP-major."""
    k, n = g.shape
    w = (n + 3) // 4
    pad = np.zeros((k, w * 4), dtype=np.uint8)
    pad[:, :n] = g
    q = pad.reshape(k, w, 4)
    return (q[:, :, 0] | (q[:, :, 1] << 2) | (q[:, :, 2] << 4) | (q[:, :, 3] << 6)).astype(np.uint8)


def unpack(raw, n):
    shifts = np.array([0, 2, 4, 6], dtype=np.uint8)
    return ((raw[:, :, None] >> shifts) & 3).reshape(raw.shape[0], -1)[:, :n]


def r2_cols(a, b):
    a = a - a.mean(0)
    b = b - b.mean(0)
    num = (a * b).sum(0)
    den = np.sqrt((a * a).sum(0) * (b * b).sum(0))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = num / den
    return r * r


def ld_stats(G, bp, pairs):
    """G: (people, variants) ALT counts (float). Neighbours and the sampled pairs per distance bin."""
    nb = r2_cols(G[:, :-1], G[:, 1:])
    out = {"neighbours_mean_r2": float(np.nanmean(nb)), "neighbours_share_r2_above_0.8": float(np.nanmean(nb > 0.8))}
    for (lo, hi), (i, j) in zip(BINS_KB, pairs):
        out[f"mean_r2_{lo}_{hi}kb"] = float(np.nanmean(r2_cols(G[:, i], G[:, j]))) if len(i) else None
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pfile", required=True)
    ap.add_argument("--panel", required=True)
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--segment-kb", type=float, default=200.0)
    ap.add_argument("--seed", type=int, default=20261215)
    ap.add_argument("--report")
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)

    fam = [l.split() for l in open(a.panel + ".fam") if l.strip()]
    psam = [l.rstrip("\n").split("\t") for l in open(a.pfile + ".psam") if l.strip() and not l.startswith("#")]
    head = [l for l in open(a.pfile + ".psam") if l.startswith("#")][-1].lstrip("#").split()
    iid = [r[head.index("IID")] for r in psam]
    if iid != [r[1] for r in fam]:
        raise SystemExit("the panel's people are not those of the phased fileset, in the same order")
    n0 = len(fam)
    ids, bp = [], []
    for l in open(a.panel + ".bim"):
        f = l.split()
        ids.append(f[1])
        bp.append(int(f[3]))
    bp = np.array(bp, dtype=np.int64)
    m = len(ids)
    want = {v: i for i, v in enumerate(ids)}
    pidx = np.full(m, -1, dtype=np.int64)
    k = 0
    with open(a.pfile + ".pvar") as f:
        col = None
        for l in f:
            if l.startswith("##"):
                continue
            if l.startswith("#"):
                col = l.lstrip("#").split("\t").index("ID")
                continue
            v = l.split("\t", col + 1)[col]
            j = want.get(v)
            if j is not None:
                pidx[j] = k
            k += 1
    if (pidx < 0).any():
        raise SystemExit(f"{int((pidx < 0).sum())} variants of the panel are not in the phased fileset")
    reader = pgenlib.PgenReader(a.pfile.encode() + b".pgen", raw_sample_ct=n0)

    # break points of every new haplotype (positions where it changes donor) and its donors
    lo, hi = int(bp.min()), int(bp.max())
    H = 2 * a.n
    rate = 1.0 / (a.segment_kb * 1000.0)
    breaks, donors = [], []
    for h in range(H):
        nb = rng.poisson((hi - lo) * rate)
        b = np.sort(rng.integers(lo, hi + 1, size=nb))
        d = [int(rng.integers(0, 2 * n0))]
        for _ in range(nb):
            x = int(rng.integers(0, 2 * n0 - 1))
            d.append(x + (x >= d[-1]))
        breaks.append(b)
        donors.append(np.array(d, dtype=np.int64))
    nseg = np.array([len(d) for d in donors])

    w0 = (n0 + 3) // 4
    w1 = (a.n + 3) // 4
    sm = min(m, STATS_M)
    real_stats = np.zeros((n0, sm), dtype=np.float32)
    ns = min(a.n, LD_PEOPLE)
    mos_stats = np.zeros((ns, sm), dtype=np.float32)
    fp = np.zeros((a.n, 2))
    fpw = np.random.default_rng(1).random((2, m))
    af_real, af_mos = np.zeros(m), np.zeros(m)
    unphased_het = het = mismatch = 0
    shutil.copyfile(a.panel + ".bim", a.out + ".bim")
    with open(a.out + ".fam", "w") as f:
        for i in range(a.n):
            f.write(f"m{i + 1} m{i + 1} 0 0 0 -9\n")
    with open(a.panel + ".bed", "rb") as fb, open(a.out + ".bed", "wb") as fo:
        if fb.read(3) != bytes([0x6C, 0x1B, 0x01]):
            raise SystemExit("not a SNP-major PLINK .bed")
        fo.write(bytes([0x6C, 0x1B, 0x01]))
        step = int(max(128, min(CHUNK, 2e7 // H)))
        for s in range(0, m, step):
            e = min(m, s + step)
            kk = e - s
            al = np.zeros((kk, 2 * n0), dtype=np.int32)
            ph = np.zeros((kk, n0), dtype=np.uint8)
            reader.read_alleles_and_phasepresent_list(pidx[s:e].astype(np.uint32), al, ph)
            if (al < 0).any():
                raise SystemExit("missing alleles in the phased fileset")
            alt = (al > 0).astype(np.int8)  # (kk, 2 n0), haplotype 2i and 2i+1 of person i
            g0 = alt[:, 0::2] + alt[:, 1::2]
            hz = g0 == 1
            het += int(hz.sum())
            unphased_het += int((hz & (ph == 0)).sum())
            real = unpack(np.frombuffer(fb.read(kk * w0), dtype=np.uint8).reshape(kk, w0), n0)
            mismatch += int((CODE[g0] != real).sum())
            af_real[s:e] = g0.mean(1) / 2
            # donors of each new haplotype at these variants
            dsel = np.empty((H, kk), dtype=np.int32)
            pos = bp[s:e]
            for h in range(H):
                dsel[h] = donors[h][np.searchsorted(breaks[h], pos, side="right")]
            newalt = alt[np.arange(kk)[None, :], dsel]  # (H, kk)
            g1 = (newalt[0::2] + newalt[1::2]).astype(np.uint8)  # (n, kk)
            af_mos[s:e] = g1.mean(0) / 2
            fp += g1 @ fpw[:, s:e].T
            fo.write(pack(CODE[g1.T]).tobytes())
            if s < sm:
                t = min(e, sm)
                real_stats[:, s:t] = g0[: t - s].T
                mos_stats[:, s:t] = g1[:ns, : t - s]
    pairs = []
    sbp = bp[:sm]
    for lo_kb, hi_kb in BINS_KB:
        i = rng.integers(0, sm, size=20000)
        tgt = sbp[i] + rng.integers(lo_kb * 1000 + 1, hi_kb * 1000 + 1, size=20000)
        j = np.searchsorted(sbp, tgt)
        ok = (j < sm) & (j != i)
        i, j = i[ok], j[ok]
        d = np.abs(sbp[j] - sbp[i])
        ok = (d > lo_kb * 1000) & (d <= hi_kb * 1000)
        pairs.append((i[ok], j[ok]))
    distinct = len({(round(x, 6), round(y, 6)) for x, y in fp})
    rep = {
        "people": a.n, "distinct_people": distinct, "variants": m, "segment_kb": a.segment_kb,
        "switch_rate_per_bp": rate, "mean_segments_per_haplotype": float(nseg.mean()), "seed": a.seed,
        "real_panel_genotypes_mismatching_its_haplotypes": mismatch, "real_hets": het, "real_hets_without_phase": unphased_het,
        "allele_frequency_correlation_with_real": float(np.corrcoef(af_real, af_mos)[0, 1]),
        "allele_frequency_max_abs_difference": float(np.abs(af_real - af_mos).max()),
        "ld_on_first_variants": sm, "ld_mosaic_people": ns,
        "ld_real": ld_stats(real_stats, sbp, pairs),
        "ld_mosaic": ld_stats(mos_stats, sbp, pairs),
        "pairs_per_bin": [int(len(p[0])) for p in pairs],
        "sha256": {x: sha256(a.out + x) for x in (".bed", ".bim", ".fam")},
    }
    if a.report:
        json.dump(rep, open(a.report, "w"), indent=1)
    print(json.dumps(rep, indent=1))
    if mismatch:
        raise SystemExit("the real panel does not match its haplotypes")


if __name__ == "__main__":
    main()
