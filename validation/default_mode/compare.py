#!/usr/bin/env python3
"""Compare two modes of run_modes.py on the public campaign (by default: exact = --exact, PWCoCo 1.1.1's files; default =
the default mode, cojo_fast and coloc_fast), and write the tables of docs/VALIDATION.md, "The default mode against --exact".

    compare.py --runs DIR [DIR ...] --cases CASES.tsv [CASES.tsv ...] --out PREFIX [--a exact] [--b default]

DIR: folders with the runs_*.tsv, coloc_*.tsv and included_*.tsv files of run_modes.py pairs. Writes PREFIX_*.tsv and
prints a summary. Nothing here knows where the runs were made.

What is compared, for each pair run in both modes:
  failures        exit status of each mode, where one of them is not 0
  first_row       the unconditioned row (H0..H4, nsnps)
  signals         the signals each mode selects in each data set (the SNP1 / SNP2 names of its conditioned rows), for
                  pairs where both modes go past the initial colocalisation (its H4 <= 0.8, PWCoCo's --init_h4 default)
  cond_rows       conditioned rows that both modes write (same SNP1 and SNP2): H3 and H4
  conclusions     "some row has H4 >= 0.8" and "some row has H3 >= 0.8", mode a against mode b
  included        the variants of each .included file
  speed           CPU time: total over all pairs, and the median of the per-pair times
  median_pair     (--original) the pair whose CPU time with the original is the median, with its times in both modes
  batch           (--batch) batch calls: total CPU per mode, and their .coloc rows in both modes
"""
import argparse
import collections
import csv
import glob
import math
import os


def read(dirs, pattern):
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, pattern))):
            for line in open(f):
                line = line.rstrip("\n")
                if line:
                    yield line.split("\t")


def num(x):
    try:
        return float(x)
    except ValueError:
        return math.nan


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))] if v else math.nan


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", nargs="+", required=True)
    p.add_argument("--cases", nargs="+", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--a", default="exact")
    p.add_argument("--b", default="default")
    p.add_argument("--original", default="", help="the original's times (validation/public/campaign/times_pairs.tsv): the median pair")
    p.add_argument("--batch", default="", help="batch_<T>t.tsv of run_modes.py batch (batch_coloc_<T>t.tsv beside it)")
    a = p.parse_args()
    A, Bm = a.a, a.b
    MODES = (A, Bm)
    cases = {}
    for f in a.cases:
        for c in csv.DictReader(open(f), delimiter="\t"):
            cases[c["case"]] = c
    runs = {}
    for r in read(a.runs, "runs_*.tsv"):
        runs[(r[0], r[1])] = {"exit": r[2], "cpu": num(r[3]) + num(r[4]), "wall": num(r[5]), "peak_kb": num(r[6]), "cpumodel": r[7], "err": r[8] if len(r) > 8 else ""}
    rows = collections.defaultdict(list)
    for r in read(a.runs, "coloc_*.tsv"):
        rows[(r[0], r[1])].append({"s1": r[4], "s2": r[5], "nsnps": int(r[6]), "pp": [num(x) for x in r[7:12]]})
    included = {}
    for r in read(a.runs, "included_*.tsv"):
        included[(r[0], r[1], r[2])] = set(r[4].split(",")) if len(r) > 4 and r[4] else set()
    done = sorted({c for c, m in runs if all((c, mm) in runs for mm in MODES)})
    print(f"pairs run in both modes: {len(done)} of {len(cases)}")
    out = a.out

    # failures
    fail = [c for c in done if any(runs[(c, m)]["exit"] != "0" for m in MODES)]
    with open(out + "_failures.tsv", "w") as f:
        f.write(f"case\texit_{A}\texit_{Bm}\tlast_stderr_{A}\tlast_stderr_{Bm}\n")
        for c in fail:
            f.write("\t".join([c] + [runs[(c, m)]["exit"] for m in MODES] + [runs[(c, m)]["err"] for m in MODES]) + "\n")
    print(f"pairs where a mode did not exit 0: {len(fail)}")
    ok = [c for c in done if c not in fail]

    def first(c, m):
        return next((r for r in rows[(c, m)] if r["s1"] == "unconditioned" and r["s2"] == "unconditioned"), None)

    # first row
    fr_rows = []
    for c in ok:
        x, y = first(c, A), first(c, Bm)
        if x and y:
            d = max(abs(u - v) for u, v in zip(x["pp"], y["pp"]))
            fr_rows.append((c, d, x["nsnps"], y["nsnps"], x["pp"][4], y["pp"][4]))
    with open(out + "_first_row.tsv", "w") as f:
        f.write(f"case\tmax_abs_diff_H0_H4\tnsnps_{A}\tnsnps_{Bm}\tH4_{A}\tH4_{Bm}\n")
        for r in fr_rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    if fr_rows:
        d = [r[1] for r in fr_rows]
        print(f"first row: {len(fr_rows)} pairs; |diff| of H0..H4 median {q(d, .5):.3g}, max {max(d):.3g}, above 0.01 in {sum(x > 0.01 for x in d)}; "
              f"nsnps differ in {sum(r[2] != r[3] for r in fr_rows)}; H4 crosses 0.8 in {sum((r[4] >= 0.8) != (r[5] >= 0.8) for r in fr_rows)}")

    # signals
    def past_first(c, m):
        r = first(c, m)
        return r is not None and r["pp"][4] <= 0.8

    def signals(c, m):
        rs = rows[(c, m)]
        return ({r["s1"].rstrip("*") for r in rs if r["s1"] != "unconditioned"}, {r["s2"].rstrip("*") for r in rs if r["s2"] != "unconditioned"})

    agree = collections.Counter()
    per_ds = {}
    sig_rows = []
    for c in ok:
        if not all(past_first(c, m) for m in MODES):
            continue
        sg = {m: signals(c, m) for m in MODES}
        for k, role in ((0, "sum_stats1"), (1, "sum_stats2")):
            x, y = sg[A][k], sg[Bm][k]
            cl = "same variants" if x == y else ("same number, other variants" if len(x) == len(y) else ("more in " + Bm if len(y) > len(x) else "fewer in " + Bm))
            agree[cl] += 1
            per_ds[(cases[c][role], k)] = cl
            sig_rows.append([c, str(k + 1), str(len(x)), str(len(y)), ",".join(sorted(x)), ",".join(sorted(y))])
    with open(out + "_signals.tsv", "w") as f:
        f.write(f"case\tdataset\tn_{A}\tn_{Bm}\tsignals_{A}\tsignals_{Bm}\n")
        for r in sig_rows:
            f.write("\t".join(r) + "\n")
    with open(out + "_signals_agreement.tsv", "w") as f:
        f.write("unit\tclass\tcount\n")
        for cl, n in sorted(agree.items()):
            f.write(f"pair side\t{cl}\t{n}\n")
        for cl, n in sorted(collections.Counter(per_ds.values()).items()):
            f.write(f"distinct data set\t{cl}\t{n}\n")
    print(f"signals (pair sides): {dict(agree)}")

    # conditioned rows
    drows = []
    unpaired = collections.Counter()
    for c in ok:
        x = {(r["s1"], r["s2"]): r for r in rows[(c, A)]}
        y = {(r["s1"], r["s2"]): r for r in rows[(c, Bm)]}
        unpaired[A + " only"] += len(x.keys() - y.keys())
        unpaired[Bm + " only"] += len(y.keys() - x.keys())
        for k in x.keys() & y.keys():
            if k == ("unconditioned", "unconditioned"):
                continue
            drows.append((c, k[0], k[1], x[k]["nsnps"], y[k]["nsnps"], x[k]["pp"][3], y[k]["pp"][3], x[k]["pp"][4], y[k]["pp"][4]))
    with open(out + "_cond_rows.tsv", "w") as f:
        f.write(f"case\tSNP1\tSNP2\tnsnps_{A}\tnsnps_{Bm}\tH3_{A}\tH3_{Bm}\tH4_{A}\tH4_{Bm}\n")
        for r in drows:
            f.write("\t".join(str(x) for x in r) + "\n")
    with open(out + "_cond_rows_summary.tsv", "w") as f:
        f.write("quantity\trows\tmedian\tp90\tp99\tmax\trows_above_1e-6\trows_above_0.01\trows_crossing_0.8\n")
        if drows:
            for nm, i, j in (("|H4 difference|", 7, 8), ("|H3 difference|", 5, 6)):
                d = [abs(r[j] - r[i]) for r in drows]
                cr = sum((r[i] >= 0.8) != (r[j] >= 0.8) for r in drows)
                f.write(f"{nm}\t{len(d)}\t{q(d, .5):.3g}\t{q(d, .9):.3g}\t{q(d, .99):.3g}\t{max(d):.3g}\t{sum(v > 1e-6 for v in d)}\t{sum(v > 0.01 for v in d)}\t{cr}\n")
        f.write(f"rows only in {A}\t{unpaired[A + ' only']}\t\t\t\t\t\t\t\n")
        f.write(f"rows only in {Bm}\t{unpaired[Bm + ' only']}\t\t\t\t\t\t\t\n")
    if drows:
        d4 = [abs(r[8] - r[7]) for r in drows]
        print(f"conditioned rows in both: {len(drows)}; |dH4| median {q(d4, .5):.3g} max {max(d4):.3g}, >0.01 in {sum(v > 0.01 for v in d4)}; "
              f"H4 crossing 0.8 {sum((r[7] >= 0.8) != (r[8] >= 0.8) for r in drows)}; rows without a partner {dict(unpaired)}")

    # conclusions
    def concl(c, m):
        rs = rows[(c, m)]
        return (any(r["pp"][4] >= 0.8 for r in rs), any(r["pp"][3] >= 0.8 for r in rs))
    tabs = []
    changed = set()
    for k, nm in ((0, "some row H4 >= 0.8"), (1, "some row H3 >= 0.8")):
        t = collections.Counter()
        for c in ok:
            x, y = concl(c, A)[k], concl(c, Bm)[k]
            t[(x, y)] += 1
            if x != y:
                changed.add(c)
        tabs.append([nm, str(len(ok)), str(t[(True, True)]), str(t[(True, False)]), str(t[(False, True)]), str(t[(False, False)])])
    with open(out + "_conclusions.tsv", "w") as f:
        f.write(f"conclusion\tpairs\tyes_both\tyes_{A}_only\tyes_{Bm}_only\tno_both\n")
        for r in tabs:
            f.write("\t".join(r) + "\n")
    for r in tabs:
        print("conclusion", *r)
    with open(out + "_changed_pairs.tsv", "w") as f:
        f.write(f"case\tH4_{A}\tH4_{Bm}\tH3_{A}\tH3_{Bm}\tsignals_{A}\tsignals_{Bm}\tbest_H4_row_{A}\tbest_H4_row_{Bm}\n")
        fmt = lambda s: "/".join(",".join(sorted(x)) or "-" for x in s)
        for c in sorted(changed):
            bo = max(rows[(c, A)], key=lambda r: r["pp"][4])
            bc = max(rows[(c, Bm)], key=lambda r: r["pp"][4])
            f.write("\t".join([c, str(concl(c, A)[0]), str(concl(c, Bm)[0]), str(concl(c, A)[1]), str(concl(c, Bm)[1]), fmt(signals(c, A)), fmt(signals(c, Bm)),
                               f"{bo['s1']}|{bo['s2']}|{bo['pp'][4]:.4g}", f"{bc['s1']}|{bc['s2']}|{bc['pp'][4]:.4g}"]) + "\n")
    print(f"pairs whose conclusion differs: {len(changed)}")

    # included variants
    inc = collections.Counter()
    for (c, m, ds), v in included.items():
        if m == Bm and (c, A, ds) in included:
            w = included[(c, A, ds)]
            inc["same" if v == w else (f"fewer in {Bm}" if v < w else (f"more in {Bm}" if v > w else "different"))] += 1
    with open(out + "_included.tsv", "w") as f:
        f.write("class\tcount\n")
        for k, n in sorted(inc.items()):
            f.write(f"{k}\t{n}\n")
    print(f"included variants per file: {dict(inc)}")

    # speed: total over all pairs, and the median pair
    with open(out + "_speed.tsv", "w") as f:
        f.write("mode\tpairs\ttotal_cpu_s\ttotal_wall_s\tlargest_peak_mb\tmedian_pair_cpu_s\n")
        for m in MODES:
            v = [runs[(c, m)] for c in done]
            cpu = [x["cpu"] for x in v]
            f.write(f"{m}\t{len(v)}\t{sum(cpu):.1f}\t{sum(x['wall'] for x in v):.1f}\t{max(x['peak_kb'] for x in v) / 1024:.1f}\t{q(cpu, .5):.3f}\n")
            print(f"speed {m}: {len(v)} pairs, total CPU {sum(cpu):.1f} s, median pair {q(cpu, .5):.3f} s, peak {max(x['peak_kb'] for x in v) / 1024:.1f} MB; cpus {dict(collections.Counter(x['cpumodel'] for x in v))}")

    # the typical single comparison: the pair whose time with the original is the median (the original's times as
    # validation/bench/summarise.py takes them: build A, exit 0, AMD Zen 3, the last row of a case)
    if a.original:
        orig = {}
        for r in csv.DictReader(open(a.original), delimiter="\t"):
            if r["build"] == "pwcoco_A" and r["exit"] == "0" and r["cpu_family_model"] == "25/1":
                orig[r["case"]] = float(r["user_s"]) + float(r["sys_s"])
        cs = sorted((c for c in orig if c in done), key=lambda c: orig[c])
        c = cs[len(cs) // 2]
        fr = first(c, A) or first(c, Bm)
        with open(out + "_median_pair.tsv", "w") as f:
            f.write(f"case\tpairs\tvariants_first_row\toriginal_cpu_s\t{A}_cpu_s\t{Bm}_cpu_s\n")
            f.write(f"{c}\t{len(cs)}\t{fr['nsnps'] if fr else ''}\t{orig[c]:.3f}\t{runs[(c, A)]['cpu']:.3f}\t{runs[(c, Bm)]['cpu']:.3f}\n")
        print(f"median pair by the original's time: {c}, original {orig[c]:.2f} s, {A} {runs[(c, A)]['cpu']:.3f} s, {Bm} {runs[(c, Bm)]['cpu']:.3f} s")

    # batch calls (run_modes.py batch): total CPU per mode (the repeat with the least CPU of each group), and the rows
    if a.batch:
        best = {}
        for r in read([os.path.dirname(a.batch)], os.path.basename(a.batch)):
            k = (r[0], r[1])
            c = num(r[6]) + num(r[7])
            if r[5] == "0" and (k not in best or c < best[k][0]):
                best[k] = (c, num(r[8]), num(r[9]))
        brows = collections.defaultdict(dict)
        for r in read([os.path.dirname(a.batch)], os.path.basename(a.batch).replace("batch_", "batch_coloc_")):
            brows[r[1]][(r[0], r[2], r[3], r[4], r[5])] = r[6:12]
        common = brows[A].keys() & brows[Bm].keys()
        with open(out + "_batch.tsv", "w") as f:
            f.write("mode\tbatch_calls\ttotal_cpu_s\ttotal_wall_s\tlargest_peak_mb\tcoloc_rows\n")
            for m in MODES:
                v = [x for k, x in best.items() if k[1] == m]
                f.write(f"{m}\t{len(v)}\t{sum(x[0] for x in v):.1f}\t{sum(x[1] for x in v):.1f}\t{max(x[2] for x in v) / 1024:.1f}\t{len(brows[m])}\n")
            f.write(f"rows in both modes\t\t\t\t\t{len(common)}\n")
            f.write(f"rows with the same nsnps and H0-H4 text\t\t\t\t\t{sum(brows[A][k] == brows[Bm][k] for k in common)}\n")
        print("batch:", open(out + "_batch.tsv").read())


if __name__ == "__main__":
    main()
