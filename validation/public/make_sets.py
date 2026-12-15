#!/usr/bin/env python3
"""Make the "one region against many datasets" sets of the public campaign.

    make_sets.py DATA_DIR INPUTS_DIR PAIR_SIGNALS.tsv --pairs PAIRS.tsv [--regions 10] [--datasets 60] [--seed 20261214]

DATA_DIR and the public files it needs: see select_pairs.py. INPUTS_DIR is where make_inputs.py wrote the
campaign's pairs (INPUTS_DIR/campaign/<pair_id>/{gwas.txt,eqtl.txt,pair.txt} and INPUTS_DIR/panels/); the sets
are written next to them. PAIR_SIGNALS.tsv (summarise.py) has, for every pair that ran, the number of signals
that PWCoCo found in the GWAS ("n1").

The rule
  1. Regions: the GWAS windows of the campaign in which at least one pair has n1 >= 3 signals in the GWAS
     (the original's own count, from its log); --regions of them are drawn at random, taking the GWAS in turn
     (a seeded shuffle of the GWAS, then one window from each, again and again) so that no GWAS dominates.
  2. Datasets of a region: the same window in each of the other GWAS of DATA_DIR, and genes of the eQTL datasets
     of DATA_DIR with at least 300 association rows in the window (every dataset, every such gene), drawn at
     random to --datasets in all.
Writes INPUTS_DIR/sets/<region>/gwas.txt, INPUTS_DIR/sets/<region>/datasets/<dataset>.txt (PWCoCo's format,
the panel's variant ids as in make_inputs.py), INPUTS_DIR/sets/sets.tsv (region, gwas, window, dataset, file).
"""
import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import make_inputs as mi  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("inputs")
    ap.add_argument("signals")
    ap.add_argument("--pairs", required=True, help="pairs.tsv of select_pairs.py")
    ap.add_argument("--regions", type=int, default=10)
    ap.add_argument("--datasets", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261214)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    pairs = {r["pair_id"]: r for r in csv.DictReader(open(a.pairs), delimiter="\t")}
    n1 = {}
    for r in csv.DictReader(open(a.signals), delimiter="\t"):
        if r["case"] in pairs and r["n1"] != "":
            p = pairs[r["case"]]
            key = (p["gwas"], p["chr"], p["start"], p["end"])
            n1[key] = max(n1.get(key, 0), int(r["n1"]))
    windows = sorted(k for k, v in n1.items() if v >= 3)
    by_gwas = {}
    for k in windows:
        by_gwas.setdefault(k[0], []).append(k)
    order = sorted(by_gwas)
    rng.shuffle(order)
    for g in by_gwas:
        rng.shuffle(by_gwas[g])
    regions = []
    while any(by_gwas.values()):                       # the whole queue; a region without enough datasets is skipped below
        for g in order:
            if by_gwas[g]:
                regions.append(by_gwas[g].pop())
    gwas_all = sorted(f[:-len(".h.tsv.gz")] for f in os.listdir(os.path.join(a.data, "gwas")) if f.endswith(".h.tsv.gz"))
    tissues = sorted(f[:-len(".all.tsv.gz")] for f in os.listdir(os.path.join(a.data, "gtex")) if f.endswith(".all.tsv.gz"))
    os.makedirs(os.path.join(a.inputs, "sets"), exist_ok=True)
    index = []
    done = 0
    for g, chrom, start, end in regions:
        if done >= a.regions:
            break
        start, end = int(start), int(end)
        win = f"{chrom}_{start}_{end}"
        prefix = os.path.join(a.data, f"kg38_eur_chr{chrom}")
        mi.cut_panel(prefix, chrom, start, end, os.path.join(a.inputs, "panels", win))
        ids = {}
        for v in mi.tabix(prefix + ".variants.tsv.gz", chrom, start, end):
            ids[(int(v[1]), frozenset((v[2], v[3])))] = v[4]

        def gwas_table(acc):
            path = os.path.join(a.data, "gwas", acc + ".h.tsv.gz")
            h = {k: i for i, k in enumerate(mi.header(path))}
            cc = "cases" in h
            rows = []
            for v in mi.tabix(path, chrom, start, end):
                pos, ea, oa = int(v[h["base_pair_location"]]), v[h["effect_allele"]].upper(), v[h["other_allele"]].upper()
                fields = [v[h["effect_allele_frequency"]], v[h["beta"]], v[h["standard_error"]], v[h["p_value"]], v[h["n"]]]
                if cc:
                    fields.append(v[h["cases"]])
                if any(x in ("NA", "") for x in fields):
                    continue
                rows.append([ids.get((pos, frozenset((ea, oa))), f"chr{chrom}:{pos}:{oa}:{ea}"), ea, oa] + fields)
            return rows, cc

        region = f"{g}_{chrom}_{start}"
        d = os.path.join(a.inputs, "sets", region)
        cand = []                                          # (name, kind, payload)
        for o in gwas_all:
            if o != g:
                cand.append((o, "gwas", o))
        for t in tissues:
            path = os.path.join(a.data, "gtex", t + ".all.tsv.gz")
            h = {k: i for i, k in enumerate(mi.header(path))}
            by_gene = {}
            for v in mi.tabix(path, chrom, start, end):
                ac, an = int(v[h["ac"]]), int(v[h["an"]])
                if an == 0 or "NA" in (v[h["beta"]], v[h["se"]], v[h["pvalue"]]):
                    continue
                by_gene.setdefault(v[h["molecular_trait_id"]], []).append(
                    [f"chr{chrom}:{v[h['position']]}:{v[h['ref']]}:{v[h['alt']]}", v[h["alt"]], v[h["ref"]], repr(ac / an), v[h["beta"]], v[h["se"]], v[h["pvalue"]], str(an // 2)])
            for gene in sorted(by_gene):
                if len(by_gene[gene]) >= 300:
                    cand.append((f"{t}_{gene}", "eqtl", by_gene[gene]))
        if len(cand) < a.datasets:
            print(f"{g} {chrom}:{start}-{end}: only {len(cand)} datasets, skipped", flush=True)
            continue
        done += 1
        keep = [c for c in cand if c[1] == "gwas"]
        others = [c for c in cand if c[1] != "gwas"]
        os.makedirs(os.path.join(d, "datasets"), exist_ok=True)
        rows, cc = gwas_table(g)
        mi.write_table(os.path.join(d, "gwas.txt"), rows, cc)
        keep += rng.sample(others, min(len(others), a.datasets - len(keep)))
        for name, kind, payload in sorted(keep):
            if kind == "gwas":
                r2, cc2 = gwas_table(payload)
                n = mi.write_table(os.path.join(d, "datasets", name + ".txt"), r2, cc2)
            else:
                n = mi.write_table(os.path.join(d, "datasets", name + ".txt"), payload, False)
            index.append((region, g, win, name, f"sets/{region}/datasets/{name}.txt", n))
        print(f"{region}: {len(keep)} datasets", flush=True)
    with open(os.path.join(a.inputs, "sets", "sets.tsv"), "w") as f:
        f.write("region\tgwas\twindow\tdataset\tfile\trows\n")
        for row in index:
            f.write("\t".join(str(x) for x in row) + "\n")
    print(f"{done} regions, {len(index)} runs")


if __name__ == "__main__":
    main()
