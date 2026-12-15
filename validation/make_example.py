#!/usr/bin/env python3
"""The example of PWCoCo's wiki (data/atp1a4_test.{exp,out}.txt: an ATP1A4 eQTL and multiple
sclerosis) renamed to the ids of the 1000 Genomes 30x panel, which is GRCh38 and names its
variants chr<N>:<pos>:<ref>:<alt>.

    make_example.py DATA_DIR OUT_DIR [GWAS_ACCESSION]

The wiki ran the example on a reference panel that is not public (ALSPAC mothers, N ~ 8,000),
with `--chr 1 --maf 0.01 --out_cond`. The two files name their variants by rsID and give no
positions. Each rsID is placed with the rsid column of a GWAS Catalog harmonised table
(GRCh38; default GCST90239658, DATA_DIR/gwas/<acc>.h.tsv.gz) over chromosome 1 from 150 to
170 Mb, and renamed to the panel variant at that position with the same two alleles
(DATA_DIR/kg38_eur_chr1.variants.tsv.gz). An rsID that cannot be placed so keeps its name: PWCoCo
then finds it in no panel, but it still enters the first colocalisation of the two files.
Every other field is copied unchanged.

The two files are fetched from GitHub at the pinned commit and checked by SHA-256.
Writes OUT_DIR/atp1a4_test.exp.txt, OUT_DIR/atp1a4_test.out.txt and OUT_DIR/renamed.tsv
(rsID, new name) and prints the counts.
"""
import hashlib
import os
import subprocess
import sys
import urllib.request

COMMIT = "357eb2fdd7eb9c6ccc426f11d4833a63c0788260"
FILES = {
    "atp1a4_test.exp.txt": "6c3813d975396cda1f209d6ecb93282add8331f21632104144ab4bd71eb9b566",
    "atp1a4_test.out.txt": "996e410b0ce7bf0cf9b1c2422153275eb895c62fa9f15931fecb14defda627a8",
}
CHROM, START, END = "1", 150_000_000, 170_000_000


def tabix(path, chrom, start, end):
    r = subprocess.run(["tabix", path, f"{chrom}:{start}-{end}"], capture_output=True, text=True, check=True)
    return [line.split("\t") for line in r.stdout.splitlines()]


def main():
    data, out = sys.argv[1], sys.argv[2]
    acc = sys.argv[3] if len(sys.argv) > 3 else "GCST90239658"
    os.makedirs(out, exist_ok=True)
    texts = {}
    for name, sha in FILES.items():
        url = f"https://raw.githubusercontent.com/jwr-git/pwcoco/{COMMIT}/data/{name}"
        b = urllib.request.urlopen(url, timeout=60).read()
        if hashlib.sha256(b).hexdigest() != sha:
            sys.exit(f"{name}: SHA-256 does not match")
        texts[name] = b.decode()

    wanted = set()
    for t in texts.values():
        for line in t.splitlines()[1:]:
            wanted.add(line.split("\t")[0])

    gwas = os.path.join(data, "gwas", acc + ".h.tsv.gz")
    head = subprocess.run(f"gzip -cd '{gwas}' | head -1", shell=True, capture_output=True, text=True).stdout.rstrip("\n").split("\t")
    h = {k: i for i, k in enumerate(head)}
    pos_of = {}
    for v in tabix(gwas, CHROM, START, END):
        rs = v[h["rsid"]]
        if rs in wanted and rs not in pos_of:
            pos_of[rs] = int(v[h["base_pair_location"]])
    panel = {}
    for v in tabix(os.path.join(data, f"kg38_eur_chr{CHROM}.variants.tsv.gz"), CHROM, START, END):
        panel.setdefault(int(v[1]), []).append((frozenset((v[2], v[3])), v[4]))

    renamed = {}
    for name, t in texts.items():
        lines = t.splitlines(keepends=True)
        res = [lines[0]]
        for line in lines[1:]:
            v = line.split("\t")
            rs, alleles = v[0], frozenset((v[1].upper(), v[2].upper()))
            new = next((pid for al, pid in panel.get(pos_of.get(rs, -1), []) if al == alleles), None)
            if new is not None:
                renamed[rs] = new
                v[0] = new
            res.append("\t".join(v))
        with open(os.path.join(out, name), "w") as f:
            f.write("".join(res))
    with open(os.path.join(out, "renamed.tsv"), "w") as f:
        for rs in sorted(renamed):
            f.write(f"{rs}\t{renamed[rs]}\n")
    print(f"rsIDs in the two files: {len(wanted)}; placed on GRCh38 by {acc}: {len(pos_of)}; "
          f"renamed to a panel variant (same position and alleles): {len(renamed)}")
    # the panel cut to the span of the renamed variants, for runs without the whole chromosome
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from make_inputs import cut_panel
    pos = [int(n.split(":")[1]) for n in renamed.values()]
    lo, hi = min(pos), max(pos)
    with open(os.path.join(out, "window.txt"), "w") as f:
        f.write(f"{CHROM}\t{lo}\t{hi}\n")
    cut_panel(os.path.join(data, f"kg38_eur_chr{CHROM}"), CHROM, lo, hi, os.path.join(out, "panel"))


if __name__ == "__main__":
    main()
