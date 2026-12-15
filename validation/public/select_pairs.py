#!/usr/bin/env python3
"""Choose the GWAS-region x gene pairs of the public campaign by a seeded rule.

    select_pairs.py DATA_DIR OUT_DIR [--seed 20261214] [--loci-per-gwas 12] [--genes-per-tissue 3]
                    [--half-window 500000] [--candidates ../candidates.tsv]

Public data needed in DATA_DIR (the same files as make_inputs.py; nothing else):
  gwas/<GCST>.h.tsv.gz (+ .tbi)   GWAS Catalog harmonised summary statistics (GRCh38), downloaded from
                                  https://ftp.ebi.ac.uk/pub/databases/gwas/summary_statistics/<range>/<GCST>/harmonised/
                                  (here GCST90239658 LDL, GCST90239664 triglycerides, GCST90239676 total
                                  cholesterol, GCST90132314 coronary artery disease), tabix -s 1 -b 2 -e 2 indexed
  gtex/<QTD>.all.tsv.gz (+ .tbi)  eQTL Catalogue, GTEx gene expression datasets, all associations, from
                                  http://ftp.ebi.ac.uk/pub/databases/spot/eQTL/sumstats/QTS000015/<QTD>/
                                  (here QTD000266 liver, QTD000356 whole blood, QTD000116 adipose)
  kg38_eur_chr<N>.{bed,bim,fam}, kg38_eur_chr<N>.variants.tsv.gz (+ .tbi)
                                  the 633 European samples of the 1000 Genomes high-coverage release on GRCh38
                                  (ftp.1000genomes.ebi.ac.uk/vol1/ftp/data_collections/1000G_2504_high_coverage),
                                  variants named chr<N>:<pos>:<ref>:<alt>
Needs tabix on the PATH. Deterministic given the data and the seed.

The rule
  1. Loci. In each GWAS, the variants with p < 5e-8 on chromosomes 1 to 22 are sorted by p; a variant opens a
     locus unless it lies within --half-window of an earlier locus' lead on the same chromosome. A locus is
     the window lead +- half-window; n_sig counts the genome-wide significant variants in it.
  2. Per GWAS, --loci-per-gwas loci outside the MHC (chr6:25-34 Mb): half drawn at random among the loci
     with more significant variants than the median, half at random among the others.
  3. Added whatever the draw gave: the MHC locus of every GWAS that has one, and the windows of the
     screening (--candidates, rows with "first:K" genes count as windows).
  4. Per locus and per eQTL dataset: the genes with at least 300 association rows in the window; for the MHC
     windows the explicit genes of --candidates first, then the draw; --genes-per-tissue genes in all
     (4 more in the MHC), drawn at random.
Writes OUT_DIR/loci.tsv and OUT_DIR/pairs.tsv (the format of make_inputs.py: set pair_id gwas chr start end tissue gene).
"""
import argparse
import csv
import gzip
import os
import random
import subprocess
import sys

P_SIG = 5e-8
MHC = (6, 25_000_000, 34_000_000)


def tabix(path, region):
    r = subprocess.run(["tabix", path, region], capture_output=True, text=True, check=True)
    return [line.split("\t") for line in r.stdout.splitlines()]


def significant(path):
    """(chromosome, position, p) of every row with p < 5e-8 on chromosomes 1 to 22."""
    rows = []
    with gzip.open(path, "rt") as f:
        h = {k: i for i, k in enumerate(f.readline().rstrip("\n").split("\t"))}
        c, b, p = h["chromosome"], h["base_pair_location"], h["p_value"]
        for line in f:
            v = line.split("\t")
            try:
                pv = float(v[p])
                ch = int(v[c])
            except ValueError:
                continue
            if pv < P_SIG and 1 <= ch <= 22:
                rows.append((ch, int(v[b]), pv))
    return rows


def loci_of(rows, half):
    rows = sorted(rows, key=lambda r: (r[2], r[0], r[1]))
    leads = []
    for ch, pos, p in rows:
        if all(not (ch == c and abs(pos - q) <= half) for c, q, _ in leads):
            leads.append((ch, pos, p))
    out = []
    for ch, pos, p in leads:
        n = sum(1 for c, q, _ in rows if c == ch and abs(q - pos) <= half)
        out.append({"chr": ch, "lead": pos, "p": p, "start": max(1, pos - half), "end": pos + half, "n_sig": n})
    return out


def in_mhc(l):
    return l["chr"] == MHC[0] and MHC[1] <= l["lead"] <= MHC[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--loci-per-gwas", type=int, default=12)
    ap.add_argument("--genes-per-tissue", type=int, default=3)
    ap.add_argument("--half-window", type=int, default=500_000)
    ap.add_argument("--candidates", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "candidates.tsv"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    gwas = sorted(f[:-len(".h.tsv.gz")] for f in os.listdir(os.path.join(a.data, "gwas")) if f.endswith(".h.tsv.gz"))
    tissues = sorted(f[:-len(".all.tsv.gz")] for f in os.listdir(os.path.join(a.data, "gtex")) if f.endswith(".all.tsv.gz"))
    cands = list(csv.DictReader(open(a.candidates), delimiter="\t"))
    rng = random.Random(a.seed)

    chosen = []                                           # (gwas, locus, why)
    for g in gwas:
        loci = loci_of(significant(os.path.join(a.data, "gwas", g + ".h.tsv.gz")), a.half_window)
        print(f"{g}: {len(loci)} loci", flush=True)
        free = [l for l in loci if not in_mhc(l)]
        med = sorted(l["n_sig"] for l in free)[len(free) // 2] if free else 0
        top = [l for l in free if l["n_sig"] > med]
        rest = [l for l in free if l["n_sig"] <= med]
        k = a.loci_per_gwas // 2
        for l in rng.sample(top, min(k, len(top))):
            chosen.append((g, l, "draw_many_signals"))
        for l in rng.sample(rest, min(a.loci_per_gwas - k, len(rest))):
            chosen.append((g, l, "draw_other"))
        for l in loci:
            if in_mhc(l):
                chosen.append((g, l, "mhc"))
    # the windows of the screening: GWAS, chromosome, start, end as given there
    for r in cands:
        l = {"chr": int(r["chr"]), "start": int(r["start"]), "end": int(r["end"]), "lead": (int(r["start"]) + int(r["end"])) // 2, "p": float("nan"), "n_sig": -1}
        chosen.append((r["gwas"], l, "screening"))
    # one entry per window
    seen, uniq = set(), []
    for g, l, why in chosen:
        key = (g, l["chr"], l["start"], l["end"])
        if key not in seen:
            seen.add(key)
            uniq.append((g, l, why))
    chosen = uniq

    explicit = {}                                         # screening rows that name one gene
    for r in cands:
        if not r["gene"].startswith("first:"):
            explicit.setdefault((r["gwas"], int(r["chr"]), int(r["start"]), int(r["end"])), []).append((r["tissue"], r["gene"]))

    pairs, loci_out = [], []
    for g, l, why in chosen:
        win = f"{l['chr']}:{l['start']}-{l['end']}"
        loci_out.append((g, l["chr"], l["start"], l["end"], l["lead"], l["p"], l["n_sig"], why))
        taken = set(explicit.get((g, l["chr"], l["start"], l["end"]), []))
        for t in tissues:
            path = os.path.join(a.data, "gtex", t + ".all.tsv.gz")
            h = {k: i for i, k in enumerate(subprocess.run(f"gzip -cd '{path}' | head -1", shell=True, capture_output=True, text=True).stdout.rstrip("\n").split("\t"))}
            count = {}
            for v in tabix(path, win):
                count[v[h["molecular_trait_id"]]] = count.get(v[h["molecular_trait_id"]], 0) + 1
            genes = sorted(x for x, n in count.items() if n >= 300)
            want = a.genes_per_tissue + (4 if why == "mhc" else 0)
            pick = [x for tt, x in sorted(taken) if tt == t and x in count]
            rest = [x for x in genes if x not in pick]
            pick += rng.sample(rest, max(0, min(want - len(pick), len(rest))))
            for x in pick:
                pairs.append(("campaign", f"{g}_{l['chr']}_{l['start']}_{t}_{x}", g, l["chr"], l["start"], l["end"], t, x))
        print(f"{g} {win} ({why}): {len([p for p in pairs if p[2] == g and p[3] == l['chr'] and p[4] == l['start']])} pairs", flush=True)
    with open(os.path.join(a.out, "loci.tsv"), "w") as f:
        f.write("gwas\tchr\tstart\tend\tlead\tlead_p\tn_sig\twhy\n")
        for row in loci_out:
            f.write("\t".join(str(x) for x in row) + "\n")
    with open(os.path.join(a.out, "pairs.tsv"), "w") as f:
        f.write("set\tpair_id\tgwas\tchr\tstart\tend\ttissue\tgene\n")
        for row in pairs:
            f.write("\t".join(str(x) for x in row) + "\n")
    print(f"{len(loci_out)} loci, {len(pairs)} pairs")


if __name__ == "__main__":
    main()
