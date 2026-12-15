#!/usr/bin/env python3
"""Compare pwcoco_fast --exact on the public campaign with the original (build A).

    compare_port.py --manifest campaign/manifest_pairs.tsv --times campaign/times_pairs.tsv --port PORT.tsv [--cpu 25/1]
                    [--table OUT.tsv]
    compare_port.py --manifest ... --times ... --run BIN --cases campaign/cases_pairs.tsv --inputs DIR [--jobs N]
                    [--table OUT.tsv]

PORT.tsv holds the port's runs, made as run_campaign.py runs the original (scratch directory, link `in`, the case's
options, --out res --log log --threads 1, plus --exact) with the log's time stamps and run time removed: one row per
output file (case, file, sha256, bytes) and one row per case (case, "_run", exit status, user s, system s, wall s,
CPU family/model). With --run, the port BIN is run here instead, in that way, on every case of --cases (N at a
time), and PORT.tsv is not needed. With --table, writes one row per case (case, result, the files or exit status
that differ). A case is identical when the port wrote exactly the files of the original's reference run, each
with the same SHA-256, and exited with the original's status.

Prints identical/total, the cases that differ, and the CPU seconds (user + system) of the port against build A at -O0
(the README's build) and -O2, over the cases run on the same CPU model (--cpu) by both.
"""
import argparse
import collections
import csv
import hashlib
import multiprocessing
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_campaign  # noqa: E402


def rows(path):
    with open(path) as f:
        r = csv.reader(f, delimiter="\t")
        head = next(r)
        return head, list(r)


def run_port(job):
    exe, case, inputs = job
    c = dict(case)
    c["options"] = (c["options"] + " --exact").strip()
    scratch, _cmd, status, _w, (user, sysu, _rss), files = run_campaign.run_once(exe, c, inputs, 1, 14400)
    shutil.rmtree(scratch)
    return case["case"], str(status), user + sysu, {f: hashlib.sha256(b).hexdigest() for f, b in files.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--times", required=True)
    ap.add_argument("--port")
    ap.add_argument("--run", help="run this binary of the port on --cases instead of reading --port")
    ap.add_argument("--cases")
    ap.add_argument("--inputs")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--cpu", default="25/1", help="CPU family/model of the time comparison")
    ap.add_argument("--table", help="write one row per case: case, identical or differs, what differs")
    a = ap.parse_args()

    want = collections.defaultdict(dict)
    h, rs = rows(a.manifest)
    for r in rs:
        d = dict(zip(h, r))
        want[d["case"]][d["file"]] = d["sha256"]
    ref_exit, t_orig = {}, collections.defaultdict(dict)
    h, rs = rows(a.times)
    for r in rs:
        d = dict(zip(h, r))
        if d["against_reference"] == "reference":
            ref_exit[d["case"]] = d["exit"]
        if d["threads"] == "1" and d["cpu_family_model"] == a.cpu:
            t_orig[d["build"]][d["case"]] = float(d["user_s"]) + float(d["sys_s"])

    got, run = collections.defaultdict(dict), {}
    if a.run:
        h, rs = rows(a.cases)
        jobs = [(os.path.abspath(a.run), dict(zip(h, r)), os.path.abspath(a.inputs)) for r in rs]
        here = run_campaign.cpu()
        with multiprocessing.Pool(a.jobs) as pool:
            for case, status, t, files in pool.imap_unordered(run_port, jobs):
                run[case] = (status, t, here)
                got[case] = files
    else:
        _, rs = rows(a.port)
        for r in rs:
            if r[1] == "_run":
                run[r[0]] = (r[2], float(r[3]) + float(r[4]), r[6])
            else:
                got[r[0]][r[1]] = r[2]

    cases = sorted(set(want) | set(run))
    same, differ = 0, []
    for c in cases:
        ok = c in run and want.get(c) == got.get(c, {}) and run[c][0] == ref_exit.get(c, "0")
        if ok:
            same += 1
        else:
            files = sorted(f for f in set(want.get(c, {})) | set(got.get(c, {})) if want.get(c, {}).get(f) != got.get(c, {}).get(f))
            differ.append((c, ",".join(files) or ("exit %s vs %s" % (run.get(c, ("none",))[0], ref_exit.get(c))) ))
    if a.table:
        bad = dict(differ)
        with open(a.table, "w") as f:
            f.write("case\tresult\tdiffers\n")
            for c in cases:
                f.write(f"{c}\t{'differs' if c in bad else 'identical'}\t{bad.get(c, '')}\n")
    print(f"identical: {same}/{len(cases)}")
    for c, f in differ[:50]:
        print("differs:", c, f)

    port_t = {c: t for c, (_, t, cpu) in run.items() if cpu == a.cpu}
    print(f"port runs on CPU {a.cpu}: {len(port_t)} of {len(run)}")
    for build in sorted(t_orig):
        both = sorted(set(port_t) & set(t_orig[build]))
        if not both:
            continue
        po = sum(port_t[c] for c in both)
        orig = sum(t_orig[build][c] for c in both)
        print(f"{build} --threads 1: {orig:.1f} CPU s; port: {po:.1f} CPU s; ratio {orig / po:.1f}x over {len(both)} cases")


if __name__ == "__main__":
    main()
