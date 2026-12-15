#!/usr/bin/env python3
"""The batch forms with --engine combined against the same pairs run one at a time with --engine combined.

    modes_compare.py --dir DIR --out FILE.tsv

DIR holds the JSON results of the glue that ran the forms (table.json / table1.json, table8.json: the job table of 20
regions, own and combined, with their times and .coloc files; pairs.json: the 1,200 pairs of the table as two-file runs
with --engine combined; folder.json: folder mode without and with --pairwise, own and combined, and the same pairs as
two-file runs with --engine combined). A row of a batch form equals a two-file row when SNP1, SNP2, nsnps and H0-H4
are the same text. Writes one row per form, threads and engine: exits, CPU and wall seconds (the repeat with the least
CPU time), peak memory, rows, and for combined the rows equal to the two-file runs and the pairs with no two-file row.
"""
import argparse
import json
import os


def rows_of(text):
    out = []
    for line in text.splitlines()[1:]:
        r = line.split("\t")
        if len(r) >= 10:
            out.append(r)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dir", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    res = []
    # the 1,200 pairs one at a time: (region number, data set file name, SNP1, SNP2) -> nsnps..H4
    two = {}
    pairs_exit = {}
    for x in json.load(open(os.path.join(a.dir, "pairs.json"))):
        pairs_exit[(x["k"], os.path.basename(x["file"]))] = x["exit"]
        for r in rows_of(x["rows"]):
            two[(x["k"], r[1], r[2], r[3])] = r[4:10]
    for f, th in (("table1.json", 1), ("table8.json", 8)):
        t = json.load(open(os.path.join(a.dir, f)))
        for eng in ("own", "combined"):
            runs = [r for r in t["runs"] if r["engine"] == eng]
            best = min(runs, key=lambda r: r["cpu"])
            n = eq = 0
            for name, text in t["colocs"][eng].items():
                k = int(name.split(".")[0][1:])
                for r in rows_of(text):
                    n += 1
                    eq += two.get((k, r[1], r[2], r[3])) == r[4:10]
            res.append(["job table (--batch), 20 regions, 1,200 pairs", th, eng, ",".join(str(r["exit"]) for r in runs), f"{best['cpu']:.1f}", f"{best['wall']:.1f}",
                         best["peak_mb"], n, eq if eng == "combined" else "", len(two) if eng == "combined" else ""])
    fo = json.load(open(os.path.join(a.dir, "folder.json")))
    ftwo = {}
    for x in fo["two_file"]:
        for r in rows_of(x["rows"]):
            ftwo[(x["a"], x["b"], r[2], r[3])] = r[4:10]
    for pw in (0, 1):
        for eng in ("own", "combined"):
            run = [r for r in fo["runs"] if r["engine"] == eng and int(r["pairwise"]) == pw][0]
            n = eq = 0
            for name, text in fo["colocs"][f"{eng}_{pw}"].items():
                for r in rows_of(text):
                    n += 1
                    d1 = r[0][:-4] if r[0].endswith(".exp") else r[0]
                    d2 = r[1][:-4] if r[1].endswith(".out") else r[1]
                    eq += ftwo.get((d1, d2, r[2], r[3])) == r[4:10]
            form = "folder mode, --pairwise (9 pairs)" if pw else "folder mode, files of the same name (3 pairs)"
            two_n = sum(1 for k in ftwo if (k[1].startswith("s") if pw else k[1].startswith("r")))
            res.append([form, 1, eng, str(run["exit"]), f"{run['cpu']:.1f}", f"{run['wall']:.1f}", run["peak_mb"], n, eq if eng == "combined" else "", two_n if eng == "combined" else ""])
    with open(a.out, "w") as f:
        f.write("form\tthreads\tengine\texits\tcpu_s\twall_s\tpeak_mb\trows\trows_equal_to_two_file_combined\ttwo_file_rows\n")
        for r in res:
            f.write("\t".join(str(x) for x in r) + "\n")
    print(open(a.out).read())
    print("two-file exits of the 1,200 pairs:", {v: list(pairs_exit.values()).count(v) for v in set(pairs_exit.values())})
    print("folder two-file exits:", [(x["a"], x["b"], x["exit"]) for x in fo["two_file"]])


if __name__ == "__main__":
    main()
