#!/usr/bin/env python3
"""Make the bundled test data and the list of cases of the answer key (tests/data, tests/cases.tsv).

    make_cases.py [TESTS_DIR]            (default: ../../tests, next to this script's repository)

Needs numpy only and simulate.py (this folder). Everything is seeded; the numpy version used is written
to tests/data/MAKE.txt together with the SHA-256 of every file (numpy does not promise its random
stream across versions: the committed files are the key, this script is how they were made).

What it makes
  * a cohort of 3000 people and 240 variants with linkage disequilibrium (simulate.py --ld), the first 500
    of whom are the reference panel; PLINK filesets `panel*` (the panel, and variants of it: missing
    genotypes, monomorphic variants, near-copies of lead variants, few people, two chromosomes,
    damaged files);
  * summary statistics of traits with 0, 1, 2, 3 and 6 independent signals, shared and distinct between
    pairs (regression of the trait on the A1 dosage in the whole cohort), in the 8-column format of PWCoCo
    (SNP A1 A2 A1_freq beta se p n) and, for one trait, with the 9th column (cases);
  * unusual files made from them (NA, '.', empty fields, beta or se of exactly 0 or 1, huge z, CRLF,
    delimiters, headers, number formats ...);
  * tests/cases.tsv: one case per line, id, class, the command line (arguments after the program name,
    files named relative to tests/data), the files to copy into the run directory first, and a note.
"""
import hashlib
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(HERE, "..", "..", "tests"))
DATA = os.path.join(TESTS, "data")
os.makedirs(DATA, exist_ok=True)
SEED = 20261214
rng = np.random.default_rng(SEED)
N_COHORT, M, N_PANEL = 3000, 240, 500
ALLELES = [("A", "G"), ("C", "T"), ("A", "C"), ("G", "T"), ("A", "T"), ("C", "G")]


# ---------------------------------------------------------------------------- PLINK files
def write_plink(prefix, G, bim, fam_n=None):
    """G: samples x variants, dosage of A1 (0, 1, 2) or nan for missing. bim: list of (chr, name, bp, a1, a2)."""
    n, m = G.shape
    code = np.full(G.shape, 1, dtype=np.uint8)               # missing
    code[G == 2] = 0
    code[G == 1] = 2
    code[G == 0] = 3
    pad = (-n) % 4
    if pad:
        code = np.concatenate([code, np.zeros((pad, m), dtype=np.uint8)], axis=0)
    c = code.T                                              # variants x samples
    packed = (c[:, 0::4] | (c[:, 1::4] << 2) | (c[:, 2::4] << 4) | (c[:, 3::4] << 6)).astype(np.uint8)
    with open(prefix + ".bed", "wb") as f:
        f.write(bytes([0x6C, 0x1B, 0x01]))
        f.write(packed.tobytes())
    with open(prefix + ".bim", "w") as f:
        for ch, name, bp, a1, a2 in bim:
            f.write(f"{ch}\t{name}\t0\t{bp}\t{a1}\t{a2}\n")
    with open(prefix + ".fam", "w") as f:
        for i in range(fam_n or n):
            f.write(f"f{i + 1}\ti{i + 1}\t0\t0\t{1 + i % 2}\t-9\n")


def read_bed_dosage(prefix, n, m):
    width = (n + 3) // 4
    raw = np.fromfile(prefix + ".bed", dtype=np.uint8, offset=3).reshape(m, width)
    code = np.stack([(raw >> s) & 3 for s in (0, 2, 4, 6)], axis=2).reshape(m, 4 * width)[:, :n]
    return np.array([2.0, np.nan, 1.0, 0.0])[code].T


# ---------------------------------------------------------------------------- the cohort
work = tempfile.mkdtemp(prefix="pwcoco_cohort_")
subprocess.run([sys.executable, os.path.join(HERE, "simulate.py"), "--n", str(N_COHORT), "--m", str(M), "--k", "1", "--fst", "0.01",
                "--admixed", "0", "--related", "0", "--duplicates", "0", "--ld", "0.98", "--founders", "200", "--spacing", "1000",
                "--seed", str(SEED), "--out", os.path.join(work, "cohort")], check=True, stdout=subprocess.DEVNULL)
G0 = read_bed_dosage(os.path.join(work, "cohort"), N_COHORT, M)             # 3000 x 160, A1 count
shutil.copy(os.path.join(work, "cohort.sim.txt"), os.path.join(DATA, "simulate.txt"))
shutil.rmtree(work)
freq0 = G0.mean(axis=0) / 2
bp = lambda i: 100000 + 1000 * i
names = [f"snp{i + 1}" for i in range(M)]
al = [ALLELES[i] for i in rng.integers(0, len(ALLELES), M)]
for i in range(6):                                                           # make sure every kind is among the first variants
    al[i] = ALLELES[i]

# five extra variants (161 to 165): in the cohort independent of everything, in the panel near-copies of
# lead variants (summary statistics that do not fit the panel's LD, as with a mismatched reference)
EXTRA = 5
extra_cols = np.stack([(rng.random(N_COHORT) < 0.3).astype(float) + (rng.random(N_COHORT) < 0.3) for _ in range(EXTRA)], axis=1)
G0x = np.concatenate([G0, extra_cols], axis=1)                              # cohort with the extras
names_x = names + [f"snp{i + 1}" for i in range(M, M + EXTRA)]
al_x = al + [ALLELES[2]] * EXTRA

# lead variants: common, nearly independent of each other
std = G0.std(axis=0)
order = [i for i in rng.permutation(M) if 0.15 < freq0[i] < 0.5 and std[i] > 0]
leads = []
for i in order:
    if all(np.corrcoef(G0[:, i], G0[:, j])[0, 1] ** 2 < 0.15 for j in leads):
        leads.append(i)
    if len(leads) == 8:
        break
assert len(leads) == 8, leads
L = leads


# ---------------------------------------------------------------------------- traits and statistics
def trait(causal, seed, binary=False, cohort=None):
    """causal: list of (column of the cohort, share of the variance explained). Returns y (N,)."""
    r = np.random.default_rng([SEED, seed])
    X = cohort if cohort is not None else G0x
    y = np.zeros(N_COHORT)
    tot = 0.0
    for j, r2 in causal:
        x = X[:, j]
        y += math.sqrt(r2) * (x - x.mean()) / x.std() * (1 if (j + seed) % 3 else -1)
        tot += r2
    y += r.standard_normal(N_COHORT) * math.sqrt(1 - tot)
    if binary:
        y = (y > np.quantile(y, 0.7)).astype(float)
    return y


def stats(X, y):
    """Regression of y on every column of X: beta, se, A1 frequency, n (X without missing)."""
    n = len(y)
    xm = X.mean(axis=0)
    xc = X - xm
    sxx = (xc * xc).sum(axis=0)
    yc = y - y.mean()
    sxy = xc.T @ yc
    beta = sxy / sxx
    rss = (yc @ yc) - beta * beta * sxx
    se = np.sqrt(rss / (n - 2) / sxx)
    return beta, se, xm / 2, n


def pval_text(z):
    p = math.erfc(abs(z) / math.sqrt(2))
    return f"{p:.6g}" if p >= 1e-300 else "0"


HEADER8 = "SNP\tA1\tA2\tA1_freq\tbeta\tse\tp\tn"
HEADER9 = HEADER8 + "\tcases"


def table(y, X=None, nm=None, alleles=None, cases=None):
    X = G0 if X is None else X
    nm = names if nm is None else nm
    alleles = al if alleles is None else alleles
    beta, se, fq, n = stats(X, y)
    rows = []
    for i in range(X.shape[1]):
        r = [nm[i], alleles[i][0], alleles[i][1], f"{fq[i]:.6g}", f"{beta[i]:.6g}", f"{se[i]:.6g}", pval_text(beta[i] / se[i]), str(n)]
        if cases is not None:
            r.append(str(cases))
        rows.append(r)
    return rows


def put(name, rows, header=HEADER8, sep="\t", eol="\n", final_eol=True):
    text = eol.join([header.replace("\t", sep)] + [sep.join(r) for r in rows]) + (eol if final_eol else "")
    with open(os.path.join(DATA, name), "w", newline="") as f:
        f.write(text)
    return text


R = 0.03
T = {}
T["t0"] = trait([], 1)
T["t1a"] = trait([(L[0], R)], 2)
T["t1b"] = trait([(L[0], R)], 3)
T["t1c"] = trait([(L[1], R)], 4)
T["t2a"] = trait([(L[0], R), (L[1], R)], 5)
T["t2b"] = trait([(L[0], R), (L[2], R)], 6)
T["t2c"] = trait([(L[2], R), (L[3], R)], 7)
T["t3a"] = trait([(L[0], R), (L[1], R), (L[2], R)], 8)
T["t3b"] = trait([(L[0], R), (L[1], R), (L[3], R)], 9)
T["t6a"] = trait([(L[i], 0.02) for i in range(6)], 10)
T["t6b"] = trait([(L[i], 0.02) for i in (1, 2, 3, 4, 5, 6)], 11)
T["tweak"] = trait([(L[0], 0.004)], 12)
T["thuge"] = trait([(L[0], 0.35), (L[1], 0.2), (L[2], 0.15)], 13)
T["thuge2"] = trait([(L[0], 0.35), (L[1], 0.2), (L[3], 0.15)], 14)
T["t2a_cc"] = trait([(L[0], R), (L[1], R)], 15, binary=True)
# traits on the variants that the panel shows as near-copies of lead variants (columns M .. M+4 of the cohort with extras)
T["tcoll"] = trait([(L[0], R), (M, R), (M + 1, R), (M + 2, 0.02), (M + 3, 0.02), (M + 4, 0.02), (L[1], R)], 16)
T["tcoll2"] = trait([(L[0], R), (L[1], R)], 17)

for k, y in T.items():
    cc = int(y.sum()) if k.endswith("_cc") else None
    put(f"gwas_{k}.txt", table(y, cases=cc), header=HEADER9 if cc else HEADER8)
for k in ("tcoll", "tcoll2"):
    put(f"gwas_{k}_x.txt", table(T[k], X=G0x, nm=names_x, alleles=al_x))
put("gwas_t2a_x.txt", table(T["t2a"], X=G0x, nm=names_x, alleles=al_x))
put("gwas_t2b_x.txt", table(T["t2b"], X=G0x, nm=names_x, alleles=al_x))

# ---------------------------------------------------------------------------- panels
Gp = G0x[:N_PANEL].copy()                                                    # panel genotypes incl. the 5 extra columns
Gp[:, M:M + EXTRA] = 0                                                        # replaced below
for k, rate in enumerate((0.0, 0.02, 0.05, 0.1, 0.2)):                       # near-copies of lead variants
    src = L[0] if k < 3 else L[1]
    col = G0[:N_PANEL, src].copy()
    flip = rng.random(N_PANEL) < rate
    col[flip] = rng.integers(0, 3, int(flip.sum()))
    Gp[:, M + k] = col
bimx = [("1", names_x[i], bp(i), al_x[i][0], al_x[i][1]) for i in range(M + EXTRA)]
bim = bimx[:M]
base = Gp[:, :M].copy()
# panel variants whose A1 count sits exactly at the default --maf of 0.1 (500 people, 1000 alleles)
for j, cnt in ((60, 100), (61, 101), (62, 99), (63, 900), (64, 899), (65, 901)):
    col = np.zeros(N_PANEL)
    idx = rng.permutation(N_PANEL * 2)[:cnt]
    col += np.bincount(idx // 2, minlength=N_PANEL)
    base[:, j] = col
write_plink(os.path.join(DATA, "panel"), base, bim)
write_plink(os.path.join(DATA, "panel_x"), np.concatenate([base, Gp[:, M:]], axis=1), bimx)

miss = base.copy()
miss[rng.random(miss.shape) < 0.05] = np.nan
write_plink(os.path.join(DATA, "panel_miss"), miss, bim)

mono = base.copy()
mono[:, 2] = 2.0                                                              # all hom A1
mono[:, 9] = 0.0                                                              # all hom A2
mono[:, 24] = np.nan                                                          # all missing
mono[:, 39] = 0.0
mono[7, 39] = 1.0                                                             # one carrier
write_plink(os.path.join(DATA, "panel_mono"), mono, bim)

write_plink(os.path.join(DATA, "panel_few"), base[:40], bim)
write_plink(os.path.join(DATA, "panel_n3"), base[:3], bim)
chr2 = [("1" if i < 80 else "2", names[i], bp(i), al[i][0], al[i][1]) for i in range(M)]
write_plink(os.path.join(DATA, "panel_chr2"), base, chr2)
chrx = [("1" if i < 150 else ("X" if i < 155 else "MT"), names[i], bp(i), al[i][0], al[i][1]) for i in range(M)]
write_plink(os.path.join(DATA, "panel_chrx"), base, chrx)
dupn = [list(b) for b in bim]
dupn[30][1] = dupn[20][1]
dupn[31][1] = dupn[21][1]
write_plink(os.path.join(DATA, "panel_dupnames"), base, [tuple(b) for b in dupn])

# damaged files of a panel
for suffix in ("bed", "bim", "fam"):
    shutil.copy(os.path.join(DATA, "panel." + suffix), os.path.join(DATA, "pd." + suffix))
for name in ("trunc", "badmagic", "emptybed", "crlf", "spaces", "bim5", "famshort", "famlong", "nobed", "nobim", "nofam", "bimnoallele", "bimbad"):
    for suffix in ("bed", "bim", "fam"):
        shutil.copy(os.path.join(DATA, "panel." + suffix), os.path.join(DATA, f"panel_{name}.{suffix}"))
bed = open(os.path.join(DATA, "panel.bed"), "rb").read()
open(os.path.join(DATA, "panel_trunc.bed"), "wb").write(bed[:3 + (len(bed) - 3) // 2])
open(os.path.join(DATA, "panel_badmagic.bed"), "wb").write(b"\x6c\x1b\x00" + bed[3:])
open(os.path.join(DATA, "panel_emptybed.bed"), "wb").write(b"")
bimt = open(os.path.join(DATA, "panel.bim")).read()
famt = open(os.path.join(DATA, "panel.fam")).read()
open(os.path.join(DATA, "panel_crlf.bim"), "w", newline="").write(bimt.replace("\n", "\r\n"))
open(os.path.join(DATA, "panel_crlf.fam"), "w", newline="").write(famt.replace("\n", "\r\n"))
open(os.path.join(DATA, "panel_spaces.bim"), "w").write(bimt.replace("\t", " "))
open(os.path.join(DATA, "panel_bim5.bim"), "w").write("".join("\t".join(l.split("\t")[:5]) + "\n" for l in bimt.splitlines()))
open(os.path.join(DATA, "panel_bimnoallele.bim"), "w").write("".join("\t".join(l.split("\t")[:4]) + "\n" for l in bimt.splitlines()))
open(os.path.join(DATA, "panel_bimbad.bim"), "w").write("".join((l.replace("\t", "\tx", 1) if i % 10 == 3 else l) + "\n" for i, l in enumerate(bimt.splitlines())))
open(os.path.join(DATA, "panel_famshort.fam"), "w").write("".join(famt.splitlines(True)[:300]))
open(os.path.join(DATA, "panel_famlong.fam"), "w").write(famt + "".join(f"g{i}\tj{i}\t0\t0\t1\t-9\n" for i in range(200)))
for name, suf in (("nobed", "bed"), ("nobim", "bim"), ("nofam", "fam")):
    os.remove(os.path.join(DATA, f"panel_{name}.{suf}"))
for suffix in ("bed", "bim", "fam"):
    os.remove(os.path.join(DATA, "pd." + suffix))

# ---------------------------------------------------------------------------- summary statistics variants
def rows_of(name):
    lines = open(os.path.join(DATA, name), newline="").read().split("\n")
    return [l.split("\t") for l in lines[1:] if l]


BASE_A, BASE_B = "gwas_t2a.txt", "gwas_t2b.txt"
rowsB = rows_of(BASE_B)
rowsA = rows_of(BASE_A)
lead_rows = [L[0], L[2]]                  # rows of B's signals
other_rows = [5, 6, 7]
for_each = {}


def variant(tag, fn, src=BASE_B, header=HEADER8, **kw):
    rows = [list(r) for r in rows_of(src)]
    out = fn(rows)
    rows = out if out is not None else rows
    put(f"{tag}.txt", rows, header=header, **kw)


def setf(rows, idx, col, val):
    for i in idx:
        rows[i][col] = val


COL = {"SNP": 0, "A1": 1, "A2": 2, "freq": 3, "beta": 4, "se": 5, "p": 6, "n": 7}
T3 = lead_rows[:1] + other_rows                                             # one lead and three others

# missing and special values, one field at a time
for field in ("freq", "beta", "se", "p", "n", "A1", "A2", "SNP"):
    for tok in ("NA", ".", ""):
        tag = f"in_{field}_{ {'NA': 'na', '.': 'dot', '': 'empty'}[tok] }"
        variant(tag, lambda r, f=field, t=tok: setf(r, T3, COL[f], t))
for field in ("freq", "beta", "se", "n"):
    for tag, tok in (("e400", "1e-400"), ("big400", "1e400"), ("inf", "inf"), ("nan", "nan"), ("hex", "0x1p3"), ("d", "1d5"),
                     ("neg0", "-0"), ("plus", "+0.1"), ("sp", " 0.1"), ("trail", "0.1x"), ("comma", "0,1"), ("minus", "-"), ("dotonly", "0.")):
        if tag in ("comma",):
            continue
        variant(f"num_{field}_{tag}", lambda r, f=field, t=tok: setf(r, T3, COL[f], t))
    variant(f"num_{field}_ok", lambda r, f=field: None)
# exact values
variant("val_beta1", lambda r: setf(r, T3, COL["beta"], "1"))
variant("val_beta1_float", lambda r: setf(r, T3, COL["beta"], "1.0"))
variant("val_beta0", lambda r: setf(r, T3, COL["beta"], "0"))
variant("val_se1", lambda r: setf(r, T3, COL["se"], "1"))
variant("val_se0", lambda r: setf(r, T3, COL["se"], "0"))
variant("val_senegative", lambda r: [x.__setitem__(5, "-" + x[5]) if i in T3 else None for i, x in enumerate(r)] and None)
variant("val_sensmall", lambda r: setf(r, T3, COL["se"], "1e-30"))
variant("val_p0", lambda r: setf(r, T3, COL["p"], "0"))
variant("val_pbad", lambda r: setf(r, T3, COL["p"], "abc"))
variant("val_freq0", lambda r: setf(r, T3, COL["freq"], "0"))
variant("val_freq1", lambda r: setf(r, T3, COL["freq"], "1"))
variant("val_freq_gt1", lambda r: setf(r, T3, COL["freq"], "1.5"))
variant("val_freq_neg", lambda r: setf(r, T3, COL["freq"], "-0.2"))
variant("val_n1", lambda r: setf(r, T3, COL["n"], "1"))
variant("val_n0", lambda r: setf(r, T3, COL["n"], "0"))
variant("val_n2", lambda r: setf(r, T3, COL["n"], "2"))
variant("val_nneg", lambda r: setf(r, T3, COL["n"], "-100"))
variant("val_nfloat", lambda r: setf(r, T3, COL["n"], "2999.5"))
variant("val_nvary", lambda r: [x.__setitem__(7, str(2500 + 7 * i)) for i, x in enumerate(r)] and None)
variant("val_nsmall", lambda r: [x.__setitem__(7, "30") for x in r] and None)
variant("val_lower", lambda r: [(x.__setitem__(1, x[1].lower()), x.__setitem__(2, x[2].lower())) for x in r] and None)
# huge z: computed p underflows to 0 (several tied)
def huge(rows):
    for j in (L[0], L[2]):
        rows[j][COL["se"]] = "0.001"
        rows[j][COL["beta"]] = "0.06"
variant("val_hugez", huge)
def huge3(rows):
    for j, b in ((L[0], 0.060), (L[2], 0.055), (L[1], 0.050), (L[3], 0.045)):
        rows[j][COL["se"]] = "0.001"
        rows[j][COL["beta"]] = repr(b)
variant("val_hugez4", huge3)
variant("val_hugez4_a", huge3, src=BASE_A)
variant("val_betaneg_huge", lambda r: (setf(r, [L[0]], COL["se"], "0.001"), setf(r, [L[0]], COL["beta"], "-0.07")) and None)
variant("val_tinyz", lambda r: [(x.__setitem__(4, "1e-12"), x.__setitem__(5, "0.05")) for x in r] and None)

# duplicates
variant("dup_rows_same", lambda r: r + [list(r[i]) for i in (3, L[0], 9)])
variant("dup_rows_other", lambda r: r + [r[i][:4] + ["0.001", "0.9"] + r[i][6:] for i in (L[0], L[2], 8)])
variant("dup_first_wins", lambda r: [r[L[0]][:4] + ["0.0123", "0.5"] + r[L[0]][6:]] + r)
variant("dup_lead_dup_a1", lambda r: [x.__setitem__(1, x[2]) if i % 9 == 0 else None for i, x in enumerate(r)] and None)

# text formats of the whole file
txt = open(os.path.join(DATA, BASE_B), newline="").read()
def text(tag, s):
    with open(os.path.join(DATA, tag + ".txt"), "w", newline="") as f:
        f.write(s)
text("fmt_crlf", txt.replace("\n", "\r\n"))
text("fmt_cr_only", txt.replace("\n", "\r"))
text("fmt_comma", txt.replace("\t", ","))
text("fmt_space", txt.replace("\t", " "))
text("fmt_two_spaces", txt.replace("\t", "  "))
text("fmt_tab_space", txt.replace("\t", "\t "))
text("fmt_semicolon", txt.replace("\t", ";"))
lines = txt.split("\n")
mixed = [lines[0]] + [(l.replace("\t", ",") if i % 3 == 1 else l.replace("\t", " ") if i % 3 == 2 else l) for i, l in enumerate(lines[1:])]
text("fmt_mixed", "\n".join(mixed))
text("fmt_noheader", "\n".join(lines[1:]))
text("fmt_header_mid", "\n".join(lines[:60] + [lines[0]] + lines[60:]))
text("fmt_header_twice", lines[0] + "\n" + "\n".join(lines))
text("fmt_header_lower", "\n".join(["snp\ta1\ta2\ta1_freq\tbeta\tse\tp\tn"] + lines[1:]))
text("fmt_header_other", "\n".join(["rsid\tea\toa\teaf\tb\tstderr\tpval\tN"] + lines[1:]))
text("fmt_header_snp_elsewhere", "\n".join(["id\tA1\tA2\tA1_freq\tbeta\tse\tp\tSnp"] + lines[1:]))
text("fmt_no_final_newline", txt.rstrip("\n"))
text("fmt_blank_end", txt + "\n\n\n")
text("fmt_blank_mid", "\n".join(lines[:40] + [""] + lines[40:]))
text("fmt_blank_spaces_line", "\n".join(lines[:40] + ["   "] + lines[40:]))
text("fmt_empty", "")
text("fmt_header_only", lines[0] + "\n")
text("fmt_one_row", lines[0] + "\n" + lines[1 + L[0]] + "\n")
text("fmt_two_rows", lines[0] + "\n" + lines[1 + L[0]] + "\n" + lines[1 + L[2]] + "\n")
text("fmt_extra_cols", "\n".join([lines[0] + "\tx\ty\tz"] + [l + "\tfoo\t1\t2" for l in lines[1:] if l]) + "\n")
text("fmt_nine_cols_all", "\n".join([HEADER9] + [l + "\t900" for l in lines[1:] if l]) + "\n")
text("fmt_nine_cols_some", "\n".join([lines[0]] + [l + ("\t900" if i % 17 == 0 else "") for i, l in enumerate(lines[1:]) if l]) + "\n")
text("fmt_nine_cols_zero", "\n".join([HEADER9] + [l + "\t0" for l in lines[1:] if l]) + "\n")
text("fmt_nine_cols_gtn", "\n".join([HEADER9] + [l + "\t99999" for l in lines[1:] if l]) + "\n")
text("fmt_7cols", "\n".join(["\t".join(l.split("\t")[:7]) for l in lines if l]) + "\n")
text("fmt_6cols", "\n".join(["\t".join(l.split("\t")[:6]) for l in lines if l]) + "\n")
text("fmt_4cols", "\n".join(["\t".join(l.split("\t")[:4]) for l in lines if l]) + "\n")
text("fmt_one_col", "\n".join([l.split("\t")[0] for l in lines if l]) + "\n")
text("fmt_no_delim_line", "\n".join(lines[:30] + ["nodelimiterhere"] + lines[30:]))
text("fmt_garbage", "this is not\x00 a table\n" * 5)
text("fmt_utf8_bom", "﻿" + txt)
text("fmt_trailing_tab", "\n".join(l + "\t" for l in lines if l) + "\n")
text("fmt_leading_tab", "\n".join("\t" + l for l in lines if l) + "\n")
text("fmt_quoted", "\n".join('"' + l.replace("\t", '"\t"') + '"' for l in lines if l) + "\n")
text("fmt_upper_alleles_mixed", "\n".join(lines[:1] + [l.replace("\tA\t", "\ta\t") for l in lines[1:]]))
text("fmt_sci_notation", "\n".join(lines[:1] + [
    "\t".join([f[0], f[1], f[2], f[3], "%.6e" % float(f[4]), "%.6e" % float(f[5]), f[6], f[7]]) if len(f) == 8 else l
    for l in lines[1:] for f in [l.split("\t")]]))
text("fmt_long_names", "\n".join(lines[:1] + [("x" * 300 + l) if i == 5 else l for i, l in enumerate(lines[1:])]))

# alleles and frequencies against the panel
pa = lambda i: (al[i][0], al[i][1])
def flip_rows(rows, idx):
    for i in idx:
        r = rows[i]
        r[1], r[2] = r[2], r[1]
        r[4] = repr(-float(r[4])) if not r[4].startswith("-") else r[4][1:]
        r[3] = "%.6g" % (1 - float(r[3]))
for tag, src in (("a", BASE_A), ("b", BASE_B)):
    variant(f"al_flip_some_{tag}", lambda r: flip_rows(r, range(0, M, 4)), src=src)
    variant(f"al_flip_all_{tag}", lambda r: flip_rows(r, range(M)), src=src)
    variant(f"al_flip_leads_{tag}", lambda r: flip_rows(r, L[:4]), src=src)
variant("al_swap_only", lambda r: [x.__setitem__(1, x[2]) or x.__setitem__(2, x[1]) for x in r[:0]] and None)
def swap_wrong(rows):                                                         # alleles swapped, beta and freq not
    for i in range(0, M, 5):
        rows[i][1], rows[i][2] = rows[i][2], rows[i][1]
variant("al_swap_no_beta", swap_wrong)
def mismatch(rows):
    for i in range(0, M, 6):
        rows[i][1], rows[i][2] = "T" if al[i][0] != "T" else "G", "C" if al[i][1] != "C" else "A"
variant("al_mismatch", mismatch)
def mismatch1(rows):
    for i in range(0, M, 7):
        rows[i][1] = "T" if al[i][0] != "T" else "G"
variant("al_mismatch_one", mismatch1)
def strand(rows):                                                             # the other strand's letters
    comp = {"A": "T", "T": "A", "C": "G", "G": "C"}
    for i in range(0, M, 3):
        rows[i][1], rows[i][2] = comp[rows[i][1]], comp[rows[i][2]]
variant("al_strand_flip", strand)
variant("al_indel", lambda r: [x.__setitem__(1, "AT") or x.__setitem__(2, "A") for i, x in enumerate(r) if i % 11 == 0] and None)
variant("al_same", lambda r: [x.__setitem__(2, x[1]) for i, x in enumerate(r) if i % 11 == 0] and None)
variant("al_multi", lambda r: [x.__setitem__(1, "A,G") for i, x in enumerate(r) if i % 11 == 0] and None)
variant("al_numeric", lambda r: [x.__setitem__(1, "1") or x.__setitem__(2, "2") for i, x in enumerate(r) if i % 11 == 0] and None)
variant("al_missing_a2", lambda r: [x.__setitem__(2, "") for i, x in enumerate(r) if i % 11 == 0] and None)

def shift_freq(rows, deltas, sign=1):
    for k, d in enumerate(deltas):
        i = 10 + k
        pf = float(base[:, i].mean() / 2)
        rows[i][3] = repr(min(max(pf + sign * d, 0.0), 1.0)) if False else "%.10g" % (pf + sign * d if pf + sign * d <= 1 else pf - d)
D = [0.0, 0.05, 0.19, 0.199999, 0.2, 0.200001, 0.21, 0.3, 0.45]
for tag, src in (("a", BASE_A), ("b", BASE_B)):
    variant(f"fq_shift_{tag}", lambda r: shift_freq(r, D), src=src)
    variant(f"fq_shift_many_{tag}", lambda r: [x.__setitem__(3, "%.6g" % min(0.99, abs(float(x[3]) + (0.3 if i % 5 == 0 else 0)))) for i, x in enumerate(r)] and None, src=src)
variant("fq_shift_leads_b", lambda r: [r[j].__setitem__(3, "%.6g" % (0.99 - float(r[j][3]) if float(r[j][3]) > 0.5 else float(r[j][3]) + 0.4)) for j in L[:3]] and None)
variant("fq_all_half", lambda r: [x.__setitem__(3, "0.5") for x in r] and None)
variant("fq_rare", lambda r: [x.__setitem__(3, "0.01") for x in r] and None)

# names
variant("nm_extra_not_in_panel", lambda r: r + [[f"zz{i}", "A", "G", "0.3", "0.01", "0.02", "0.5", "3000"] for i in range(25)])
variant("nm_half_missing", lambda r: [x for i, x in enumerate(r) if i % 2 == 0])
variant("nm_few_common", lambda r: [x for i, x in enumerate(r) if i in (3, 4, 5, L[0])])
variant("nm_none_common", lambda r: [[f"other{i}"] + x[1:] for i, x in enumerate(r)])
variant("nm_one_common", lambda r: [[f"other{i}"] + x[1:] if i != 4 else x for i, x in enumerate(r)])
variant("nm_case", lambda r: [[x[0].upper()] + x[1:] for x in r])
variant("nm_prefix_changed", lambda r: [["rs" + x[0]] + x[1:] for x in r])
variant("nm_sorted_reverse", lambda r: r[::-1])
variant("nm_sorted_random", lambda r: [r[i] for i in np.random.default_rng(3).permutation(len(r))])
variant("nm_space_in_name", lambda r: [[x[0] + " b"] + x[1:] if i % 7 == 0 else x for i, x in enumerate(r)], sep="\t")
variant("nm_numeric", lambda r: [[str(i)] + x[1:] for i, x in enumerate(r)])
variant("nm_in_both_equal", lambda r: None, src=BASE_A)
for tag, keep in (("a_sub", lambda i: i % 3 != 0), ("b_sub", lambda i: i % 3 != 1)):
    variant(f"nm_{tag}", lambda r, k=keep: [x for i, x in enumerate(r) if k(i)], src=BASE_A if tag[0] == "a" else BASE_B)

# data set 2 in the 9-column format with a different case share
put("gwas_t2b_cc.txt", table(T["t2a_cc"], cases=int(T["t2a_cc"].sum())), header=HEADER9)

# a file with several effects where p is far from chi-squared (the stored p is never used)
variant("p_wrong", lambda r: [x.__setitem__(6, "0.5") for x in r] and None)
variant("p_all_zero", lambda r: [x.__setitem__(6, "0") for x in r] and None)
variant("p_empty_col", lambda r: [x.__setitem__(6, "") for x in r] and None)

# phenotypic variance files: a longer table of another trait (the median of Vp from it)
put("pve_full.txt", table(T["t3a"]))
put("pve_small.txt", [r for i, r in enumerate(table(T["t3a"])) if i % 4 == 0])
put("pve_odd.txt", [r for i, r in enumerate(table(T["t3a"])) if i < 31])
put("pve_nan.txt", [r if i % 3 else r[:4] + ["NA"] + r[5:] for i, r in enumerate(table(T["t3a"]))])
put("pve_empty.txt", [])
open(os.path.join(DATA, "pve_notable.txt"), "w").write("nothing here\n")

# an existing result file to append to
with open(os.path.join(DATA, "prior.coloc"), "w") as f:
    f.write("Dataset1\tDataset2\tSNP1\tSNP2\tnsnps\tH0\tH1\tH2\tH3\tH4\tlog_abf_all\n")
    f.write("old1\told2\tunconditioned\tunconditioned\t3\t0.1\t0.2\t0.3\t0.2\t0.2\t1\n")
with open(os.path.join(DATA, "prior_noheader.coloc"), "w") as f:
    f.write("old1\told2\tunconditioned\tunconditioned\t3\t0.1\t0.2\t0.3\t0.2\t0.2\t1\n")
open(os.path.join(DATA, "prior_empty.coloc"), "w").write("")
open(os.path.join(DATA, "prior.included"), "w").write("old content\n")

# folders for folder mode
def mk(dirname, files):
    d = os.path.join(DATA, dirname)
    os.makedirs(d, exist_ok=True)
    for dst, src in files:
        p = os.path.join(d, dst)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copy(os.path.join(DATA, src), p)
mk("fold1_a", [("one.txt", "gwas_t2a.txt")])
mk("fold1_b", [("one.txt", "gwas_t2b.txt")])
mk("fold2_a", [("g1.txt", "gwas_t2a.txt"), ("g2.txt", "gwas_t3a.txt")])
mk("fold3_b", [("e1.txt", "gwas_t2b.txt"), ("e2.txt", "gwas_t3b.txt"), ("e3.txt", "gwas_t1c.txt")])
mk("fold_sub_a", [("g1.txt", "gwas_t2a.txt"), ("sub/g2.txt", "gwas_t3a.txt")])
mk("fold_empty_a", [])
mk("fold_same_a", [("same.txt", "gwas_t2a.txt")])
mk("fold_same_b", [("same.txt", "gwas_t2b.txt")])
mk("fold_early_a", [("h1.txt", "gwas_t1a.txt"), ("h2.txt", "gwas_t2a.txt")])
mk("fold_early_b", [("h1.txt", "gwas_t1b.txt"), ("h2.txt", "gwas_t2b.txt")])
mk("fold_bad_b", [("e1.txt", "gwas_t2b.txt"), ("e2.txt", "fmt_empty.txt")])
os.makedirs(os.path.join(DATA, "fold_empty_a"), exist_ok=True)
open(os.path.join(DATA, "fold_empty_a", ".keep"), "w").write("")
os.remove(os.path.join(DATA, "fold_empty_a", ".keep"))
open(os.path.join(DATA, "fold_empty_a", "KEEP_DIRECTORY_EMPTY"), "w").close()      # git cannot hold an empty folder: the harness removes this file before every run
# lists for the harness: copies instead of links for these directories
open(os.path.join(DATA, "FOLDERS.txt"), "w").write("\n".join(sorted(d for d in os.listdir(DATA) if d.startswith("fold") and os.path.isdir(os.path.join(DATA, d)))) + "\n")

# ---------------------------------------------------------------------------- the cases
CASES = []                      # (id, class, args, prelude, note)
B = "--bfile panel --sum_stats1 {a} --sum_stats2 {b}"
FULL = "--init_h4 100"          # never stop early


def case(cid, cls, args, prelude="", note=""):
    CASES.append((cid, cls, args, prelude, note))


def std(cid, cls, a=BASE_A, b=BASE_B, panel="panel", opts=FULL, prelude="", note=""):
    case(cid, cls, f"--bfile {panel} --sum_stats1 {a} --sum_stats2 {b} {opts}".strip(), prelude, note)


# --- signals: pairs of traits, with and without early stop
PAIRS = [("t0", "t0"), ("t0", "t1a"), ("t1a", "t0"), ("t0", "t3a"), ("t3a", "t0"), ("t1a", "t1b"), ("t1a", "t1c"), ("t1c", "t1a"),
         ("t2a", "t2b"), ("t2b", "t2a"), ("t2a", "t2c"), ("t3a", "t3b"), ("t3b", "t3a"), ("t6a", "t6b"), ("t6b", "t6a"), ("t2a", "t6a"),
         ("t6a", "t2a"), ("t3a", "t3a"), ("t1a", "t3a"), ("t3a", "t1a"), ("tweak", "tweak"), ("tweak", "t2a"), ("thuge", "thuge2"),
         ("thuge", "thuge"), ("t2a", "thuge"), ("t2a_cc", "t2b"), ("t2b", "t2a_cc"), ("t2a_cc", "t2a_cc")]
for a, b in PAIRS:
    std(f"sig_{a}_{b}", "signal", f"gwas_{a}.txt", f"gwas_{b}.txt")
    std(f"sig_{a}_{b}_default", "signal", f"gwas_{a}.txt", f"gwas_{b}.txt", opts="", note="default --init_h4 80: stops at the initial coloc when H4 is high")
for a, b in (("t2a", "t2b"), ("t3a", "t3b"), ("t6a", "t6b"), ("t1a", "t1c"), ("t3a", "t0"), ("t0", "t3a"), ("thuge", "thuge2")):
    std(f"sig_{a}_{b}_condssize", "signal", f"gwas_{a}.txt", f"gwas_{b}.txt", opts=FULL + " --cond_ssize")
    std(f"sig_{a}_{b}_outcond", "signal", f"gwas_{a}.txt", f"gwas_{b}.txt", opts=FULL + " --out_cond")
    std(f"sig_{a}_{b}_verbose", "signal", f"gwas_{a}.txt", f"gwas_{b}.txt", opts=FULL + " --verbose")
    std(f"sig_{a}_{b}_condssize_verbose", "signal", f"gwas_{a}.txt", f"gwas_{b}.txt", opts=FULL + " --cond_ssize --verbose")
std("sig_t6a_t6b_topsnp2", "signal", "gwas_t6a.txt", "gwas_t6b.txt", opts=FULL + " --top_snp 2 --out_cond", note="--top_snp reached")
std("sig_t3a_t3b_topsnp1", "signal", "gwas_t3a.txt", "gwas_t3b.txt", opts=FULL + " --top_snp 1 --out_cond", note="--top_snp 1: one signal each")
std("sig_t6a_t6b_topsnp5", "signal", "gwas_t6a.txt", "gwas_t6b.txt", opts=FULL + " --top_snp 5")
std("sig_t6a_t6b_pc1e12", "signal", "gwas_t6a.txt", "gwas_t6b.txt", opts=FULL + " --p_cutoff 1e-12")
std("sig_t6a_t6b_pc1e-3", "signal", "gwas_t6a.txt", "gwas_t6b.txt", opts=FULL + " --p_cutoff 1e-3 --out_cond")
# collinearity: summary statistics of near-copies (panel_x), see make_cases.py
for pf, a, b in (("panel_x", "gwas_tcoll_x.txt", "gwas_t2b_x.txt"), ("panel_x", "gwas_t2a_x.txt", "gwas_tcoll_x.txt"),
                 ("panel_x", "gwas_tcoll_x.txt", "gwas_tcoll_x.txt"), ("panel_x", "gwas_t2a_x.txt", "gwas_t2b_x.txt"), ("panel_x", "gwas_tcoll2_x.txt", "gwas_tcoll_x.txt")):
    for coll in ("0.9", "0.99", "0.5", "0.1", "0.8", "0.95"):
        std(f"coll_{a[5:-4]}_{b[5:-4]}_c{coll}", "collinear", a, b, panel=pf, opts=f"{FULL} --collinear {coll}" + (" --out_cond" if coll == "0.9" else ""),
            note="near-copies of lead variants in the panel (r2 about 1, .96, .9, .8, .6); the summary statistics see them as independent signals")
for coll in ("0.9", "0.5", "0.99"):
    std(f"coll_tcoll_t0_c{coll}", "collinear", "gwas_tcoll_x.txt", "gwas_t0.txt", panel="panel_x", opts=f"{FULL} --collinear {coll}")
    std(f"coll_t0_tcoll_c{coll}", "collinear", "gwas_t0.txt", "gwas_tcoll_x.txt", panel="panel_x", opts=f"{FULL} --collinear {coll}")
std("coll_no_failure_panel", "collinear", "gwas_tcoll.txt", "gwas_t2b.txt", opts=FULL, note="the summary statistics without the extra variants, on the plain panel")

# --- every option alone, in combination with the base pair (3 signals vs 3 signals, one shared)
BA, BB = "gwas_t3a.txt", "gwas_t3b.txt"
OPT = []
for v in ("1e-3", "1e-5", "5e-8", "1e-10", "1e-30", "1e-100", "0.01", "0.05", "0.5", "1", "0", "-1", "1e-400"):
    OPT.append((f"pcut_{v}", f"--p_cutoff {v}"))
for v in ("1e-3", "1e-12", "0.01"):
    OPT += [(f"pcut1_{v}", f"--p_cutoff1 {v}"), (f"pcut2_{v}", f"--p_cutoff2 {v}")]
OPT += [("pcut1_pcut2", "--p_cutoff1 1e-3 --p_cutoff2 1e-12"), ("pcut2_pcut1", "--p_cutoff2 1e-3 --p_cutoff1 1e-12"),
        ("pcut_then_pcut1", "--p_cutoff 1e-3 --p_cutoff1 1e-12"), ("pcut1_then_pcut", "--p_cutoff1 1e-12 --p_cutoff 1e-3"),
        ("pcut_twice", "--p_cutoff 1e-3 --p_cutoff 1e-12")]
for v in ("1", "2", "3", "5", "10", "10000", "0", "-5", "1e6", "2.5"):
    OPT.append((f"top_{v}", f"--top_snp {v}"))
for v in ("1", "5", "10", "20", "50", "100", "10000", "20000", "0", "-3", "2.5", "1e3"):
    OPT.append((f"ldwin_{v}", f"--ld_window {v}"))
for v in ("0.01", "0.1", "0.3", "0.5", "0.7", "0.9", "0.99", "0", "1", "1.5", "-2", "0.995"):
    OPT.append((f"coll_{v}", f"--collinear {v}"))
for v in ("0", "0.01", "0.05", "0.1", "0.15", "0.2", "0.3", "0.4", "0.5", "0.6", "-1", "0.125", "0.0999", "0.1001"):
    OPT.append((f"maf_{v}", f"--maf {v}"))
for v in ("0", "0.05", "0.2", "0.5", "1", "1.5", "-1"):
    OPT.append((f"freqthr_{v}", f"--freq_threshold {v}"))
for v in ("0", "10", "50", "80", "99", "100", "-5", "150", "1e-3"):
    OPT.append((f"inith4_{v}", f"--init_h4 {v}"))
for v in ("1e-4 1e-4 1e-5", "1e-3 1e-3 1e-4", "1e-2 1e-2 1e-3", "0.5 0.5 0.5", "1 1 1", "0 0 0", "1e-60 1e-60 1e-60", "-1 -1 -1", "2 2 2", "1e-4 1e-5 1e-6", "1e-6 1e-4 1e-4"):
    OPT.append((f"pp_{v.replace(' ', '_')}", f"--coloc_pp {v}"))
for v in ("100", "1000", "3000", "10000", "5", "2", "1", "0", "-1", "30.5"):
    OPT += [(f"n1_{v}", f"--n1 {v}"), (f"n2_{v}", f"--n2 {v}")]
OPT += [("n1_n2", "--n1 500 --n2 800"), ("n1case_100", "--n1_case 100"), ("n2case_100", "--n2_case 100"), ("n1case_n1", "--n1 1000 --n1_case 200"),
        ("n2case_n2", "--n2 1000 --n2_case 400"), ("ncase_all", "--n1 1000 --n1_case 200 --n2 1500 --n2_case 500"), ("n1case_0", "--n1_case 0"),
        ("n1case_big", "--n1 100 --n1_case 5000"), ("n1case_neg", "--n1_case -5")]
for v in ("0.5", "1", "5", "0", "-1", "0.01", "100", "1e-5"):
    OPT += [(f"pve1_{v}", f"--pve1 {v}"), (f"pve2_{v}", f"--pve2 {v}")]
OPT += [("pve_both", "--pve1 2 --pve2 3"), ("pvefile1", "--pve_file1 pve_full.txt"), ("pvefile2", "--pve_file2 pve_full.txt"),
        ("pvefile_both", "--pve_file1 pve_full.txt --pve_file2 pve_small.txt"), ("pvefile_small", "--pve_file1 pve_small.txt"),
        ("pvefile_odd", "--pve_file1 pve_odd.txt"), ("pvefile_nan", "--pve_file1 pve_nan.txt"), ("pvefile_empty", "--pve_file1 pve_empty.txt"),
        ("pvefile_notable", "--pve_file1 pve_notable.txt"), ("pvefile_missing", "--pve_file1 no_such_file.txt"),
        ("pve_and_file", "--pve1 2 --pve_file1 pve_full.txt"), ("pvefile_cc", "--pve_file2 pve_full.txt --n2 1000 --n2_case 300")]
OPT += [("condssize", "--cond_ssize"), ("outcond", "--out_cond"), ("verbose", "--verbose"), ("verbose_outcond", "--verbose --out_cond"),
        ("chr1", "--chr 1"), ("chr2", "--chr 2"), ("chr0", "--chr 0"), ("chr23", "--chr 23"), ("chr24", "--chr 24"), ("chr_neg", "--chr -3"), ("chr_big", "--chr 70000"),
        ("pairwise", "--pairwise"), ("log_named", "--log mylog"), ("out_named", "--out myout"), ("out_named_log_named", "--out myout --log mylog"),
        ("alias1", ""), ("threads_default", ""), ("repeat_maf", "--maf 0.2 --maf 0.05"), ("opts_after", "")]
for cid, o in OPT:
    if cid.startswith(("pcut_", "pcut1_", "pcut2_")) and cid.split("_")[-1] in ("0.01", "0.05", "0.5", "1"):
        o += " --top_snp 3"                    # a p cut-off this high selects dozens of SNPs and the run takes hours at -O0
    if cid in ("alias1", "threads_default", "opts_after"):
        continue
    std(f"opt_{cid}", "option", BA, BB, opts=(FULL + " " + o) if "--init_h4" not in o else o)
# options alone with the default --init_h4 on a pair that does not stop
std("opt_defaults_only", "option", BA, BB, opts="")
case("opt_phen_aliases", "option", f"--bfile panel --phen1_file {BA} --phen2_file {BB} {FULL}")
case("opt_arg_order_1", "option", f"{FULL} --sum_stats2 {BB} --sum_stats1 {BA} --bfile panel")
case("opt_bfile_suffix", "option", f"--bfile panel.bfile --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", note="'.bfile' is stripped only when 6 characters are compared with 5 (never true)")
case("opt_bfile_ends_bed", "option", f"--bfile panel.bed --sum_stats1 {BA} --sum_stats2 {BB} {FULL}")
case("opt_bfile_dot_slash", "option", f"--bfile ./panel --sum_stats1 ./{BA} --sum_stats2 ./{BB} {FULL}")
case("opt_log_nested", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --log sub_dir_missing/lg", note="log in a folder that does not exist: the original falls back to pwcoco_log.txt")
case("opt_out_nested", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --out sub_dir_missing/res", note="output in a folder that does not exist")
case("opt_out_append", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", "prior.coloc:res.coloc", "an earlier res.coloc with a header")
case("opt_out_append_noheader", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", "prior_noheader.coloc:res.coloc", "an earlier res.coloc without a header")
case("opt_out_append_empty", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", "prior_empty.coloc:res.coloc", "an earlier empty res.coloc")
case("opt_out_included_exists", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", f"prior.included:res.{BA}.included", "an earlier .included file is overwritten")
case("opt_out_append_early_stop", "option", f"--bfile panel --sum_stats1 gwas_t1a.txt --sum_stats2 gwas_t1b.txt", "prior.coloc:res.coloc", "early stop: the initial coloc row is appended")
case("opt_log_exists", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", "prior.included:log.txt", "an earlier log.txt: the log is appended to")
case("opt_out_empty", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --out ''")
case("opt_log_empty", "option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --log ''")
for t in ("1", "2", "3", "4", "8", "16"):
    case(f"threads_{t}", "threads", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --threads {t}", note="as given (also at 1 and 8 in every other case)")
for t in ("0", "-1", "abc", "1.5", "1000", ""):
    case(f"threads_odd_{t or 'empty'}", "threads", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --threads {t}".strip())
case("threads_default_no_option", "threads", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL}", note="no --threads: default 8; run exactly as given")

# --- combinations
cr = random.Random(SEED)
combo_pool = ["--p_cutoff 1e-10", "--p_cutoff1 1e-6", "--p_cutoff2 1e-12", "--top_snp 2", "--top_snp 4", "--ld_window 30", "--ld_window 80", "--collinear 0.5", "--collinear 0.99",
              "--maf 0.05", "--maf 0.2", "--freq_threshold 0.1", "--coloc_pp 1e-3 1e-3 1e-4", "--n1 1000", "--n2 2000", "--pve1 2", "--pve2 3", "--cond_ssize", "--out_cond",
              "--verbose", "--chr 1", "--init_h4 50", "--init_h4 95", "--threads 3"]
for k in range(40):
    opts = cr.sample(combo_pool, cr.choice([2, 3, 4, 5]))
    pair = cr.choice([("gwas_t3a.txt", "gwas_t3b.txt"), ("gwas_t6a.txt", "gwas_t6b.txt"), ("gwas_t2a.txt", "gwas_t2b.txt"), ("gwas_t3a.txt", "gwas_t0.txt"), ("gwas_t0.txt", "gwas_t2a.txt")])
    pf = cr.choice(["panel", "panel", "panel_miss", "panel_chr2"])
    o = " ".join(opts)
    if "--init_h4" not in o:
        o = FULL + " " + o
    std(f"combo_{k:02d}", "combination", pair[0], pair[1], panel=pf, opts=o)
std("combo_everything", "combination", "gwas_t3a.txt", "gwas_t3b_cc.txt" if False else "gwas_t3b.txt",
    opts="--init_h4 100 --p_cutoff1 1e-6 --p_cutoff2 1e-8 --top_snp 3 --ld_window 100 --collinear 0.8 --maf 0.05 --freq_threshold 0.15 --coloc_pp 1e-3 1e-3 1e-4 --n1 2000 --n2 2500 --pve1 2 --pve2 2.5 --cond_ssize --verbose --chr 1 --log lg --out o2")

# --- signals/inputs on the other side and with a different panel
for tag in ("flip_some", "flip_all", "flip_leads"):
    std(f"al_{tag}_b", "alleles", BA, f"al_{tag}_b.txt")
    std(f"al_{tag}_a", "alleles", f"al_{tag}_a.txt", BB)
    std(f"al_{tag}_both", "alleles", f"al_{tag}_a.txt", f"al_{tag}_b.txt", note="both flipped: the second match overwrites ref_A (bug 2), --out_cond shows it", opts=FULL + " --out_cond")
std("al_flip_b_outcond", "alleles", BA, "al_flip_some_b.txt", opts=FULL + " --out_cond")
std("al_flip_a_outcond", "alleles", "al_flip_some_a.txt", BB, opts=FULL + " --out_cond")
std("al_flip_a_b_differ_outcond", "alleles", "al_flip_some_a.txt", "al_flip_leads_b.txt", opts=FULL + " --out_cond", note="bug 2: the .cojo refA column and LD r of data set 1 follow data set 2's alleles")
for tag in ("swap_no_beta", "mismatch", "mismatch_one", "strand_flip", "indel", "same", "multi", "numeric", "missing_a2"):
    std(f"al_{tag}", "alleles", BA, f"al_{tag}.txt", opts=FULL + " --out_cond")
    std(f"al_{tag}_a", "alleles", f"al_{tag}.txt".replace("al_", "al_"), BB, opts=FULL) if False else None
for tag in ("fq_shift_a", "fq_shift_b", "fq_shift_many_a", "fq_shift_many_b"):
    side_a = tag.endswith("_a")
    a, b = (f"{tag}.txt", BB) if side_a else (BA, f"{tag}.txt")
    for thr in ("0.2", "0.1", "0.3", "0.19", "0", "1"):
        std(f"{tag}_thr{thr}", "frequency", a, b, opts=f"{FULL} --freq_threshold {thr}" + (" --verbose" if thr in ("0.2", "0.19") else ""))
    std(f"{tag}_default", "frequency", a, b, opts=FULL)
std("fq_shift_leads_b_default", "frequency", BA, "fq_shift_leads_b.txt", opts=FULL)
std("fq_shift_leads_b_verbose", "frequency", BA, "fq_shift_leads_b.txt", opts=FULL + " --verbose")
std("fq_all_half", "frequency", BA, "fq_all_half.txt", opts=FULL)
std("fq_all_half_a", "frequency", "fq_all_half.txt", BB, opts=FULL + " --verbose")
std("fq_rare", "frequency", BA, "fq_rare.txt", opts=FULL + " --maf 0.01")
for mv in ("0.1", "0.099", "0.101", "0.9", "0.0999"):
    std(f"maf_edge_{mv}", "frequency", BA, BB, opts=f"{FULL} --maf {mv}", note="panel variants 61 to 66 have A1 counts 100, 101, 99, 900, 899, 901 of 1000")

# panels
for pf in ("panel_miss", "panel_mono", "panel_x", "panel_few", "panel_n3", "panel_chr2", "panel_chrx", "panel_dupnames", "panel_crlf", "panel_spaces", "panel_famlong"):
    std(f"panel_{pf[6:] or 'x'}_pair", "panel", BA, BB, panel=pf, opts=FULL + " --out_cond")
    std(f"panel_{pf[6:] or 'x'}_pair_small_sig", "panel", "gwas_t1a.txt", "gwas_t1c.txt", panel=pf, opts=FULL)
for pf in ("panel_chr2", "panel_chrx"):
    for c in ("1", "2", "23", "24"):
        std(f"panel_{pf[6:]}_chr{c}", "panel", BA, BB, panel=pf, opts=f"{FULL} --chr {c}")
    std(f"panel_{pf[6:]}_chr1_maf", "panel", BA, BB, panel=pf, opts=f"{FULL} --chr 1 --maf 0.2")
std("panel_miss_maf0", "panel", BA, BB, panel="panel_miss", opts=FULL + " --maf 0")
std("panel_mono_maf0", "panel", BA, BB, panel="panel_mono", opts=FULL + " --maf 0 --out_cond", note="monomorphic variants kept: maf 0 drops f <= 0")
std("panel_mono_maf0_outcond_verbose", "panel", BA, BB, panel="panel_mono", opts=FULL + " --maf 0 --verbose")
std("panel_few_maf0", "panel", BA, BB, panel="panel_few", opts=FULL + " --maf 0")
for pf in ("panel_trunc", "panel_badmagic", "panel_emptybed", "panel_bim5", "panel_bimnoallele", "panel_bimbad", "panel_famshort", "panel_nobed", "panel_nobim", "panel_nofam", "panel_nothere"):
    std(f"panelbad_{pf[6:]}", "panel_failure", BA, BB, panel=pf, opts=FULL)
    std(f"panelbad_{pf[6:]}_default_h4", "panel_failure", "gwas_t1a.txt", "gwas_t1b.txt", panel=pf, opts="", note="stops at the initial coloc before the panel is read")
std("panelbad_crlf_maf0", "panel", BA, BB, panel="panel_crlf", opts=FULL + " --maf 0")

# damaged summary statistics, each as data set 2 and, for a part, as data set 1
inputs = sorted(f[:-4] for f in os.listdir(DATA) if f[:-4].startswith(("in_", "num_", "val_", "dup_", "fmt_", "nm_", "p_", "al_swap_only")) and f.endswith(".txt"))
for f in inputs:
    if f == "al_swap_only":
        continue
    std(f"inp_{f}_b", "input", BA, f"{f}.txt")
    if (hash(f) if False else sum(map(ord, f))) % 3 == 0 or f.startswith(("fmt_", "val_")):
        std(f"inp_{f}_a", "input", f"{f}.txt", BB)
std("inp_empty_both", "input", "fmt_empty.txt", "fmt_empty.txt")
std("inp_same_file", "input", BA, BA)
std("inp_same_file_default", "input", BA, BA, opts="", note="identical files: initial H4 is high")
std("inp_one_row_both", "input", "fmt_one_row.txt", "fmt_one_row.txt")
std("inp_two_rows_both", "input", "fmt_two_rows.txt", "fmt_two_rows.txt")
std("inp_two_rows_a", "input", "fmt_two_rows.txt", BB)
std("inp_nine_a_eight_b", "input", "gwas_t2a_cc.txt", BB)
std("inp_eight_a_nine_b", "input", BA, "gwas_t2b_cc.txt")
std("inp_nine_both_ncases", "input", "gwas_t2a_cc.txt", "gwas_t2b_cc.txt", opts=FULL + " --n1_case 500 --n2_case 700")
std("inp_nine_both_nn", "input", "gwas_t2a_cc.txt", "gwas_t2b_cc.txt", opts=FULL + " --n1 1000 --n2 1500")
std("inp_nine_n1_case_zero", "input", "fmt_nine_cols_zero.txt", BB)
std("inp_nine_gtn", "input", "fmt_nine_cols_gtn.txt", BB)
std("inp_n1_in_file_and_cmd", "input", BA, BB, opts=FULL + " --n1 1000 --n2 1000", note="N given on the command line and in the file: warning")

# failures: every error path of the options and of the file reading
def fail(cid, args, note=""):
    case(cid, "failure", args, "", note)
fail("f_no_args", "")
fail("f_version", "--version")
fail("f_help", "--help")
fail("f_version_run", f"--version --bfile panel --sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_help_run", f"--help --bfile panel --sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_no_bfile", f"--sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_no_ss1", f"--bfile panel --sum_stats2 {BB}")
fail("f_no_ss2", f"--bfile panel --sum_stats1 {BA}")
fail("f_no_ss", "--bfile panel")
fail("f_ss1_missing", f"--bfile panel --sum_stats1 nothere.txt --sum_stats2 {BB}")
fail("f_ss2_missing", f"--bfile panel --sum_stats1 {BA} --sum_stats2 nothere.txt")
fail("f_ss_both_missing", "--bfile panel --sum_stats1 nothere.txt --sum_stats2 nothere2.txt")
fail("f_ss1_is_dir", f"--bfile panel --sum_stats1 fold1_a --sum_stats2 {BB}")
fail("f_ss2_is_dir", f"--bfile panel --sum_stats1 {BA} --sum_stats2 fold1_b")
fail("f_ss1_dir_ss2_missing", "--bfile panel --sum_stats1 fold1_a --sum_stats2 nothere")
fail("f_bfile_nothing", f"--bfile nothere --sum_stats1 {BA} --sum_stats2 {BB} {FULL}")
fail("f_bfile_nothing_early", "--bfile nothere --sum_stats1 gwas_t1a.txt --sum_stats2 gwas_t1b.txt")
fail("f_bfile_short", f"--bfile ab --sum_stats1 {BA} --sum_stats2 {BB}", "a prefix shorter than 5 characters: substr throws")
fail("f_bfile_4chars", f"--bfile abcd --sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_bfile_5chars", f"--bfile abcde --sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_bfile_empty", f"--bfile '' --sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_bfile_last", f"--sum_stats1 {BA} --sum_stats2 {BB} --bfile")
fail("f_ss1_last", f"--bfile panel --sum_stats2 {BB} --sum_stats1")
fail("f_maf_last", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --maf")
fail("f_out_last", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --out")
fail("f_log_last", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --log")
fail("f_coloc_pp_two", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --coloc_pp 1e-4 1e-4")
fail("f_coloc_pp_text", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --coloc_pp a b c")
fail("f_coloc_pp_one", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --coloc_pp 1e-4")
for o in ("maf", "p_cutoff", "p_cutoff1", "p_cutoff2", "top_snp", "ld_window", "collinear", "freq_threshold", "init_h4", "n1", "n2", "n1_case", "n2_case", "pve1", "pve2", "chr", "threads"):
    fail(f"f_{o}_text", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --{o} abc", "stod/stoi throws std::invalid_argument")
    fail(f"f_{o}_empty", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --{o} ''")
for o in ("p_cutoff", "maf", "n1", "init_h4", "ld_window", "threads", "chr", "top_snp"):
    fail(f"f_{o}_big", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --{o} 1e999", "out of range")
    fail(f"f_{o}_nan", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --{o} nan {FULL}")
    fail(f"f_{o}_inf", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} --{o} inf {FULL}")
fail("f_unknown_option", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --nonsense 3")
fail("f_unknown_flag", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --nonsense")
fail("f_single_dash", f"-bfile panel --sum_stats1 {BA} --sum_stats2 {BB}")
fail("f_equals_form", f"--bfile=panel --sum_stats1={BA} --sum_stats2={BB}")
fail("f_positional", f"panel {BA} {BB}")
fail("f_ss1_ss2_swapped_with_bfile", f"--bfile {BA} --sum_stats1 panel --sum_stats2 {BB}")
fail("f_bfile_is_bed_file", f"--bfile panel.bed --sum_stats1 gwas_t1a.txt --sum_stats2 gwas_t1b.txt")
fail("f_ss_unreadable_dir_mix", f"--bfile panel --sum_stats1 {BA} --sum_stats2 .")
fail("f_ss_dot", "--bfile panel --sum_stats1 . --sum_stats2 .")
fail("f_chr_not_in_panel", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --chr 5", "no variants on the chromosome")
fail("f_maf_removes_all", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --maf 0.5")
fail("f_no_signal_in_both_default", "--bfile panel --sum_stats1 gwas_t0.txt --sum_stats2 gwas_t0.txt", "initial H4 low, no signals: both conditional analyses fail")
fail("f_no_snps_matching_panel", f"--bfile panel --sum_stats1 nm_none_common.txt --sum_stats2 nm_none_common.txt {FULL}")
fail("f_nothing_common_between", f"--bfile panel --sum_stats1 nm_none_common.txt --sum_stats2 {BB} {FULL}")
fail("f_out_unwritable", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --out /proc/nowhere/res")
fail("f_log_unwritable", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --log /proc/nowhere/log")
fail("f_out_is_dir", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --out fold1_a")
fail("f_pve_file_dir", f"--bfile panel --sum_stats1 {BA} --sum_stats2 {BB} {FULL} --pve_file1 fold1_a")

# folder mode
def fold(cid, a, b, opts="", note="", pre=""):
    case(cid, "folder", f"--bfile panel --sum_stats1 {a} --sum_stats2 {b} {FULL} {opts}".strip(), pre, note)
fold("fold_1x1", "fold1_a", "fold1_b", note="one file against one file")
fold("fold_1x1_pairwise", "fold1_a", "fold1_b", "--pairwise")
fold("fold_1x1_outcond", "fold1_a", "fold1_b", "--out_cond")
fold("fold_2x3", "fold2_a", "fold3_b", note="2 files against 3: every file of folder 1 with every file of folder 2")
fold("fold_2x3_pairwise", "fold2_a", "fold3_b", "--pairwise")
fold("fold_2x3_outcond", "fold2_a", "fold3_b", "--out_cond --verbose")
fold("fold_2x3_maf", "fold2_a", "fold3_b", "--maf 0.2")
fold("fold_2x3_condssize", "fold2_a", "fold3_b", "--cond_ssize")
fold("fold_sub", "fold_sub_a", "fold1_b", note="a subdirectory in folder 1: treated as a file entry and read")
fold("fold_sub_pairwise", "fold_sub_a", "fold3_b", "--pairwise")
fold("fold_same_names", "fold_same_a", "fold_same_b", note="same file name in the two folders (names differ by folder)")
fold("fold_same_names_pairwise", "fold_same_a", "fold_same_b", "--pairwise")
fold("fold_same_folder", "fold2_a", "fold2_a", note="a folder against itself")
fold("fold_same_folder_pairwise", "fold2_a", "fold2_a", "--pairwise")
fold("fold_empty_a", "fold_empty_a", "fold3_b", note="an empty folder 1")
fold("fold_empty_b", "fold2_a", "fold_empty_a", note="an empty folder 2")
fold("fold_bad_file_b", "fold1_a", "fold_bad_b", note="one empty file among the files of folder 2")
fold("fold_early_stop_mixed", "fold_early_a", "fold_early_b", note="some pairs stop at the initial coloc (H4 above 80), others do not")
case("fold_early_stop_mixed_default", "folder", "--bfile panel --sum_stats1 fold_early_a --sum_stats2 fold_early_b")
case("fold_early_pairwise_default", "folder", "--bfile panel --sum_stats1 fold_early_a --sum_stats2 fold_early_b --pairwise")
fold("fold_ss1_dir_ss2_file", "fold1_a", BB, note="folder against a file: stops")
fold("fold_ss1_file_ss2_dir", BA, "fold1_b", note="file against a folder: stops")
fold("fold_panel_missing", "fold1_a", "fold1_b", note="")
fold("fold_chr", "fold2_a", "fold3_b", "--chr 1")
fold("fold_append", "fold1_a", "fold1_b", "", "res.coloc from an earlier run is appended to", "prior.coloc:res.coloc")
case("fold_panel_trunc", "folder", "--bfile panel_trunc --sum_stats1 fold1_a --sum_stats2 fold1_b " + FULL)
case("fold_panel_missing_files", "folder", "--bfile nothere --sum_stats1 fold1_a --sum_stats2 fold1_b " + FULL)

# remove cases whose id is repeated
seen, uniq = set(), []
for c in CASES:
    if c[0] in seen:
        continue
    seen.add(c[0])
    uniq.append(c)
CASES = uniq
CASES = [c for c in CASES if c[0] != "fold_panel_missing"]
with open(os.path.join(TESTS, "cases.tsv"), "w") as f:
    f.write("# id\tclass\targuments after the program name (files relative to tests/data)\tfiles copied into the run directory first (src:dst)\tnote\n")
    for cid, cls, args, pre, note in CASES:
        f.write(f"{cid}\t{cls}\t{args}\t{pre}\t{note}\n")

# ---------------------------------------------------------------------------- what was made
with open(os.path.join(DATA, "MAKE.txt"), "w") as f:
    f.write(f"make_cases.py, seed {SEED}, numpy {np.__version__}, lead variants (0-based columns) {L}\n")
    for name in sorted(os.listdir(DATA)):
        p = os.path.join(DATA, name)
        if os.path.isfile(p) and name != "MAKE.txt":
            f.write(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {name}\n")
print(f"{len(CASES)} cases, {len(os.listdir(DATA))} entries in {DATA}")
