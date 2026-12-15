#!/usr/bin/env python3
"""Write the benchmark's job lists: jobs/containers.tsv and one jobs/<name>.tsv per container.

    make_bench_jobs.py --order region_order.tsv --windows win_index.tsv --out jobs [--region NAME] [--probe]

A container is one machine with the given cores and memory; its jobs run one after the other (bench_run.py). The list of
containers says how many cores each gets: a run with T threads has T cores to itself, a run with one thread has one.
Paths are relative to the inputs folder given to bench_run.py: the campaign's own inputs (panels/, campaign/, sets/), the
public panels (data/kg38_eur_chr<N>), and what make_bench_inputs.py wrote (region/, win/, sim/, panels/).

  totals    tp_*, ts_*, ts_rerun, tb1, tb8
  region    r_inter, r_o2_*, r_port_*, r_b1, r_b8 (region-cut panel); c_o2_*, c_a_*, c_port_*, c_b1, c_b8 (whole chromosome)
  hard      h_chr1, h_chr6
  scaling   w_* (variants), p_* (panel people, public and simulated), s_* (simulated), t_* (threads of the batch)
"""
import argparse
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CAMP = os.path.join(HERE, "..", "public", "campaign")
FIELDS = ["job", "series", "program", "mode", "form", "threads", "panel", "sum_stats1", "sum_stats2", "options", "repeat"]
NL = [1, 5, 10, 20, 40, 60, 100, 200, 300, 400, 500]
CONT, FILES = [], {}


def row(series, program, mode, form, threads, panel, s1, s2, options="", repeat=1, name=None):
    return dict(job=name or f"{series}", series=series, program=program, mode=mode, form=form, threads=threads, panel=panel, sum_stats1=s1,
                sum_stats2=s2, options=options, repeat=repeat)


PORT_ONLY = False


def add(name, config, jobs, timeout=3600):
    if PORT_ONLY:
        jobs = [j for j in jobs if j["program"] == "port"]
        if not jobs:
            return
        name = name + "_port"
    for i, j in enumerate(jobs):
        j["job"] = f"{name}:{i}:{j['job']}"
    FILES[name] = jobs
    CONT.append((name, config, timeout, name + ".tsv"))


def shards(items, n):
    return [items[i::n] for i in range(n)]


def read(p):
    return list(csv.DictReader(open(p), delimiter="\t"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--order", required=True)
    ap.add_argument("--windows", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--region", default="GCST90239676_6_32850007")
    ap.add_argument("--sets20", help="sets.tsv of make_sets.py --regions 20 (region, gwas, window, dataset, file): adds the 20 x 60 job table")
    ap.add_argument("--port-only", action="store_true", help="only the runs of the port (the original's runs are kept from an earlier list)")
    a = ap.parse_args()
    global PORT_ONLY
    PORT_ONLY = a.port_only
    pairs = read(os.path.join(CAMP, "cases_pairs.tsv"))
    sets = read(os.path.join(CAMP, "cases_sets.tsv"))
    times_sets = read(os.path.join(CAMP, "times_sets.tsv"))

    # ---- totals of the public campaign
    for k, part in enumerate(shards(pairs, 8)):
        jobs = []
        for c in part:
            for mode in ("exact", "default"):
                jobs.append(row("totals_pairs", "port", mode, "pair", 1, c["panel"], c["sum_stats1"], c["sum_stats2"], c["options"], name=f"{c['case']}_{mode}"))
        add(f"tp_{k}", "c1", jobs)
    for k, part in enumerate(shards(sets, 8)):
        jobs = []
        for c in part:
            for mode in ("exact", "default"):
                jobs.append(row("totals_sets", "port", mode, "pair", 1, c["panel"], c["sum_stats1"], c["sum_stats2"], c["options"], name=f"{c['case']}_{mode}"))
        add(f"ts_{k}", "c1", jobs)
    other = sorted({r["case"] for r in times_sets if r["build"] == "pwcoco_A_O2" and r["cpu_family_model"] != "25/1"})
    byc = {c["case"]: c for c in sets}
    add("ts_rerun", "c1", [row("totals_sets_rerun", "orig_A_O2", "-", "pair", 1, byc[c]["panel"], byc[c]["sum_stats1"], byc[c]["sum_stats2"], "", name=c) for c in other])
    groups = sorted({c["group"] for c in sets})
    for T, cfg in ((1, "c1"), (8, "c8")):
        jobs = []
        for rep in (1, 2):
            for g in groups:
                cs = [c for c in sets if c["group"] == g]
                for mode in ("default", "exact"):
                    jobs.append(row("totals_sets_batch", "port", mode, "batch", T, cs[0]["panel"], cs[0]["sum_stats1"], ",".join(c["sum_stats2"] for c in cs), "", rep,
                                    name=f"{g}_{mode}_{T}t"))
        add(f"tb{T}", cfg, jobs)

    # a sample of 107 campaign pairs (every tenth) run again with the original (the README build only where it takes under 20 s) and the port: its peak memory (the campaign's
    # recorded peak memory is the size of the timing script, about 40 MB, not the program's) and its time on today's machine
    jobs = []
    recA = {r["case"]: float(r["user_s"]) + float(r["sys_s"]) for r in read(os.path.join(CAMP, "times_pairs.tsv")) if r["build"] == "pwcoco_A"}
    for c in pairs[::10]:
        for prog, mode in (("orig_A_O2", "-"), ("orig_A", "-"), ("port", "exact"), ("port", "default")):
            if prog == "orig_A" and recA.get(c["case"], 1e9) > 20:       # the README build needs hours on the whole sample; its peak memory is the -O2 build's
                continue
            jobs.append(row("memory_sample", prog, mode, "pair", 1, c["panel"], c["sum_stats1"], c["sum_stats2"], c["options"], name=f"{c['case']}_{prog}_{mode}"))
    add("m_sample", "c1", jobs, 3600)

    # ---- one region against N data sets
    R = a.region
    order = read(a.order)
    files = [o["file"] for o in order]
    chrom, start = R.split("_")[1], R.split("_")[2]
    win = [r for r in read(os.path.join(CAMP, "sets.tsv")) if r["region"] == R][0]["window"]
    panel, whole = f"panels/{win}", f"data/kg38_eur_chr{chrom}"
    s1 = f"sets/{R}/gwas.txt"

    def one(series, prog, mode, p, f, name, threads=1):
        return row(series, prog, mode, "pair", threads, p, s1, f, "", name=name)

    inter = []
    for i, f in enumerate(files[:20], 1):
        if i <= 5:
            inter.append(one("region_pair", "orig_README", "-", panel, f, f"d{i}_readme"))
        inter += [one("region_pair", "orig_A", "-", panel, f, f"d{i}_A"), one("region_pair", "orig_A_O2", "-", panel, f, f"d{i}_A_O2"),
                  one("region_pair", "port", "exact", panel, f, f"d{i}_exact"), one("region_pair", "port", "default", panel, f, f"d{i}_default")]
    add("r_inter", "c1", inter, 3600)
    for k, part in enumerate(shards(list(range(60, 500)), 11)):
        add(f"r_o2_{k}", "c1", [one("region_pair", "orig_A_O2", "-", panel, files[i], f"d{i + 1}_A_O2") for i in part])
    port_ix = list(range(20, 500))
    for k, part in enumerate(shards(port_ix, 8)):
        jobs = []
        for i in part:
            jobs += [one("region_pair", "port", "exact", panel, files[i], f"d{i + 1}_exact"), one("region_pair", "port", "default", panel, files[i], f"d{i + 1}_default")]
        add(f"r_port_{k}", "c1", jobs)

    def batches(series, p, T, reps_default, reps_exact):
        jobs = []
        for N in NL:
            for rep in range(1, max(reps_default, reps_exact) + 1):
                for mode, reps in (("default", reps_default), ("exact", reps_exact)):
                    if rep <= reps:
                        jobs.append(row(series, "port", mode, "batch", T, p, s1, ",".join(files[:N]), "", rep, name=f"N{N}_{mode}_{T}t"))
        return jobs
    add("r_b1", "c1big", batches("region_batch", panel, 1, 2, 2))
    add("r_b8", "c8", batches("region_batch", panel, 8, 2, 1))

    # ---- the same on the panel of the whole chromosome
    for i in range(10):
        add(f"c_o2_{i}", "c1big", [one("chrom_pair", "orig_A_O2", "-", whole, files[i], f"d{i + 1}_A_O2")], 3300)
    for i in range(3):
        add(f"c_a_{i}", "c1big", [one("chrom_pair", "orig_A", "-", whole, files[i], f"d{i + 1}_A")], 3300)
    for k, part in enumerate(shards(list(range(100)), 4)):
        jobs = []
        for i in part:
            jobs += [one("chrom_pair", "port", "exact", whole, files[i], f"d{i + 1}_exact"), one("chrom_pair", "port", "default", whole, files[i], f"d{i + 1}_default")]
        add(f"c_port_{k}", "c1big", jobs)
    add("c_b1", "c1big", batches("chrom_batch", whole, 1, 1, 1))
    add("c_b8", "c8", batches("chrom_batch", whole, 8, 1, 0))

    # ---- hard cases: a whole chromosome 1 and 6 with the 42-signal region and with the MHC region of 23 signals
    hard = {"chr1": "GCST90239658_1_108774968_QTD000356_ENSG00000181754", "chr6": "GCST90239664_6_31410718_QTD000356_ENSG00000196735"}
    byp = {c["case"]: c for c in pairs}
    for tag, case in hard.items():
        c = byp[case]
        c_whole = f"data/kg38_eur_{tag}"
        jobs = []
        for prog, mode in (("port", "exact"), ("port", "default"), ("orig_A_O2", "-"), ("orig_A", "-")):
            jobs.append(row("hard_whole_chrom", prog, mode, "pair", 1, c_whole, c["sum_stats1"], c["sum_stats2"], c["options"], name=f"{case}_{prog}_{mode}"))
        add(f"h_{tag}", "c1big", jobs, 3300)

    # ---- scaling: variants in the region (two real loci, windows of 0.1 to 4 Mb)
    win_ix = read(a.windows)
    for r in win_ix:
        kb = int(r["window_kb"])
        jobs = [row("scaling_window", "port", "exact", "pair", 1, r["panel"], r["sum_stats1"], r["sum_stats2"], "", name=f"{r['locus']}_{kb}kb_exact"),
                row("scaling_window", "port", "default", "pair", 1, r["panel"], r["sum_stats1"], r["sum_stats2"], "", name=f"{r['locus']}_{kb}kb_default"),
                row("scaling_window", "orig_A_O2", "-", "pair", 1, r["panel"], r["sum_stats1"], r["sum_stats2"], "", name=f"{r['locus']}_{kb}kb_A_O2")]
        if kb <= 2000:
            jobs.append(row("scaling_window", "orig_A", "-", "pair", 1, r["panel"], r["sum_stats1"], r["sum_stats2"], "", name=f"{r['locus']}_{kb}kb_A"))
        add(f"w_{r['locus']}_{kb}", "c1big", jobs, 3300)
    # panel people: 633 (the 1 Mb window above) and 3,202 (public); simulated 2,000 / 10,000 / 50,000
    for r in win_ix:
        if int(r["window_kb"]) == 1000:
            p3202 = f"panels/all_{r['chr']}_{r['start']}_{r['end']}"
            jobs = []
            for prog, mode in (("port", "exact"), ("port", "default"), ("orig_A_O2", "-"), ("orig_A", "-")):
                jobs.append(row("scaling_panel", prog, mode, "pair", 1, p3202, r["sum_stats1"], r["sum_stats2"], "", name=f"{r['locus']}_3202_{prog}_{mode}"))
            add(f"p_{r['locus']}_3202", "c1big", jobs, 3300)
    for n in (2000, 10000, 50000):
        jobs = []
        for prog, mode in (("port", "exact"), ("port", "default"), ("orig_A_O2", "-"), ("orig_A", "-")):
            jobs.append(row("scaling_sim_panel", prog, mode, "pair", 1, f"sim/n{n}/panel", f"sim/n{n}/gwas.txt", f"sim/n{n}/eqtl.txt", "", name=f"sim{n}_{prog}_{mode}"))
        add(f"s_{n}", "c1big", jobs, 3300)

    # ---- threads of the batch: one region against 60 data sets, 1 to 16 threads
    for T in (1, 2, 4, 8, 16):
        jobs = []
        for rep in (1, 2, 3):
            jobs.append(row("threads_batch", "port", "default", "batch", T, panel, s1, ",".join(files[:60]), "", rep, name=f"N60_default_{T}t"))
        for rep in (1, 2):
            jobs.append(row("threads_batch", "port", "exact", "batch", T, panel, s1, ",".join(files[:60]), "", rep, name=f"N60_exact_{T}t"))
        add(f"t_{T}", f"c{T}", jobs)

    # ---- twenty regions of 60 data sets in one call (a job table), against the same 1,200 pairs run one by one
    if a.sets20:
        s20 = read(a.sets20)
        regs = []
        for r in s20:
            if not regs or regs[-1][0] != r["region"]:
                regs.append((r["region"], r["window"], []))
            regs[-1][2].append(r["file"])
        spec = ";".join(f"panels/{w}|sets/{g}/gwas.txt|{','.join(fl)}" for g, w, fl in regs)
        for T, cfg in ((1, "c1big"), (8, "c8")):
            jobs = []
            for rep in (1, 2):
                jobs.append(row("regions20_table", "port", "default", "table", T, "panels/" + regs[0][1], "-", spec, "", rep, name=f"r20_default_{T}t"))
            jobs.append(row("regions20_table", "port", "exact", "table", T, "panels/" + regs[0][1], "-", spec, "", 1, name=f"r20_exact_{T}t"))
            add(f"r20_table_{T}t", cfg, jobs)
        allp = [(g, w, f) for g, w, fl in regs for f in fl]
        for k, part in enumerate(shards(allp, 6)):
            jobs = []
            for g, w, f in part:
                for mode in ("default", "exact"):
                    jobs.append(row("regions20_pair", "port", mode, "pair", 1, "panels/" + w, f"sets/{g}/gwas.txt", f, "", name=f"{g}_{os.path.basename(f)}_{mode}"))
            add(f"r20_pair_{k}", "c1", jobs)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "containers.tsv"), "w") as f:
        f.write("name\tconfig\ttimeout\tjobfile\n")
        for c in CONT:
            f.write("\t".join(str(x) for x in c) + "\n")
    for name, jobs in FILES.items():
        with open(os.path.join(a.out, name + ".tsv"), "w") as f:
            f.write("\t".join(FIELDS) + "\n")
            for j in jobs:
                f.write("\t".join(str(j[k]) for k in FIELDS) + "\n")
    print(len(CONT), "containers,", sum(len(v) for v in FILES.values()), "runs")


if __name__ == "__main__":
    main()
