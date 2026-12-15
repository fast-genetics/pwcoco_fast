#!/usr/bin/env python3
"""The batch mode on the campaign's sets (one GWAS against 60 data sets each).

    batch_sets.py --binary BIN --inputs DIR --cases cases_sets.tsv --manifest manifest_sets.tsv \
                  --group GROUP --work DIR --out result.tsv [--two-file]

For one set (GROUP):
  * --exact as one batch at 1 and at 8 threads: each pair's files (its rows of res.coloc after the
    header, its .included files) against the original's SHA-256 manifest of the two-file run;
    8 threads must give the 1-thread files byte for byte;
  * the default mode as one batch at 1 and 8 threads against the default mode's 60 two-file runs
    made one after the other in one folder (the batch's files are those of that sequence);
  * with --pairs-out FILE, one row per pair, mode and thread count (case, group, mode, threads,
    identical or differs): in --exact against the manifest, in the default mode against the
    two-file runs, each pair's rows of res.coloc and its files;
  * with --local DIR, the inputs are copied to DIR first;
  * with --two-file, also the 60 two-file runs of the port in --exact, one folder each, as the
    campaign runs them (for the times).
Times: wall, user and system seconds and peak memory of each run (getrusage of the child).
Writes one row per measurement: group, what, threads, wall_s, user_s, sys_s, maxrss_kb, result.
"""
import argparse
import csv
import hashlib
import os
import resource
import shutil
import subprocess
import tempfile
import time


def run(cmd, cwd):
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    _, st, ru = os.wait4(p.pid, 0)
    err = p.stderr.read().decode(errors="replace")
    return os.waitstatus_to_exitcode(st), time.perf_counter() - t0, ru.ru_utime, ru.ru_stime, ru.ru_maxrss, err


def result_files(d):
    out = {}
    for f in sorted(os.listdir(d)):
        if f.endswith((".coloc", ".included", ".cojo", ".badfreq")):
            out[f] = open(os.path.join(d, f), "rb").read()
    return out


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    for a in ("--binary", "--inputs", "--cases", "--manifest", "--group", "--work", "--out"):
        ap.add_argument(a, required=True)
    ap.add_argument("--two-file", action="store_true")
    ap.add_argument("--pairs-out", help="write one row per pair: case, group, mode, threads, identical or differs")
    ap.add_argument("--local", help="copy the set's inputs to this folder first (times without a network file system)")
    a = ap.parse_args()
    cases = [r for r in csv.DictReader(open(a.cases), delimiter="\t") if r["group"] == a.group]
    man = {}
    for r in csv.DictReader(open(a.manifest), delimiter="\t"):
        if r["group"] == a.group and r["file"] != "log.txt":
            man.setdefault(r["case"], {})[r["file"]] = r["sha256"]
    panel, s1 = cases[0]["panel"], cases[0]["sum_stats1"]
    assert all(c["panel"] == panel and c["sum_stats1"] == s1 and not c["options"].strip() for c in cases)
    os.makedirs(a.work, exist_ok=True)
    if a.local:
        exts = (".bed", ".bim", ".fam")
        for rel in [panel + e for e in exts] + [s1] + [c["sum_stats2"] for c in cases]:
            dst = os.path.join(a.local, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(os.path.join(a.inputs, rel), dst)
        a.inputs = a.local
    rows = []

    def folder(tag):
        d = tempfile.mkdtemp(prefix=tag + "_", dir=a.work)
        os.symlink(a.inputs, os.path.join(d, "in"))
        with open(os.path.join(d, "list.txt"), "w") as f:
            f.write("".join("in/" + c["sum_stats2"] + "\n" for c in cases))
        return d

    base = [a.binary, "--bfile", "in/" + panel, "--sum_stats1", "in/" + s1, "--out", "res", "--log", "log"]
    got = {}
    for mode in ("exact", "default"):
        for threads in (1, 8):
            d = folder(f"{mode}{threads}")
            cmd = base + ["--sum_stats2_list", "list.txt", "--threads", str(threads)] + (["--exact"] if mode == "exact" else [])
            st, wall, u, s, rss, err = run(cmd, d)
            files = result_files(d)
            got[(mode, threads)] = files
            res = f"exit {st}"
            if mode == "exact":
                if threads == 1:
                    # each pair's files against the manifest of its two-file run
                    lines = files.get("res.coloc", b"").splitlines(keepends=True)
                    head, body = (lines[0], lines[1:]) if lines else (b"", [])
                    same = 0
                    bad = []
                    for c in cases:
                        name = os.path.basename(c["sum_stats2"]).encode()
                        mine = [l for l in body if l.split(b"\t")[1] == name]
                        want = man.get(c["case"], {})
                        ok = True
                        for f, h in want.items():
                            b = head + b"".join(mine) if f == "res.coloc" else files.get(f)
                            if b is None or sha(b) != h:
                                ok = False
                        if mine and "res.coloc" not in want:
                            ok = False
                        same += ok
                        if not ok:
                            bad.append(c["case"])
                    res += f"; pairs identical to the original's manifest {same}/{len(cases)}" + (f" (differ: {','.join(bad[:5])})" if bad else "")
                else:
                    res += "; files identical to 1 thread" if files == got[("exact", 1)] else "; FILES DIFFER FROM 1 THREAD"
            else:
                if threads == 8:
                    res += "; files identical to 1 thread" if files == got[("default", 1)] else "; FILES DIFFER FROM 1 THREAD"
            rows.append([a.group, f"{mode} batch", threads, wall, u, s, rss, res])
            shutil.rmtree(d)
    # the default mode's two-file runs one after the other in one folder
    d = folder("default2f")
    tw = tu = ts = 0.0
    mx = 0
    fails = 0
    for c in cases:
        st, wall, u, s, rss, err = run(base[:5] + ["--sum_stats2", "in/" + c["sum_stats2"], "--out", "res", "--log", "log", "--threads", "1"], d)
        tw, tu, ts, mx = tw + wall, tu + u, ts + s, max(mx, rss)
        fails += st != 0
    two = result_files(d)
    same = two == got[("default", 1)]
    rows.append([a.group, "default 60 two-file runs", 1, tw, tu, ts, mx, f"{fails} failed; batch files {'identical' if same else 'DIFFER'}"])
    shutil.rmtree(d)
    if a.two_file:
        tw = tu = ts = 0.0
        mx = 0
        same = 0
        for c in cases:
            d = folder("exact2f")
            st, wall, u, s, rss, err = run(base[:5] + ["--sum_stats2", "in/" + c["sum_stats2"], "--out", "res", "--log", "log", "--threads", "1", "--exact"], d)
            tw, tu, ts, mx = tw + wall, tu + u, ts + s, max(mx, rss)
            files = result_files(d)
            want = man.get(c["case"], {})
            same += set(files) == set(want) and all(sha(files[f]) == h for f, h in want.items())
            shutil.rmtree(d)
        rows.append([a.group, "exact 60 two-file runs", 1, tw, tu, ts, mx, f"identical to the manifest {same}/{len(cases)}"])
    if a.pairs_out:
        # one row per pair, mode and thread count: the pair's rows of res.coloc and its files
        # (those that name its data set 2, and those of data set 1 alone) against the original's
        # manifest (--exact) or the default mode's two-file runs one after the other
        stems = [os.path.splitext(os.path.basename(c["sum_stats2"]))[0] for c in cases]

        def view(files, c):
            name = os.path.basename(c["sum_stats2"]).encode()
            stem = os.path.splitext(os.path.basename(c["sum_stats2"]))[0]
            lines = files.get("res.coloc", b"").splitlines(keepends=True)
            v = {"res.coloc": b"".join(lines[:1] + [l for l in lines[1:] if l.split(b"\t")[1] == name])}
            for f, b in files.items():
                if f != "res.coloc" and (stem in f or not any(s in f for s in stems)):
                    v[f] = b
            return v

        with open(a.pairs_out, "w") as f:
            for mode in ("exact", "default"):
                for threads in (1, 8):
                    for c in cases:
                        mine = view(got[(mode, threads)], c)
                        if mode == "exact":
                            want = man.get(c["case"], {})
                            ok = all(f in mine and sha(mine[f]) == h for f, h in want.items()) and (
                                "res.coloc" in want or mine["res.coloc"].count(b"\n") <= 1)
                        else:
                            ok = mine == view(two, c)
                        f.write(f"{c['case']}\t{a.group}\t{'--exact' if mode == 'exact' else 'default'}\t{threads}\t"
                                f"{'identical' if ok else 'differs'}\n")
    with open(a.out, "w") as f:
        for r in rows:
            f.write("\t".join(str(round(x, 3)) if isinstance(x, float) else str(x) for x in r) + "\n")
    for r in rows:
        print("\t".join(str(round(x, 3)) if isinstance(x, float) else str(x) for x in r))


if __name__ == "__main__":
    main()
