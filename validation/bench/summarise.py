#!/usr/bin/env python3
"""Make the tables and the chart data of docs/BENCHMARKS.md from the raw result tables.

    summarise.py [RESULTS_DIR] [OUT_DIR]        (defaults: results/ next to this script; results/derived/)

Reads RESULTS_DIR/*.tsv (what bench_run.py wrote, one file per container) and the original's timings recorded in the
campaign (../public/campaign/times_*.tsv). Writes OUT_DIR/*.tsv (the data the charts are made from, plot.py) and
OUT_DIR/tables.md (the tables of the page). CPU time is user plus system seconds. Of repeated runs the one with the least
CPU time counts. A number that is an estimate carries the word "estimate" in the tables and "estimate" = 1 in the data.
"""
import csv
import glob
import os
import statistics as st
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
CAMP = os.path.join(HERE, "..", "public", "campaign")
RES = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(RES, "derived")
REGION = "GCST90239676_6_32850007"
NL = [1, 5, 10, 20, 40, 60, 100, 200, 300, 400, 500]
os.makedirs(OUT, exist_ok=True)
md = []


def read(p):
    return list(csv.DictReader(open(p), delimiter="\t"))


def f(x):
    return float(x)


def fmt(v, d=None):
    if v is None:
        return ""
    if d is not None:
        return f"{v:,.{d}f}"
    if v >= 100:
        return f"{v:,.0f}"
    if v >= 10:
        return f"{v:.1f}"
    if v >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def table(head, rows):
    md.append("| " + " | ".join(head) + " |")
    md.append("|" + "|".join("---:" if i else "---" for i in range(len(head))) + "|")
    for r in rows:
        md.append("| " + " | ".join(str(x) for x in r) + " |")
    md.append("")


def write(name, head, rows):
    with open(os.path.join(OUT, name), "w") as fh:
        fh.write("\t".join(head) + "\n")
        for r in rows:
            fh.write("\t".join("" if x is None else (f"{x:.4f}" if isinstance(x, float) else str(x)) for x in r) + "\n")


# ---------------------------------------------------------------- the measured runs, best of the repeats
runs = []
for p in sorted(glob.glob(os.path.join(RES, "*.tsv"))):
    runs += read(p)
best = {}
for r in runs:
    name = r["job"].split(":", 2)[2] if r["job"].count(":") >= 2 else r["job"]
    key = (r["series"], name, r["program"], r["mode"], r["form"], r["threads"])
    c = f(r["cpu_s"])
    if r["exit"] != "0" and key in best and best[key]["exit"] == "0":
        continue
    if key not in best or (r["exit"] == "0" and (best[key]["exit"] != "0" or c < f(best[key]["cpu_s"]))):
        best[key] = r
        r["_name"] = name


def sel(series, program=None, mode=None, form=None, threads=None):
    out = []
    for k, r in best.items():
        if k[0] == series and (program is None or k[2] == program) and (mode is None or k[3] == mode) and (form is None or k[4] == form) \
                and (threads is None or k[5] == str(threads)):
            out.append(r)
    return out


def cpu(r):
    return f(r["cpu_s"])


# ---------------------------------------------------------------- the original's recorded times
pairs_c = read(os.path.join(CAMP, "cases_pairs.tsv"))
sets_c = read(os.path.join(CAMP, "cases_sets.tsv"))
tp = read(os.path.join(CAMP, "times_pairs.tsv"))
ts = read(os.path.join(CAMP, "times_sets.tsv"))


def rec(rows, build, zen3=True):
    d = {}
    for r in rows:
        if r["build"] == build and r["exit"] == "0" and (not zen3 or r["cpu_family_model"] == "25/1"):
            d[r["case"]] = (f(r["user_s"]) + f(r["sys_s"]), f(r["wall_s"]), f(r["maxrss_kb"]) / 1024)
    return d


rp = {b: rec(tp, b) for b in ("pwcoco_A", "pwcoco_A_O2", "pwcoco")}
rs = {b: rec(ts, b) for b in ("pwcoco_A", "pwcoco_A_O2", "pwcoco")}
for r in sel("totals_sets_rerun"):                         # the 30 set runs that the campaign had made on another CPU
    rs["pwcoco_A_O2"][r["_name"]] = (cpu(r), f(r["wall_s"]), f(r["peak_mb"]))
tot = {}                                                   # (scope, label) -> dict


def addtot(scope, label, n, c, w, mem_max, kind="measured", note=""):
    tot[(scope, label)] = dict(scope=scope, label=label, runs=n, cpu=c, wall=w, mem=mem_max, kind=kind, note=note)


# ---- the 1,063 pairs
pa, po = rp["pwcoco_A"], rp["pwcoco_A_O2"]
ids = [c["case"] for c in pairs_c]
miss = [i for i in ids if i not in pa or i not in po]
addtot("pairs", "original, README build (build A)", len(ids) - len(miss), sum(pa[i][0] for i in ids if i in pa), sum(pa[i][1] for i in ids if i in pa), None)
addtot("pairs", "original -O2 (build A)", len(ids) - len(miss), sum(po[i][0] for i in ids if i in po), sum(po[i][1] for i in ids if i in po), None)
rd = rp["pwcoco"]
samp = [i for i in rd if i in pa]
ratio_readme_A = sum(rd[i][0] for i in samp) / sum(pa[i][0] for i in samp) if samp else None
for mode in ("exact", "default"):
    rr = [r for r in sel("totals_pairs", "port", mode)]
    addtot("pairs", f"port two-file {mode}", len(rr), sum(map(cpu, rr)), sum(f(r["wall_s"]) for r in rr), max([f(r["peak_mb"]) for r in rr] or [0]))

# ---- the 600 set pairs
so = rs["pwcoco_A_O2"]
sid = [c["case"] for c in sets_c]
O2_total = sum(so[i][0] for i in sid if i in so)
O2_wall = sum(so[i][1] for i in sid if i in so)
n_o2 = sum(1 for i in sid if i in so)
sa, sr = rs["pwcoco_A"], rs["pwcoco"]
sampA = [i for i in sa if i in so]
rA = sum(sa[i][0] for i in sampA) / sum(so[i][0] for i in sampA) if sampA else None
sampR = [i for i in sr if i in so]
rR = sum(sr[i][0] for i in sampR) / sum(so[i][0] for i in sampR) if sampR else None
addtot("sets", "original -O2 (build A)", n_o2, O2_total, O2_wall, None)
if rA:
    addtot("sets", "original, README build (build A)", len(sid), O2_total * rA, O2_wall * sum(sa[i][1] for i in sampA) / sum(so[i][1] for i in sampA), None, "estimate",
           f"-O2 total times {rA:.2f}, the ratio build A / -O2 of {len(sampA)} sampled pairs")
for mode in ("exact", "default"):
    rr = sel("totals_sets", "port", mode)
    addtot("sets", f"port two-file {mode}", len(rr), sum(map(cpu, rr)), sum(f(r["wall_s"]) for r in rr), max([f(r["peak_mb"]) for r in rr] or [0]))
for T in (1, 8):
    for mode in ("exact", "default"):
        rr = [r for r in sel("totals_sets_batch", "port", mode, "batch", T)]
        addtot("sets", f"port batch {mode}, {T} thread{'s' if T > 1 else ''}", len(rr), sum(map(cpu, rr)), sum(f(r["wall_s"]) for r in rr), max([f(r["peak_mb"]) for r in rr] or [0]))

msamp = defaultdict(list)
for r in sel("memory_sample"):
    msamp[r["program"]].append(f(r["peak_mb"]))
for (scope, lab), t in tot.items():
    if scope == "pairs" and t["mem"] is None and msamp.get("orig_A_O2"):
        t["mem"] = max(msamp["orig_A_O2"])
        t["note"] = "peak memory: largest of a sample of 107 pairs run again (the build does not change it)"
md.append("## totals\n")
for scope, title in (("pairs", "1,063 pairs, one thread each"), ("sets", "10 sets of 60 (600 pairs), one thread each")):
    rows = []
    for (s, lab), t in tot.items():
        if s == scope:
            rows.append([lab + (" (estimate)" if t["kind"] == "estimate" else ""), t["runs"], fmt(t["cpu"], 0), fmt(t["wall"], 0), fmt(t["mem"]) if t["mem"] else "", t["note"]])
    md.append(f"**{title}**\n")
    table(["program", "runs", "CPU s", "wall s", "peak MB (largest run)", "note"], rows)
if ratio_readme_A:
    md.append(f"README build against build A on the {len(samp)} sampled pairs: CPU time ratio {ratio_readme_A:.3f}.\n")
write("totals.tsv", ["scope", "label", "runs", "cpu_s", "wall_s", "peak_mb", "kind"], [[t["scope"], t["label"], t["runs"], t["cpu"], t["wall"], t["mem"], t["kind"]] for t in tot.values()])

# ---------------------------------------------------------------- one region against N data sets
order = read(os.path.join(HERE, "jobs", "region_order.tsv"))
files = [o["file"] for o in order]
kinds = [o["kind"] for o in order]
case_of = {c["sum_stats2"]: c["case"] for c in sets_c}
o2 = {}                                                    # data set position (1-based) -> CPU of the -O2 run
for i, fl in enumerate(files, 1):
    if fl in case_of and case_of[fl] in so:
        o2[i] = (so[case_of[fl]][0], so[case_of[fl]][1], "recorded")
for r in sel("region_pair", "orig_A_O2"):
    i = int(r["_name"].split("_")[0][1:])
    o2.setdefault(i, (cpu(r), f(r["wall_s"]), "measured"))
inter = {}
for r in sel("region_pair"):
    nm = r["_name"]
    i = int(nm.split("_")[0][1:])
    tag = nm.split("_", 1)[1]
    inter.setdefault(tag, {})[i] = r
aA = {i: r for i, r in inter.get("A", {}).items()}
ratioA = None
if aA:
    ratioA = sum(cpu(aA[i]) for i in aA) / sum(cpu(inter["A_O2"][i]) for i in aA)
rdme = inter.get("readme", {})
ratioR = sum(cpu(rdme[i]) for i in rdme) / sum(cpu(inter["A"][i]) for i in rdme) if rdme else None
port_pair = {"exact": {}, "default": {}}
for mode in ("exact", "default"):
    for r in sel("region_pair", "port", mode):
        port_pair[mode][int(r["_name"].split("_")[0][1:])] = r


def prefix(d, N, k=0, default=None):
    v = 0.0
    for i in range(1, N + 1):
        if i not in d:
            return default
        v += d[i][k] if isinstance(d[i], tuple) else (cpu(d[i]) if k == 0 else (f(d[i]["wall_s"]) if k == 1 else f(d[i]["peak_mb"])))
    return v


def batch(series, mode, T, N):
    for r in sel(series, "port", mode, "batch", T):
        if r["_name"] == f"N{N}_{mode}_{T}t":
            return r
    return None


def panel_series(series_b, label, oN, aN, pN):
    """rows for the N ladder: original -O2, README build, port two-file exact/default, batch 1 and 8 threads"""
    rows, data = [], []
    for N in NL:
        row = dict(N=N)
        # -O2: the sum of N separate runs; measured where the runs exist
        if label == "region":
            v = prefix(o2, N, 0)
            row["o2"], row["o2_est"] = v, 0
            row["a"], row["a_est"] = (prefix({i: (cpu(r),) for i, r in aA.items()}, N, 0) if N <= max(aA or [0]) else ((v * ratioA) if (v and ratioA) else None)), int(N > max(aA or [0]))
            row["pe"] = prefix(port_pair["exact"], N, 0)
            row["pd"] = prefix(port_pair["default"], N, 0)
        else:
            o = {int(r["_name"].split("_")[0][1:]): r for r in sel("chrom_pair", "orig_A_O2")}
            a_ = {int(r["_name"].split("_")[0][1:]): r for r in sel("chrom_pair", "orig_A")}
            pe = {int(r["_name"].split("_")[0][1:]): r for r in sel("chrom_pair", "port", "exact")}
            pd_ = {int(r["_name"].split("_")[0][1:]): r for r in sel("chrom_pair", "port", "default")}
            if o:
                mo = sum(cpu(r) for r in o.values() if r["exit"] == "0") / max(1, sum(1 for r in o.values() if r["exit"] == "0"))
                row["o2"] = sum(cpu(o[i]) for i in range(1, N + 1)) if N <= len(o) and all(i in o and o[i]["exit"] == "0" for i in range(1, N + 1)) else mo * N
                row["o2_est"] = int(not (N <= len(o) and all(i in o and o[i]["exit"] == "0" for i in range(1, N + 1))))
                rr = (sum(cpu(a_[i]) for i in a_ if a_[i]["exit"] == "0") / sum(cpu(o[i]) for i in a_ if a_[i]["exit"] == "0")) if a_ and any(a_[i]["exit"] == "0" for i in a_) else None
                row["a"] = row["o2"] * rr if rr else None
                row["a_est"] = 1
            for nm, d in (("pe", pe), ("pd", pd_)):
                if d:
                    mean = sum(cpu(r) for r in d.values()) / len(d)
                    row[nm] = sum(cpu(d[i]) for i in range(1, N + 1)) if all(i in d for i in range(1, N + 1)) else mean * N
                    row[nm + "_est"] = int(not all(i in d for i in range(1, N + 1)))
        for nm, mode, T in (("b1", "default", 1), ("b1x", "exact", 1), ("b8", "default", 8)):
            r = batch(series_b, mode, T, N)
            row[nm] = cpu(r) if r else None
            row[nm + "_wall"] = f(r["wall_s"]) if r else None
            row[nm + "_mem"] = f(r["peak_mb"]) if r else None
        data.append(row)
    return data


reg = panel_series("region_batch", "region", None, None, None)
chr_ = panel_series("chrom_batch", "chrom", None, None, None)
for nm, data in (("region", reg), ("chrom", chr_)):
    write(f"batch_n_{nm}.tsv", ["N", "orig_readme_cpu", "readme_est", "orig_o2_cpu", "o2_est", "port_two_exact", "port_two_default", "port_two_est", "batch_default_1t",
                                 "batch_exact_1t", "batch_default_8t", "batch_default_1t_wall", "batch_default_8t_wall", "batch_default_1t_mem"],
          [[d["N"], d.get("a"), d.get("a_est", 1), d.get("o2"), d.get("o2_est", 1), d.get("pe"), d.get("pd"), int(d.get("pd_est", 0) or d.get("pe_est", 0)),
            d["b1"], d["b1x"], d["b8"], d["b1_wall"], d["b8_wall"], d["b1_mem"]] for d in data])
    md.append(f"## one region against N data sets, {'panel cut to the region' if nm == 'region' else 'panel of the whole chromosome 6'}\n")
    rows = []
    for d in data:
        def c(k, e=None):
            v = d.get(k)
            if v is None:
                return ""
            return fmt(v) + (" (est.)" if d.get(e or k + "_est") else "")
        rows.append([d["N"], c("a"), c("o2"), c("pe"), c("pd"), fmt(d["b1"]) if d["b1"] else "", fmt(d["b1x"]) if d["b1x"] else "",
                     fmt(d["b8"]) if d["b8"] else "", fmt(d["b8_wall"]) if d["b8_wall"] else "", fmt(d["b1_mem"]) if d["b1_mem"] else ""])
    table(["N", "original README build, CPU s", "original -O2, CPU s", "port two-file exact, CPU s", "port two-file default, CPU s", "batch default 1 thread, CPU s",
           "batch exact 1 thread, CPU s", "batch default 8 threads, CPU s (all threads)", "8 threads wall s", "batch peak MB"], rows)
if ratioA:
    md.append(f"Original README build (build A) against -O2 (build A) on the first {len(aA)} data sets of the region: CPU ratio {ratioA:.2f}"
              + (f"; README build proper against build A on the first {len(rdme)}: {ratioR:.3f}" if ratioR else "") + ".\n")
kinds_n = {"campaign": sum(1 for k in kinds if k == "campaign"), "new": sum(1 for k in kinds if k == "new"), "copy": sum(1 for k in kinds if k == "copy")}
md.append(f"Data sets in the order: {kinds_n}. Positions {kinds_n['campaign'] + kinds_n['new'] + 1} to {len(kinds)} are copies of earlier data sets under new names.\n")

# ---------------------------------------------------------------- hard cases
hard = []
byc = {c["case"]: c for c in pairs_c}
sig = {r["case"]: r for r in read(os.path.join(CAMP, "pair_signals_pairs.tsv"))}
port_t = {}
for mode in ("exact", "default"):
    for r in sel("totals_pairs", "port", mode):
        port_t[(r["_name"].rsplit("_", 1)[0], mode)] = r
named = {"the region with 42 signals in the GWAS (chr1)": "GCST90239658_1_108774968_QTD000356_ENSG00000181754",
         "most signals in both data sets (13 and 7)": "GCST90239676_6_32159923_QTD000116_ENSG00000237541",
         "MHC region, 23 and 3 signals": "GCST90239664_6_31410718_QTD000356_ENSG00000196735"}
rows = []
for lab, case in named.items():
    pe, pd_ = port_t.get((case, "exact")), port_t.get((case, "default"))
    rows.append([lab, "region panel", sig[case]["n1"] + "/" + sig[case]["n2"], fmt(pa[case][0]), fmt(po[case][0]), fmt(cpu(pe)) if pe else "", fmt(cpu(pd_)) if pd_ else "",
                 fmt(po[case][0] / cpu(pe), 0) if pe else "", fmt(pa[case][2]), fmt(f(pe["peak_mb"])) if pe else ""])
hc = defaultdict(dict)
for r in sel("hard_whole_chrom"):
    case = r["_name"].rsplit("_" + r["program"] + "_" + r["mode"], 1)[0]
    hc[case][(r["program"], r["mode"])] = r
for tag, case in (("chr1", named["the region with 42 signals in the GWAS (chr1)"]), ("chr6", named["MHC region, 23 and 3 signals"])):
    d = hc.get(case, {})
    g = lambda k: d.get(k)
    def cv(k):
        r = g(k)
        return (fmt(cpu(r)) if r["exit"] == "0" else f"stopped ({r['exit']})") if r else ""
    rows.append([f"same pair, panel of the whole {tag}", "whole chromosome", sig[case]["n1"] + "/" + sig[case]["n2"], cv(("orig_A", "-")), cv(("orig_A_O2", "-")),
                 cv(("port", "exact")), cv(("port", "default")), fmt(cpu(g(("orig_A_O2", "-"))) / cpu(g(("port", "exact"))), 0) if g(("orig_A_O2", "-")) and g(("port", "exact")) and g(("orig_A_O2", "-"))["exit"] == "0" else "",
                 fmt(f(g(("orig_A_O2", "-"))["peak_mb"])) if g(("orig_A_O2", "-")) else "", fmt(f(g(("port", "exact"))["peak_mb"])) if g(("port", "exact")) else ""])
md.append("## hard cases\n")
table(["case", "panel", "signals (data set 1 / 2)", "original README build, CPU s", "original -O2, CPU s", "port exact, CPU s", "port default, CPU s", "ratio -O2 / port exact",
       "original peak MB", "port peak MB"], rows)

# ---------------------------------------------------------------- scaling: variants in the region
wr = {(r["locus"], int(r["window_kb"])): r for r in read(os.path.join(HERE, "jobs", "window_rows.tsv"))}
wd = defaultdict(dict)
for r in sel("scaling_window"):
    locus, kb = r["_name"].split("_")[0] + "_" + r["_name"].split("_")[1], int(r["_name"].split("_")[2][:-2])
    wd[(locus, kb)][(r["program"], r["mode"])] = r
rows, data = [], []
for (locus, kb) in sorted(wd):
    d = wd[(locus, kb)]
    def cv(k):
        r = d.get(k)
        return cpu(r) if r and r["exit"] == "0" else None
    mem = lambda k: f(d[k]["peak_mb"]) if k in d else None
    gr = int(wr[(locus, kb)]["gwas_rows"])
    rows.append([locus, kb, gr, fmt(cv(("orig_A", "-"))) if cv(("orig_A", "-")) else ("not run" if kb > 2000 else "timeout"), fmt(cv(("orig_A_O2", "-"))) if cv(("orig_A_O2", "-")) else "timeout",
                 fmt(cv(("port", "exact"))), fmt(cv(("port", "default"))), fmt(mem(("orig_A_O2", "-"))) if mem(("orig_A_O2", "-")) else "", fmt(mem(("port", "exact")))])
    data.append([locus, kb, gr, cv(("orig_A", "-")), cv(("orig_A_O2", "-")), cv(("port", "exact")), cv(("port", "default")), mem(("orig_A_O2", "-")), mem(("port", "exact")), d[("port", "exact")]["coloc_rows"]])
write("scaling_window.tsv", ["locus", "window_kb", "gwas_rows", "orig_readme", "orig_o2", "port_exact", "port_default", "orig_o2_mb", "port_mb", "coloc_rows"], data)
md.append("## variants in the region\n")
table(["locus (signal class)", "window kb", "rows of the GWAS table", "original README build, CPU s", "original -O2, CPU s", "port exact, CPU s", "port default, CPU s", "original -O2 peak MB", "port peak MB"], rows)

# ---------------------------------------------------------------- scaling: signals (campaign pairs)
ps = defaultdict(list)
for c in pairs_c:
    s = sig[c["case"]]
    if s["n1"] != "" and c["case"] in pa and c["case"] in po and (c["case"], "exact") in port_t:
        n1, n2 = int(s["n1"]), int(s["n2"] or 0)
        ps[n1].append((n2, pa[c["case"]][0], po[c["case"]][0], cpu(port_t[(c["case"], "exact")]), cpu(port_t[(c["case"], "default")])))
rows, data = [], []
avail = sorted(ps)
for target in (0, 1, 3, 10, 23, 42):
    n1 = min(avail, key=lambda k: (abs(k - target), k))
    v = [x for x in ps[n1] if x[0] <= 1]
    if not v:
        v = ps[n1]
    med = lambda i: st.median(x[i] for x in v)
    rows.append([target, n1, len(v), "0-1" if any(x[0] <= 1 for x in ps[n1]) else "more", fmt(med(1)), fmt(med(2)), fmt(med(3)), fmt(med(4)), fmt(med(2) / med(3), 0)])
    data.append([target, n1, len(v), med(1), med(2), med(3), med(4)])
write("scaling_signals.tsv", ["target", "n1", "pairs", "orig_readme_median", "orig_o2_median", "port_exact_median", "port_default_median"], data)
allp = [(int(sig[c["case"]]["n1"]), int(sig[c["case"]]["n2"] or 0), pa[c["case"]][0], po[c["case"]][0], cpu(port_t[(c["case"], "exact")]))
        for c in pairs_c if sig[c["case"]]["n1"] != "" and c["case"] in pa and (c["case"], "exact") in port_t]
write("pairs_all.tsv", ["n1", "n2", "orig_readme_cpu", "orig_o2_cpu", "port_exact_cpu"], allp)
md.append("## number of signals (campaign pairs with the signals found in data set 1; data set 2 with 0 or 1 where there are such pairs)\n")
table(["asked", "n1 used", "pairs", "n2", "original README build, median CPU s", "original -O2, median CPU s", "port exact, median CPU s", "port default, median CPU s", "ratio -O2 / port exact"], rows)

# ---------------------------------------------------------------- scaling: people in the panel
rows, data = [], []


def pset(label, people, d, simulated):
    def cv(k):
        r = d.get(k)
        return cpu(r) if r and r["exit"] == "0" else None
    mem = lambda k: f(d[k]["peak_mb"]) if k in d and d[k]["exit"] == "0" else None
    rows.append([label + (" (simulated)" if simulated else ""), people, fmt(cv(("orig_A", "-"))) if cv(("orig_A", "-")) else "timeout", fmt(cv(("orig_A_O2", "-"))) if cv(("orig_A_O2", "-")) else "timeout",
                 fmt(cv(("port", "exact"))), fmt(cv(("port", "default"))), fmt(mem(("orig_A_O2", "-"))) if mem(("orig_A_O2", "-")) else "", fmt(mem(("port", "exact")))])
    data.append([label, people, int(simulated), cv(("orig_A", "-")), cv(("orig_A_O2", "-")), cv(("port", "exact")), cv(("port", "default")), mem(("orig_A_O2", "-")), mem(("port", "exact"))])


for locus in ("sig1_1", "sig5_1"):
    d = wd.get((locus, 1000), {})
    pset(f"{locus}, 1 Mb window, 1000 Genomes Europeans", 633, d, False)
    d3 = {}
    for r in sel("scaling_panel"):
        if r["_name"].startswith(locus + "_3202_"):
            d3[(r["program"], r["mode"])] = r
    pset(f"{locus}, 1 Mb window, all of 1000 Genomes", 3202, d3, False)
for n in (2000, 10000, 50000):
    d = {}
    for r in sel("scaling_sim_panel"):
        if r["_name"].startswith(f"sim{n}_"):
            d[(r["program"], r["mode"])] = r
    pset("simulated cohort, 2,000 variants, 2 traits", n, d, True)
write("scaling_panel.tsv", ["case", "people", "simulated", "orig_readme", "orig_o2", "port_exact", "port_default", "orig_o2_mb", "port_mb"], data)
md.append("## people in the reference panel\n")
table(["case", "people", "original README build, CPU s", "original -O2, CPU s", "port exact, CPU s", "port default, CPU s", "original -O2 peak MB", "port peak MB"], rows)

# ---------------------------------------------------------------- threads of the batch
rows, data = [], []
for T in (1, 2, 4, 8, 16):
    for mode in ("default", "exact"):
        rr = [r for r in sel("threads_batch", "port", mode, "batch", T)]
        if rr:
            r = rr[0]
            rows.append([T, mode, fmt(cpu(r)), fmt(f(r["wall_s"])), fmt(f(r["peak_mb"]))])
            data.append([T, mode, cpu(r), f(r["wall_s"]), f(r["peak_mb"])])
write("scaling_threads.tsv", ["threads", "mode", "cpu_s", "wall_s", "peak_mb"], data)
md.append("## threads of the batch (one region, 60 data sets)\n")
table(["threads", "mode", "CPU s (all threads)", "wall s", "peak MB"], rows)

# ---------------------------------------------------------------- memory sample and recorded times check
ms = defaultdict(list)
for r in sel("memory_sample"):
    ms[(r["program"], r["mode"])].append(r)
rows = []
for k, v in sorted(ms.items()):
    rows.append([k[0] + (" " + k[1] if k[1] != "-" else ""), len(v), fmt(sum(map(cpu, v))), fmt(st.median(f(r["peak_mb"]) for r in v)), fmt(max(f(r["peak_mb"]) for r in v))])
md.append("## sample of campaign pairs: time and peak memory measured again (every tenth pair)\n")
table(["program", "runs", "CPU s", "median peak MB", "largest peak MB"], rows)
chk = []
for r in sel("memory_sample", "orig_A_O2"):
    cs = r["_name"].rsplit("_orig_A_O2", 1)[0] if "_orig_A_O2" in r["_name"] else None
    if cs in po:
        chk.append((po[cs][0], cpu(r)))
if chk:
    md.append(f"The -O2 times of the campaign against the same {len(chk)} pairs run again: recorded {sum(a for a, _ in chk):.1f} s, again {sum(b for _, b in chk):.1f} s.\n")

# ---------------------------------------------------------------- twenty regions of 60 data sets in one call
rows, data = [], []
r20 = []
for T in (1, 8):
    for mode in ("default", "exact"):
        rr = sel("regions20_table", "port", mode, "table", T)
        if rr:
            r = rr[0]
            rows.append([f"job table, {T} thread{'s' if T > 1 else ''}, {mode}", 1200, fmt(cpu(r)), fmt(f(r["wall_s"])), fmt(f(r["peak_mb"]))])
            data.append(["table", T, mode, cpu(r), f(r["wall_s"]), f(r["peak_mb"])])
for mode in ("default", "exact"):
    rr = sel("regions20_pair", "port", mode)
    if rr:
        rows.append([f"1,200 two-file runs of the port, {mode}", len(rr), fmt(sum(map(cpu, rr))), fmt(sum(f(r["wall_s"]) for r in rr)), fmt(max(f(r["peak_mb"]) for r in rr))])
        data.append(["two-file", 1, mode, sum(map(cpu, rr)), sum(f(r["wall_s"]) for r in rr), max(f(r["peak_mb"]) for r in rr)])
mean_o2 = O2_total / n_o2
rows.append(["original -O2: 600 recorded (10 regions) + 600 estimated (the mean of the recorded, " + fmt(mean_o2) + " s a pair)", 1200, fmt(O2_total + 600 * mean_o2) + " (estimate for half)", "", ""])
if rA:
    rows.append(["original README build: the same, times " + fmt(rA, 2) + " (sample of 48 pairs)", 1200, fmt((O2_total + 600 * mean_o2) * rA) + " (estimate)", "", ""])
write("regions20.tsv", ["form", "threads", "mode", "cpu_s", "wall_s", "peak_mb"], data)
md.append("## twenty regions of 60 data sets in one call\n")
table(["run", "pairs", "CPU s (all threads)", "wall s", "peak MB"], rows)

open(os.path.join(OUT, "tables.md"), "w").write("\n".join(md))
print("\n".join(md))
