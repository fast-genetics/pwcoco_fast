#!/usr/bin/env python3
"""Key cases of the classes the held-out review had and the key lacked (December 2026).

    python3 validation/synthetic/make_review_cases.py [--data tests/data] [--cases tests/cases.tsv]

The review (an independent agent with its own simulated cohorts, damaged files and public data)
found three things the bundled key did not cover. This script adds them on the key's own small
synthetic files, derived from tests/data/panel and the gwas_t* files (Python standard library only,
seeded), and appends the cases to tests/cases.tsv with ids starting `rv_` and a note naming where
they came from:

  * class `repeat`: every option of the original that takes a value, given twice (the original keeps
    the last value; review call c0757 repeated --sum_stats1), flags given twice, and --threads twice
    (class `threads`, so that the harness does not replace it);
  * class `panel_zero_pivot`: genotype files that are empty, only the three magic bytes, cut at
    several places, and a sample file with one column, with --maf 0 (review calls c0657, c0676,
    c0677, c0697): the original computes from a value it never set there (validation/valgrind_original.py);
  * class `panel_odd`: .bim files with lower-case, exchanged, complementary or multi-letter alleles,
    positions beyond 2^31, a `chr` prefix, a seventh column; and the one-column .fam with the default MAF;
  * class `input_hard`: summary statistics that are binary, cut in the middle of a field, with text
    in N or in a ninth column, rows short of fields, N of 1e12, p-values that do not fit b and se.

Run again, it replaces what it made before (the `rv_` files and cases) and rewrites the SHA-256
lines of tests/data/MAKE.txt for them. Then make the key of the new cases with the original:
tests/make_golden.py --only '^rv_' (see its header) and tests/make_golden.py merge.
"""
import argparse
import hashlib
import os
import random

SEED = 20261215
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FULL = "--init_h4 100"
BASE = "--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "tests", "data"))
    ap.add_argument("--cases", default=os.path.join(ROOT, "tests", "cases.tsv"))
    a = ap.parse_args()
    data = a.data
    rnd = random.Random(SEED)

    def rd(name):
        return open(os.path.join(data, name), "rb").read()

    def wr(name, b):
        with open(os.path.join(data, name), "wb") as f:
            f.write(b)

    bed, bim, fam = rd("panel.bed"), rd("panel.bim").decode(), rd("panel.fam").decode()
    bim_rows = [l.split("\t") for l in bim.splitlines()]

    # --- panels: the genotype file damaged, the rest as panel
    def panel(name, bed_b=None, bim_t=None, fam_t=None):
        wr(name + ".bed", bed if bed_b is None else bed_b)
        wr(name + ".bim", (bim if bim_t is None else bim_t).encode())
        wr(name + ".fam", (fam if fam_t is None else fam_t).encode())

    per = (len(bed) - 3) // len(bim_rows)                    # bytes per variant
    panel("rv_bed_magic_only", bed_b=bed[:3])
    panel("rv_bed_cut_first", bed_b=bed[:3 + per // 2])      # inside the first variant
    panel("rv_bed_cut_quarter", bed_b=bed[:3 + per * (len(bim_rows) // 4) + 7])
    panel("rv_bed_one_short", bed_b=bed[:-1])
    panel("rv_fam_one_col", fam_t="".join(l.split("\t")[0] + "\n" for l in fam.splitlines()))

    def bim_with(f):
        return "".join("\t".join(f(list(r))) + "\n" for r in bim_rows)

    comp = {"A": "T", "T": "A", "C": "G", "G": "C"}
    panel("rv_pan_lower", bim_t=bim_with(lambda r: r[:4] + [r[4].lower(), r[5].lower()]))
    panel("rv_pan_swapped", bim_t=bim_with(lambda r: r[:4] + [r[5], r[4]]))
    panel("rv_pan_complement", bim_t=bim_with(lambda r: r[:4] + [comp.get(r[4], r[4]), comp.get(r[5], r[5])]))
    panel("rv_pan_indel", bim_t=bim_with(lambda r: r[:4] + ([r[4] + "T", r[5]] if int(r[3]) % 3 == 0 else r[4:6])))
    panel("rv_pan_pos_big", bim_t=bim_with(lambda r: r[:3] + [str(int(r[3]) + 3000000000)] + r[4:6]))
    panel("rv_pan_chr_prefix", bim_t=bim_with(lambda r: ["chr" + r[0]] + r[1:6]))
    panel("rv_pan_bim7", bim_t=bim_with(lambda r: r[:6] + ["extra"]))

    # --- summary statistics, from gwas_t3b.txt
    ss = rd("gwas_t3b.txt").decode()
    head, *rows = ss.splitlines()
    cols = head.split("\t")
    ci = {c.lower(): k for k, c in enumerate(cols)}

    def table(rs, h=head):
        return (h + "\n" + "".join("\t".join(r) + "\n" for r in rs)).encode()

    R = [r.split("\t") for r in rows]
    wr("rv_ss_binary.txt", bytes(rnd.randrange(256) for _ in range(2000)))
    wr("rv_ss_cut_mid.txt", ss.encode()[: int(len(ss) * 0.6)].rstrip(b"\n")[:-2])
    pick = set(rnd.sample(range(len(R)), 12))
    wr("rv_ss_n_text.txt", table([r[: ci["n"]] + ["many"] + r[ci["n"] + 1:] if k in pick else r for k, r in enumerate(R)]))
    wr("rv_ss_ninth_text.txt", table([r + ["x"] for r in R], head + "\tN_case"))
    wr("rv_ss_short_rows.txt", table([r[:-2] if k in pick else r for k, r in enumerate(R)]))
    wr("rv_ss_huge_n.txt", table([r[: ci["n"]] + ["1000000000000"] + r[ci["n"] + 1:] for r in R]))
    ps = [r[ci["p"]] for r in R]
    rnd.shuffle(ps)
    wr("rv_ss_p_inconsistent.txt", table([r[: ci["p"]] + [ps[k]] + r[ci["p"] + 1:] for k, r in enumerate(R)]))

    # --- the cases
    cases = []

    def case(cid, cls, args, note):
        cases.append((cid, cls, args, "", note))

    rep = "held-out review: an option given twice (the original keeps the last value)"
    twice = [
        ("sum_stats1", f"{BASE} {FULL} --sum_stats1 gwas_t2a.txt", "review call c0757"),
        ("sum_stats2", f"{BASE} {FULL} --sum_stats2 gwas_t2b.txt", ""),
        ("phen1_file_alias", f"{BASE} {FULL} --phen1_file gwas_t2a.txt", "--sum_stats1 then its alias"),
        ("sum_stats2_several", f"--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt gwas_t0.txt --sum_stats2 gwas_t2b.txt {FULL}", "several values, then the option again"),
        ("bfile_first_missing", f"--bfile nothere {BASE} {FULL}", ""),
        ("bfile_last_missing", f"{BASE} {FULL} --bfile nothere", ""),
        ("out", f"{BASE} {FULL} --out o1 --out o2 --log log", ""),
        ("log", f"{BASE} {FULL} --log l1 --log l2 --out res", ""),
        ("pve_file1", f"{BASE} {FULL} --pve_file1 gwas_t2a.txt --pve_file1 gwas_t3a.txt", ""),
        ("pve_file2", f"{BASE} {FULL} --pve_file2 gwas_t2b.txt --pve_file2 gwas_t3b.txt", ""),
        ("n1", f"{BASE} {FULL} --n1 1000 --n1 3000", ""),
        ("n2", f"{BASE} {FULL} --n2 3000 --n2 1000", ""),
        ("n1_case", f"{BASE} {FULL} --n1_case 100 --n1_case 0", ""),
        ("n2_case", f"{BASE} {FULL} --n2_case 0 --n2_case 100", ""),
        ("p_cutoff", f"{BASE} {FULL} --p_cutoff 1e-3 --p_cutoff 1e-8", ""),
        ("p_cutoff1", f"{BASE} {FULL} --p_cutoff1 1e-8 --p_cutoff1 1e-3", ""),
        ("p_cutoff2", f"{BASE} {FULL} --p_cutoff2 1e-3 --p_cutoff2 1e-10", ""),
        ("chr", f"{BASE} {FULL} --chr 2 --chr 1", ""),
        ("top_snp", f"{BASE} {FULL} --top_snp 1 --top_snp 5", ""),
        ("ld_window", f"{BASE} {FULL} --ld_window 10 --ld_window 1000", ""),
        ("collinear", f"{BASE} {FULL} --collinear 0.5 --collinear 0.9", ""),
        ("maf", f"{BASE} {FULL} --maf 0.3 --maf 0.05", ""),
        ("freq_threshold", f"{BASE} {FULL} --freq_threshold 0 --freq_threshold 0.2", ""),
        ("init_h4", f"{BASE} --init_h4 1 --init_h4 100", ""),
        ("coloc_pp", f"{BASE} {FULL} --coloc_pp 1e-2 1e-2 1e-3 --coloc_pp 1e-4 1e-4 1e-5", ""),
        ("pve1", f"{BASE} {FULL} --pve1 0.5 --pve1 2", ""),
        ("pve2", f"{BASE} {FULL} --pve2 2 --pve2 0.5", ""),
        ("flags", f"{BASE} {FULL} --out_cond --out_cond --cond_ssize --cond_ssize --verbose --verbose", "flags given twice"),
        ("pairwise", f"{BASE} {FULL} --pairwise --pairwise", ""),
    ]
    for name, args, more in twice:
        case(f"rv_rep_{name}", "repeat", args, rep + (f"; {more}" if more else ""))
    case("rv_rep_threads", "threads", f"{BASE} {FULL} --threads 8 --threads 1 --out res --log log", rep + "; --threads (class threads: run as written)")

    zp = "held-out review: a damaged panel that can reach a zero pivot; where valgrind shows the original computing from a value it never set (validation/valgrind_zero_pivot.tsv), its output is not defined and --exact stops (tests/exact_stops.tsv)"
    for pf, what in (("panel_emptybed", "empty genotype file"), ("rv_bed_magic_only", "genotype file of the 3 magic bytes"),
                     ("rv_bed_cut_first", "genotype file cut inside the first variant"), ("rv_bed_cut_quarter", "genotype file cut after a quarter"),
                     ("panel_trunc", "genotype file cut in the middle"), ("rv_bed_one_short", "genotype file one byte short"),
                     ("rv_fam_one_col", "sample file with one column"), ("panel_famshort", "sample file of 300 of the 500 samples")):
        case(f"rv_zp_{pf}_maf0_outcond", "panel_zero_pivot", f"--bfile {pf} --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt {FULL} --maf 0 --out_cond", f"{zp}; {what}" + ("; review calls c0657, c0697" if pf == "panel_emptybed" else "; review call c0677" if pf == "rv_fam_one_col" else ""))
        case(f"rv_zp_{pf}_maf0_t2", "panel_zero_pivot", f"--bfile {pf} --sum_stats1 gwas_t2a.txt --sum_stats2 gwas_t2b.txt {FULL} --maf 0", f"{zp}; {what}")
    case("rv_zp_rv_fam_one_col_default_maf", "panel_zero_pivot", f"--bfile rv_fam_one_col {BASE.split(' ', 2)[2]} {FULL}", f"{zp}; sample file with one column, default MAF; review call c0676")

    for pf in ("rv_pan_lower", "rv_pan_swapped", "rv_pan_complement", "rv_pan_indel", "rv_pan_pos_big", "rv_pan_chr_prefix", "rv_pan_bim7"):
        case(f"rv_{pf[3:]}", "panel_odd", f"--bfile {pf} --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t3b.txt {FULL} --out_cond", "held-out review: a panel the key lacked")
    for f in ("binary", "cut_mid", "n_text", "ninth_text", "short_rows", "huge_n", "p_inconsistent"):
        case(f"rv_ss_{f}_b", "input_hard", f"--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 rv_ss_{f}.txt {FULL}", "held-out review: summary statistics the key lacked")
        if f in ("cut_mid", "n_text", "short_rows", "p_inconsistent"):
            case(f"rv_ss_{f}_a", "input_hard", f"--bfile panel --sum_stats1 rv_ss_{f}.txt --sum_stats2 gwas_t3a.txt {FULL}", "held-out review: summary statistics the key lacked")

    # --- tests/cases.tsv: the earlier rv_ rows replaced
    lines = [l for l in open(a.cases).read().splitlines() if not l.startswith("rv_")]
    with open(a.cases, "w") as f:
        f.write("\n".join(lines + ["\t".join(c) for c in cases]) + "\n")

    # --- tests/data/MAKE.txt: a line for every file (the first line names the generators)
    make = open(os.path.join(data, "MAKE.txt")).read().splitlines()
    first = make[0]
    if "make_review_cases.py" not in first:
        first += f"; make_review_cases.py, seed {SEED}"
    with open(os.path.join(data, "MAKE.txt"), "w") as f:
        f.write(first + "\n")
        for name in sorted(os.listdir(data)):
            p = os.path.join(data, name)
            if os.path.isfile(p) and name != "MAKE.txt":
                f.write(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {name}\n")
    print(f"{len(cases)} cases")


if __name__ == "__main__":
    main()
