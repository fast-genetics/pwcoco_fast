#!/usr/bin/env python3
"""The per-object member cases of the answer key: tests/cases_members.tsv and tests/expected_members/.

The original makes one cond_analysis object for each data set, and each has its own two unset members, cond_ssize and
verbose (container/original/cond_ssize_verbose.patch). Build A gives both objects one value; the diagnostic build P
(/opt/pwcoco/pwcoco_P, container/original/cond_per_object.patch) takes four values from the environment, so that every
output the original can produce is reproduced: the setting CS1,CS2,V1,V2 = cond_ssize of data set 1, of data set 2,
verbose of data set 1, of data set 2 (each 0 or 1). A tool under test gets the same four values as
`--exact-members CS1,CS2,V1,V2` after the case's arguments; P gets them as PW_CS1, PW_CS2, PW_V1, PW_V2.

    make_golden_members.py select [--out tests/members_base.tsv]            choose the base cases (from the stored key; no original needed)
    make_golden_members.py run --shard I/N --out DIR [--bin /opt/pwcoco] [--jobs N]   run P (a cloud container or any machine with the image)
    make_golden_members.py merge DIR... [--out tests/expected_members]      join the shards and write tests/cases_members.tsv

select: from the cases of tests/cases.tsv whose stored run (tests/expected) ended with status 0, had no --cond_ssize,
--verbose or --threads in its arguments and found 1 to 4 signals in a data set, a seeded draw (seed 20261214) of 20 cases with
signals in both data sets, 9 + 9 with signals in data set 1 only and in data set 2 only, 10 with --out_cond, 10 of the
frequency class (so that --verbose gives a .badfreq file), and the two folder-mode 1 x 1 cases. About 60 in all.

run: every base case under all 16 settings, at --threads 1 and 8, twice each (the command is the case's, with
`--out res --log log --threads T` added exactly as tests/make_golden.py does; P ignores --cond_ssize and --verbose,
so the base cases have neither). A setting whose four runs differ is listed as unstable and not in the key. Also checks, and
prints, that P gives build A's bytes: P with 0000, 1100, 0011, 1111 against build A with no flag, --cond_ssize, --verbose,
both (with --out_cond added; the log lines that echo the two flags are ignored), and that P with -O2 gives P's bytes.

merge: for each case the 12 settings that build A's flags do not already give (not 0000, 1100, 0011, 1111: the 4 that
`--exact` with `--cond_ssize` and `--verbose` reaches) become rows of tests/cases_members.tsv, with the column
`members` (CS1,CS2,V1,V2) and `same_as`: empty when the output is stored, otherwise the setting (id) whose output it is, an
earlier row of the case, or `A:` and a setting of build A's four (output equal to what that setting gives, not stored).
Stored outputs are in tests/expected_members/manifest.tsv (case, kind, name, sha256, bytes, as tests/expected) and
blobs/<sha256>.gz; a blob that is already in tests/expected/blobs is not stored again: look in both. The normalisation is that of
tests/make_golden.py.
"""
import argparse
import concurrent.futures
import gzip
import hashlib
import itertools
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_golden as G  # noqa: E402  (its functions are used as they are)

SETTINGS = ["%d%d%d%d" % s for s in itertools.product((0, 1), repeat=4)]     # 0000 .. 1111, CS1 CS2 V1 V2
A_REACHABLE = ["0000", "1100", "0011", "1111"]
ECHO = re.compile(rb"^.*\[info\] --(cond_ssize|verbose)\.\n", re.M)


def read_cases(path):
    out = {}
    for line in open(path):
        if line.startswith("#") or not line.strip():
            continue
        f = line.rstrip("\n").split("\t")
        f += [""] * (5 - len(f))
        out[f[0]] = f
    return out


def stored(case):
    m = {}
    for l in open(os.path.join(HERE, "expected", "manifest.tsv")).read().splitlines()[1:]:
        c, k, n, sha, b = l.split("\t")
        m.setdefault(c, {})[(k, n)] = sha
    return m


def blob(sha):
    for d in ("expected", "expected_members"):
        p = os.path.join(HERE, d, "blobs", sha + ".gz")
        if os.path.exists(p):
            return gzip.open(p).read()
    raise KeyError(sha)


def select(a):
    cases = read_cases(os.path.join(HERE, "cases.tsv"))
    man = stored(None)
    rng = random.Random(20261214)
    cat = {"both": [], "one1": [], "one2": [], "outcond": [], "freq": [], "folder": []}
    for cid, (_, cls, args, pre, _n) in cases.items():
        if cid not in man or man[cid].get(("exit", ""), None) is None:
            continue
        if cls == "folder":
            if cid in ("fold_1x1", "fold_1x1_outcond"):
                cat["folder"].append(cid)
            continue
        if cls in ("failure", "threads", "panel_failure") or re.search(r"--(cond_ssize|verbose|threads)\b", args) or pre:
            continue
        # the exit status is in the manifest as kind 'exit' with the status in the sha column
        if man[cid][("exit", "")] != "0":
            continue
        so = man[cid].get(("stdout", ""))
        if not so:
            continue
        t = blob(so).decode(errors="replace")
        m = re.search(r"There are (\d+) selected SNPs in the exposure dataset and (\d+) in the outcome", t)
        if not m:
            continue
        n1, n2 = int(m.group(1)), int(m.group(2))
        if max(n1, n2) > 4 or max(n1, n2) == 0:
            continue
        if n1 and n2:
            cat["both"].append(cid)
        elif n1:
            cat["one1"].append(cid)
        else:
            cat["one2"].append(cid)
        if "--out_cond" in args:
            cat["outcond"].append(cid)
        if cls == "frequency":
            cat["freq"].append(cid)
    want = {"both": 20, "one1": 9, "one2": 9, "outcond": 10, "freq": 10, "folder": 2}
    chosen = {}
    for k, n in want.items():
        pool = sorted(c for c in cat[k] if c not in chosen)
        for c in rng.sample(pool, min(n, len(pool))):
            chosen[c] = k
    with open(a.out, "w") as f:
        f.write("base_case\tdrawn_for\n")
        for c in sorted(chosen):
            f.write(f"{c}\t{chosen[c]}\n")
    print(len(chosen), "base cases;", {k: sum(1 for v in chosen.values() if v == k) for k in want}, "available:", {k: len(v) for k, v in cat.items()})


def run_env(exe, case, data, folders, threads, env, timeout, work, extra=()):
    """Like make_golden.one_run, with environment variables (and extra arguments) added."""
    cid, cls, args, prelude = case
    run = tempfile.mkdtemp(dir=work)
    shutil.rmtree(run)
    G.make_run_dir(data, folders, prelude, run)
    before = set(os.listdir(run))
    cmd = G.build_command(exe, args, cls, threads) + list(extra)
    e = dict(os.environ)
    e.update(env)
    try:
        p = subprocess.run(cmd, cwd=run, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, env=e)
        status = p.returncode if p.returncode >= 0 else 128 - p.returncode
        out, err = p.stdout, p.stderr
    except subprocess.TimeoutExpired as ex:
        status, out, err = "timeout", ex.stdout or b"", ex.stderr or b""
    files = {}
    for dp, dn, fn in os.walk(run):
        for f in fn:
            path = os.path.join(dp, f)
            rel = os.path.relpath(path, run)
            if os.path.islink(path) or (rel.split(os.sep)[0] in folders and rel.split(os.sep)[0] in before and os.sep in rel):
                continue
            files[rel] = open(path, "rb").read()
    shutil.rmtree(run)
    n = lambda b: G.normalise(b, True)
    res = {"exit": str(status), "stdout": n(out), "stderr": n(err)}
    for rel, b in files.items():
        res["file:" + rel] = n(b)
    return res


def env_of(s):
    return {"PW_CS1": s[0], "PW_CS2": s[1], "PW_V1": s[2], "PW_V2": s[3]}


def strip_echo(r):
    return {k: (ECHO.sub(b"", v) if isinstance(v, bytes) else v) for k, v in r.items()}


def run_case(task):
    bindir, cid, case, data, folders, timeout, work = task
    exe_p, exe_a, exe_p2 = (os.path.join(bindir, x) for x in ("pwcoco_P", "pwcoco_A", "pwcoco_P_O2"))
    outs, unstable = {}, []
    reps = [(1, 0), (1, 1), (8, 0), (8, 1)]
    for s in SETTINGS:
        runs = [run_env(exe_p, case, data, folders, t, env_of(s), timeout, work) for t, _ in reps]
        if all(r == runs[0] for r in runs):
            outs[s] = runs[0]
        else:
            unstable.append(s)
    check = []
    oc = ["--out_cond"] if "--out_cond" not in case[2] else []
    for s, flags in zip(A_REACHABLE, ([], ["--cond_ssize"], ["--verbose"], ["--cond_ssize", "--verbose"])):
        p = run_env(exe_p, case, data, folders, 1, env_of(s), timeout, work, extra=oc)
        r = run_env(exe_a, case, data, folders, 1, {}, timeout, work, extra=oc + flags)
        check.append(("A", s, strip_echo(p) == strip_echo(r)))
    s = SETTINGS[hash(cid) % 16 if False else sum(map(ord, cid)) % 16]
    p2 = run_env(exe_p2, case, data, folders, 1, env_of(s), timeout, work)
    check.append(("O2", s, p2 == outs.get(s)))
    return cid, outs, unstable, check


def run(a):
    data = os.path.join(HERE, "data")
    folders = set(open(os.path.join(data, "FOLDERS.txt")).read().split())
    cases = read_cases(os.path.join(HERE, "cases.tsv"))
    base = [l.split("\t")[0] for l in open(os.path.join(HERE, "members_base.tsv")).read().splitlines()[1:]]
    si, sn = (int(x) for x in a.shard.split("/"))
    base = base[si::sn]
    work = tempfile.mkdtemp(prefix="pwcoco_members_")
    os.makedirs(os.path.join(a.out, "blobs"), exist_ok=True)
    tasks = [(a.bin, c, (c, cases[c][1], cases[c][2], cases[c][3]), data, folders, a.timeout, work) for c in base]
    man, rows, checks = [], [], []
    with concurrent.futures.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for cid, outs, unstable, check in ex.map(run_case, tasks):
            reps = {}                                           # output -> first setting giving it
            for s in SETTINGS:
                if s not in outs:
                    continue
                key = tuple(sorted(outs[s].items()))
                reps.setdefault(key, s)
            for s in SETTINGS:
                if s in A_REACHABLE:
                    continue
                mid = f"mem_{cid}_{s}"
                if s in unstable:
                    rows.append((mid, cid, s, "unstable", ""))
                    continue
                first = reps[tuple(sorted(outs[s].items()))]
                if first != s:
                    same = ("A:" if first in A_REACHABLE else f"mem_{cid}_") + first
                    rows.append((mid, cid, s, same, ""))
                    continue
                rows.append((mid, cid, s, "", ""))
                for name, b in sorted(outs[s].items()):
                    if name == "exit":
                        man.append((mid, "exit", "", b, ""))
                        continue
                    kind, _, fname = name.partition(":")
                    kind = kind if kind in ("stdout", "stderr") else "file"
                    sha = hashlib.sha256(b).hexdigest()
                    for d in (os.path.join(a.out, "blobs"), os.path.join(HERE, "expected", "blobs")):
                        if os.path.exists(os.path.join(d, sha + ".gz")) or os.path.exists(os.path.join(d, sha)):
                            break
                    else:
                        with open(os.path.join(a.out, "blobs", sha + ".gz"), "wb") as f:
                            f.write(gzip.compress(b, 9, mtime=0))
                    man.append((mid, kind, fname if name.startswith("file:") else "", sha, str(len(b))))
            checks += [(cid,) + c for c in check]
            print(cid, "unstable:", unstable, flush=True)
    with open(os.path.join(a.out, f"manifest.{si}.tsv"), "w") as f:
        for r in man:
            f.write("\t".join(r) + "\n")
    with open(os.path.join(a.out, f"rows.{si}.tsv"), "w") as f:
        for r in rows:
            f.write("\t".join(r) + "\n")
    with open(os.path.join(a.out, f"check.{si}.tsv"), "w") as f:
        for c in checks:
            f.write("\t".join(map(str, c)) + "\n")
    bad = [c for c in checks if not c[3]]
    print(f"{len(base)} cases, {len(checks)} checks (P against build A, P -O2 against P), {len(bad)} differ", bad[:5])


def merge(a):
    cases = read_cases(os.path.join(HERE, "cases.tsv"))
    drawn = dict(l.split("\t") for l in open(os.path.join(HERE, "members_base.tsv")).read().splitlines()[1:])
    out = a.out
    os.makedirs(os.path.join(out, "blobs"), exist_ok=True)
    man, rows, chk = [], [], []
    for d in a.dirs:
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            if fn.startswith("manifest."):
                man += [l.split("\t") for l in open(p).read().splitlines()]
            elif fn.startswith("rows."):
                rows += [l.split("\t") for l in open(p).read().splitlines()]
            elif fn.startswith("check."):
                chk += [l.split("\t") for l in open(p).read().splitlines()]
        for b in os.listdir(os.path.join(d, "blobs")):
            shutil.copy(os.path.join(d, "blobs", b), os.path.join(out, "blobs", b))
    man.sort()
    with open(os.path.join(out, "manifest.tsv"), "w") as f:
        f.write("case\tkind\tname\tsha256\tbytes\n")
        for r in man:
            f.write("\t".join(r) + "\n")
    rows.sort()
    with open(os.path.join(HERE, "cases_members.tsv"), "w") as f:
        f.write("# Per-object member cases (tests/make_golden_members.py). The command of a case is the arguments of base_case in tests/cases.tsv\n")
        f.write("# (same files, same added --out res --log log --threads T, prelude files as there) followed by `--exact-members CS1,CS2,V1,V2`;\n")
        f.write("# the column `members` holds those four values, cond_ssize of data set 1 and 2, verbose of data set 1 and 2 (0 or 1).\n")
        f.write("# same_as: empty = the output is stored in tests/expected_members (blobs also in tests/expected/blobs); mem_<case>_<setting> = the\n")
        f.write("# output equals that earlier row's; A:<setting> = equals what build A gives with the flags of that setting (0000 none, 1100 --cond_ssize,\n")
        f.write("# 0011 --verbose, 1111 both: tests/cases.tsv and the flags cover it); unstable = the four runs of P differed (not in the key).\n")
        f.write("id\tclass\targuments (base case)\tprelude\tbase_case\tmembers\tsame_as\tdrawn_for\n")
        for mid, cid, s, same, _ in rows:
            c = cases[cid]
            f.write("\t".join([mid, "members_" + c[1], c[2], c[3], cid, ",".join(s), same, drawn[cid]]) + "\n")
    bad = [c for c in chk if c[3] != "True"]
    kept = sum(1 for r in rows if not r[3])
    print(len(rows), "rows,", kept, "stored,", sum(1 for r in rows if r[3] == "unstable"), "unstable,", len(chk), "checks,", len(bad), "differ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["select", "run", "merge"])
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("--out", default=None)
    ap.add_argument("--bin", default="/opt/pwcoco")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args()
    if a.mode == "select":
        a.out = a.out or os.path.join(HERE, "members_base.tsv")
        select(a)
    elif a.mode == "run":
        run(a)
    else:
        a.out = a.out or os.path.join(HERE, "expected_members")
        merge(a)


if __name__ == "__main__":
    main()
