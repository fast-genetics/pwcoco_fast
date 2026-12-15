#!/usr/bin/env python3
"""Run the original PWCoCo on a list of campaign cases; record its outputs, its time and its memory.

    run_campaign.py --cases CASES.tsv --inputs INPUTS_DIR --out OUT_DIR [--bin /opt/pwcoco]
                    [--shard I/N] [--timeout 14400] [--only REGEX]

Run it in the image of container/original/pwcoco_1.1.1.def (Python 3 standard library only), one process per
shard (several shards side by side on one machine disturb each other's times: give each its own core).

CASES.tsv, tab-separated, with a header:
  case      a name
  group     a name that groups cases (pairs, or one region of the many-datasets sets)
  panel     PLINK prefix, relative to INPUTS_DIR
  sum_stats1, sum_stats2   relative to INPUTS_DIR
  options   more options, as words ("--out_cond"); --out res --log log --threads T are added
  runs      comma-separated "build:threads" or "build:threads:keep": build is a program of --bin
            (pwcoco_A, pwcoco_A_O2, pwcoco = the README build); the run marked "keep" is the
            reference: its output files are copied to OUT_DIR/<case>/ and listed in manifest.tsv; every other
            run is compared with it file by file (SHA-256) and only its time is kept.

Every run happens in a new scratch directory with a link `in` to INPUTS_DIR, and the command names its files
`in/...`, so that the logs hold no machine paths and the same command line gives the same log anywhere.

Per case, in OUT_DIR/<case>/:
  result.tsv    one row per run: build, threads, exit status, wall, user and system seconds, peak memory (kB),
                the CPU's family/model, and "equal" or the files that differ from the reference run
  manifest.tsv  the reference run's files: name, SHA-256, bytes (log.txt after the normalisation below)
  command.txt   the reference command line
  done          written last: a rerun skips the case
Times and peak memory come from wait4 (the resource usage of that one child). The log's time stamps and run
time are removed before hashing: "[2026-12-14 19:14:12.336] " at the start of a line; "Computational time: 12.3
secs" becomes "Computational time: <TIME> secs"; "--threads 1." and the OpenMP line keep their number.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

TS = re.compile(rb"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}\] ", re.M)
THREADS = re.compile(rb"(--threads |up to )-?\d+")
RUNTIME = re.compile(rb"(Computational time: )[0-9.e+-]+( secs)")


def normalise(b):
    return RUNTIME.sub(rb"\1<TIME>\2", TS.sub(b"", b))


def masked(f, b):
    """What a run is compared on: the file, except that the log's thread echo ("--threads 8.", "OpenMP will attempt to
    use up to 8 threads") is not (it is the option itself)."""
    return THREADS.sub(rb"\1<T>", b) if f == "log.txt" else b


def cpu():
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


def run_once(exe, case, inputs, threads, timeout):
    scratch = tempfile.mkdtemp(prefix="pwcoco_run_")
    os.symlink(inputs, os.path.join(scratch, "in"))
    cmd = [exe, "--bfile", "in/" + case["panel"], "--sum_stats1", "in/" + case["sum_stats1"], "--sum_stats2", "in/" + case["sum_stats2"]]
    cmd += case["options"].split() + ["--out", "res", "--log", "log", "--threads", str(threads)]
    t0 = time.perf_counter()
    with open(os.path.join(scratch, "stdout.txt"), "wb") as so:
        p = subprocess.Popen(cmd, cwd=scratch, stdout=so, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        status, ru = None, None
        while True:
            pid, st, ru = os.wait4(p.pid, os.WNOHANG)
            if pid:
                status = os.waitstatus_to_exitcode(st)
                break
            if time.perf_counter() - t0 > timeout:
                p.kill()
                os.wait4(p.pid, 0)
                status = "timeout"
                break
            time.sleep(0.05)
    wall = time.perf_counter() - t0
    if status is not None and status != "timeout" and status < 0:
        status = 128 - status
    files = {}
    for f in sorted(os.listdir(scratch)):
        path = os.path.join(scratch, f)
        if f == "in" or f == "stdout.txt":
            continue
        b = open(path, "rb").read()
        files[f] = normalise(b) if f == "log.txt" else b
    return scratch, cmd, status, wall, (ru.ru_utime, ru.ru_stime, ru.ru_maxrss) if ru else (0, 0, 0), files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bin", default="/opt/pwcoco")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--timeout", type=float, default=14400)
    ap.add_argument("--only", default=None)
    ap.add_argument("--require-cpu", default=None, help="family/model, e.g. 25/1: do nothing (exit 3) on another CPU")
    a = ap.parse_args()
    i, n = (int(x) for x in a.shard.split("/"))
    inputs = os.path.abspath(a.inputs)
    lines = [l.rstrip("\n").split("\t") for l in open(a.cases) if l.strip()]
    head, rows = lines[0], lines[1:]
    cases = [dict(zip(head, r)) for r in rows]
    if a.only:
        cases = [c for c in cases if re.search(a.only, c["case"])]
    cases = cases[i::n]
    here = cpu()
    if a.require_cpu and here != a.require_cpu:
        print(f"this machine is {here}, not {a.require_cpu}", file=sys.stderr)
        sys.exit(3)
    for k, case in enumerate(cases):
        out = os.path.join(a.out, case["case"])
        if os.path.exists(os.path.join(out, "done")):
            continue
        os.makedirs(out, exist_ok=True)
        ref = None
        res_rows = []
        for spec in case["runs"].split(","):
            parts = spec.split(":")
            build, threads, keep = parts[0], int(parts[1]), len(parts) > 2 and parts[2] == "keep"
            scratch, cmd, status, wall, (user, sysu, rss), files = run_once(os.path.join(a.bin, build), case, inputs, threads, a.timeout)
            shas = {f: hashlib.sha256(b).hexdigest() for f, b in files.items()}
            mshas = {f: hashlib.sha256(masked(f, b)).hexdigest() for f, b in files.items()}
            if keep and ref is None:
                ref = (mshas, status)
                for f, b in files.items():
                    open(os.path.join(out, f), "wb").write(b)
                with open(os.path.join(out, "manifest.tsv"), "w") as m:
                    m.write("file\tsha256\tbytes\n")
                    for f in sorted(files):
                        m.write(f"{f}\t{shas[f]}\t{len(files[f])}\n")
                with open(os.path.join(out, "command.txt"), "w") as m:
                    m.write(" ".join(["pwcoco"] + cmd[1:]) + "\n")
                cmpr = "reference"
            elif ref is None:
                cmpr = "no reference yet"
            else:
                bad = sorted(set(mshas) ^ set(ref[0]) | {f for f in mshas if f in ref[0] and mshas[f] != ref[0][f]})
                cmpr = "equal" if not bad and status == ref[1] else ("differs: " + ",".join(bad) + ("" if status == ref[1] else f" exit {status} vs {ref[1]}"))
            res_rows.append((build, threads, status, wall, user, sysu, rss, here, cmpr))
            shutil.rmtree(scratch)
        with open(os.path.join(out, "result.tsv"), "w") as r:
            r.write("build\tthreads\texit\twall_s\tuser_s\tsys_s\tmaxrss_kb\tcpu_family_model\tagainst_reference\n")
            for row in res_rows:
                r.write("\t".join(f"{x:.3f}" if isinstance(x, float) else str(x) for x in row) + "\n")
        open(os.path.join(out, "done"), "w").close()
        print(f"[{a.shard}] {k + 1}/{len(cases)} {case['case']} " + " ".join(f"{b}:{t}={w:.0f}s" for b, t, _, w, *_ in res_rows), flush=True)


if __name__ == "__main__":
    main()
