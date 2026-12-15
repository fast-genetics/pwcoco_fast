#!/usr/bin/env python3
"""Write the job lists of the second measurement round: the original as its README builds it (build A) wherever the first round
only estimated its time, and the port's runs that were still estimates.

    make_readme_jobs.py --order jobs/region_order.tsv --sets20 jobs/sets20.tsv --out jobs_readme [--region NAME]

One list per container and jobs_readme/containers.tsv (name, config, timeout, jobfile), in the format of make_bench_jobs.py.
Paths are relative to the inputs folder given to bench_run.py. What it adds:

  q_sets_*     build A on the 600 pairs of the ten sets that the campaign did not time with build A (all but a sample of 48)
  q_r20_*      build A on the 600 pairs of the ten further regions of the job table of 20 regions
  q_reg_*      build A on data sets 61 to 500 of the region (1 to 60 are timed by the sets and by r_inter, 1 to 20)
  q_w_*        build A on the 4 Mb windows (one run each, up to 2 hours)
  q_chr_*      build A on data sets 4 to 60 against the whole chromosome 6 panel (1 to 3 were run in the first round)
  q_chrx_*     build A on data sets 61 to 500 against the whole chromosome 6 panel
  q_cp_*       the port (--exact and default, one pair per run) on data sets 101 to 500 against the whole chromosome 6 panel

The build-A times that exist already (campaign times, first round) are not run again.
"""
import argparse
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CAMP = os.path.join(HERE, "..", "public", "campaign")
FIELDS = ["job", "series", "program", "mode", "form", "threads", "panel", "sum_stats1", "sum_stats2", "options", "repeat"]
CONT, FILES = [], {}


def read(p):
    return list(csv.DictReader(open(p), delimiter="\t"))


def row(series, program, mode, threads, panel, s1, s2, options, name):
    return dict(job=name, series=series, program=program, mode=mode, form="pair", threads=threads, panel=panel, sum_stats1=s1, sum_stats2=s2,
                options=options, repeat=1)


def add(name, config, jobs, timeout):
    for i, j in enumerate(jobs):
        j["job"] = f"{name}:{i}:{j['job']}"
    FILES[name] = jobs
    CONT.append((name, config, timeout, name + ".tsv"))


def deal(items, n):
    return [items[i::n] for i in range(n) if items[i::n]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--order", required=True)
    ap.add_argument("--sets20", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--region", default="GCST90239676_6_32850007")
    ap.add_argument("--windows", default=os.path.join(HERE, "jobs", "window_index.tsv"))
    a = ap.parse_args()
    LONG = 7200                                   # one run of the original is never allowed more than 2 hours
    sets = read(os.path.join(CAMP, "cases_sets.tsv"))
    times = read(os.path.join(CAMP, "times_sets.tsv"))
    have = {r["case"] for r in times if r["build"] == "pwcoco_A" and r["exit"] == "0" and r["cpu_family_model"] == "25/1"}
    o2 = {r["case"]: float(r["user_s"]) + float(r["sys_s"]) for r in times if r["build"] == "pwcoco_A_O2" and r["exit"] == "0"}
    todo = [c for c in sets if c["case"] not in have]
    todo.sort(key=lambda c: -o2.get(c["case"], 0))             # longest first, dealt round robin: the containers end about together
    for k, part in enumerate(deal(todo, 40)):
        add(f"q_sets_{k}", "c1s", [row("totals_sets_readme", "orig_A", "-", 1, c["panel"], c["sum_stats1"], c["sum_stats2"], c["options"], c["case"]) for c in part], LONG)

    camp_regions = {r["region"] for r in read(os.path.join(CAMP, "sets.tsv"))}
    new = [r for r in read(a.sets20) if r["region"] not in camp_regions]
    jobs = [row("regions20_readme", "orig_A", "-", 1, "panels/" + r["window"], f"sets/{r['region']}/gwas.txt", r["file"], "",
                f"{r['region']}_{os.path.basename(r['file'])}") for r in new]
    for k, part in enumerate(deal(jobs, 40)):
        add(f"q_r20_{k}", "c1s", part, LONG)

    R = a.region
    files = [o["file"] for o in read(a.order)]
    chrom = R.split("_")[1]
    win = [r for r in read(os.path.join(CAMP, "sets.tsv")) if r["region"] == R][0]["window"]
    panel, whole = f"panels/{win}", f"data/kg38_eur_chr{chrom}"
    s1 = f"sets/{R}/gwas.txt"
    jobs = [row("region_pair", "orig_A", "-", 1, panel, s1, files[i], "", f"d{i + 1}_A") for i in range(60, 500)]
    for k, part in enumerate(deal(jobs, 12)):
        add(f"q_reg_{k}", "c1s", part, LONG)

    for r in read(a.windows):
        if int(r["window_kb"]) == 4000:
            add(f"q_w_{r['locus']}", "c1m", [row("scaling_window", "orig_A", "-", 1, r["panel"], r["sum_stats1"], r["sum_stats2"], "", f"{r['locus']}_4000kb_A")], LONG)

    jobs = [row("chrom_pair", "orig_A", "-", 1, whole, s1, files[i], "", f"d{i + 1}_A") for i in range(3, 60)]
    for k, part in enumerate(deal(jobs, 19)):
        add(f"q_chr_{k}", "c1m", part, LONG)

    jobs = [row("chrom_pair", "orig_A", "-", 1, whole, s1, files[i], "", f"d{i + 1}_A") for i in range(60, 500)]
    for k, part in enumerate(deal(jobs, 44)):
        add(f"q_chrx_{k}", "c1m", part, LONG)

    jobs = []
    for i in range(100, 500):
        jobs += [row("chrom_pair", "port", "exact", 1, whole, s1, files[i], "", f"d{i + 1}_exact"), row("chrom_pair", "port", "default", 1, whole, s1, files[i], "", f"d{i + 1}_default")]
    for k, part in enumerate(deal(list(zip(jobs[0::2], jobs[1::2])), 4)):
        add(f"q_cp_{k}", "c1m", [j for p in part for j in p], 3600)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "containers.tsv"), "w") as f:
        f.write("name\tconfig\ttimeout\tjobfile\n")
        for c in CONT:
            f.write("\t".join(str(x) for x in c) + "\n")
    for name, js in FILES.items():
        with open(os.path.join(a.out, name + ".tsv"), "w") as f:
            f.write("\t".join(FIELDS) + "\n")
            for j in js:
                f.write("\t".join(str(j[k]) for k in FIELDS) + "\n")
    print(len(CONT), "containers,", sum(len(v) for v in FILES.values()), "runs")


if __name__ == "__main__":
    main()
