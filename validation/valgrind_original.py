#!/usr/bin/env python3
"""Does the original read memory it never set on a case? Build A under valgrind (memcheck).

    python3 validation/valgrind_original.py --only REGEX [--bin /opt/pwcoco] [--cases tests/cases.tsv] [--jobs N] --out OUT.tsv

Run it in the image of container/original/pwcoco_1.1.1.def with valgrind installed (`apt-get install
valgrind`). Each case of tests/cases.tsv whose id matches REGEX is run as tests/make_golden.py runs it
(same run directory, same command with --out res --log log --threads 1), once under
`valgrind --error-limit=no --track-origins=yes` with OMP_NUM_THREADS=1. Writes one row per case:
the exit status, the number of errors "Conditional jump or move depends on uninitialised value(s)"
and "Use of uninitialised value", the number of invalid reads and writes, and the first such error
with its first frames and the origin of the value.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))
import make_golden  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", required=True)
    ap.add_argument("--bin", default="/opt/pwcoco")
    ap.add_argument("--cases", default=os.path.join(os.path.dirname(HERE), "tests", "cases.tsv"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=1, help="cases run at the same time (each valgrind run is one thread)")
    a = ap.parse_args()
    data = os.path.join(os.path.dirname(HERE), "tests", "data")
    folders = set(open(os.path.join(data, "FOLDERS.txt")).read().split())
    cases = []
    for line in open(a.cases):
        if line.startswith("#") or not line.strip():
            continue
        f = line.rstrip("\n").split("\t") + [""] * 4
        if re.search(a.only, f[0]):
            cases.append(f[:4])
    def one(case):
        cid, cls, args, prelude = case
        work = tempfile.mkdtemp()
        run = os.path.join(work, "run")
        make_golden.make_run_dir(data, folders, prelude, run)
        cmd = make_golden.build_command(os.path.join(a.bin, "pwcoco_A"), args, cls, 1)
        log = os.path.join(work, "vg.log")
        p = subprocess.run(["valgrind", "--error-limit=no", "--track-origins=yes", f"--log-file={log}"] + cmd, cwd=run,
                           capture_output=True, env={**os.environ, "OMP_NUM_THREADS": "1"}, timeout=3600)
        t = open(log, errors="replace").read()
        uninit = len(re.findall(r"depends on uninitialised value|Use of uninitialised value", t))
        invalid = len(re.findall(r"Invalid (?:read|write)", t))
        first = ""
        m = re.search(r"==\d+== ((?:Conditional jump|Use of uninit|Invalid )[^\n]*)\n((?:==\d+==\s+(?:at|by) [^\n]*\n){1,4})", t)
        if m:
            frames = " / ".join(x.split(": ", 1)[-1].strip()[:90] for x in m.group(2).strip().split("\n"))
            first = m.group(1) + " | " + frames
            o = re.search(r"Uninitialised value was created by ([^\n]*)\n((?:==\d+==\s+(?:at|by) [^\n]*\n){1,3})", t[m.start():])
            if o:
                first += " | origin: " + o.group(1) + " " + " / ".join(x.split(": ", 1)[-1].strip()[:90] for x in o.group(2).strip().split("\n"))
        shutil.rmtree(work)
        row = (cid, str(p.returncode), str(uninit), str(invalid), first.replace("\t", " "))
        print("\t".join(row), flush=True)
        return row

    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(one, cases))
    with open(a.out, "w") as f:
        f.write("case\texit\tuninitialised_value_errors\tinvalid_reads_writes\tfirst error (frames; origin)\n")
        for r in rows:
            f.write("\t".join(r) + "\n")


if __name__ == "__main__":
    main()
