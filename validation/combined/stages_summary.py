#!/usr/bin/env python3
"""Time per stage of the two engines, from the stage tables of profile runs (PWCOCO_FAST_STAGES).

    stages_summary.py --stages LABEL=FILE [LABEL=FILE ...] --out FILE.tsv

FILE: rows of "what, engine, stage, seconds, times" (what: set:<group>:rep<k>, pair:<case>, pairwhole6:<case>; the
stages _cpu, _wall, _peak_mb and _exit are the process's). For the sets, the repeat with the least CPU time of each
group and engine counts, and the 10 groups are summed. Writes one row per label, kind (sets, or each pair), engine and
stage, with its seconds and its share of the process's CPU time; "other" is the CPU time no stage covers.
"""
import argparse
import collections


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stages", nargs="+", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = open(a.out, "w")
    out.write("label\tkind\tengine\tstage\tseconds\tshare_of_cpu\ttimes\n")
    for spec in a.stages:
        label, f = spec.split("=", 1)
        runs = collections.defaultdict(dict)  # (what, engine) -> stage -> (s, n)
        for line in open(f):
            r = line.rstrip("\n").split("\t")
            if len(r) == 5:
                runs[(r[0], r[1])][r[2]] = (float(r[3]), int(r[4]))
        best = {}
        for (what, eng), st in runs.items():
            if what.startswith("set:"):
                g = what.split(":")[1]
                if (g, eng) not in best or st["_cpu"][0] < runs[best[(g, eng)]]["_cpu"][0]:
                    best[(g, eng)] = (what, eng)
        groups = collections.defaultdict(list)
        for (g, eng), key in best.items():
            groups[("sets (10 batch calls)", eng)].append(runs[key])
        for (what, eng), st in runs.items():
            if not what.startswith("set:"):
                groups[(what, eng)].append(st)
        for (kind, eng), lst in sorted(groups.items()):
            tot = collections.defaultdict(float)
            cnt = collections.defaultdict(int)
            for st in lst:
                for k, (s, n) in st.items():
                    if k == "_peak_mb":
                        tot[k] = max(tot[k], s)
                    else:
                        tot[k] += s
                    cnt[k] += n
            cpu = tot["_cpu"]
            covered = sum(v for k, v in tot.items() if not k.startswith("_"))
            for k in sorted(tot, key=lambda k: (k.startswith("_"), -tot[k])):
                if k == "_exit":
                    continue
                share = f"{tot[k] / cpu:.3f}" if not k.startswith("_") and cpu > 0 else ""
                out.write(f"{label}\t{kind}\t{eng}\t{k}\t{tot[k]:.3f}\t{share}\t{cnt[k]}\n")
            out.write(f"{label}\t{kind}\t{eng}\tother\t{cpu - covered:.3f}\t{(cpu - covered) / cpu if cpu else 0:.3f}\t\n")
    out.close()


if __name__ == "__main__":
    main()
