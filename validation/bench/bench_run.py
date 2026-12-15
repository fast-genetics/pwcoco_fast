#!/usr/bin/env python3
"""Time PWCoCo 1.1.1 and pwcoco_fast on a list of jobs: CPU time, wall time and peak memory of every run.

    bench_run.py --jobs JOBS.tsv --inputs DIR --out RESULT.tsv --work SCRATCH
                 [--original-dir /opt/pwcoco] [--port PATH_TO_pwcoco_fast] [--require-cpu 25/1] [--timeout 3600]
                 [--only REGEX] [--timer PATH_TO_timeit]

Nothing in this script knows a cluster or a cloud: the folders and the binary come from the arguments.
Every run is one child process; its user and system CPU seconds and its peak resident memory come from wait4
(the resource usage of that child and its threads), its wall time from the clock. Run it on a machine that
does nothing else, with the inputs on a local disk, and give every run with T threads at least T free cores.

JOBS.tsv (tab-separated, header):
  job        a name (also the folder of the run's outputs while it lasts)
  series     which table or chart the row belongs to
  program    orig_README (build /opt/pwcoco/pwcoco), orig_O2 (pwcoco_O2), orig_A (pwcoco_A, the README build with the
             two constructor lines corrected: the answer key's build), orig_A_O2 (pwcoco_A_O2), or port
  mode       for port: exact or default; for the original: -
  form       pair: one run with one data set 2; batch: one run of the port with every data set 2 of the row; table: one
             call of the port with a job table of many regions (sum_stats2 is "panel|gwas|file,file,...;panel|gwas|...")
  threads    --threads of the run (the original's two-file runs and the port's --exact two-file runs ignore it: the
             port's default mode and every batch use it); the original is called with --threads 1
  panel      PLINK prefix, relative to --inputs
  sum_stats1 file, relative to --inputs
  sum_stats2 file, or for form batch a comma-separated list of files
  options    more options, as words (for example --out_cond)
  repeat     1, 2, ...: the same run again (the tables keep the run with the least CPU time)
The runs of a job list go one after the other in the order of the list. Put the original and the port side by
side in the list to have them back to back on one machine.

RESULT.tsv: job, series, program, mode, form, threads, n_pairs, exit, cpu_s (user plus system), user_s, sys_s,
wall_s, peak_mb, coloc_rows (lines of the .coloc file or files, header excluded), cpu_model (family/model),
repeat. A run that does not end within --timeout is killed and has exit "timeout".
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import time
import re

COLS = ["job", "series", "program", "mode", "form", "threads", "n_pairs", "exit", "cpu_s", "user_s", "sys_s", "wall_s", "peak_mb",
        "coloc_rows", "cpu_model", "repeat"]
BUILD = {"orig_README": "pwcoco", "orig_O2": "pwcoco_O2", "orig_A": "pwcoco_A", "orig_A_O2": "pwcoco_A_O2"}


def cpu_model():
    fam = mod = None
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("cpu family") and fam is None:
                fam = line.split(":")[1].strip()
            if line.startswith("model\t") and mod is None:
                mod = line.split(":")[1].strip()
    except OSError:
        pass
    return f"{fam}/{mod}"


class Ru:
    def __init__(self, u, s, rss):
        self.ru_utime, self.ru_stime, self.ru_maxrss = u, s, rss


def timed(cmd, cwd, timeout, timer=None):
    """Run cmd; return (status, wall seconds, usage). With timer (the compiled timeit.c) the usage is that of the program
    alone; without it, wait4 of this script, whose peak memory never reads below this interpreter's own (about 40 MB)."""
    t0 = time.perf_counter()
    tf = os.path.join(cwd, "timeit.out")
    full = [timer, tf] + cmd if timer else cmd
    with open(os.path.join(cwd, "stdout.txt"), "wb") as so:
        p = subprocess.Popen(full, cwd=cwd, stdout=so, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        while True:
            pid, st, ru = os.wait4(p.pid, os.WNOHANG)
            if pid:
                status = os.waitstatus_to_exitcode(st)
                if status < 0:
                    status = 128 - status
                break
            if time.perf_counter() - t0 > timeout:
                os.killpg(p.pid, 9)
                _, st, ru = os.wait4(p.pid, 0)
                status = "timeout"
                break
            time.sleep(0.02)
    wall = time.perf_counter() - t0
    if timer and os.path.exists(tf) and status != "timeout":
        u, s, w, rss, code = open(tf).read().split()
        return int(code), float(w), Ru(float(u), float(s), int(rss))
    return status, wall, ru


def coloc_rows(d):
    n = 0
    for f in os.listdir(d):
        if f.endswith(".coloc"):
            with open(os.path.join(d, f), "rb") as fh:
                n += max(0, sum(1 for _ in fh) - 1)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", required=True, help="scratch folder on a local disk")
    ap.add_argument("--original-dir", default=os.environ.get("PWCOCO_ORIGINAL_DIR", "/opt/pwcoco"))
    ap.add_argument("--port", default=os.environ.get("PWCOCO_FAST"))
    ap.add_argument("--require-cpu", default=None, help="family/model, e.g. 25/1: do nothing (exit 3) on another CPU")
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--only", default=None)
    ap.add_argument("--timer", default=os.environ.get("PWCOCO_TIMER"), help="timeit (timeit.c compiled): time the program alone")
    a = ap.parse_args()
    here = cpu_model()
    if a.require_cpu and here != a.require_cpu:
        print(f"this machine is {here}, not {a.require_cpu}", file=sys.stderr)
        sys.exit(3)
    inputs = os.path.abspath(a.inputs)
    os.makedirs(a.work, exist_ok=True)
    jobs = list(csv.DictReader(open(a.jobs), delimiter="\t"))
    if a.only:
        jobs = [j for j in jobs if re.search(a.only, j["job"])]
    new = not os.path.exists(a.out)
    out = open(a.out, "a")
    if new:
        out.write("\t".join(COLS) + "\n")
    for j in jobs:
        scratch = tempfile.mkdtemp(prefix="run_", dir=a.work)
        os.symlink(inputs, os.path.join(scratch, "in"))
        prog = j["program"]
        if prog == "port":
            if not a.port:
                sys.exit("--port (or PWCOCO_FAST) is needed")
            exe = a.port
        else:
            exe = os.path.join(a.original_dir, BUILD[prog])
        if j["form"] == "table":
            # sum_stats2: regions separated by ";", each "panel|sum_stats1|file,file,...": one job table, one call
            tab = os.path.join(scratch, "jobs_table.tsv")
            second = []
            with open(tab, "w") as f:
                f.write("sum_stats1\tsum_stats2\tbfile\tout\n")
                for k, reg in enumerate(j["sum_stats2"].split(";")):
                    p, g, fl = reg.split("|")
                    second += fl.split(",")
                    f.write(f"in/{g}\t" + ",".join("in/" + x for x in fl.split(",")) + f"\tin/{p}\to{k}\n")
            cmd = [exe, "--bfile", "in/" + j["panel"], "--batch", tab]
        else:
            second = [("in/" + f) for f in j["sum_stats2"].split(",")]
            cmd = [exe, "--bfile", "in/" + j["panel"], "--sum_stats1", "in/" + j["sum_stats1"]]
            if j["form"] == "batch":
                lst = os.path.join(scratch, "list2.txt")
                with open(lst, "w") as f:
                    f.write("\n".join(second) + "\n")
                cmd += ["--sum_stats2_list", lst]
            else:
                cmd += ["--sum_stats2", second[0]]
        cmd += j["options"].split() + ["--out", "res", "--log", "log"]
        threads = int(j["threads"]) if prog == "port" else 1
        cmd += ["--threads", str(threads)]
        if prog == "port" and j["mode"] == "exact":
            cmd += ["--exact"]
        status, wall, ru = timed(cmd, scratch, a.timeout, a.timer)
        row = [j["job"], j["series"], prog, j["mode"], j["form"], j["threads"], len(second), status, f"{ru.ru_utime + ru.ru_stime:.3f}",
               f"{ru.ru_utime:.3f}", f"{ru.ru_stime:.3f}", f"{wall:.3f}", f"{ru.ru_maxrss / 1024:.1f}", coloc_rows(scratch), here, j["repeat"]]
        out.write("\t".join(str(x) for x in row) + "\n")
        out.flush()
        shutil.rmtree(scratch)
    out.close()


if __name__ == "__main__":
    main()
