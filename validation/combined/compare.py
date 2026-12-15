#!/usr/bin/env python3
"""Compare the three programs of run_three.py (exact = PWCoCo 1.1.1's answer, own = the default mode as released,
combined = --engine combined) on the public campaign, and write the tables of docs/COMBINED.md.

    compare.py --runs DIR [DIR ...] --cases CASES.tsv [CASES.tsv ...] --out PREFIX

DIR: folders with the runs_*.tsv, coloc_*.tsv and included_*.tsv files of run_three.py pairs. Writes PREFIX_*.tsv and
prints a summary. Nothing here knows where the runs were made.
"""
import argparse
import collections
import csv
import glob
import math
import os

MODES = ("exact", "own", "combined")
PAIRS = (("own", "combined"), ("exact", "own"), ("exact", "combined"))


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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", nargs="+", required=True)
    p.add_argument("--cases", nargs="+", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    cases = {}
    for f in a.cases:
        for c in csv.DictReader(open(f), delimiter="\t"):
            cases[c["case"]] = c
    runs = {}
    for r in read(a.runs, "runs_*.tsv"):
        runs[(r[0], r[1])] = {"exit": r[2], "cpu": num(r[3]) + num(r[4]), "wall": num(r[5]), "peak_kb": num(r[6]), "cpumodel": r[7], "err": r[8] if len(r) > 8 else ""}
    rows = collections.defaultdict(list)  # (case, mode) -> rows
    for r in read(a.runs, "coloc_*.tsv"):
        rows[(r[0], r[1])].append({"s1": r[4], "s2": r[5], "nsnps": int(r[6]), "pp": [num(x) for x in r[7:12]]})
    included = {}
    for r in read(a.runs, "included_*.tsv"):
        included[(r[0], r[1], r[2])] = set(r[4].split(",")) if len(r) > 4 and r[4] else set()
    done = sorted({c for c, m in runs if all((c, mm) in runs for mm in MODES)})
    print(f"pairs with all three runs: {len(done)} of {len(cases)}")
    out = a.out

    # ---------------------------------------------------------------- failures
    fail = []
    for c in done:
        ex = {m: runs[(c, m)]["exit"] for m in MODES}
        if len(set(ex.values())) > 1 or any(v != "0" for v in ex.values()):
            fail.append([c] + [ex[m] for m in MODES] + [runs[(c, m)]["err"] for m in MODES])
    with open(out + "_failures.tsv", "w") as f:
        f.write("case\texit_exact\texit_own\texit_combined\tlast_stderr_exact\tlast_stderr_own\tlast_stderr_combined\n")
        for r in fail:
            f.write("\t".join(r) + "\n")
    print(f"pairs where some program did not exit 0: {len(fail)}")

    ok = [c for c in done if all(runs[(c, m)]["exit"] == "0" for m in MODES)]

    # ---------------------------------------------------------------- first row
    first = []
    for c in ok:
        fr = {m: next((r for r in rows[(c, m)] if r["s1"] == "unconditioned" and r["s2"] == "unconditioned"), None) for m in MODES}
        if fr["own"] and fr["combined"]:
            d = max(abs(x - y) for x, y in zip(fr["own"]["pp"], fr["combined"]["pp"]))
            rel = max((abs(x - y) / max(abs(x), abs(y)) if max(abs(x), abs(y)) > 0 else 0.0) for x, y in zip(fr["own"]["pp"], fr["combined"]["pp"]))
            first.append((c, d, rel, fr["own"]["nsnps"], fr["combined"]["nsnps"], fr["own"]["pp"][4], fr["combined"]["pp"][4]))
    with open(out + "_first_row.tsv", "w") as f:
        f.write("case\tmax_abs_diff_H0_H4\tmax_rel_diff\tnsnps_own\tnsnps_combined\tH4_own\tH4_combined\n")
        for r in first:
            f.write("\t".join(str(x) for x in r) + "\n")
    if first:
        print(f"first row: {len(first)} pairs; largest |diff| of H0..H4 {max(r[1] for r in first):.3g}; largest relative {max(r[2] for r in first):.3g}; nsnps differ in {sum(r[3] != r[4] for r in first)}")

    # ---------------------------------------------------------------- signals
    def past_first(c, m):
        rs = rows[(c, m)]
        fr = next((r for r in rs if r["s1"] == "unconditioned" and r["s2"] == "unconditioned"), None)
        return fr is not None and fr["pp"][4] <= 0.8

    def signals(c, m):
        rs = rows[(c, m)]
        s1 = {r["s1"].rstrip("*") for r in rs if r["s1"] != "unconditioned"}
        s2 = {r["s2"].rstrip("*") for r in rs if r["s2"] != "unconditioned"}
        return s1, s2

    sig_rows = []
    agree = {pq: collections.Counter() for pq in PAIRS}
    seen_ds = {pq: {} for pq in PAIRS}
    for c in ok:
        if not all(past_first(c, m) for m in MODES):
            continue
        sg = {m: signals(c, m) for m in MODES}
        for k, role in ((0, "sum_stats1"), (1, "sum_stats2")):
            ds = cases[c][role]
            sig_rows.append([c, str(k + 1), ds] + [str(len(sg[m][k])) for m in MODES] + [",".join(sorted(sg[m][k])) for m in MODES])
            for pq in PAIRS:
                x, y = sg[pq[0]][k], sg[pq[1]][k]
                cl = "same variants" if x == y else ("same number, other variants" if len(x) == len(y) else ("more in " + pq[1] if len(y) > len(x) else "fewer in " + pq[1]))
                agree[pq][cl] += 1
                seen_ds[pq][(ds, k)] = cl
    with open(out + "_signals.tsv", "w") as f:
        f.write("case\tdataset\tfile\tn_exact\tn_own\tn_combined\tsignals_exact\tsignals_own\tsignals_combined\n")
        for r in sig_rows:
            f.write("\t".join(r) + "\n")
    with open(out + "_signals_agreement.tsv", "w") as f:
        f.write("comparison\tunit\tclass\tcount\n")
        for pq in PAIRS:
            for cl, n in sorted(agree[pq].items()):
                f.write(f"{pq[0]} vs {pq[1]}\tpair side\t{cl}\t{n}\n")
            for cl, n in sorted(collections.Counter(seen_ds[pq].values()).items()):
                f.write(f"{pq[0]} vs {pq[1]}\tdistinct data set\t{cl}\t{n}\n")
    for pq in PAIRS:
        print(f"signals {pq[0]} vs {pq[1]} (pair sides): {dict(agree[pq])}")

    # ---------------------------------------------------------------- conditioned rows
    drows = []
    for c in ok:
        a_ = {(r["s1"], r["s2"]): r for r in rows[(c, "own")] if not (r["s1"] == "unconditioned" and r["s2"] == "unconditioned")}
        b_ = {(r["s1"], r["s2"]): r for r in rows[(c, "combined")] if not (r["s1"] == "unconditioned" and r["s2"] == "unconditioned")}
        for k in a_.keys() & b_.keys():
            x, y = a_[k]["pp"], b_[k]["pp"]
            drows.append((c, k[0], k[1], a_[k]["nsnps"], b_[k]["nsnps"], x[3], y[3], x[4], y[4]))
    with open(out + "_cond_rows.tsv", "w") as f:
        f.write("case\tSNP1\tSNP2\tnsnps_own\tnsnps_combined\tH3_own\tH3_combined\tH4_own\tH4_combined\n")
        for r in drows:
            f.write("\t".join(str(x) for x in r) + "\n")

    def q(v, p):
        v = sorted(v)
        return v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))] if v else math.nan
    if drows:
        d4 = [abs(r[8] - r[7]) for r in drows]
        d3 = [abs(r[6] - r[5]) for r in drows]
        cross4 = sum((r[7] >= 0.8) != (r[8] >= 0.8) for r in drows)
        cross3 = sum((r[5] >= 0.8) != (r[6] >= 0.8) for r in drows)
        with open(out + "_cond_rows_summary.tsv", "w") as f:
            f.write("quantity\trows\tmedian\tp90\tp99\tmax\trows_above_1e-6\trows_above_0.01\trows_crossing_0.8\n")
            for nm, d, cr in (("|H4 own - H4 combined|", d4, cross4), ("|H3 own - H3 combined|", d3, cross3)):
                f.write(f"{nm}\t{len(d)}\t{q(d, .5):.3g}\t{q(d, .9):.3g}\t{q(d, .99):.3g}\t{max(d):.3g}\t{sum(x > 1e-6 for x in d)}\t{sum(x > 0.01 for x in d)}\t{cr}\n")
        print(f"conditioned rows matched: {len(drows)}; |dH4| median {q(d4, .5):.3g} max {max(d4):.3g}, >0.01 in {sum(x > 0.01 for x in d4)}; crossing 0.8: H4 {cross4}, H3 {cross3}")
    only = collections.Counter()
    for c in ok:
        a_ = {(r["s1"], r["s2"]) for r in rows[(c, "own")]}
        b_ = {(r["s1"], r["s2"]) for r in rows[(c, "combined")]}
        only["own only"] += len(a_ - b_)
        only["combined only"] += len(b_ - a_)
    print(f"rows without a partner: {dict(only)}")

    # ---------------------------------------------------------------- conclusions
    def concl(c, m):
        rs = rows[(c, m)]
        return (any(r["pp"][4] >= 0.8 for r in rs), any(r["pp"][3] >= 0.8 for r in rs))
    tabs = []
    changed = []
    for pq in PAIRS:
        for k, nm in ((0, "some row H4 >= 0.8"), (1, "some row H3 >= 0.8")):
            t = collections.Counter()
            for c in ok:
                x, y = concl(c, pq[0])[k], concl(c, pq[1])[k]
                t[(x, y)] += 1
                if pq == ("own", "combined") and x != y:
                    changed.append(c)
            tabs.append([f"{pq[0]} vs {pq[1]}", nm, str(t[(True, True)]), str(t[(True, False)]), str(t[(False, True)]), str(t[(False, False)])])
    with open(out + "_conclusions.tsv", "w") as f:
        f.write("comparison\tconclusion\tyes_yes\tyes_no\tno_yes\tno_no\n")
        for r in tabs:
            f.write("\t".join(r) + "\n")
    for r in tabs:
        print("conclusion", *r)
    with open(out + "_changed_pairs.tsv", "w") as f:
        f.write("case\tH4_own\tH4_combined\tH3_own\tH3_combined\tsignals_own\tsignals_combined\tsignals_exact\tmax_H4_row_own\tmax_H4_row_combined\n")
        for c in sorted(set(changed)):
            so, sc, se = signals(c, "own"), signals(c, "combined"), signals(c, "exact")
            fmt = lambda s: "/".join(",".join(sorted(x)) or "-" for x in s)
            best = lambda m, k: max(rows[(c, m)], key=lambda r: r["pp"][k])
            bo, bc = best("own", 4), best("combined", 4)
            f.write("\t".join([c, str(concl(c, "own")[0]), str(concl(c, "combined")[0]), str(concl(c, "own")[1]), str(concl(c, "combined")[1]), fmt(so), fmt(sc), fmt(se),
                               f"{bo['s1']}|{bo['s2']}|{bo['pp'][4]:.4g}", f"{bc['s1']}|{bc['s2']}|{bc['pp'][4]:.4g}"]) + "\n")
    print(f"pairs whose conclusion changes own vs combined: {len(set(changed))}")

    # ---------------------------------------------------------------- included variants
    inc = collections.Counter()
    for (c, m, ds), v in included.items():
        if m == "combined" and (c, "own", ds) in included:
            w = included[(c, "own", ds)]
            inc["same" if v == w else ("combined has fewer" if v < w else ("combined has more" if v > w else "different"))] += 1
    print(f"included variants combined vs own (per data set file): {dict(inc)}")
    with open(out + "_included.tsv", "w") as f:
        f.write("class\tcount\n")
        for k, n in sorted(inc.items()):
            f.write(f"{k}\t{n}\n")

    # ---------------------------------------------------------------- speed
    with open(out + "_speed.tsv", "w") as f:
        f.write("mode\truns\tcpu_s\twall_s\tlargest_peak_mb\tmedian_cpu_s\n")
        for m in MODES:
            v = [runs[(c, m)] for c in done]
            cpu = [x["cpu"] for x in v]
            f.write(f"{m}\t{len(v)}\t{sum(cpu):.1f}\t{sum(x['wall'] for x in v):.1f}\t{max(x['peak_kb'] for x in v) / 1024:.1f}\t{q(cpu, .5):.3f}\n")
            print(f"speed {m}: {len(v)} runs, CPU {sum(cpu):.1f} s, peak {max(x['peak_kb'] for x in v) / 1024:.1f} MB; cpu models {collections.Counter(x['cpumodel'] for x in v)}")


if __name__ == "__main__":
    main()
