#!/usr/bin/env python3
"""Make PWCoCo inputs from public data: GWAS Catalog harmonised summary statistics (GRCh38),
eQTL Catalogue tables of GTEx tissues, and the 1000 Genomes 30x panels as PLINK filesets.

    make_inputs.py PAIRS.tsv DATA_DIR OUT_DIR

PAIRS.tsv (tab-separated, with a header):
    set  pair_id  gwas  chr  start  end  tissue  gene
  set      a name that groups pairs (a folder of OUT_DIR)
  gwas     GWAS Catalog accession; the table is DATA_DIR/gwas/<gwas>.h.tsv.gz (with .tbi)
  tissue   eQTL Catalogue dataset (QTD...); the table is DATA_DIR/gtex/<tissue>.all.tsv.gz
  gene     an Ensembl gene id, or "first:K" for the first K genes (sorted) that the table has
           in the window
DATA_DIR also holds the panels kg38_eur_chr<N>.{bed,bim,fam} and kg38_eur_chr<N>.variants.tsv.gz.

What is written, for every pair (OUT_DIR/<set>/<pair_id>/):
  gwas.txt, eqtl.txt   PWCoCo's input format: SNP A1 A2 A1_freq beta se p n [cases]
and for every window once (OUT_DIR/panels/<chr>_<start>_<end>.{bed,bim,fam}): the panel cut
to the window (the rows of the .bed file copied unchanged).

Rules (the same for every pair):
  * SNP names are the panel's ids, chr<N>:<pos>:<ref>:<alt>. A GWAS row is named after the
    panel variant with the same position and the same two alleles; a GWAS row that matches
    no panel variant is named chr<N>:<pos>:<other_allele>:<effect_allele>. An eQTL row is
    named after its own ref and alt.
  * GWAS: A1 = effect_allele, A2 = other_allele, A1_freq = effect_allele_frequency, beta,
    standard_error, p_value, n copied as text; a case-control study (a "cases" column) also
    gets the cases column, so PWCoCo treats it as case-control. Rows with NA in any of these
    fields are left out.
  * eQTL: A1 = alt, A2 = ref, A1_freq = ac / an (the alt allele's frequency, Python's repr),
    beta, se, pvalue copied as text, n = an / 2.
  * A name that occurs twice in one file keeps its first row.
Needs tabix on the PATH. Deterministic: the same inputs give the same bytes.
"""
import csv
import os
import subprocess
import sys


def tabix(path, chrom, start, end):
    r = subprocess.run(["tabix", path, f"{chrom}:{start}-{end}"], capture_output=True, text=True, check=True)
    return [line.split("\t") for line in r.stdout.splitlines()]


def header(path):
    r = subprocess.run(f"gzip -cd '{path}' | head -1", shell=True, capture_output=True, text=True)
    return r.stdout.rstrip("\n").split("\t")


def cut_panel(prefix, chrom, start, end, out):
    """Copy the variants of the window (bim rows and their bed rows) and the fam file."""
    if os.path.exists(out + ".bed"):
        return
    with open(prefix + ".fam") as f:
        fam = f.read()
    n = fam.count("\n")
    row = (n + 3) // 4
    keep = []
    with open(prefix + ".bim") as f:
        for i, line in enumerate(f):
            v = line.split("\t")
            if v[0] == str(chrom) and start <= int(v[3]) <= end:
                keep.append((i, line))
    with open(prefix + ".bed", "rb") as f:
        magic = f.read(3)
        assert magic == b"\x6c\x1b\x01", "not a SNP-major PLINK .bed file"
        rows = []
        for i, _ in keep:
            f.seek(3 + i * row)
            rows.append(f.read(row))
    with open(out + ".bed.tmp", "wb") as f:
        f.write(magic)
        f.write(b"".join(rows))
    with open(out + ".bim", "w") as f:
        f.write("".join(line for _, line in keep))
    with open(out + ".fam", "w") as f:
        f.write(fam)
    os.replace(out + ".bed.tmp", out + ".bed")
    print(f"panel {os.path.basename(out)}: {len(keep)} variants, {n} samples", flush=True)


def write_table(path, rows, cc):
    seen = set()
    with open(path, "w") as f:
        f.write("SNP\tA1\tA2\tA1_freq\tbeta\tse\tp\tn" + ("\tcases" if cc else "") + "\n")
        for r in rows:
            if r[0] in seen:
                continue
            seen.add(r[0])
            f.write("\t".join(r) + "\n")
    return len(seen)


def main():
    pairs_f, data, out = sys.argv[1:4]
    pairs = list(csv.DictReader(open(pairs_f), delimiter="\t"))
    os.makedirs(os.path.join(out, "panels"), exist_ok=True)
    gwas_cache, eqtl_cache, panel_ids = {}, {}, {}
    for p in pairs:
        chrom, start, end = p["chr"], int(p["start"]), int(p["end"])
        win = f"{chrom}_{start}_{end}"
        prefix = os.path.join(data, f"kg38_eur_chr{chrom}")
        cut_panel(prefix, chrom, start, end, os.path.join(out, "panels", win))
        if win not in panel_ids:
            ids = {}
            for v in tabix(prefix + ".variants.tsv.gz", chrom, start, end):
                ids[(int(v[1]), frozenset((v[2], v[3])))] = v[4]
            panel_ids[win] = ids
        ids = panel_ids[win]

        key = (p["gwas"], win)
        if key not in gwas_cache:
            path = os.path.join(data, "gwas", p["gwas"] + ".h.tsv.gz")
            h = {k: i for i, k in enumerate(header(path))}
            cc = "cases" in h
            rows = []
            for v in tabix(path, chrom, start, end):
                pos, ea, oa = int(v[h["base_pair_location"]]), v[h["effect_allele"]].upper(), v[h["other_allele"]].upper()
                fields = [v[h["effect_allele_frequency"]], v[h["beta"]], v[h["standard_error"]], v[h["p_value"]], v[h["n"]]]
                if cc:
                    fields.append(v[h["cases"]])
                if any(x in ("NA", "") for x in fields):
                    continue
                name = ids.get((pos, frozenset((ea, oa))), f"chr{chrom}:{pos}:{oa}:{ea}")
                rows.append([name, ea, oa] + fields)
            gwas_cache[key] = (rows, cc)

        tkey = (p["tissue"], win)
        if tkey not in eqtl_cache:
            path = os.path.join(data, "gtex", p["tissue"] + ".all.tsv.gz")
            h = {k: i for i, k in enumerate(header(path))}
            by_gene = {}
            for v in tabix(path, chrom, start, end):
                ac, an = int(v[h["ac"]]), int(v[h["an"]])
                if an == 0 or "NA" in (v[h["beta"]], v[h["se"]], v[h["pvalue"]]):
                    continue
                name = f"chr{chrom}:{v[h['position']]}:{v[h['ref']]}:{v[h['alt']]}"
                by_gene.setdefault(v[h["molecular_trait_id"]], []).append(
                    [name, v[h["alt"]], v[h["ref"]], repr(ac / an), v[h["beta"]], v[h["se"]], v[h["pvalue"]], str(an // 2)])
            eqtl_cache[tkey] = by_gene
        by_gene = eqtl_cache[tkey]

        genes = sorted(by_gene)[: int(p["gene"].split(":")[1])] if p["gene"].startswith("first:") else [p["gene"]]
        for g in genes:
            pid = p["pair_id"] if len(genes) == 1 else f"{p['pair_id']}_{g}"
            d = os.path.join(out, p["set"], pid)
            os.makedirs(d, exist_ok=True)
            rows, cc = gwas_cache[key]
            n1 = write_table(os.path.join(d, "gwas.txt"), rows, cc)
            n2 = write_table(os.path.join(d, "eqtl.txt"), by_gene.get(g, []), False)
            with open(os.path.join(d, "pair.txt"), "w") as f:
                f.write(f"{p['gwas']}\t{chrom}\t{start}\t{end}\t{p['tissue']}\t{g}\t{win}\n")
            print(f"{p['set']}/{pid}: gwas {n1} rows, eqtl {n2} rows", flush=True)


if __name__ == "__main__":
    main()
