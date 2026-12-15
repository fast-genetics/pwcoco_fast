#!/usr/bin/env python3
"""Run pwcoco_fast three ways on the pairs of a case list, or as batch calls, and keep what the comparison needs.

    run_three.py pairs --cases CASES.tsv --inputs DIR --binary PWCOCO_FAST --timer TIMEIT --work SCRATCH --out DIR
                 [--modes exact,own,combined] [--shard I/N] [--panel-override PREFIX] [--only CASE,...]
    run_three.py batch --cases CASES.tsv --inputs DIR --binary PWCOCO_FAST --timer TIMEIT --work SCRATCH --out DIR
                 --threads T [--modes own,combined] [--repeats R] [--panel-override PREFIX] [--groups G,...]

Nothing here knows a cluster or a cloud: folders and the binary come from the arguments.

CASES.tsv: validation/public/campaign/cases_pairs.tsv or cases_sets.tsv (case, group, panel, sum_stats1, sum_stats2,
options, runs; paths relative to --inputs). Modes: exact (--exact, the answer key: PWCoCo 1.1.1's files), own (the
default mode as released), combined (the default mode with --engine combined). Every run is one process with
--threads 1 (pairs) or --threads T (batch), timed by TIMEIT (validation/bench/timeit.c: user and system CPU seconds,
wall seconds, peak resident memory of that process).

pairs writes to --out (with the shard's number in the names):
  runs_*.tsv      case, mode, exit, user_s, sys_s, wall_s, peak_kb, cpu (family/model), last line of standard error
  coloc_*.tsv     case, mode, then the columns of <out>.coloc (every row)
  included_*.tsv  case, mode, data set, number of variants in its .included file, the variants (sorted, comma-separated)
batch writes batch_<T>t.tsv: group, mode, threads, repeat, pairs, exit, user_s, sys_s, wall_s, peak_kb, cpu, coloc rows;
and batch_coloc_<T>t.tsv: group, mode, then the rows of <out>.coloc (first repeat).
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys


def cpu_model():
    fam = mod = None
    for line in open("/proc/cpuinfo"):
        if line.startswith("cpu family") and fam is None:
            fam = line.split(":")[1].strip()
        if line.startswith("model\t") and mod is None:
            mod = line.split(":")[1].strip()
    return f"{fam}/{mod}"


MODE_ARGS = {"exact": ["--exact"], "own": [], "combined": ["--engine", "combined"]}


def timed(timer, cmd, cwd):
    tf = os.path.join(cwd, ".time")
    with open(os.path.join(cwd, "stdout.txt"), "wb") as so, open(os.path.join(cwd, "stderr.txt"), "wb") as se:
        subprocess.run([timer, tf] + cmd, cwd=cwd, stdout=so, stderr=se, stdin=subprocess.DEVNULL)
    u, s, w, rss, st = open(tf).read().split()
    err = open(os.path.join(cwd, "stderr.txt"), "rb").read().decode("utf-8", "replace").strip().splitlines()
    last = err[-1].replace("\t", " ")[:400] if err else ""
    return st, u, s, w, rss, last


def cases_of(path):
    return list(csv.DictReader(open(path), delimiter="\t"))


def pairs(a):
    cases = cases_of(a.cases)
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c["case"] in keep]
    i, n = (int(x) for x in a.shard.split("/"))
    mine = cases[i::n]
    cpu = cpu_model()
    os.makedirs(a.out, exist_ok=True)
    runs = open(os.path.join(a.out, f"runs_{i}.tsv"), "w")
    col = open(os.path.join(a.out, f"coloc_{i}.tsv"), "w")
    inc = open(os.path.join(a.out, f"included_{i}.tsv"), "w")
    for c in mine:
        panel = a.panel_override or c["panel"]
        for m in a.modes.split(","):
            d = os.path.join(a.work, "run")
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
            cmd = [a.binary, "--bfile", os.path.join(a.inputs, panel), "--sum_stats1", os.path.join(a.inputs, c["sum_stats1"]),
                   "--sum_stats2", os.path.join(a.inputs, c["sum_stats2"])] + c["options"].split()
            cmd += ["--out", "res", "--log", "log", "--threads", "1"] + MODE_ARGS[m]
            st, u, s, w, rss, last = timed(a.timer, cmd, d)
            runs.write("\t".join([c["case"], m, st, u, s, w, rss, cpu, last]) + "\n")
            f = os.path.join(d, "res.coloc")
            if os.path.exists(f):
                for line in open(f).read().splitlines()[1:]:
                    col.write(f"{c['case']}\t{m}\t{line}\n")
            for fn in sorted(os.listdir(d)):
                if fn.startswith("res.") and fn.endswith(".included"):
                    names = sorted(l.split("\t")[0] for l in open(os.path.join(d, fn)).read().splitlines()[1:] if l)
                    inc.write(f"{c['case']}\t{m}\t{fn[4:-9]}\t{len(names)}\t{','.join(names)}\n")
        runs.flush()
    for f in (runs, col, inc):
        f.close()


def batch(a):
    groups = {}
    for c in cases_of(a.cases):
        groups.setdefault(c["group"], []).append(c)
    if a.groups:
        groups = {g: groups[g] for g in a.groups.split(",")}
    cpu = cpu_model()
    os.makedirs(a.out, exist_ok=True)
    res = open(os.path.join(a.out, f"batch_{a.threads}t.tsv"), "a")
    col = open(os.path.join(a.out, f"batch_coloc_{a.threads}t.tsv"), "a")
    for g, cs in groups.items():
        s1 = {c["sum_stats1"] for c in cs}
        assert len(s1) == 1, g
        panel = a.panel_override or cs[0]["panel"]
        for rep in range(1, a.repeats + 1):
            for m in a.modes.split(","):
                d = os.path.join(a.work, "batch")
                shutil.rmtree(d, ignore_errors=True)
                os.makedirs(d)
                with open(os.path.join(d, "list.txt"), "w") as f:
                    for c in cs:
                        f.write(os.path.join(a.inputs, c["sum_stats2"]) + "\n")
                cmd = [a.binary, "--bfile", os.path.join(a.inputs, panel), "--sum_stats1", os.path.join(a.inputs, cs[0]["sum_stats1"]),
                       "--sum_stats2_list", "list.txt"] + cs[0]["options"].split()
                cmd += ["--out", "res", "--log", "log", "--threads", str(a.threads)] + MODE_ARGS[m]
                st, u, s, w, rss, last = timed(a.timer, cmd, d)
                rows = open(os.path.join(d, "res.coloc")).read().splitlines()[1:] if os.path.exists(os.path.join(d, "res.coloc")) else []
                res.write("\t".join([g, m, str(a.threads), str(rep), str(len(cs)), st, u, s, w, rss, cpu, str(len(rows))]) + "\n")
                res.flush()
                if rep == 1:
                    for line in rows:
                        col.write(f"{g}\t{m}\t{line}\n")
    res.close()
    col.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["pairs", "batch"])
    p.add_argument("--cases", required=True)
    p.add_argument("--inputs", required=True)
    p.add_argument("--binary", required=True)
    p.add_argument("--timer", required=True)
    p.add_argument("--work", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--modes", default="exact,own,combined")
    p.add_argument("--shard", default="0/1")
    p.add_argument("--only", default="")
    p.add_argument("--groups", default="")
    p.add_argument("--panel-override", default="")
    p.add_argument("--threads", type=int, default=1)
    p.add_argument("--repeats", type=int, default=1)
    a = p.parse_args()
    pairs(a) if a.what == "pairs" else batch(a)


if __name__ == "__main__":
    sys.exit(main())
