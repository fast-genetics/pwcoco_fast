#!/usr/bin/env python3
"""Summarise the panel-size ladder (docs/COMBINED.md, "People in the reference panel").

    ladder_summary.py RESULTS.jsonl --out docs/results/combined_panel_ladder.tsv --changes CHANGES.tsv

RESULTS.jsonl: one line per task as the runner wrote it (case, n, program, threads, cpu_model, runs: exit, cpu, wall,
peak_mb, stages, coloc). Port runs were repeated: the run with the least CPU is kept. The original's batch was run one
data set at a time in shards: its CPU and wall are the sums of the 60 runs, its peak the largest. A rung of the original
that was not run (its estimate from the last two rungs it ran, straight line in people, passed two hours) is written
with "estimate" in the column status.

CHANGES.tsv: the mosaic series only (the same summary statistics on a larger panel; each simulated rung is a cohort of
its own, so its results are not compared across rungs): per case and program, against the real panel of 633 people,
the largest change of H4 over the rows present at both sizes, and the signals (names conditioned on, both data sets)
added or lost.

AGREEMENT.tsv (--agreement): every case and size, each program against the original where it ran, else against
--exact: the largest difference of H4 over the rows both wrote, and whether the rows (data sets and signals) are the same.
"""
import argparse
import collections
import json
import re

STAGE = {"read": "read", "panel": "panel", "match": "match", "match_text": "match", "select": "select_cond",
         "cond": "select_cond", "cond_cojo_fast": "select_cond", "cond_glue": "select_cond", "coloc_inputs": "coloc",
         "coloc": "coloc", "coloc_fast_prepare": "coloc", "coloc_fast_merge": "coloc", "coloc_fast_finish": "coloc",
         "write": "write"}
GROUPS = ["read", "panel", "match", "select_cond", "coloc", "write"]
LIMIT = 7200.0


def series(case):
    return "simulated" if case.startswith("sim_") else "mosaic of the 633 Europeans (not real people)"


def rows_of(text):
    out = {}
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) < 11 or f[0] == "Dataset1":
            continue
        d2 = re.sub(r"^\d\d_", "", f[1].split("/")[-1])
        out[(d2, f[2], f[3])] = float(f[9]) if f[9] not in ("NA", "nan") else None
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--out", required=True)
    ap.add_argument("--changes", required=True)
    ap.add_argument("--agreement")
    a = ap.parse_args()
    task = {}
    for line in open(a.results):
        r = json.loads(line)
        if "runs" in r:
            task[r["id"]] = r
    agg = {}
    for r in task.values():
        k = (r["case"], r["n"], r["program"], r["threads"])
        runs = r["runs"]
        if r["program"] != "original":
            ok = [x for x in runs if x["exit"] == 0] or runs
            b = min(ok, key=lambda x: x["cpu"] if x["cpu"] is not None else 1e18)
            agg[k] = {"cpu": b["cpu"], "wall": b["wall"], "peak": b["peak_mb"], "stages": b["stages"], "exit": b["exit"],
                      "coloc": b["coloc"], "model": r["cpu_model"], "parts": 1}
            continue
        g = agg.setdefault(k, {"cpu": 0.0, "wall": 0.0, "peak": 0.0, "stages": {}, "exit": 0, "coloc": "", "model": r["cpu_model"],
                               "parts": 0, "runs": 0})
        for x in runs:
            g["runs"] += 1
            if x["exit"] != 0:
                g["exit"] = x["exit"]
            if x["cpu"] is not None:
                g["cpu"] += x["cpu"]
                g["wall"] += x["wall"]
                g["peak"] = max(g["peak"], x["peak_mb"])
            g["coloc"] += x["coloc"]
        g["parts"] += 1
    # the original's rungs not run: straight line through its last two rungs, per case
    est = {}
    sizes = sorted({k[1] for k in agg})
    for case in sorted({k[0] for k in agg}):
        have = sorted(n for (c, n, p, t) in agg if c == case and p == "original")
        if len(have) < 2:
            continue
        (n1, n2) = have[-2:]
        c1, c2 = agg[(case, n1, "original", 1)]["cpu"], agg[(case, n2, "original", 1)]["cpu"]
        slope = (c2 - c1) / (n2 - n1)
        for n in sizes:
            if n > n2 and any(c == case and nn == n for (c, nn, p, t) in agg):
                est[(case, n, "original", 1)] = c2 + slope * (n - n2)
    with open(a.out, "w") as f:
        f.write("\t".join(["series", "case", "people", "program", "threads", "cpu_s", "wall_s", "peak_mb"] +
                          [f"{g}_s" for g in GROUPS] + ["status", "cpu_model"]) + "\n")
        keys = sorted(set(agg) | set(est), key=lambda k: (k[0], k[1], ["original", "own", "combined", "exact"].index(k[2]), k[3]))
        for k in keys:
            if k in agg:
                g = agg[k]
                st = collections.Counter()
                for s, v in g["stages"].items():
                    st[STAGE.get(s, s)] += v
                status = "measured" if g["exit"] == 0 else f"exit {g['exit']}"
                if k[2] == "original" and k[0].endswith("batch"):
                    status += f" ({g.get('runs', 0)} runs)"
                f.write("\t".join(map(str, [series(k[0]), k[0], k[1], k[2], k[3], round(g["cpu"], 2), round(g["wall"], 2), g["peak"]] +
                                       [round(st[x], 3) if g["stages"] else "" for x in GROUPS] + [status, "AMD Zen 3 (family 25 model 1)"])) + "\n")
            else:
                f.write("\t".join(map(str, [series(k[0]), k[0], k[1], k[2], k[3], round(est[k]), "", ""] + [""] * len(GROUPS) +
                                       [f"estimate (straight line through the last two rungs; one run over {LIMIT:.0f} s, not run)"
                                        if est[k] / (60 if k[0].endswith("batch") else 1) > LIMIT else "estimate", ""])) + "\n")
    with open(a.changes, "w") as f:
        f.write("series\tcase\tpeople\tprogram\trows_compared\tmax_abs_change_H4\tsignals_633\tsignals_here\tsignals_added\tsignals_lost\n")
        for k in sorted(agg, key=lambda k: (k[0], k[2], k[1])):
            if k[3] != 1 or k[1] == 633 or (k[0], 633, k[2], 1) not in agg or not k[0].startswith("mos_"):
                continue
            r0, r1 = rows_of(agg[(k[0], 633, k[2], 1)]["coloc"]), rows_of(agg[k]["coloc"])
            common = [x for x in r0 if x in r1 and r0[x] is not None and r1[x] is not None]
            dmax = max((abs(r0[x] - r1[x]) for x in common), default=float("nan"))
            sig = lambda r: {(x[0], i, s) for x in r for i, s in ((1, x[1]), (2, x[2])) if s != "unconditioned"}
            s0, s1 = sig(r0), sig(r1)
            f.write("\t".join(map(str, [series(k[0]), k[0], k[1], k[2], len(common), f"{dmax:.3g}", len(s0), len(s1),
                                        len(s1 - s0), len(s0 - s1)])) + "\n")
    if a.agreement:
        with open(a.agreement, "w") as f:
            f.write("series\tcase\tpeople\tprogram\tthreads\tagainst\trows\tsame_rows\tmax_abs_difference_H4\n")
            for k in sorted(agg, key=lambda k: (k[0], k[1], k[2], k[3])):
                if k[2] == "original":
                    continue
                ref = (k[0], k[1], "original", 1)
                if ref not in agg or agg[ref]["exit"] != 0:
                    ref = (k[0], k[1], "exact", 1)
                if ref == k or ref not in agg:
                    continue
                r0, r1 = rows_of(agg[ref]["coloc"]), rows_of(agg[k]["coloc"])
                common = [x for x in r0 if x in r1 and r0[x] is not None and r1[x] is not None]
                dmax = max((abs(r0[x] - r1[x]) for x in common), default=float("nan"))
                f.write("\t".join(map(str, [series(k[0]), k[0], k[1], k[2], k[3], ref[2], len(r1), "yes" if set(r0) == set(r1) else "no",
                                            f"{dmax:.3g}"])) + "\n")


if __name__ == "__main__":
    main()
