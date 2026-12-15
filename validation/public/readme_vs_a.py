#!/usr/bin/env python3
"""Does build A reproduce what the README build of the original wrote?

    readme_vs_a.py --inputs INPUTS_DIR --readme-runs RUNS_DIR --cases self_check_cases.tsv --work WORK_DIR
                   [--earlier-inputs-path P] [--bin /opt/pwcoco] [--jobs N] [--timeout 14400]

The README build leaves two members of its colour-less constructor unset (container/original/cond_ssize_verbose.patch),
so its output depends on what the heap held: build A sets them as the authors meant. Here every case of the
self-check (validation/self_check_cases.tsv; inputs made by make_inputs.py and make_example.py, the README build's
earlier runs in RUNS_DIR/<case>/<build>_t<threads>_<repeat>/ as run_cases.sh wrote them) is run with build A (-O0) in
the four combinations of --cond_ssize (off, on) and --verbose (off, on), at 1 thread, and each earlier run of the
README build (and of the -O2 and no-OpenMP builds, listed separately) is compared with them.

A run "matches" a combination when every file it wrote (res.* and the log) is the same, byte for byte, after the
log's time stamps, run time and thread echo are removed (as in tests/make_golden.py) and the echo lines "--cond_ssize."
and "--verbose." are ignored (the README build was run without the flags; it has the same effect as the flag only
through the uninitialised member). Writes WORK_DIR/readme_vs_a.tsv: case, earlier run, combinations it matches
(cond_ssize=0|1, verbose=0|1), or "none", and prints counts. --verbose also switches --out_cond on, which the
self-check always had.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile

TS = re.compile(rb"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}\] ", re.M)
RUNTIME = re.compile(rb"(Computational time: )[0-9.e+-]+( secs)")
THR1 = re.compile(rb"--threads -?\d+\.")
THR2 = re.compile(rb"(OpenMP will attempt to use up to )-?\d+( threads)")
ECHO = re.compile(rb"^.*\[info\] (--(cond_ssize|verbose)\.|OpenMP will attempt.*)\n", re.M)


def norm(b, prefix):
    b = b.replace(prefix.encode(), b"<IN>")
    b = TS.sub(b"", b)
    b = RUNTIME.sub(rb"\1<TIME>\2", b)
    b = THR1.sub(b"--threads <T>.", b)
    b = THR2.sub(rb"\1<T>\2", b)
    return ECHO.sub(b"", b)


def case_spec(inputs, name):
    if name == "example":
        e = os.path.join(inputs, "example")
        return os.path.join(e, "panel"), os.path.join(e, "atp1a4_test.out.txt"), os.path.join(e, "atp1a4_test.exp.txt"), ["--chr", "1", "--maf", "0.01", "--out_cond"]
    d = os.path.join(inputs, name)
    win = open(os.path.join(d, "pair.txt")).read().rstrip("\n").split("\t")[6]
    return os.path.join(inputs, "panels", win), os.path.join(d, "gwas.txt"), os.path.join(d, "eqtl.txt"), ["--out_cond"]


def files_of(d, prefix):
    out = {}
    for f in sorted(os.listdir(d)):
        if f.startswith("res.") or f == "log.txt":
            out[f] = norm(open(os.path.join(d, f), "rb").read(), prefix)
    return out


def run_a(exes, spec, combo, timeout, prefix):
    """combo = (cond_ssize of data set 1, of data set 2, verbose of 1, of 2). Equal values: build A with the flags;
    otherwise the per-object build with the environment."""
    panel, s1, s2, more = spec
    d = tempfile.mkdtemp(prefix="pwcoco_ra_")
    cs1, cs2, v1, v2 = combo
    cmd = [exes[0], "--bfile", panel, "--sum_stats1", s1, "--sum_stats2", s2, "--out", "res", "--log", "log", "--threads", "1"] + more
    env = dict(os.environ)
    if cs1 == cs2 and v1 == v2:
        cmd += (["--cond_ssize"] if cs1 else []) + (["--verbose"] if v1 else [])
    else:
        cmd[0] = exes[1]
        env.update(PW_CS1=str(cs1), PW_CS2=str(cs2), PW_V1=str(v1), PW_V2=str(v2))
    subprocess.run(cmd, cwd=d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
    r = files_of(d, prefix)
    shutil.rmtree(d)
    return r


COMBOS = [(a, b, c, d) for a in (0, 1) for b in (0, 1) for c in (0, 1) for d in (0, 1)]


def task(args):
    exes, inputs, name, combo, timeout = args
    return name, combo, run_a(exes, case_spec(inputs, name), combo, timeout, inputs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--readme-runs", required=True)
    ap.add_argument("--earlier-inputs-path", default=None, help="the path of the inputs as the earlier runs saw it (it is in their logs); default --inputs")
    ap.add_argument("--cases", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--bin", default="/opt/pwcoco")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--timeout", type=float, default=14400)
    a = ap.parse_args()
    names = [l.split("\t")[0].strip() for l in open(a.cases) if l.strip() and not l.startswith("#")]
    os.makedirs(a.work, exist_ok=True)
    exes = (os.path.join(a.bin, "pwcoco_A"), os.path.join(a.bin, "pwcoco_P"))   # P: container/original/cond_per_object.patch
    inputs = os.path.abspath(a.inputs)
    earlier = a.earlier_inputs_path or inputs
    tasks = [(exes, inputs, n, c, a.timeout) for n in names for c in COMBOS]
    outs = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for name, combo, r in ex.map(task, tasks):
            outs[(name, combo)] = r
    rows, distinct = [], []
    for n in names:
        case_id = os.path.basename(n)
        cdir = os.path.join(os.path.abspath(a.readme_runs), case_id)
        combos = {c: outs[(n, c)] for c in COMBOS}
        for r in sorted(os.listdir(cdir)):
            d = os.path.join(cdir, r)
            if not os.path.isdir(d) or not os.path.exists(os.path.join(d, "log.txt")):
                continue
            f = files_of(d, earlier)
            hit = ["cs=%d%d,v=%d%d" % c for c, g in sorted(combos.items()) if g == f]
            rows.append((case_id, r, ";".join(hit) if hit else "none"))
        distinct.append((case_id, len({tuple(sorted(g.items())) for g in combos.values()})))
    with open(os.path.join(a.work, "readme_vs_a.tsv"), "w") as f:
        f.write("case\tearlier run\tmatches (cond_ssize of data set 1, 2; verbose of 1, 2)\n")
        for row in rows:
            f.write("\t".join(row) + "\n")
    print(f"{len(rows)} earlier runs of {len(names)} cases")
    kinds = {}
    for case, run, hit in rows:
        build = re.sub(r"_t\d+_[a-z]$", "", run)
        k = kinds.setdefault(build, [0, 0, {}])
        k[0] += 1
        if hit == "none":
            k[1] += 1
        for h in hit.split(";"):
            if h != "none":
                k[2][h] = k[2].get(h, 0) + 1
    for build, (n, none, hits) in sorted(kinds.items()):
        print(f"{build}: {n} runs, {none} match no combination; matches per combination: {hits}")
    print("cases where the four combinations of build A give different files:", sum(1 for c, d in distinct if d > 1), "of", len(distinct))
    for c, d in distinct:
        print("  ", c, d, "distinct outputs")
    for row in rows:
        if row[2] == "none":
            print("no match:", *row)


if __name__ == "__main__":
    main()
