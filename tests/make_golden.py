#!/usr/bin/env python3
"""Run the original PWCoCo on the bundled cases and store what it writes (tests/expected).

    python3 tests/make_golden.py [--bin /opt/pwcoco] [--jobs N] [--only REGEX] [--out tests/expected]
                                 [--work DIR] [--cases tests/cases.tsv] [--timeout 600]
    python3 tests/make_golden.py --merge DIR

--merge DIR adds the result of a run with --only (DIR: its manifest.tsv and blobs/, and the
unstable.tsv and readme_build.tsv it wrote) to tests/expected, tests/unstable.tsv and
tests/readme_build.tsv: the rows of those cases are replaced, the blobs are stored gzip-compressed
(blobs/<sha256>.gz, as the rest of the key). No original is needed for it.

Run it in the image of container/original/pwcoco_1.1.1.def (Python 3 standard library only). It needs
build A (`pwcoco_A`, the README build with the two constructor lines of conditional.cpp set as the
authors meant, container/original/cond_ssize_verbose.patch) and, for the table of what the README
build gives, the README build (`pwcoco`). The tests themselves do not need the original.

Every case of tests/cases.tsv is one command line (arguments after the program name; files named
relative to tests/data), files to copy into the run directory first, and a class. A run is made in
a new directory that holds a link to every file of tests/data (a copy of the folders used by folder
mode), so the options name files without a directory and the outputs land next to them.

What is run, per case, with build A:
  * classes failure and threads: the command exactly as written, twice (no --out, --log or --threads is
    added, so a missing option value or the default of 8 threads is what the original sees);
  * all other classes: `--out res --log log --threads T` is added; T = 1 and T = 8, twice each (folder
    mode: four times each, because the original reads out of bounds there);
and once at --threads 1 and once at 8 with the README build (/opt/pwcoco/pwcoco), for the table
tests/readme_build.tsv: "equal", or which files differ from build A, per thread count.

What is stored for a case (tests/expected): its exit status, and every file the run left in its
directory (the original's outputs and its log) plus what it wrote to standard output and standard error.
Text is stored as the original wrote it, except the normalisation of the log lines below. A case whose
four (or eight) runs with build A do not all give the same bytes is NOT part of the key: it is
listed in tests/unstable.tsv with what varies.

The normalisation (everything else is compared byte for byte), applied to every file and to both
streams: (1) the time stamp at the start of a log line, "[2026-12-14 19:14:12.336] ", is removed;
(2) the run time of the last log line, "Computational time: 12.3 secs", becomes "Computational time:
<TIME> secs"; (3) the thread count in "--threads 8." and "OpenMP will attempt to use up to 8 threads."
becomes <T> (cases with T = 1 and T = 8 only).

Files: expected/manifest.tsv (case, kind, name, sha256, bytes; kind is exit, file, stdout or stderr) and
expected/blobs/<sha256> (the content, shared by every case that wrote the same bytes).
"""
import argparse
import concurrent.futures
import gzip
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TS = re.compile(rb"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}\] ", re.M)
RUNTIME = re.compile(rb"(Computational time: )[0-9.e+-]+( secs)")
THR1 = re.compile(rb"--threads -?\d+\.")
THR2 = re.compile(rb"(OpenMP will attempt to use up to )-?\d+( threads)")


def normalise(b, threads):
    b = TS.sub(b"", b)
    b = RUNTIME.sub(rb"\1<TIME>\2", b)
    if threads:
        b = THR1.sub(b"--threads <T>.", b)
        b = THR2.sub(rb"\1<T>\2", b)
    return b


def fixed_mode(cls, cid):
    return cls in ("failure", "threads")


def build_command(exe, args, cls, threads):
    toks = shlex.split(args)
    if not fixed_mode(cls, ""):
        i = 0
        while i < len(toks):                       # a --threads in the case is replaced by the harness's
            if toks[i] == "--threads":
                del toks[i:i + 2]
            else:
                i += 1
        if "--out" not in toks:
            toks += ["--out", "res"]
        if "--log" not in toks:
            toks += ["--log", "log"]
        toks += ["--threads", str(threads)]
    return [exe] + toks


def make_run_dir(data, folders, prelude, run):
    os.makedirs(run)
    for name in sorted(os.listdir(data)):
        src = os.path.join(data, name)
        if name in folders:
            shutil.copytree(src, os.path.join(run, name))
        elif name not in ("MAKE.txt", "FOLDERS.txt"):
            os.symlink(src, os.path.join(run, name))
    keep = os.path.join(run, "fold_empty_a", "KEEP_DIRECTORY_EMPTY")
    if os.path.exists(keep):
        os.unlink(keep)                            # git cannot hold an empty folder
    for item in [p for p in prelude.split(",") if p]:
        src, dst = item.split(":")
        shutil.copy(os.path.join(data, src), os.path.join(run, dst))


def one_run(exe, case, data, folders, threads, timeout, workroot):
    cid, cls, args, prelude = case
    run = tempfile.mkdtemp(dir=workroot)
    shutil.rmtree(run)
    make_run_dir(data, folders, prelude, run)
    before = {n for n in os.listdir(run)}
    cmd = build_command(exe, args, cls, threads)
    try:
        p = subprocess.run(cmd, cwd=run, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        status, out, err = p.returncode, p.stdout, p.stderr
        status = status if status >= 0 else 128 - status
    except OSError as e:                           # the system refused to start it
        status, out, err = "oserror", b"", str(e).encode()
    except subprocess.TimeoutExpired as e:
        status, out, err = "timeout", e.stdout or b"", e.stderr or b""
    files = {}
    for dp, dn, fn in os.walk(run):
        for f in fn:
            path = os.path.join(dp, f)
            rel = os.path.relpath(path, run)
            if os.path.islink(path):
                continue
            top = rel.split(os.sep)[0]
            if top in folders and top in before and rel.count(os.sep) >= 1 and top != "":
                continue                           # the copied input folders
            files[rel] = open(path, "rb").read()
    shutil.rmtree(run)
    pair = not fixed_mode(cls, cid)
    norm = lambda b: normalise(b, pair)
    result = {"exit": str(status), "stdout": norm(out), "stderr": norm(err)}
    for rel, b in files.items():
        result["file:" + rel] = norm(b)
    return result


def run_case(exe_a, exe_readme, case, data, folders, timeout, workroot):
    cid, cls, args, prelude = case
    pair = not fixed_mode(cls, cid)
    reps = 4 if cls == "folder" else 2
    configs = [(1, r) for r in range(reps)] + [(8, r) for r in range(reps)] if pair else [(None, r) for r in range(reps)]
    runs = []
    for t, r in configs:
        runs.append((t, one_run(exe_a, case, data, folders, t, timeout, workroot)))
        if runs[0][1]["exit"] == "timeout":
            break
    key = runs[0][1]
    if key["exit"] == "timeout":
        return {"case": cid, "key": key, "unstable": [(runs[0][0], "first run did not finish within the time limit (%d s): not in the key" % timeout)], "readme": {}}
    differs = []
    for t, res in runs[1:]:
        if res != key:
            differs.append((t, diff(key, res)))
    readme = {}
    if pair and exe_readme:
        for t in (1, 8):
            res = one_run(exe_readme, case, data, folders, t, timeout, workroot)
            readme[t] = "equal" if res == key else "differs: " + diff(key, res)
    return {"case": cid, "key": key, "unstable": differs, "readme": readme}


def diff(a, b):
    names = sorted(set(a) | set(b))
    return ",".join(n for n in names if a.get(n) != b.get(n))


def merge(src):
    def table(path):
        lines = open(path).read().splitlines()
        return lines[0], [l.split("\t") for l in lines[1:] if l]

    h, new = table(os.path.join(src, "manifest.tsv"))
    ids = {r[0] for r in new}
    for name, path in (("unstable.tsv", os.path.join(HERE, "unstable.tsv")), ("readme_build.tsv", os.path.join(HERE, "readme_build.tsv"))):
        hh, add = table(os.path.join(src, name))
        ids |= {r[0] for r in add}
        hh, old = table(path)
        keep = [r for r in old if r[0] not in {x[0] for x in add} and r[0] not in ids]
        with open(path, "w") as f:
            f.write(hh + "\n" + "".join("\t".join(r) + "\n" for r in sorted(keep + add)))
    hm, old = table(os.path.join(HERE, "expected", "manifest.tsv"))
    rows = [r for r in old if r[0] not in ids] + new
    with open(os.path.join(HERE, "expected", "manifest.tsv"), "w") as f:
        f.write(hm + "\n" + "".join("\t".join(r) + "\n" for r in sorted(rows)))
    blobs = os.path.join(HERE, "expected", "blobs")
    added = 0
    for r in new:
        sha = r[3]
        if r[1] == "exit" or not sha or os.path.exists(os.path.join(blobs, sha + ".gz")):
            continue
        b = open(os.path.join(src, "blobs", sha), "rb").read()
        assert hashlib.sha256(b).hexdigest() == sha
        with open(os.path.join(blobs, sha + ".gz"), "wb") as f:
            f.write(gzip.compress(b, 9, mtime=0))
        added += 1
    print(f"{len({r[0] for r in new})} cases merged into tests/expected ({added} new blobs)")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--merge":
        return merge(sys.argv[2])
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default="/opt/pwcoco")
    ap.add_argument("--out", default=os.path.join(HERE, "expected"))
    ap.add_argument("--cases", default=os.path.join(HERE, "cases.tsv"))
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--work", default=None)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--only", default=None)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--no-readme", action="store_true")
    ap.add_argument("--shard", default="0/1", help="I/N: only cases I, I+N, ... (the tables then get the suffix .I; concatenate them)")
    a = ap.parse_args()
    data = os.path.abspath(a.data)
    folders = set(open(os.path.join(data, "FOLDERS.txt")).read().split())
    cases = []
    for line in open(a.cases):
        if line.startswith("#") or not line.strip():
            continue
        f = line.rstrip("\n").split("\t")
        f += [""] * (5 - len(f))
        if a.only and not re.search(a.only, f[0]):
            continue
        cases.append((f[0], f[1], f[2], f[3]))
    si, sn = (int(x) for x in a.shard.split("/"))
    cases = cases[si::sn]
    suffix = "" if sn == 1 else f".{si}"
    exe_a = os.path.join(a.bin, "pwcoco_A")
    exe_r = None if a.no_readme else os.path.join(a.bin, "pwcoco")
    work = a.work or tempfile.mkdtemp(prefix="pwcoco_golden_")
    os.makedirs(work, exist_ok=True)
    out = os.path.abspath(a.out)
    blobs = os.path.join(out, "blobs")
    os.makedirs(blobs, exist_ok=True)
    t0 = time.time()
    manifest, unstable, readme = [], [], []
    with concurrent.futures.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(run_case, exe_a, exe_r, c, data, folders, a.timeout, work) for c in cases]
        for i, fu in enumerate(futs):
            r = fu.result()
            cid = r["case"]
            if r["unstable"]:
                unstable.append((cid, "; ".join(f"threads {t}: {d}" for t, d in r["unstable"])))
            else:
                for name, b in sorted(r["key"].items()):
                    if name == "exit":
                        manifest.append((cid, "exit", "", b, ""))
                        continue
                    kind, _, fname = name.partition(":")
                    kind = kind if kind in ("stdout", "stderr") else "file"
                    fname = fname if name.startswith("file:") else ""
                    sha = hashlib.sha256(b).hexdigest()
                    p = os.path.join(blobs, sha)
                    if not os.path.exists(p):
                        open(p, "wb").write(b)
                    manifest.append((cid, kind, fname, sha, str(len(b))))
            readme.append((cid, r["readme"].get(1, "-"), r["readme"].get(8, "-")))
            if (i + 1) % 50 == 0:
                print(f"{i + 1}/{len(cases)} cases, {time.time() - t0:.0f} s", flush=True)
    manifest.sort()
    with open(os.path.join(out, f"manifest{suffix}.tsv"), "w") as f:
        f.write("case\tkind\tname\tsha256\tbytes\n")
        for row in manifest:
            f.write("\t".join(row) + "\n")
    with open(os.path.join(HERE, f"unstable{suffix}.tsv"), "w") as f:
        f.write("case\twhat varies between the runs of build A\n")
        for row in sorted(unstable):
            f.write("\t".join(row) + "\n")
    with open(os.path.join(HERE, f"readme_build{suffix}.tsv"), "w") as f:
        f.write("case\tREADME build --threads 1 against build A\tREADME build --threads 8 against build A\n")
        for row in sorted(readme):
            f.write("\t".join(row) + "\n")
    print(f"{len(cases)} cases, {len(unstable)} not reproducible, {len({m[3] for m in manifest if m[3]})} distinct blobs, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
