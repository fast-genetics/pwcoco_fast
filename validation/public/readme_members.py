#!/usr/bin/env python3
"""Which member setting does a README-build output match? (tests/make_golden_members.py explains the settings.)

    readme_members.py campaign --cases CASES.tsv --inputs INPUTS_DIR --out OUT_DIR [--bin /opt/pwcoco] [--shard I/N]
    readme_members.py scoping  --runs RUNS_DIR --matches readme_vs_a.tsv --inputs-path P --out OUT_DIR
    readme_members.py join OUT_DIR...  --out campaign

campaign: for every case of CASES.tsv (run_campaign.py's list) whose runs include the README build (`pwcoco:1`), runs the README
build again in run_campaign.py's way (files named `in/...`, --out res --log log --threads 1) and then build P with -O2
(pwcoco_P_O2, same bytes as -O0) under each of the 16 settings CS1,CS2,V1,V2 (cond_ssize of data set 1 and 2, verbose of
data set 1 and 2); the README build's output matches a setting when every file (the log after run_campaign.py's
normalisation) has the same SHA-256. Writes OUT_DIR/readme_members.<shard>.tsv and manifest.<shard>.tsv.
scoping: the same table for earlier runs of the README, -O2 and no-OpenMP builds (RUNS_DIR/<case>/<build>_t<threads>_<repeat>/,
run_cases.sh's layout): the settings are read from readme_vs_a.py's table (--matches), the files are hashed here (path of the
inputs INPUTS_PATH in the logs replaced by `in`, time stamps and run time removed as in run_campaign.py).
join: concatenates the tables of the shards into campaign/readme_members.tsv and campaign/readme_members_manifest.tsv.

Columns of readme_members.tsv: case, group (pairs, a region of the sets, scoping), build, threads, settings it matches
(CS1,CS2,V1,V2 separated by ;, "none" if none of the 16), and whether build A alone (settings 0000, 1100, 0011, 1111, the ones
`--exact` with the flags reaches) can give it.
"""
import argparse
import csv
import hashlib
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_campaign as RC  # noqa: E402

SETTINGS = ["%d%d%d%d" % s for s in __import__("itertools").product((0, 1), repeat=4)]
A_REACHABLE = {"0000", "1100", "0011", "1111"}


def sha_files(files):
    return {f: hashlib.sha256(b).hexdigest() for f, b in files.items()}


def campaign(a):
    i, n = (int(x) for x in a.shard.split("/"))
    inputs = os.path.abspath(a.inputs)
    lines = [l.rstrip("\n").split("\t") for l in open(a.cases) if l.strip()]
    head = lines[0]
    cases = [dict(zip(head, r)) for r in lines[1:]]
    cases = [c for c in cases if "pwcoco:1" in c["runs"].split(",")][i::n]
    rows, man = [], []
    for c in cases:
        sc, cmd, status, wall, _, files = RC.run_once(os.path.join(a.bin, "pwcoco"), c, inputs, 1, 36000)
        shutil.rmtree(sc)
        sh = sha_files(files)
        hit = []
        for s in SETTINGS:
            os.environ.update(PW_CS1=s[0], PW_CS2=s[1], PW_V1=s[2], PW_V2=s[3])
            sc2, _, st2, _, _, f2 = RC.run_once(os.path.join(a.bin, "pwcoco_P_O2"), c, inputs, 1, 36000)
            shutil.rmtree(sc2)
            if sha_files(f2) == sh and st2 == status:
                hit.append(s)
        rows.append((c["case"], c["group"], "pwcoco", "1", ";".join(",".join(s) for s in hit) or "none", "yes" if set(hit) & A_REACHABLE else "no"))
        for f in sorted(files):
            man.append((c["case"], "pwcoco", "1", f, sh[f], str(len(files[f]))))
        print(c["case"], rows[-1][4], flush=True)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, f"readme_members.{i}.tsv"), "w") as f:
        for r in rows:
            f.write("\t".join(r) + "\n")
    with open(os.path.join(a.out, f"manifest.{i}.tsv"), "w") as f:
        for r in man:
            f.write("\t".join(r) + "\n")


def scoping(a):
    rows, man = [], []
    TS, RT = RC.TS, RC.RUNTIME
    for l in list(csv.reader(open(a.matches), delimiter="\t"))[1:]:
        case, run, hit = l
        d = os.path.join(a.runs, case, run)
        files = {}
        for f in sorted(os.listdir(d)):
            if f.startswith("res.") or f == "log.txt":
                b = open(os.path.join(d, f), "rb").read()
                if f == "log.txt":
                    b = RT.sub(rb"\1<TIME>\2", TS.sub(b"", b.replace(a.inputs_path.encode(), b"in")))
                files[f] = b
        m = re.match(r"(.*)_t(\d+)_[a-z]$", run)
        build, thr = m.group(1), m.group(2)
        sets = [x for x in hit.split(";") if x != "none"]
        keys = [re.match(r"cs=(\d)(\d),v=(\d)(\d)", x).groups() for x in sets]
        rows.append((case, "scoping", build, thr, ";".join(",".join(k) for k in keys) or "none", "yes" if {"".join(k) for k in keys} & A_REACHABLE else "no"))
        for f, b in files.items():
            man.append((f"{case}/{run}", build, thr, f, hashlib.sha256(b).hexdigest(), str(len(b))))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "readme_members.scoping.tsv"), "w") as f:
        for r in rows:
            f.write("\t".join(r) + "\n")
    with open(os.path.join(a.out, "manifest.scoping.tsv"), "w") as f:
        for r in man:
            f.write("\t".join(r) + "\n")


def join(a):
    rows, man = [], []
    for d in a.dirs:
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if fn.startswith("readme_members."):
                rows += [l for l in open(p).read().splitlines()]
            elif fn.startswith("manifest."):
                man += [l for l in open(p).read().splitlines()]
    with open(os.path.join(a.out, "readme_members.tsv"), "w") as f:
        f.write("case\tgroup\tbuild\tthreads\tmatches (CS1,CS2,V1,V2)\tbuild A with flags can give it\n" + "\n".join(sorted(rows)) + "\n")
    with open(os.path.join(a.out, "readme_members_manifest.tsv"), "w") as f:
        f.write("case\tbuild\tthreads\tfile\tsha256\tbytes\n" + "\n".join(sorted(man)) + "\n")
    print(len(rows), "runs;", sum(1 for r in rows if r.split("\t")[4] == "none"), "match none of the 16")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["campaign", "scoping", "join"])
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("--cases")
    ap.add_argument("--inputs")
    ap.add_argument("--runs")
    ap.add_argument("--matches")
    ap.add_argument("--inputs-path", dest="inputs_path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bin", default="/opt/pwcoco")
    ap.add_argument("--shard", default="0/1")
    a = ap.parse_args()
    {"campaign": campaign, "scoping": scoping, "join": join}[a.mode](a)


if __name__ == "__main__":
    main()
