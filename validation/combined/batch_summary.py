#!/usr/bin/env python3
"""Summarise the batch runs of run_three.py (batch_<T>t.tsv) and check their rows against the two-file runs.

    batch_summary.py --batch FILE [FILE ...] --twofile DIR --out FILE.tsv

For each file, mode and threads: the 10 batch calls (the repeat with the least CPU time counts), their CPU and wall
seconds, the largest peak memory, the exit statuses, and how many rows of <out>.coloc equal the rows of the two-file
runs of the same pairs (run_three.py pairs on cases_sets.tsv, in DIR) in the same mode.
"""
import argparse
import collections
import glob
import os


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--batch", nargs="+", required=True)
    p.add_argument("--twofile", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    two = collections.defaultdict(dict)
    for g in glob.glob(os.path.join(a.twofile, "coloc_*.tsv")):
        for line in open(g):
            r = line.rstrip("\n").split("\t")
            two[r[1]][(r[0], r[4], r[5])] = r[6:12]
    out = open(a.out, "w")
    out.write("calls\tmode\tthreads\tcalls_n\tpairs\tcpu_s\twall_s\tlargest_peak_mb\texits\trows\trows_equal_to_two_file\n")
    for f in a.batch:
        rows = {tuple(l.rstrip("\n").split("\t")) for l in open(f) if l.strip()}
        best = {}
        for r in rows:
            g, m, t, rep, n, st, u, s, w, rss, cpu, nrow = r
            c = float(u) + float(s)
            if (g, m) not in best or c < best[(g, m)][0]:
                best[(g, m)] = (c, float(w), int(rss), st, int(n), int(nrow), t)
        cf = f.replace("batch_", "batch_coloc_")
        eq = collections.Counter()
        tot = collections.Counter()
        if os.path.exists(cf):
            for line in open(cf):
                r = line.rstrip("\n").split("\t")
                k = (r[0] + "__" + r[3].rsplit(".", 1)[0], r[4], r[5])
                tot[r[1]] += 1
                eq[r[1]] += two[r[1]].get(k) == r[6:12]
        for m in sorted({k[1] for k in best}, key=lambda x: ("exact", "own", "combined").index(x)):
            v = [x for k, x in best.items() if k[1] == m]
            out.write("\t".join(str(x) for x in [os.path.basename(f), m, v[0][6], len(v), sum(x[4] for x in v), f"{sum(x[0] for x in v):.1f}",
                                                 f"{sum(x[1] for x in v):.1f}", f"{max(x[2] for x in v) / 1024:.0f}", ",".join(sorted({x[3] for x in v})),
                                                 tot[m], eq[m]]) + "\n")
    out.close()
    print(open(a.out).read())


if __name__ == "__main__":
    main()
