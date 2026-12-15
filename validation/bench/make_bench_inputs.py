#!/usr/bin/env python3
"""The inputs of the benchmark that the public campaign does not already hold (public data and simulated cohorts only).

    make_bench_inputs.py region  --data DATA --campaign-inputs DIR --out DIR --region NAME [--n-max 500]
    make_bench_inputs.py windows --data DATA --campaign-inputs DIR --out DIR
    make_bench_inputs.py sim     --out DIR [--sizes 2000,10000,50000] [--m 2000]

DATA: the public tables the campaign was made from (GWAS Catalog harmonised tables, eQTL Catalogue tables of three GTEx
tissues, 1000 Genomes PLINK panels kg38_eur_chr<N> and kg38_all_chr<N> with their tabix-indexed variant lists; see
select_pairs.py and make_inputs.py). DIR (--campaign-inputs): what make_inputs.py and make_sets.py wrote for the campaign.
Needs tabix on the PATH; sim needs numpy. Everything is seeded.

region   One region of the campaign's sets and more data sets of it. The campaign's 60 data sets of the region come
         first (in a seeded order), then the other data sets that make_sets.py would have admitted (the other GWAS of DATA
         and every gene of the eQTL tables with at least 300 rows in the window), then, when the region has fewer than
         --n-max distinct data sets, copies of data sets under new names (<name>_copy<k>: the same rows, so the same work for
         the program, which does not know a file by its content). Writes OUT/region/<NAME>/datasets/*.txt (the new ones),
         OUT/region/<NAME>/order.tsv (position, file relative to the inputs, "campaign" / "new" / "copy").
windows  Two real loci (the first pair, by name, of the campaign's classes sig1_1 and sig5_1: signals found in the GWAS and
         in the eQTL data set) in windows of 0.1, 0.25, 0.5, 1, 2 and 4 Mb around the same centre, with the panel of 633
         Europeans, and in the 1 Mb window with the panel of 3,202 people. Writes OUT/win/ and OUT/win/index.tsv.
regions20 Twenty regions of 60 data sets each (public/make_sets.py with --regions 20) into OUT/sets/ and OUT/panels/.
sim      Simulated cohorts of --sizes people and --m variants in linkage disequilibrium (simulate.py of
         ../synthetic) with two quantitative traits; the cohort is the panel, trait 1 is data set 1, trait 2 data set 2.
         Writes OUT/sim/n<N>/{panel.*,gwas.txt,eqtl.txt,sim.txt}.
"""
import argparse
import csv
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
CAMPAIGN = os.path.join(HERE, "..", "public", "campaign")


def region(a):
    import make_inputs as mi
    rows = [r for r in csv.DictReader(open(os.path.join(CAMPAIGN, "sets.tsv")), delimiter="\t") if r["region"] == a.region]
    chrom, start, end = rows[0]["window"].split("_")
    start, end = int(start), int(end)
    g = rows[0]["gwas"]
    have = {r["dataset"] for r in rows}
    prefix = os.path.join(a.data, f"kg38_eur_chr{chrom}")
    ids = {}
    for v in mi.tabix(prefix + ".variants.tsv.gz", chrom, start, end):
        ids[(int(v[1]), frozenset((v[2], v[3])))] = v[4]

    def gwas_table(acc):
        path = os.path.join(a.data, "gwas", acc + ".h.tsv.gz")
        h = {k: i for i, k in enumerate(mi.header(path))}
        cc = "cases" in h
        out = []
        for v in mi.tabix(path, chrom, start, end):
            pos, ea, oa = int(v[h["base_pair_location"]]), v[h["effect_allele"]].upper(), v[h["other_allele"]].upper()
            f = [v[h["effect_allele_frequency"]], v[h["beta"]], v[h["standard_error"]], v[h["p_value"]], v[h["n"]]]
            if cc:
                f.append(v[h["cases"]])
            if any(x in ("NA", "") for x in f):
                continue
            out.append([ids.get((pos, frozenset((ea, oa))), f"chr{chrom}:{pos}:{oa}:{ea}"), ea, oa] + f)
        return out, cc

    cand = []
    for o in sorted(f[:-len(".h.tsv.gz")] for f in os.listdir(os.path.join(a.data, "gwas")) if f.endswith(".h.tsv.gz")):
        if o != g:
            cand.append((o, "gwas", o))
    for t in sorted(f[:-len(".all.tsv.gz")] for f in os.listdir(os.path.join(a.data, "gtex")) if f.endswith(".all.tsv.gz")):
        path = os.path.join(a.data, "gtex", t + ".all.tsv.gz")
        h = {k: i for i, k in enumerate(mi.header(path))}
        by_gene = {}
        for v in mi.tabix(path, chrom, start, end):
            ac, an = int(v[h["ac"]]), int(v[h["an"]])
            if an == 0 or "NA" in (v[h["beta"]], v[h["se"]], v[h["pvalue"]]):
                continue
            by_gene.setdefault(v[h["molecular_trait_id"]], []).append(
                [f"chr{chrom}:{v[h['position']]}:{v[h['ref']]}:{v[h['alt']]}", v[h["alt"]], v[h["ref"]], repr(ac / an), v[h["beta"]], v[h["se"]],
                 v[h["pvalue"]], str(an // 2)])
        for gene in sorted(by_gene):
            if len(by_gene[gene]) >= 300:
                cand.append((f"{t}_{gene}", "eqtl", by_gene[gene]))
    rng = random.Random(20261215)
    d = os.path.join(a.out, "region", a.region)
    os.makedirs(os.path.join(d, "datasets"), exist_ok=True)
    first = sorted(rows, key=lambda r: r["dataset"])
    rng.shuffle(first)
    order = [(r["file"], "campaign") for r in first]
    new = [c for c in cand if c[0] not in have]
    rng.shuffle(new)
    for name, kind, payload in new:
        if kind == "gwas":
            r2, cc = gwas_table(payload)
            mi.write_table(os.path.join(d, "datasets", name + ".txt"), r2, cc)
        else:
            mi.write_table(os.path.join(d, "datasets", name + ".txt"), payload, False)
        order.append((f"region/{a.region}/datasets/{name}.txt", "new"))
    distinct = list(order)
    k = 0
    while len(order) < a.n_max:
        src, _ = distinct[k % len(distinct)]
        copy = f"region/{a.region}/datasets/copy{k // len(distinct) + 1}_{os.path.basename(src)}"
        root = a.out if src.startswith("region/") else a.campaign_inputs
        with open(os.path.join(a.out, copy), "wb") as f:
            f.write(open(os.path.join(root, src), "rb").read())
        order.append((copy, "copy"))
        k += 1
    with open(os.path.join(d, "order.tsv"), "w") as f:
        f.write("position\tfile\tkind\n")
        for i, (p, kd) in enumerate(order[: a.n_max], 1):
            f.write(f"{i}\t{p}\t{kd}\n")
    print(f"{a.region}: {len(distinct)} distinct data sets, {min(len(order), a.n_max)} in the order", flush=True)


def windows(a):
    import make_inputs as mi
    pairs = {r["pair_id"]: r for r in csv.DictReader(open(os.path.join(CAMPAIGN, "pairs.tsv")), delimiter="\t")}
    sig = list(csv.DictReader(open(os.path.join(CAMPAIGN, "pair_signals_pairs.tsv")), delimiter="\t"))
    loci = []
    for cls in ("sig1_1", "sig5_1"):
        loci.append((cls, sorted(r["case"] for r in sig if r["class"] == cls)[0]))
    table = os.path.join(a.out, "win_pairs.tsv")
    os.makedirs(a.out, exist_ok=True)
    index = []
    with open(table, "w") as f:
        f.write("set\tpair_id\tgwas\tchr\tstart\tend\ttissue\tgene\n")
        for cls, case in loci:
            p = pairs[case]
            centre = (int(p["start"]) + int(p["end"])) // 2
            for kb in (100, 250, 500, 1000, 2000, 4000):
                s, e = centre - kb * 500, centre + kb * 500
                pid = f"{cls}_{kb}kb"
                f.write("\t".join(["win", pid, p["gwas"], p["chr"], str(s), str(e), p["tissue"], p["gene"]]) + "\n")
                index.append((cls, case, kb, f"win/{pid}/gwas.txt", f"win/{pid}/eqtl.txt", f"panels/{p['chr']}_{s}_{e}", p["chr"], s, e))
    old = sys.argv
    sys.argv = ["make_inputs.py", table, a.data, a.out]
    mi.main()
    sys.argv = old
    # the 1 Mb window with the panel of 3,202 people
    for cls, case, kb, g, q, panel, chrom, s, e in list(index):
        if kb == 1000:
            out = os.path.join(a.out, "panels", f"all_{chrom}_{s}_{e}")
            mi.cut_panel(os.path.join(a.data, f"kg38_all_chr{chrom}"), chrom, s, e, out)
    with open(os.path.join(a.out, "win", "index.tsv"), "w") as f:
        f.write("locus\tpair\twindow_kb\tsum_stats1\tsum_stats2\tpanel\tchr\tstart\tend\n")
        for r in index:
            f.write("\t".join(str(x) for x in r) + "\n")


def regions20(a):
    """Twenty regions of 60 data sets: make_sets.py with --regions 20 (the seeded draw gives the campaign's ten first)."""
    pub = os.path.join(HERE, "..", "public")
    cmd = [sys.executable, os.path.join(pub, "make_sets.py"), a.data, a.out, os.path.join(CAMPAIGN, "pair_signals_pairs.tsv"),
           "--pairs", os.path.join(CAMPAIGN, "pairs.tsv"), "--regions", "20", "--datasets", "60"]
    subprocess.run(cmd, check=True)


def sim(a):
    sizes = [int(x) for x in a.sizes.split(",")]
    for n in sizes:
        d = os.path.join(a.out, "sim", f"n{n}")
        os.makedirs(d, exist_ok=True)
        # about 4 independent signals per trait, each explaining a share of the variance that gives a chi-square near 150
        h2 = min(0.9, 4 * 150.0 / n)
        cmd = [sys.executable, os.path.join(HERE, "..", "synthetic", "simulate.py"), "--n", str(n), "--m", str(a.m), "--k", "1", "--fst", "0.01",
               "--admixed", "0", "--related", "0", "--duplicates", "0", "--ld", "0.98", "--founders", "200", "--spacing", "1000", "--seed", "20261215",
               "--traits", "2", "--causal", "4", "--h2", f"{h2:.4g}", "--out", os.path.join(d, "panel")]
        r = subprocess.run(cmd, check=True, capture_output=True, text=True)
        open(os.path.join(d, "sim.txt"), "w").write("command: " + " ".join(["simulate.py"] + cmd[2:-2] + ["--out", "PREFIX"]) + "\n" + r.stdout)
        for t, name in ((1, "gwas.txt"), (2, "eqtl.txt")):
            src = os.path.join(d, f"panel.trait{t}.sumstats.tsv")
            with open(src) as fi, open(os.path.join(d, name), "w") as fo:
                head = fi.readline().rstrip("\n").split("\t")
                ix = {k: i for i, k in enumerate(head)}
                fo.write("SNP\tA1\tA2\tA1_freq\tbeta\tse\tp\tn\n")
                for line in fi:
                    v = line.rstrip("\n").split("\t")
                    if "NA" in (v[ix["beta"]], v[ix["standard_error"]], v[ix["p_value"]]):
                        continue
                    p = float(v[ix["p_value"]])
                    fo.write("\t".join([v[ix["rsid"]], v[ix["effect_allele"]], v[ix["other_allele"]], v[ix["effect_allele_frequency"]], v[ix["beta"]],
                                        v[ix["standard_error"]], f"{p:.6g}", v[ix["n"]]]) + "\n")
        for f in os.listdir(d):
            if f.startswith("panel.") and f.split(".")[-1] not in ("bed", "bim", "fam"):
                os.remove(os.path.join(d, f))
        print(f"n={n}: done", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["region", "windows", "sim", "regions20"])
    ap.add_argument("--data")
    ap.add_argument("--campaign-inputs", dest="campaign_inputs")
    ap.add_argument("--out", required=True)
    ap.add_argument("--region")
    ap.add_argument("--n-max", type=int, default=500, dest="n_max")
    ap.add_argument("--sizes", default="2000,10000,50000")
    ap.add_argument("--m", type=int, default=2000)
    a = ap.parse_args()
    {"region": region, "windows": windows, "sim": sim, "regions20": regions20}[a.what](a)


if __name__ == "__main__":
    main()
