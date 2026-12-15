#!/usr/bin/env python3
"""Held-out set for pwcoco_fast, stage 1: the inputs.  Everything is seeded.
   prep.py OUTDIR [DATA]      OUTDIR gets sim/, der/, edge/, pub/ ; DATA is the folder with the public data
   (1000 Genomes EUR panels kg38_eur_chr*, GWAS Catalog harmonised files, eQTL Catalogue files)."""
import os, sys, math, random, subprocess, gzip, shutil, json, glob

OUT = sys.argv[1]
DATA = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("HELD_DATA", "")
HERE = os.path.dirname(os.path.abspath(__file__))
for d in ("sim", "der", "edge", "pub"):
    os.makedirs(f"{OUT}/{d}", exist_ok=True)
HEAD = "SNP\tA1\tA2\tfreq\tb\tse\tp\tN"

def p_text(z):
    p = math.erfc(abs(z) / math.sqrt(2))
    if p >= 1e-300:
        return f"{p:.6g}"
    l10 = (-z * z / 2 + math.log(2 / (abs(z) * math.sqrt(2 * math.pi))) + math.log1p(-1 / (z * z))) / math.log(10)
    e = math.floor(l10)
    return f"{10 ** (l10 - e):.2f}e{e}"

def write_ss(path, rows, delim="\t", header=HEAD, eol="\n", final_eol=True, bom=False):
    txt = ""
    if header is not None:
        txt += header.replace("\t", delim) + eol
    txt += eol.join(delim.join(str(x) for x in r) for r in rows)
    if final_eol and rows:
        txt += eol
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(("﻿" if bom else "") + txt)

def read_ss(path):
    rows = []
    for i, line in enumerate(open(path)):
        if i == 0:
            continue
        rows.append(line.rstrip("\n").split("\t"))
    return rows

# ------------------------------------------------------------------ simulated cohorts
SIMS = {   # name: (settings, seed)
    "S1": "--n 900 --m 1800 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --ld 0.995 --founders 200 --spacing 1500 --traits 6 --causal 5 --h2 0.4 --seed 101",
    "S2": "--n 1200 --m 2400 --k 3 --fst 0.02 --admixed 0.2 --related 0.1 --duplicates 0.002 --ld 0.99 --founders 150 --spacing 1000 --traits 6 --causal 4 --h2 0.35 --seed 202",
    "S3": "--n 700 --m 1500 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --missing 0.02 --ld 0.995 --founders 200 --spacing 2000 --traits 6 --causal 5 --h2 0.4 --seed 303",
    "S4": "--n 1500 --m 2000 --k 2 --fst 0.01 --admixed 0.1 --related 0 --duplicates 0 --ld 0.999 --founders 300 --spacing 500 --traits 6 --causal 3 --h2 0.3 --seed 404",
    "S5": "--n 1000 --m 2000 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --spectrum sequencing --ld 0.99 --founders 200 --spacing 800 --traits 6 --causal 4 --h2 0.4 --seed 505",
    "S6": "--n 300 --m 800 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --ld 0.995 --founders 100 --spacing 3000 --traits 6 --causal 3 --h2 0.5 --seed 606",
    "S7": "--n 800 --m 1500 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --traits 6 --causal 4 --h2 0.4 --seed 707",
    # a second, different panel with the variant names of S1 (genotypes of another seed): the panel does not match the data
    "S1b": "--n 900 --m 1800 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --ld 0.995 --founders 200 --spacing 1500 --seed 111",
    # tiny panels
    "T12": "--n 12 --m 600 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --ld 0.99 --founders 20 --spacing 1500 --seed 121",
    "T40": "--n 40 --m 1800 --k 1 --fst 0.05 --admixed 0 --related 0 --duplicates 0 --ld 0.99 --founders 40 --spacing 1500 --seed 122",
}
for name, st in SIMS.items():
    if os.path.exists(f"{OUT}/sim/{name}.bed"):
        continue
    subprocess.run([sys.executable, f"{HERE}/simulate.py", *st.split(), "--out", f"{OUT}/sim/{name}"], check=True, stdout=subprocess.DEVNULL)

trait = {}   # (cohort, t) -> rows in the standard layout
for name in SIMS:
    for t in range(1, 7):
        src = f"{OUT}/sim/{name}.trait{t}.sumstats.tsv"
        if not os.path.exists(src):
            continue
        rows = []
        for i, line in enumerate(open(src)):
            if i == 0:
                continue
            c = line.rstrip("\n").split("\t")
            rows.append([c[8], c[2], c[3], c[6], c[4], c[5], c[7], c[9]])
        trait[(name, t)] = rows
        write_ss(f"{OUT}/sim/{name}.t{t}.txt", rows)

# ------------------------------------------------------------------ derived data sets
rng = random.Random(20261215)

def num(x):
    try:
        return float(x)
    except ValueError:
        return None

def derive(rows, noise=0.3, nscale=0.8, fnoise=0.01):
    out = []
    for r in rows:
        s, a1, a2, f, b, se, p, n = r
        fb, fse, ff, fn = num(b), num(se), num(f), num(n)
        if None in (fb, fse, ff, fn) or fse <= 0:
            out.append(list(r)); continue
        nb = fb + rng.gauss(0, noise * fse)
        nf = min(0.999, max(0.001, ff + rng.gauss(0, fnoise)))
        out.append([s, a1, a2, f"{nf:.6g}", f"{nb:.6g}", se, p_text(nb / fse), str(max(10, int(fn * nscale)))])
    return out

def flip_some(rows, frac):
    out = []
    for r in rows:
        r = list(r)
        if rng.random() < frac:
            fb, ff = num(r[4]), num(r[3])
            if fb is not None and ff is not None:
                r[1], r[2] = r[2], r[1]; r[3] = f"{1 - ff:.6g}"; r[4] = f"{-fb:.6g}"
        out.append(r)
    return out

def mixed(a, b):
    h = len(a) // 2
    return [list(x) for x in a[:h]] + [list(x) for x in b[h:]]

der = {}
for name in ("S1", "S2", "S3", "S4", "S6", "S7", "S5"):
    for t in (1, 2, 3):
        der[f"{name}.d{t}"] = derive(trait[(name, t)])                    # replicates trait t: colocalises
    der[f"{name}.m12"] = mixed(trait[(name, 1)], trait[(name, 2)])        # signals of trait 1 on the left, of 2 on the right
    der[f"{name}.f1"] = flip_some(trait[(name, 1)], 0.3)                   # alleles the other way round in 30 % of rows
    der[f"{name}.s2"] = rng.sample(trait[(name, 2)], int(0.7 * len(trait[(name, 2)])))   # a 70 % subset in random order
for k, rows in der.items():
    write_ss(f"{OUT}/der/{k}.txt", rows)
# case-control: the 9th column
for name, t in (("S1", 4), ("S2", 4), ("S3", 5), ("S4", 5), ("S7", 4)):
    rows = [r + [str(max(1, int(0.3 * int(float(r[7])))) if num(r[7]) else "NA")] for r in trait[(name, t)]]
    write_ss(f"{OUT}/der/{name}.cc{t}.txt", rows, header=HEAD + "\tN_case")
    rows2 = [r + [str(max(1, int(0.45 * int(float(r[7])))) if num(r[7]) else "NA")] for r in derive(trait[(name, t)])]
    write_ss(f"{OUT}/der/{name}.cc{t}d.txt", rows2, header=HEAD + "\tN_case")
# no N column (for --n1/--n2), other delimiters
for name, t in (("S1", 5), ("S2", 5), ("S3", 6), ("S7", 5)):
    rows = [r[:7] for r in trait[(name, t)]]
    write_ss(f"{OUT}/der/{name}.noN{t}.txt", rows, header="SNP\tA1\tA2\tfreq\tb\tse\tp")
for name, t in (("S1", 6), ("S2", 6), ("S7", 6)):
    write_ss(f"{OUT}/der/{name}.csv{t}.csv", trait[(name, t)], delim=",", header=HEAD.replace("\t", ","))
    write_ss(f"{OUT}/der/{name}.sp{t}.txt", trait[(name, t)], delim=" ", header=HEAD.replace("\t", " "))
# full summary statistics of a region for --pve_file: S1 trait 1 (the data set itself is a subset: the first 60 % of the rows)
write_ss(f"{OUT}/der/S1.t1_sub.txt", trait[("S1", 1)][: int(0.6 * len(trait[("S1", 1)]))])
write_ss(f"{OUT}/der/S2.t1_sub.txt", trait[("S2", 1)][: int(0.6 * len(trait[("S2", 1)]))])

# ------------------------------------------------------------------ edge files (hand-made, from S1)
base = trait[("S1", 1)]
part = trait[("S1", 2)]
E = f"{OUT}/edge"
def edit(rows, fn):
    return [fn(i, list(r)) or r for i, r in enumerate(rows)]
def setcol(col, val, every):
    def f(i, r):
        if i % every == 3:
            r[col] = val
        return r
    return f
def ed(name, rows, **kw):
    write_ss(f"{E}/{name}.txt", rows, **kw)

ed("empty", [], header=None)
ed("header_only", [])
ed("one_row", base[:1])
ed("two_rows", base[:2])
ed("crlf", base, eol="\r\n")
ed("bom", base, bom=True)
ed("no_final_newline", base, final_eol=False)
ed("semicolon", base[:200], delim=";", header=HEAD.replace("\t", ";"))
ed("no_header", base, header=None)
ed("header_lowercase", base, header=HEAD.replace("SNP", "snp"))
ed("header_other_names", base, header="id\teffect\tother\teaf\tbeta\tsd\tpval\tnobs")
ed("na_se", edit(base, setcol(5, "NA", 17)))
ed("na_freq", edit(base, setcol(3, "NA", 23)))
ed("na_beta", edit(base, setcol(4, "NA", 29)))
ed("na_p", edit(base, setcol(6, "NA", 31)))
ed("na_n", edit(base, setcol(7, "NA", 37)))
ed("na_snp", edit(base, setcol(0, "NA", 41)))
ed("dot_values", edit(edit(base, setcol(4, ".", 19)), setcol(7, ".", 43)))
ed("empty_cells", edit(base, setcol(5, "", 13)))
ed("se_zero", edit(base, setcol(5, "0", 11)))
ed("se_one", edit(base, setcol(5, "1", 11)))
ed("beta_one", edit(base, setcol(4, "1", 11)))
ed("p_zero", edit(base, setcol(6, "0", 7)))
ed("p_one_neg", edit(edit(base, setcol(6, "1", 19)), setcol(6, "-0.5", 23)))
ed("p_tiny", edit(edit(base, setcol(6, "3.21e-400", 9)), setcol(6, "1e-320", 14)))
ed("inf_nan_strings", edit(edit(base, setcol(4, "inf", 31)), setcol(5, "nan", 47)))
ed("beta_huge", edit(base, setcol(4, "1e300", 29)))
ed("se_tiny", edit(base, setcol(5, "1e-200", 29)))
ed("freq_zero_one", edit(edit(base, setcol(3, "0", 17)), setcol(3, "1", 19)))
ed("freq_out_of_range", edit(edit(base, setcol(3, "1.5", 17)), setcol(3, "-0.2", 19)))
ed("n_zero_neg", edit(edit(base, setcol(7, "0", 17)), setcol(7, "-5", 19)))
ed("n_one", edit(base, setcol(7, "1", 17)))
ed("n_text", edit(base, setcol(7, "many", 17)))
ed("lowercase_alleles", edit(base, lambda i, r: [r[0], r[1].lower(), r[2].lower()] + r[3:]))
ed("alleles_complement", edit(base, lambda i, r: [r[0], {"A": "T", "C": "G"}[r[1]], {"A": "T", "C": "G"}[r[2]]] + r[3:]))
ed("alleles_swapped_all", edit(base, lambda i, r: [r[0], r[2], r[1], f"{1 - float(r[3]):.6g}", (f"{-float(r[4]):.6g}" if num(r[4]) is not None else r[4])] + r[5:]))
ed("alleles_indel", edit(base, lambda i, r: [r[0], "AT" if i % 9 == 0 else r[1], r[2]] + r[3:]))
ed("alleles_dot", edit(base, lambda i, r: [r[0], "." if i % 9 == 0 else r[1], r[2]] + r[3:]))
ed("alleles_equal", edit(base, lambda i, r: [r[0], "A" if i % 9 == 0 else r[1], "A" if i % 9 == 0 else r[2]] + r[3:]))
ed("snp_unknown", edit(base, lambda i, r: [("x_" + r[0]) if i % 2 == 0 else r[0]] + r[1:]))
ed("snp_all_unknown", edit(base, lambda i, r: ["zz_" + r[0]] + r[1:]))
ed("snp_dups", base + [list(r) for r in base[::6]])
ed("snp_dups_conflict", base + [[r[0], r[1], r[2], r[3], f"{-float(r[4]):.6g}" if num(r[4]) else r[4]] + r[5:] for r in base[::6]])
ed("sorted_by_p", sorted(base, key=lambda r: num(r[6]) if num(r[6]) is not None else 2))
ed("reversed", base[::-1])
ed("snp_long_name", edit(base, lambda i, r: [r[0] + "_" + "x" * 300] + r[1:] if i == 5 else r))
ed("extra_columns", [r + ["1", "2", "3"] for r in base], header=HEAD + "\ta\tb\tc")
ed("ninth_col_some_rows", [r + ["300"] if i % 3 == 0 else r for i, r in enumerate(base)])
ed("ninth_col_zero", [r + ["0"] for r in base], header=HEAD + "\tN_case")
ed("ninth_col_ge_n", [r + [r[7]] for r in base], header=HEAD + "\tN_case")
ed("ninth_col_text", [r + ["cases"] for r in base], header=HEAD + "\tN_case")
ed("fewer_columns", [r[:6] for r in base], header="SNP\tA1\tA2\tfreq\tb\tse")
ed("short_rows", edit(base, lambda i, r: r[:5] if i % 11 == 0 else r))
ed("blank_lines", [[""] if i % 7 == 0 else r for i, r in enumerate(base)])
ed("header_repeated", [HEAD.split("\t") if i % 400 == 399 else r for i, r in enumerate(base)])
ed("space_in_tab_file", edit(base, lambda i, r: [r[0] + " x"] + r[1:] if i % 5 == 0 else r))
open(f"{E}/mixed_delims.txt", "w").write(HEAD + "\n" + "".join((" ".join(r) if i % 2 else "\t".join(r)) + "\n" for i, r in enumerate(base)))
ed("big_numbers_exp", edit(base, lambda i, r: [r[0], r[1], r[2], r[3], f"{float(r[4]):.6e}" if num(r[4]) is not None else r[4], r[5], r[6], r[7]]))
ed("tail_garbage", base + [["###", "!!"]])
# a file cut short: the last line half written
txt = open(f"{E}/crlf.txt", newline="").read().replace("\r\n", "\n")
open(f"{E}/truncated.txt", "w").write(txt[: int(len(txt) * 0.9)])
open(f"{E}/cut_mid_field.txt", "w").write(txt[: len(txt) - 7])
# damaged: binary noise
rr = random.Random(5)
open(f"{E}/binary.txt", "wb").write(bytes(rr.randrange(256) for _ in range(5000)))
ed("one_snp_signal", [r for r in base if num(r[6]) is not None and num(r[6]) < 1e-12][:1] + base[:30])
ed("no_signal", [r for r in base if num(r[6]) is not None and num(r[6]) > 1e-3])
ed("all_snps_signal", [[r[0], r[1], r[2], r[3], f"{abs(float(r[4])) + 0.5:.6g}" if num(r[4]) is not None else r[4], r[5], "1e-30", r[7]] for r in base])
ed("tiny_n", [r[:7] + ["12"] for r in base])
ed("huge_n", [r[:7] + ["4000000000"] for r in base])
ed("p_inconsistent", edit(base, lambda i, r: [r[0], r[1], r[2], r[3], r[4], r[5], "0.5" if i % 2 else r[6], r[7]]))

# edge panels (copies of simulated panels with a damaged part)
def cp(src, dst):
    for e in ("bed", "bim", "fam"):
        shutil.copy(f"{OUT}/sim/{src}.{e}", f"{E}/{dst}.{e}")
def rewrite(path, fn):
    lines = open(path).read().splitlines()
    open(path, "w").write("\n".join(fn(lines)) + "\n")
cp("S1", "pan_dupid");     rewrite(f"{E}/pan_dupid.bim", lambda L: [l if i != 11 else L[10] for i, l in enumerate(L)])
cp("S1", "pan_chrX");      rewrite(f"{E}/pan_chrX.bim", lambda L: [l.replace("1\t", "X\t", 1) for l in L])
cp("S1", "pan_chrchr");    rewrite(f"{E}/pan_chrchr.bim", lambda L: ["chr" + l for l in L])
cp("S1", "pan_chr2");      rewrite(f"{E}/pan_chr2.bim", lambda L: [l.replace("1\t", "2\t", 1) if i >= 900 else l for i, l in enumerate(L)])
cp("S1", "pan_lower");     rewrite(f"{E}/pan_lower.bim", lambda L: [l.replace("\tA\tC", "\ta\tc") for l in L])
cp("S1", "pan_zero");      rewrite(f"{E}/pan_zero.bim", lambda L: [l.replace("\tA\tC", "\t0\tC") if i % 8 == 0 else l for i, l in enumerate(L)])
cp("S1", "pan_indel");     rewrite(f"{E}/pan_indel.bim", lambda L: [l.replace("\tA\tC", "\tAT\tC") if i % 8 == 0 else l for i, l in enumerate(L)])
cp("S1", "pan_swapped");   rewrite(f"{E}/pan_swapped.bim", lambda L: [l.replace("\tA\tC", "\tC\tA") for l in L])
cp("S1", "pan_complement"); rewrite(f"{E}/pan_complement.bim", lambda L: [l.replace("\tA\tC", "\tT\tG") for l in L])
cp("S1", "pan_bim_short"); rewrite(f"{E}/pan_bim_short.bim", lambda L: L[:1500])
cp("S1", "pan_bim_long");  rewrite(f"{E}/pan_bim_long.bim", lambda L: L + L[:50])
cp("S1", "pan_fam_short"); rewrite(f"{E}/pan_fam_short.fam", lambda L: L[:850])
cp("S1", "pan_fam_long");  rewrite(f"{E}/pan_fam_long.fam", lambda L: L + ["x\ty\t0\t0\t0\t-9"] * 20)
cp("S1", "pan_trunc_bed"); open(f"{E}/pan_trunc_bed.bed", "wb").write(open(f"{E}/pan_trunc_bed.bed", "rb").read()[: 3 + 225 * 1000])
cp("S1", "pan_bed_magic"); b = bytearray(open(f"{E}/pan_bed_magic.bed", "rb").read()); b[2] = 0; open(f"{E}/pan_bed_magic.bed", "wb").write(bytes(b))
cp("S1", "pan_bed_empty"); open(f"{E}/pan_bed_empty.bed", "wb").write(b"")
cp("S1", "pan_fam_one_col"); rewrite(f"{E}/pan_fam_one_col.fam", lambda L: [l.split("\t")[1] for l in L])
cp("S1", "pan_pos_big");   rewrite(f"{E}/pan_pos_big.bim", lambda L: [l.replace("\t1501\t", "\t2147483000\t") if "\t1501\t" in l else l for l in L])
cp("S1", "pan_names_chr"); rewrite(f"{E}/pan_names_chr.bim", lambda L: [l.split("\t")[0] + "\tx:" + l.split("\t")[1] + "\t" + "\t".join(l.split("\t")[2:]) for l in L])
for ext in ("bim", "fam"):   # no bed file at all
    shutil.copy(f"{OUT}/sim/S1.{ext}", f"{E}/pan_nobed.{ext}")
shutil.copy(f"{OUT}/sim/S1.bed", f"{E}/pan_nofam.bed"); shutil.copy(f"{OUT}/sim/S1.bim", f"{E}/pan_nofam.bim")
# allele-count extreme panels: all-missing genotypes for one variant block, monomorphic block
b = bytearray(open(f"{OUT}/sim/S1.bed", "rb").read()); w = (900 + 3) // 4
for v in range(100, 130):
    for k in range(w):
        b[3 + v * w + k] = 0x55       # code 01 = missing
for v in range(200, 230):
    for k in range(w):
        b[3 + v * w + k] = 0xFF       # code 11 = homozygous second allele: monomorphic
open(f"{E}/pan_missing_mono.bed", "wb").write(bytes(b))
shutil.copy(f"{OUT}/sim/S1.bim", f"{E}/pan_missing_mono.bim"); shutil.copy(f"{OUT}/sim/S1.fam", f"{E}/pan_missing_mono.fam")

# ------------------------------------------------------------------ public data
PUBLIC = {}
if DATA and os.path.isdir(f"{DATA}/gwas"):
    def tabix(f, region):
        r = subprocess.run(["tabix", f, region], capture_output=True, text=True)
        return [l.split("\t") for l in r.stdout.splitlines()]
    gw = sorted(os.path.basename(p)[:-9] for p in glob.glob(f"{DATA}/gwas/*.h.tsv.gz"))
    qt = sorted(os.path.basename(p)[:-11] for p in glob.glob(f"{DATA}/gtex/QTD*.all.tsv.gz"))
    # loci: the strongest credible-set variants of three tissues on chromosomes 22, 21, 20, 19, spaced by more than 1 Mb
    prng = random.Random(8675309)
    loci = []
    for chrom in (22, 21, 20, 19):
        cand = []
        for q in qt:
            with gzip.open(f"{DATA}/gtex/{q}.credible_sets.tsv.gz", "rt") as f:
                hdr = f.readline().rstrip("\n").split("\t")
                ix = {h: i for i, h in enumerate(hdr)}
                for line in f:
                    c = line.rstrip("\n").split("\t")
                    v = c[ix["variant"]].split("_")
                    if v[0] == f"chr{chrom}":
                        cand.append((float(c[ix["pvalue"]]), int(v[1]), c[ix["molecular_trait_id"]], q))
        cand.sort()
        picked = []
        for p, pos, g, q in cand:
            if all(abs(pos - x) > 1_000_000 for x in picked):
                picked.append(pos)
        prng.shuffle(picked)
        for pos in picked[:3]:
            loci.append((chrom, pos))
    meta = []
    for chrom, center in loci:
        s, e = max(1, center - 250_000), center + 250_000
        # panel variants of the window -> names
        var = {}
        for c in tabix(f"{DATA}/kg38_eur_chr{chrom}.variants.tsv.gz", f"{chrom}:{s}-{e}"):
            var[(int(c[1]), frozenset((c[2], c[3])))] = c[4]
        tag = f"c{chrom}_{center}"
        for g in gw:
            rows = []
            for c in tabix(f"{DATA}/gwas/{g}.h.tsv.gz", f"{chrom}:{s}-{e}"):
                if len(c) < 8:
                    continue
                key = (int(c[1]), frozenset((c[2], c[3])))
                if key in var and c[4] not in ("NA", "") and c[5] not in ("NA", ""):
                    n = c[20] if g == "GCST90132314" else c[9]
                    rows.append([var[key], c[2], c[3], c[6], c[4], c[5], c[7], n if n not in ("", "NA") else "NA"])
            if len(rows) > 50:
                write_ss(f"{OUT}/pub/{g}.{tag}.txt", rows); meta.append((g, tag, len(rows)))
        # eQTL genes whose credible-set lead lies within 100 kb of the centre, in every tissue
        for q in qt:
            genes = set()
            with gzip.open(f"{DATA}/gtex/{q}.credible_sets.tsv.gz", "rt") as f:
                hdr = f.readline().rstrip("\n").split("\t"); ix = {h: i for i, h in enumerate(hdr)}
                for line in f:
                    c = line.rstrip("\n").split("\t"); v = c[ix["variant"]].split("_")
                    if v[0] == f"chr{chrom}" and abs(int(v[1]) - center) <= 100_000:
                        genes.add(c[ix["molecular_trait_id"]])
            byg = {}
            for c in tabix(f"{DATA}/gtex/{q}.all.tsv.gz", f"{chrom}:{s}-{e}"):
                if c[0] in genes and c[11] == "SNP":
                    key = (int(c[2]), frozenset((c[3], c[4])))
                    if key in var and c[8] != "NA":
                        an, ac = float(c[13]), float(c[12])
                        byg.setdefault(c[0], []).append([var[key], c[4], c[3], f"{ac / an:.6g}", c[9], c[10], c[8], str(int(an // 2))])
            for gene, rows in sorted(byg.items())[:4]:
                if len(rows) > 50:
                    write_ss(f"{OUT}/pub/{q}.{gene}.{tag}.txt", rows); meta.append((q + "." + gene, tag, len(rows)))
    json.dump({"loci": loci, "files": meta}, open(f"{OUT}/pub/public_meta.json", "w"), indent=1)
print("prep done", len(os.listdir(f"{OUT}/sim")), len(os.listdir(f"{OUT}/der")), len(os.listdir(f"{OUT}/edge")), len(os.listdir(f"{OUT}/pub")))
