#!/usr/bin/env python3
"""The simulated cohorts of the panel-size ladder (docs/BENCHMARKS.md, "People in the reference panel").

    make_ladder_cohorts.py NAME --out DIR [--plan]
    make_ladder_cohorts.py --list

Runs simulate.py (this folder) for the cohort NAME and turns the summary statistics of each trait into the input of
pwcoco: DIR/NAME/panel.{bed,bim,fam}, DIR/NAME/t<T>.txt (SNP A1 A2 A1_freq beta se p n) and DIR/NAME/sim.txt (the
command, numpy's version and the SHA-256 of the files simulate.py wrote, then that of every t<T>.txt). The cohort is
the panel: the traits are simulated on the same people whose genotypes are the LD reference.

Every cohort: one population (--k 1 --fst 0.01), no admixture, relatives or copies, a 1 Mb region (--spacing is
1,000,000 / variants), --founders 200, seed 20261215. Each causal variant is given about a chi-square of 150
(--h2 = min(0.9, 150 x causal / people)), as in the earlier simulated rows of docs/BENCHMARKS.md, so that it reaches
the cut-off. What is varied, by name:

  L<people>      the ladder: 633 ... 20,000 people, 10,000 variants, LD 0.98, 2 causal variants per trait,
                 61 traits (trait 1 against trait 2: the typical pair; trait 1 against traits 2..61: the batch)
  H<people>      the same people with 20 causal variants per trait, 2 traits (the hard pair)
  V_m2000, V_m20000          10,000 people, 2,000 or 20,000 variants in the 1 Mb (10,000 is L10000)
  V_c1, V_c5                 10,000 people, 1 or 5 causal variants (2 is L10000, 20 is H10000)
  V_ld0.95, V_ld0.995        10,000 people, LD 0.95 or 0.995 (0.98 is L10000)

Simulated data: time and memory only.
"""
import argparse
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [633, 1000, 2000, 5000, 10000, 20000]


def cohorts():
    c = {}
    base = {"n": 10000, "m": 10000, "ld": 0.98, "causal": 2, "traits": 2}
    for n in SIZES:
        c[f"L{n}"] = {**base, "n": n, "traits": 61}
        c[f"H{n}"] = {**base, "n": n, "causal": 20}
    for m in (2000, 20000):
        c[f"V_m{m}"] = {**base, "m": m}
    for k in (1, 5):
        c[f"V_c{k}"] = {**base, "causal": k}
    for ld in (0.95, 0.995):
        c[f"V_ld{ld}"] = {**base, "ld": ld}
    return c


def args_of(s):
    h2 = min(0.9, 150.0 * s["causal"] / s["n"])
    return ["--n", str(s["n"]), "--m", str(s["m"]), "--k", "1", "--fst", "0.01", "--admixed", "0", "--related", "0",
            "--duplicates", "0", "--ld", str(s["ld"]), "--founders", "200", "--spacing", str(1_000_000 // s["m"]),
            "--seed", "20261215", "--traits", str(s["traits"]), "--causal", str(s["causal"]), "--h2", f"{h2:.4g}"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for k, s in cohorts().items():
            print(k, "simulate.py " + " ".join(args_of(s)))
        return
    s = cohorts()[a.name]
    d = os.path.join(a.out, a.name)
    os.makedirs(d, exist_ok=True)
    cmd = [sys.executable, os.path.join(HERE, "simulate.py")] + args_of(s) + ["--out", os.path.join(d, "panel")]
    if a.plan:
        r = subprocess.run(cmd + ["--plan"], capture_output=True, text=True)
        print(r.stderr, end="")
        sys.exit(r.returncode)
    r = subprocess.run(cmd, check=True, capture_output=True, text=True)
    lines = ["command: simulate.py " + " ".join(args_of(s)) + " --out PREFIX", r.stdout.rstrip("\n")]
    for t in range(1, s["traits"] + 1):
        src = os.path.join(d, f"panel.trait{t}.sumstats.tsv")
        dst = os.path.join(d, f"t{t}.txt")
        with open(src) as fi, open(dst, "w") as fo:
            head = fi.readline().rstrip("\n").split("\t")
            ix = {k: i for i, k in enumerate(head)}
            fo.write("SNP\tA1\tA2\tA1_freq\tbeta\tse\tp\tn\n")
            for line in fi:
                v = line.rstrip("\n").split("\t")
                if "NA" in (v[ix["beta"]], v[ix["standard_error"]], v[ix["p_value"]]):
                    continue
                p = float(v[ix["p_value"]])
                fo.write("\t".join([v[ix["rsid"]], v[ix["effect_allele"]], v[ix["other_allele"]], v[ix["effect_allele_frequency"]],
                                    v[ix["beta"]], v[ix["standard_error"]], f"{p:.6g}", v[ix["n"]]]) + "\n")
        lines.append(f"{sha256(dst)}  t{t}.txt")
    open(os.path.join(d, "sim.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
