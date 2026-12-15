#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Peak memory and CPU time of the batch mode as the batch grows: one region against N data sets,
R regions against 60 each, the thread ladder, and a batch of one against a two-file run.

    batch_scaling.py --binary LABEL=PATH [--binary LABEL=PATH ...] --campaign-inputs DIR --bench-inputs DIR
                     --order validation/bench/jobs/region_order.tsv --cases validation/public/campaign/cases_sets.tsv
                     --local SCRATCH --out RESULT.tsv [--what one,n,ladder,regions] [--chrom-panel PREFIX]
                     [--n 1,60,500] [--threads 1,8] [--ladder 1,2,4,8,16] [--regions 20] [--repeat 1] [--mode default]

Inputs are copied to SCRATCH first (local disk). The data sets of the region come in the order of
region_order.tsv (paths starting `sets/` are in the campaign's inputs, `region/` in the benchmark's).
`regions`: the 10 sets of cases_sets.tsv, each copied as many times as needed for R regions under
new names (panel, GWAS and data sets), as one --batch table, rows region by region; also each set
alone as a batch at the same thread count. Every run is one child process; CPU (user + system),
wall and peak memory from wait4. Writes one row per run: what, binary, threads, n_jobs, exit,
cpu_s, wall_s, peak_mb.
"""
import argparse
import csv
import os
import shutil
import subprocess
import time

PANEL_EXT = (".bed", ".bim", ".fam")


def run(cmd, cwd):
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    err = p.stderr.read()
    _, st, ru = os.wait4(p.pid, 0)
    return os.waitstatus_to_exitcode(st), time.perf_counter() - t0, ru.ru_utime + ru.ru_stime, ru.ru_maxrss / 1024.0, err.decode(errors="replace")


def copy(src, dst):
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", action="append", required=True)
    for x in ("--campaign-inputs", "--bench-inputs", "--order", "--cases", "--local", "--out"):
        ap.add_argument(x, required=True)
    ap.add_argument("--what", default="one,n,ladder,regions")
    ap.add_argument("--chrom-panel", default="")
    ap.add_argument("--n", default="1,60,500")
    ap.add_argument("--threads", default="1,8")
    ap.add_argument("--ladder", default="1,2,4,8,16")
    ap.add_argument("--regions", type=int, default=20)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--mode", default="default", choices=["default", "exact"])
    a = ap.parse_args()
    bins = [b.split("=", 1) for b in a.binary]
    what = a.what.split(",")
    L = a.local
    os.makedirs(L, exist_ok=True)
    mode = ["--exact"] if a.mode == "exact" else []

    def src(rel):
        return os.path.join(a.bench_inputs if rel.startswith("region/") else a.campaign_inputs, rel)

    order = [r["file"] for r in csv.DictReader(open(a.order), delimiter="\t")]
    sets = {}
    for r in csv.DictReader(open(a.cases), delimiter="\t"):
        g = sets.setdefault(r["group"], {"panel": r["panel"], "gwas": r["sum_stats1"], "data": []})
        g["data"].append(r["sum_stats2"])
    region = "GCST90239676_6_32850007"
    rpanel, rgwas = sets[region]["panel"], sets[region]["gwas"]
    nmax = max(int(x) for x in a.n.split(",")) if "n" in what else 60
    for rel in [rpanel + e for e in PANEL_EXT] + [rgwas] + order[:nmax]:
        copy(src(rel), os.path.join(L, rel))
    if a.chrom_panel:
        for e in PANEL_EXT:
            copy(a.chrom_panel + e, os.path.join(L, "chrom", "panel" + e))

    out = open(a.out, "w")
    out.write("what\tbinary\tthreads\tn_jobs\texit\tcpu_s\twall_s\tpeak_mb\n")

    def measure(label, args, threads, n, cwd=L):
        for lab, exe in bins:
            best = None
            for _ in range(a.repeat):
                d = os.path.join(L, "w")
                os.makedirs(d, exist_ok=True)
                code, wall, cpu, mb, err = run([exe] + args + ["--out", os.path.join(d, "res"), "--log", os.path.join(d, "log"), "--threads", str(threads)] + mode, cwd)
                for f in os.listdir(d):
                    os.remove(os.path.join(d, f))
                if best is None or cpu < best[2]:
                    best = (code, wall, cpu, mb)
                if code not in (0, 1):
                    print(label, lab, "exit", code, err[-500:], flush=True)
            out.write(f"{label}\t{lab}\t{threads}\t{n}\t{best[0]}\t{best[2]:.3f}\t{best[1]:.3f}\t{best[3]:.1f}\n")
            out.flush()
            print(label, lab, threads, n, best, flush=True)

    with open(os.path.join(L, "list500.txt"), "w") as f:
        f.write("".join(os.path.join(L, r) + "\n" for r in order[:nmax]))

    def listfile(n):
        p = os.path.join(L, f"list{n}.txt")
        with open(p, "w") as f:
            f.write("".join(os.path.join(L, r) + "\n" for r in order[:n]))
        return p

    if "one" in what:
        panels = [("region", rpanel)] + ([("chrom", "chrom/panel")] if a.chrom_panel else [])
        for name, pan in panels:
            base = ["--bfile", pan, "--sum_stats1", rgwas, "--sum_stats2", order[0]]
            measure(f"two_file_{name}", base, 1, 1)
            measure(f"batch_of_one_{name}", ["--bfile", pan, "--sum_stats1", rgwas, "--sum_stats2_list", listfile(1)], 1, 1)
    if "n" in what:
        for n in [int(x) for x in a.n.split(",")]:
            for t in [int(x) for x in a.threads.split(",")]:
                measure(f"region_1x{n}", ["--bfile", rpanel, "--sum_stats1", rgwas, "--sum_stats2_list", listfile(n)], t, n)
    if "ladder" in what:
        for t in [int(x) for x in a.ladder.split(",")]:
            measure("ladder_1x60", ["--bfile", rpanel, "--sum_stats1", rgwas, "--sum_stats2_list", listfile(60)], t, 60)
    if "regions" in what:
        groups = sorted(sets)
        rows = []
        for k in range(a.regions):
            g = sets[groups[k % len(groups)]]
            rdir = f"regions/r{k:02d}"
            for e in PANEL_EXT:
                copy(src(g["panel"] + e), os.path.join(L, rdir, "panel" + e))
            copy(src(g["gwas"]), os.path.join(L, rdir, "gwas.txt"))
            os.makedirs(os.path.join(L, rdir, "out"), exist_ok=True)
            for rel in g["data"]:
                dst = os.path.join(rdir, "datasets", os.path.basename(rel))
                copy(src(rel), os.path.join(L, dst))
                rows.append((f"{rdir}/gwas.txt", dst, f"{rdir}/panel", f"{rdir}/out/res"))
        with open(os.path.join(L, "regions.tsv"), "w") as f:
            f.write("sum_stats1\tsum_stats2\tbfile\tout\n" + "".join("\t".join(r) + "\n" for r in rows))
        for t in [int(x) for x in a.threads.split(",")]:
            measure(f"regions_{a.regions}x60", ["--batch", "regions.tsv"], t, len(rows))
            for k in range(len(groups)):
                rdir = f"regions/r{k:02d}"
                lst = os.path.join(L, f"set{k}.txt")
                with open(lst, "w") as f:
                    f.write("".join(os.path.join(L, r[1]) + "\n" for r in rows if r[0].startswith(rdir + "/")))
                measure(f"set_alone_{groups[k]}", ["--bfile", f"{rdir}/panel", "--sum_stats1", f"{rdir}/gwas.txt", "--sum_stats2_list", lst], t, 60)


if __name__ == "__main__":
    main()
