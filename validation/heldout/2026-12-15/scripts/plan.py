#!/usr/bin/env python3
"""Held-out set for pwcoco_fast, stage 2: the list of calls (seeded).  plan.py INDIR PLANDIR
Writes PLANDIR/runs.json (every run of the original that is needed) and PLANDIR/calls.json (the calls, each with
the rule that turns the original's runs into its expected output) and the extra inputs (folders, tables) under INDIR.
Calls are mode-neutral: the tool is run with and without --exact on the same arguments."""
import os, sys, json, random, hashlib, shutil, itertools

IN, PLAN = sys.argv[1], sys.argv[2]
os.makedirs(PLAN, exist_ok=True)
R = random.Random(98765)
runs, calls = {}, []
meta = json.load(open(f"{IN}/pub/public_meta.json"))

def mk_run(args, setup=None, exe="pwcoco_A", env=None):
    key = json.dumps([exe, args, setup or [], env or {}], sort_keys=True)
    rid = "r" + hashlib.sha1(key.encode()).hexdigest()[:10]
    runs.setdefault(rid, {"id": rid, "exe": f"/opt/pwcoco/{exe}", "args": args, "setup": setup or [], "env": env or {}})
    return rid

def add_call(kind, tag, args, setup=None, exact=None, default=None, note=""):
    cid = f"c{len(calls) + 1:04d}"
    calls.append({"id": cid, "kind": kind, "tag": tag, "args": args, "setup": setup or [], "exact": exact, "default": default, "note": note})
    return cid

def two(tag, panel, a, b, opts=(), out="res", log="log", setup=None, note="", raw_prefix=None):
    args = (raw_prefix if raw_prefix is not None else ["--bfile", panel, "--sum_stats1", a, "--sum_stats2", b, "--out", out, "--log", log]) + list(opts)
    rid = mk_run(args, setup)
    return add_call("two", tag, args, setup, {"type": "run", "run": rid}, {"type": "run", "run": rid}, note)

def raw(tag, args, setup=None, note=""):
    rid = mk_run(args, setup)
    return add_call("two", tag, args, setup, {"type": "run", "run": rid}, {"type": "run", "run": rid}, note)

# ---------------------------------------------------------------- the data sets
COH = ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]
def pool(x):
    p = {f"t{t}": f"in/sim/{x}.t{t}.txt" for t in range(1, 7)}
    for k in ("d1", "d2", "d3", "m12", "f1", "s2"):
        p[k] = f"in/der/{x}.{k}.txt"
    return p
GOOD = [("t1", "d1"), ("t1", "t2"), ("t1", "t3"), ("t2", "t3"), ("m12", "t3"), ("f1", "d1"), ("s2", "t1"), ("t4", "t5"), ("d2", "t2"), ("t6", "t1"), ("t2", "d2"), ("m12", "t1")]
def panel(x):
    return f"in/sim/{x}"
def rpair(x=None):
    x = x or R.choice(COH)
    p = pool(x); a, b = R.choice(GOOD)
    return x, p[a], p[b]

# ---------------------------------------------------------------- options
OPT = {
    "--p_cutoff": ["1e-3", "1e-5", "1e-6", "1e-10", "1e-12", "5e-8", "1e-20", "1e-50", "0", "1", "-1", "2"],
    "--p_cutoff1": ["1e-3", "1e-5", "1e-8", "1e-12", "1e-30", "0", "1"],
    "--p_cutoff2": ["1e-3", "1e-5", "1e-8", "1e-12", "1e-30", "0", "1"],
    "--collinear": ["0", "0.01", "0.2", "0.5", "0.8", "0.9", "0.95", "0.99", "1", "1.5", "-3"],
    "--maf": ["0", "0.01", "0.05", "0.1", "0.15", "0.25", "0.4", "0.5", "0.9", "-1"],
    "--freq_threshold": ["0", "0.001", "0.05", "0.1", "0.2", "0.4", "1", "3", "-1"],
    "--ld_window": ["1", "5", "20", "100", "500", "3000", "10000", "10001", "99999"],
    "--top_snp": ["0", "1", "2", "3", "5", "50", "10000", "10001"],
    "--init_h4": ["0", "1", "20", "50", "80", "95", "100", "101", "-1"],
    "--coloc_pp": [["1e-4", "1e-4", "1e-5"], ["1e-3", "1e-3", "1e-4"], ["1e-2", "1e-2", "1e-3"], ["0.5", "0.5", "0.5"], ["1e-60", "1e-60", "1e-60"], ["2", "2", "2"], ["0", "0", "0"], ["1e-6", "1e-5", "1e-7"]],
    "--n1": ["50", "200", "1000", "100000", "0", "-5"], "--n2": ["50", "200", "1000", "100000", "0", "-5"],
    "--n1_case": ["10", "100", "300", "5000", "0"], "--n2_case": ["10", "100", "300", "5000", "0"],
    "--pve1": ["0.1", "0.5", "1", "3", "0", "-1", "50"], "--pve2": ["0.1", "0.5", "1", "3", "0", "-1", "50"],
    "--threads": ["1", "2", "3", "4", "8"],
    "--out_cond": None, "--cond_ssize": None, "--verbose": None,
}
SANE = {"--p_cutoff": ["1e-3", "1e-5", "1e-6", "1e-10", "1e-12", "5e-8"], "--collinear": ["0.2", "0.5", "0.8", "0.9", "0.95", "0.99"], "--maf": ["0", "0.01", "0.05", "0.1", "0.25", "0.4"],
        "--init_h4": ["0", "20", "80", "100"], "--top_snp": ["1", "2", "3", "50"], "--ld_window": ["20", "100", "500", "10000"], "--freq_threshold": ["0.05", "0.2", "1"]}
def flat(o, v):
    return [o] + (v if isinstance(v, list) else [v] if v is not None else [])
def draw(o, sane=False):
    vals = SANE.get(o) if (sane and o in SANE) else OPT[o]
    if vals is None:
        return [o]
    return flat(o, R.choice(vals))
def combo(k, sane=False, exclude=()):
    names = [o for o in OPT if o not in exclude]
    out = []
    for o in R.sample(names, k):
        out += draw(o, sane)
    return out

# ---------------------------------------------------------------- 1. every row of the scope table, defaults
for x in COH:
    p = pool(x)
    two(f"basic {x} t1 t2", panel(x), p["t1"], p["t2"])
    two(f"basic {x} t1 d1 (colocalises: stops at init_h4)", panel(x), p["t1"], p["d1"])
    two(f"basic {x} t3 t4 init_h4 100", panel(x), p["t3"], p["t4"], ["--init_h4", "100"])
    two(f"basic {x} m12 t3 init_h4 100 out_cond", panel(x), p["m12"], p["t3"], ["--init_h4", "100", "--out_cond"])
# aliases and defaults of --out and --log
two("alias phen files", panel("S1"), "in/sim/S1.t1.txt", "in/sim/S1.t2.txt", raw_prefix=["--bfile", "in/sim/S1", "--phen1_file", "in/sim/S1.t1.txt", "--phen2_file", "in/sim/S1.t2.txt"])
two("default out and log names", None, None, None, raw_prefix=["--bfile", "in/sim/S2", "--sum_stats1", "in/sim/S2.t1.txt", "--sum_stats2", "in/sim/S2.t2.txt"])
two("bfile .bfile suffix", None, None, None, raw_prefix=["--bfile", "in/sim/S1.bfile", "--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "res", "--log", "log"])
two("log in a new folder", None, None, None, raw_prefix=["--bfile", "in/sim/S1", "--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "res", "--log", "logs/new/log"])
two("out in a missing folder", None, None, None, raw_prefix=["--bfile", "in/sim/S1", "--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "nodir/res", "--log", "log"])
two("out empty string", None, None, None, raw_prefix=["--bfile", "in/sim/S1", "--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "", "--log", "log"])
two("log empty string", None, None, None, raw_prefix=["--bfile", "in/sim/S1", "--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "res", "--log", ""])
# appending to an existing .coloc
os.makedirs(f"{IN}/fixtures", exist_ok=True)
hdr = "Dataset1\tDataset2\tSNP1\tSNP2\tnsnps\tH0\tH1\tH2\tH3\tH4\tlog_abf_all\n"
open(f"{IN}/fixtures/prior_with_header.coloc", "w").write(hdr + "old1\told2\tunconditioned\tunconditioned\t10\t0.1\t0.2\t0.3\t0.2\t0.2\t1.5\n")
open(f"{IN}/fixtures/prior_empty.coloc", "w").write("")
open(f"{IN}/fixtures/prior_no_newline.coloc", "w").write(hdr.rstrip("\n"))
open(f"{IN}/fixtures/prior_garbage.coloc", "w").write("not a coloc file\n")
for fx in ("prior_with_header", "prior_empty", "prior_no_newline", "prior_garbage"):
    for init in ("80", "100"):
        two(f"append to existing coloc: {fx} init_h4 {init}", panel("S1"), "in/sim/S1.t1.txt", "in/sim/S1.t2.txt", ["--init_h4", init], setup=[{"copy": [f"in/fixtures/{fx}.coloc", "res.coloc"]}])
two("run twice into the same out", panel("S1"), "in/sim/S1.t1.txt", "in/sim/S1.t2.txt", ["--init_h4", "100"], raw_prefix=None, setup=[{"copy": ["in/fixtures/prior_with_header.coloc", "res.coloc"]}, {"mkdir": "x"}])

# ---------------------------------------------------------------- 2. each option alone, each value
for o, vals in OPT.items():
    vs = [None] if vals is None else vals
    for v in vs:
        x, a, b = rpair()
        extra = flat(o, v) if vals is not None else [o]
        base_extra = ["--init_h4", "100"] if o != "--init_h4" and R.random() < 0.7 else []
        two(f"alone {o} {v if vals is not None else ''} on {x}", panel(x), a, b, base_extra + extra)
    if o in ("--out_cond", "--cond_ssize", "--verbose"):
        for x in ("S1", "S2", "S4"):
            p = pool(x)
            two(f"alone {o} {x} t1 t2 init_h4 100", panel(x), p["t1"], p["t2"], ["--init_h4", "100", o])

# ---------------------------------------------------------------- 3. seeded combinations
for i in range(240):
    x, a, b = rpair()
    k = R.choice([2, 3, 3, 4, 5, 6, 8])
    opts = combo(k, sane=(R.random() < 0.6))
    if "--init_h4" not in opts and R.random() < 0.6:
        opts += ["--init_h4", "100"]
    two(f"random combo {i} on {x}", panel(x), a, b, opts)

# ---------------------------------------------------------------- 4. trait types and inputs of other shapes
for x, t in (("S1", 4), ("S2", 4), ("S3", 5), ("S4", 5), ("S7", 4)):
    cc, ccd = f"in/der/{x}.cc{t}.txt", f"in/der/{x}.cc{t}d.txt"
    two(f"case-control pair {x}", panel(x), cc, ccd, ["--init_h4", "100"])
    two(f"case-control vs quantitative {x}", panel(x), cc, f"in/sim/{x}.t1.txt", ["--init_h4", "100"])
    two(f"quantitative vs case-control {x}", panel(x), f"in/sim/{x}.t2.txt", cc, ["--init_h4", "100", "--out_cond"])
    two(f"case-control with n1_case {x}", panel(x), cc, ccd, ["--init_h4", "100", "--n1_case", "200", "--n2_case", "300"])
    two(f"case-control with n1 n2 {x}", panel(x), cc, ccd, ["--init_h4", "100", "--n1", "500", "--n2", "700"])
for x, t in (("S1", 5), ("S2", 5), ("S3", 6), ("S7", 5)):
    f = f"in/der/{x}.noN{t}.txt"
    two(f"no N column, n1 given {x}", panel(x), f, f"in/sim/{x}.t1.txt", ["--n1", "800", "--init_h4", "100"])
    two(f"no N column, n2 given {x}", panel(x), f"in/sim/{x}.t1.txt", f, ["--n2", "800", "--init_h4", "100"])
    two(f"no N column, no n given {x}", panel(x), f, f"in/sim/{x}.t1.txt", ["--init_h4", "100"])
for x, t in (("S1", 6), ("S2", 6), ("S7", 6)):
    two(f"csv {x}", panel(x), f"in/der/{x}.csv{t}.csv", f"in/sim/{x}.t1.txt", ["--init_h4", "100"])
    two(f"space-delimited {x}", panel(x), f"in/sim/{x}.t1.txt", f"in/der/{x}.sp{t}.txt", ["--init_h4", "100"])
    two(f"csv vs space {x}", panel(x), f"in/der/{x}.csv{t}.csv", f"in/der/{x}.sp{t}.txt", ["--init_h4", "100", "--out_cond"])
for x in ("S1", "S2"):
    two(f"pve_file1 from fuller file {x}", panel(x), f"in/der/{x}.t1_sub.txt", f"in/sim/{x}.t2.txt", ["--pve_file1", f"in/sim/{x}.t1.txt", "--init_h4", "100"])
    two(f"pve_file2 from fuller file {x}", panel(x), f"in/sim/{x}.t2.txt", f"in/der/{x}.t1_sub.txt", ["--pve_file2", f"in/sim/{x}.t1.txt", "--init_h4", "100"])
    two(f"pve_file1 and pve1 {x}", panel(x), f"in/der/{x}.t1_sub.txt", f"in/sim/{x}.t2.txt", ["--pve_file1", f"in/sim/{x}.t1.txt", "--pve1", "0.7", "--init_h4", "100"])
    two(f"pve_file missing {x}", panel(x), f"in/der/{x}.t1_sub.txt", f"in/sim/{x}.t2.txt", ["--pve_file1", "in/nothing.txt", "--init_h4", "100"])
    two(f"pve_file with n1 {x}", panel(x), f"in/der/{x}.t1_sub.txt", f"in/sim/{x}.t2.txt", ["--pve_file1", f"in/sim/{x}.t1.txt", "--n1", "500", "--init_h4", "100"])
two("same file twice", panel("S1"), "in/sim/S1.t1.txt", "in/sim/S1.t1.txt", ["--init_h4", "100"])
two("same file twice, out_cond", panel("S2"), "in/sim/S2.t2.txt", "in/sim/S2.t2.txt", ["--init_h4", "100", "--out_cond", "--verbose"])
two("data of another cohort on this panel (names overlap)", panel("S1"), "in/sim/S2.t1.txt", "in/sim/S2.t2.txt")
two("partial overlap of the two data sets", panel("S1"), "in/sim/S1.t1.txt", "in/der/S1.s2.txt", ["--init_h4", "100"])
for x in ("S1", "S3"):
    two(f"data set 1 is a mixture, data set 2 replicate {x}", panel(x), f"in/der/{x}.m12.txt", f"in/der/{x}.d2.txt", ["--init_h4", "100", "--out_cond"])

# ---------------------------------------------------------------- 5. hard summary statistics
edge_files = sorted(f[:-4] for f in os.listdir(f"{IN}/edge") if f.endswith(".txt") and not f.startswith("pan_"))
for e in edge_files:
    p = f"in/edge/{e}.txt"
    two(f"hard input: {e} as data set 1", panel("S1"), p, "in/sim/S1.t2.txt", ["--init_h4", "100"])
    two(f"hard input: {e} as data set 2", panel("S1"), "in/sim/S1.t1.txt", p, ["--init_h4", "100"] + (["--out_cond"] if R.random() < 0.3 else []))
for e in R.sample(edge_files, 14):
    two(f"hard input with options: {e}", panel("S1"), f"in/edge/{e}.txt", "in/der/S1.d2.txt", combo(R.choice([2, 3, 4]), sane=True) + ["--init_h4", "100"])
for e in ("na_n", "n_text", "n_zero_neg", "n_one", "ninth_col_zero", "ninth_col_ge_n", "extra_columns", "na_se"):
    two(f"hard input with n1 n1_case: {e}", panel("S1"), f"in/edge/{e}.txt", "in/sim/S1.t2.txt", ["--init_h4", "100", "--n1", "600", "--n1_case", "100"])
    two(f"hard input with pve1: {e}", panel("S1"), f"in/edge/{e}.txt", "in/sim/S1.t2.txt", ["--init_h4", "100", "--pve1", "0.6"])

# ---------------------------------------------------------------- 6. hard panels
pan_files = sorted(set(f[:-4] for f in os.listdir(f"{IN}/edge") if f.startswith("pan_") and f.endswith((".bed", ".bim", ".fam"))))
for pn in pan_files:
    two(f"hard panel: {pn}", f"in/edge/{pn}", "in/sim/S1.t1.txt", "in/sim/S1.t2.txt", ["--init_h4", "100"])
    two(f"hard panel: {pn} no maf filter out_cond", f"in/edge/{pn}", "in/sim/S1.t3.txt", "in/der/S1.d2.txt", ["--init_h4", "100", "--maf", "0", "--out_cond"])
for pn, a, b in (("S1b", "S1.t1", "S1.t2"), ("S1b", "S1.t3", "S1.d3"), ("T12", "S1.t1", "S1.t2"), ("T40", "S1.t1", "S1.t2"), ("T40", "S1.t4", "S1.t5")):
    for opts in (["--init_h4", "100"], ["--init_h4", "100", "--maf", "0"], ["--init_h4", "100", "--maf", "0.05", "--out_cond"]):
        d = lambda n: f"in/der/{n}.txt" if n.split(".")[1][0] in "dmfs" else f"in/sim/{n}.txt"
        two(f"other panel {pn} with {a} {b}", f"in/sim/{pn}", d(a), d(b), opts)
for x in ("S5", "S1", "S4"):
    for m in ("0", "0.001", "0.02", "0.2"):
        p = pool(x)
        two(f"maf filter {m} on {x}", panel(x), p["t1"], p["t2"], ["--init_h4", "100", "--maf", m])
for chrv in ("1", "2", "0", "23", "65537"):
    two(f"chr {chrv}", panel("S2"), "in/sim/S2.t1.txt", "in/sim/S2.t2.txt", ["--init_h4", "100", "--chr", chrv])
    two(f"chr {chrv} with panel of other chromosomes", "in/edge/pan_chr2", "in/sim/S1.t1.txt", "in/sim/S1.t2.txt", ["--init_h4", "100", "--chr", chrv])

# ---------------------------------------------------------------- 7. the command line
S = ["--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "res", "--log", "log"]
B = ["--bfile", "in/sim/S1"]
for tag, args in [
    ("no arguments", []), ("--help", ["--help"]), ("--version", ["--version"]), ("--help --version", ["--help", "--version"]),
    ("help then a full run", ["--help"] + B + S), ("version then a full run", ["--version"] + B + S),
    ("only bfile", B + ["--log", "log"]), ("only sum_stats", S), ("bfile value 3 characters", ["--bfile", "abc"] + S), ("bfile value 5 characters", ["--bfile", "abcde"] + S),
    ("bfile value 4 characters, existing", ["--bfile", "in/sim/S1"[:0] + "xyz1"] + S), ("bfile is last argument", S + ["--bfile"]), ("sum_stats1 is last argument", B + ["--sum_stats2", "in/sim/S1.t2.txt", "--sum_stats1"]),
    ("unknown option", B + S + ["--foo", "bar"]), ("unknown flag at the end", B + S + ["--bar"]), ("equals form", B + S + ["--maf=0.2"]), ("short options", B + S + ["-h", "-v"]),
    ("option repeated", B + S + ["--maf", "0.2", "--maf", "0.3"]), ("p_cutoff then p_cutoff1", B + S + ["--p_cutoff", "1e-3", "--p_cutoff1", "1e-6", "--init_h4", "100"]),
    ("p_cutoff1 then p_cutoff", B + S + ["--p_cutoff1", "1e-6", "--p_cutoff", "1e-3", "--init_h4", "100"]),
    ("sum_stats repeated", B + S + ["--sum_stats1", "in/sim/S1.t3.txt", "--init_h4", "100"]),
    ("sum_stats1 missing file", B + ["--sum_stats1", "in/none.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--log", "log"]),
    ("sum_stats2 missing file", B + ["--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/none.txt", "--log", "log"]),
    ("sum_stats1 empty value", B + ["--sum_stats1", "", "--sum_stats2", "in/sim/S1.t2.txt", "--log", "log"]),
    ("sum_stats1 folder, sum_stats2 file", B + ["--sum_stats1", "in/fixtures", "--sum_stats2", "in/sim/S1.t2.txt", "--log", "log"]),
    ("sum_stats1 file, sum_stats2 folder", B + ["--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/fixtures", "--log", "log"]),
    ("panel missing", ["--bfile", "in/sim/nothing"] + S), ("panel bim only", ["--bfile", "in/edge/pan_nobed"] + S),
    ("p_cutoff not a number", B + S + ["--p_cutoff", "abc"]), ("maf not a number", B + S + ["--maf", "x"]), ("threads not a number", B + S + ["--threads", "x"]),
    ("chr not a number", B + S + ["--chr", "x"]), ("n1 not a number", B + S + ["--n1", "x"]), ("coloc_pp short", B + S + ["--coloc_pp", "1e-4", "1e-4"]),
    ("coloc_pp short then option", B + S + ["--coloc_pp", "1e-4", "1e-4", "--maf", "0.1"]), ("coloc_pp with option names", B + S + ["--coloc_pp", "--out_cond", "1", "2"]),
    ("threads 0", B + S + ["--threads", "0"]), ("threads -1", B + S + ["--threads", "-1"]), ("threads 64", B + S + ["--threads", "64", "--init_h4", "100"]),
    ("threads 1.5", B + S + ["--threads", "1.5"]), ("chr 1.9", B + S + ["--chr", "1.9", "--init_h4", "100"]),
    ("ld_window 1e3", B + S + ["--ld_window", "1e3", "--init_h4", "100"]), ("top_snp 1e3", B + S + ["--top_snp", "1e3", "--init_h4", "100"]),
    ("n1 1e3", B + S + ["--n1", "1e3", "--init_h4", "100"]), ("p_cutoff 5E-8 uppercase", B + S + ["--p_cutoff", "5E-8", "--init_h4", "100"]),
    ("p_cutoff hex", B + S + ["--p_cutoff", "0x1p-20", "--init_h4", "100"]), ("p_cutoff with spaces", B + S + ["--p_cutoff", " 1e-6 ", "--init_h4", "100"]),
    ("p_cutoff nan", B + S + ["--p_cutoff", "nan", "--init_h4", "100"]), ("p_cutoff inf", B + S + ["--p_cutoff", "inf", "--init_h4", "100"]),
    ("maf nan", B + S + ["--maf", "nan", "--init_h4", "100"]), ("collinear nan", B + S + ["--collinear", "nan", "--init_h4", "100"]),
    ("init_h4 nan", B + S + ["--init_h4", "nan"]), ("freq_threshold nan", B + S + ["--freq_threshold", "nan", "--init_h4", "100"]),
    ("coloc_pp nan", B + S + ["--coloc_pp", "nan", "nan", "nan", "--init_h4", "100"]), ("pve1 nan", B + S + ["--pve1", "nan", "--init_h4", "100"]),
    ("n1 nan", B + S + ["--n1", "nan", "--init_h4", "100"]), ("top_snp nan", B + S + ["--top_snp", "nan", "--init_h4", "100"]),
    ("flag with a value", B + S + ["--out_cond", "1", "--init_h4", "100"]), ("verbose twice", B + S + ["--verbose", "--verbose", "--init_h4", "100"]),
    ("pairwise with files", B + S + ["--pairwise", "--init_h4", "100"]),
    ("options before the files", ["--init_h4", "100", "--maf", "0.2", "--out", "res", "--log", "log"] + B + S[:4]),
    ("out is an existing folder", B + ["--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "in", "--log", "log"]),
    ("log is an existing folder", B + ["--sum_stats1", "in/sim/S1.t1.txt", "--sum_stats2", "in/sim/S1.t2.txt", "--out", "res", "--log", "in"]),
]:
    raw(f"command line: {tag}", args)

# ---------------------------------------------------------------- 8. public data
pubfiles = meta["files"]
tags = sorted(set(t for _, t, _ in pubfiles))
tags = [t for t in tags if any(g.startswith("GCST") and tt == t for g, tt, _ in pubfiles) and any(g.startswith("QTD") and tt == t for g, tt, _ in pubfiles)]
gw = {t: [g for g, tt, _ in pubfiles if tt == t and g.startswith("GCST")] for t in tags}
eq = {t: [g for g, tt, _ in pubfiles if tt == t and g.startswith("QTD")] for t in tags}
chrom = lambda t: t.split("_")[0][1:]
pub = lambda g, t: f"in/pub/{g}.{t}.txt"
ppanel = lambda t: f"panel/kg38_eur_chr{chrom(t)}"
for t in tags:
    for g in R.sample(gw[t], min(2, len(gw[t]))):
        for q in R.sample(eq[t], min(3, len(eq[t]))):
            opts = ["--init_h4", "100", "--p_cutoff", R.choice(["1e-4", "1e-5", "1e-6", "5e-8"])]
            if R.random() < 0.5:
                opts += combo(R.choice([1, 2, 3]), sane=True, exclude=("--p_cutoff", "--p_cutoff1", "--p_cutoff2", "--init_h4"))
            two(f"public {t} {g} {q}", ppanel(t), pub(g, t), pub(q, t), opts)
for t in R.sample(tags, 4):
    g, q = R.choice(gw[t]), R.choice(eq[t])
    two(f"public {t} default options", ppanel(t), pub(g, t), pub(q, t))
    two(f"public {t} reversed roles", ppanel(t), pub(q, t), pub(g, t), ["--init_h4", "100", "--p_cutoff", "1e-5"])
    two(f"public {t} chr option", ppanel(t), pub(g, t), pub(q, t), ["--init_h4", "100", "--p_cutoff", "1e-5", "--chr", chrom(t)])
    two(f"public {t} out_cond", ppanel(t), pub(g, t), pub(q, t), ["--init_h4", "100", "--p_cutoff", "1e-5", "--out_cond", "--cond_ssize"])
    other = R.choice([u for u in tags if chrom(u) != chrom(t)])
    two(f"public {t} on the panel of another chromosome", ppanel(other), pub(g, t), pub(q, t), ["--init_h4", "100"])

# ---------------------------------------------------------------- 9. folders
def mkdir_files(name, exp, out):
    d = f"{IN}/dir/{name}"
    for sub, files in (("exp", exp), ("out", out)):
        os.makedirs(f"{d}/{sub}", exist_ok=True)
        for dst, src in files.items():
            shutil.copy(f"{IN}/{src[3:]}", f"{d}/{sub}/{dst}")
    return f"in/dir/{name}/exp", f"in/dir/{name}/out"

def renamed_pairs(exp_d, out_d, exp_files, out_files, pairwise, panel_, opts):
    """Pair runs of the two-file original on copies named as folder mode names the data sets."""
    pairs = []
    if pairwise:
        combos = [(a, b) for a in sorted(exp_files) for b in sorted(out_files)]
    else:
        combos = [(a, a) for a in sorted(exp_files) if a in out_files]
    for a, b in combos:
        na, nb = (a, b) if pairwise else (a + ".exp", a + ".out")
        setup = [{"mkdir": "ren"}, {"copy": [f"{exp_d}/{a}", f"ren/{na}"]}, {"copy": [f"{out_d}/{b}", f"ren/{nb}"]}]
        args = ["--bfile", panel_, "--sum_stats1", f"ren/{na}", "--sum_stats2", f"ren/{nb}", "--out", "res", "--log", "log", "--threads", "2"] + opts
        pairs.append({"run": mk_run(args, setup), "ds1": na, "ds2": nb, "out_rel": "res", "a": a, "b": b})
    return pairs

def all_combo_pairs(exp_d, out_d, exp_files, out_files, panel_, opts, pairwise):
    """The pair runs of the original's own folder walk, to say which pairs reach the panel (two-file runs on the same files)."""
    pairs = []
    for a in sorted(exp_files):
        for b in sorted(out_files):
            na, nb = (a, b) if pairwise else (a + ".exp", b + ".out")
            setup = [{"mkdir": "ren"}, {"copy": [f"{exp_d}/{a}", f"ren/{na}"]}, {"copy": [f"{out_d}/{b}", f"ren/{nb}"]}]
            args = ["--bfile", panel_, "--sum_stats1", f"ren/{na}", "--sum_stats2", f"ren/{nb}", "--out", "res", "--log", "log", "--threads", "2"] + opts
            pairs.append({"run": mk_run(args, setup), "ds1": na, "ds2": nb, "a": a, "b": b})
    return pairs

def folder_call(tag, name, exp, out, panel_, opts=(), pairwise=False):
    exp_d, out_d = mkdir_files(name, exp, out)
    args = ["--bfile", panel_, "--sum_stats1", exp_d, "--sum_stats2", out_d, "--out", "res", "--log", "log"] + (["--pairwise"] if pairwise else []) + list(opts)
    # exact: the original's own folder walk
    rid = mk_run(args)
    ex = {"type": "folder_exact", "run": rid, "combos": all_combo_pairs(exp_d, out_d, exp, out, panel_, ["--threads", "2"] + list(o for o in opts if o != "--threads"), pairwise)}
    names_common = [f for f in sorted(exp) if f in out]
    if pairwise:
        de = {"type": "batch", "pairs": renamed_pairs(exp_d, out_d, exp, out, True, panel_, ["--threads", "2"] + list(opts)), "order": "name", "exit_expect": "0"}
    elif names_common:
        de = {"type": "batch", "pairs": renamed_pairs(exp_d, out_d, exp, out, False, panel_, ["--threads", "2"] + list(opts)), "order": "name", "exit_expect": "0"}
    else:
        de = {"type": "refuse", "exit": 4, "why": "no file name common to the two folders (AGENTS.md, folder mode)"}
    return add_call("folder", tag, args, None, ex, de)

X = "S1"; p1 = pool(X); P1 = panel(X)
folder_call("folder 1x1 same name", "f01", {"a.txt": p1["t1"]}, {"a.txt": p1["t2"]}, P1, ["--init_h4", "100"])
folder_call("folder 1x1 same name default init_h4", "f02", {"a.txt": p1["t1"]}, {"a.txt": p1["t2"]}, P1)
folder_call("folder 1x1 colocalising", "f03", {"a.txt": p1["t1"]}, {"a.txt": p1["d1"]}, P1)
folder_call("folder 1x1 different names", "f04", {"a.txt": p1["t1"]}, {"b.txt": p1["t2"]}, P1, ["--init_h4", "100"])
folder_call("folder 1x1 different names pairwise", "f05", {"a.txt": p1["t1"]}, {"b.txt": p1["t2"]}, P1, ["--init_h4", "100"], pairwise=True)
folder_call("folder one pair reaches the panel, others stop early", "f06", {"a.txt": p1["t1"], "b.txt": p1["t2"]}, {"a.txt": p1["d1"], "b.txt": p1["t3"]}, P1, [], pairwise=False)
folder_call("folder pairwise, one pair reaches the panel", "f07", {"a.txt": p1["t1"], "b.txt": p1["t2"]}, {"a.txt": p1["d1"], "b.txt": p1["d2"]}, P1, [], pairwise=True)
folder_call("folder two pairs reach the panel", "f08", {"a.txt": p1["t1"], "b.txt": p1["t2"]}, {"a.txt": p1["t3"], "b.txt": p1["t4"]}, P1, ["--init_h4", "100"])
folder_call("folder pairwise four pairs reach the panel", "f09", {"a.txt": p1["t1"], "b.txt": p1["t2"]}, {"a.txt": p1["t3"], "b.txt": p1["t4"]}, P1, ["--init_h4", "100"], pairwise=True)
folder_call("folder with out_cond one pair", "f10", {"a.txt": p1["t1"]}, {"a.txt": p1["t2"]}, P1, ["--init_h4", "100", "--out_cond", "--cond_ssize"])
folder_call("folder with options one pair", "f11", {"a.txt": p1["t3"]}, {"a.txt": p1["t4"]}, P1, ["--init_h4", "100", "--p_cutoff", "1e-6", "--maf", "0.05", "--collinear", "0.8"])
p2 = pool("S2")
folder_call("folder three same-name pairs early stop", "f12", {"a.txt": p2["t1"], "b.txt": p2["t2"], "c.txt": p2["t3"]}, {"a.txt": p2["d1"], "b.txt": p2["d2"], "c.txt": p2["d3"]}, panel("S2"))
folder_call("folder three files pairwise, early stops and one panel pair", "f13", {"a.txt": p2["t1"], "b.txt": p2["t2"]}, {"c.txt": p2["d1"], "d.txt": p2["t3"], "e.txt": p2["d2"]}, panel("S2"), [], pairwise=True)
folder_call("folder a file that does not parse", "f14", {"a.txt": "in/edge/binary.txt", "b.txt": p1["t2"]}, {"a.txt": p1["t1"], "b.txt": p1["d2"]}, P1)
folder_call("folder with a missing panel", "f15", {"a.txt": p1["t1"]}, {"a.txt": p1["t2"]}, "in/sim/nothing", ["--init_h4", "100"])
folder_call("folder public data", "f16", {"a.txt": pub(gw[tags[0]][0], tags[0])[3:] and "in/pub/" + f"{gw[tags[0]][0]}.{tags[0]}.txt"}, {"a.txt": "in/pub/" + f"{eq[tags[0]][0]}.{tags[0]}.txt"}, ppanel(tags[0]), ["--init_h4", "100", "--p_cutoff", "1e-5"])
# a folder with a sub-folder (the original reads it as a file and crashes)
os.makedirs(f"{IN}/dir/f17/exp/sub", exist_ok=True); os.makedirs(f"{IN}/dir/f17/out", exist_ok=True)
shutil.copy(f"{IN}/sim/S1.t1.txt", f"{IN}/dir/f17/exp/a.txt"); shutil.copy(f"{IN}/sim/S1.t2.txt", f"{IN}/dir/f17/out/a.txt")
open(f"{IN}/dir/f17/exp/sub/x.txt", "w").write("x\n")   # a folder cannot hold an empty placeholder in git: the file keeps it
args = ["--bfile", P1, "--sum_stats1", "in/dir/f17/exp", "--sum_stats2", "in/dir/f17/out", "--out", "res", "--log", "log", "--init_h4", "100"]
rid = mk_run(args)
add_call("folder", "folder with a sub-folder", args, None, {"type": "run", "run": rid, "folder_order_dependent": True},
         {"type": "batch", "pairs": renamed_pairs("in/dir/f17/exp", "in/dir/f17/out", {"a.txt": 1}, {"a.txt": 1}, False, P1, ["--threads", "2", "--init_h4", "100"]), "order": "name", "exit_expect": "0", "note_expected": True})

# ---------------------------------------------------------------- 10. batch mode
def flat_opts(shared):
    out = []
    for o, v in shared:
        out += flat(o, v)
    return out
OPTMAP = {"n1": "--n1", "n2": "--n2", "n1_case": "--n1_case", "n2_case": "--n2_case", "pve1": "--pve1", "pve2": "--pve2", "p_cutoff1": "--p_cutoff1", "p_cutoff2": "--p_cutoff2", "chr": "--chr"}
def pair_run(pnl, a, b, shared, row=None):
    row = row or {}
    over = []
    for k, v in row.items():
        if k in OPTMAP and v != "":
            over += [OPTMAP[k], v]
    args = ["--bfile", pnl, "--sum_stats1", a, "--sum_stats2", b, "--out", "res", "--log", "log", "--threads", "2"] + list(shared) + over
    return mk_run(args)

def batch_call(tag, cli, pairs, shared, setup=None, ordered=True, exact_rule=None, default_rule=None, note=""):
    """pairs: list of dicts ds1, ds2, panel, row, out_rel; the expected output is what the original gives for each as a two-file run"""
    plist = []
    for p in pairs:
        rid = pair_run(p["panel"], p["ds1"], p["ds2"], shared, p.get("row"))
        plist.append({"run": rid, "ds1": os.path.basename(p["ds1"]), "ds2": os.path.basename(p["ds2"]), "out_rel": p.get("out_rel", "res"), "src1": p["ds1"], "src2": p["ds2"]})
    ex = {"type": "batch", "pairs": plist, "order": "given", "exit_expect": "0"}
    de = {"type": "batch", "pairs": plist, "order": "given", "exit_expect": "0"}
    if exact_rule: ex.update(exact_rule)
    if default_rule: de.update(default_rule)
    return add_call("batch", tag, cli, setup, ex, de, note)

SH_CHOICES = [[], ["--init_h4", "100"], ["--init_h4", "100", "--p_cutoff", "1e-6"], ["--maf", "0.05", "--init_h4", "100"], ["--init_h4", "100", "--collinear", "0.8", "--top_snp", "3"], ["--init_h4", "100", "--out_cond"], ["--init_h4", "100", "--cond_ssize"], ["--init_h4", "50", "--freq_threshold", "0.1"]]
nb = 0
def shared_for(exclude_outcond=False):
    s = R.choice([c for c in SH_CHOICES if not (exclude_outcond and "--out_cond" in c)])
    return s
# 10a one data set against many (files after the option)
for i in range(10):
    x = R.choice(COH); p = pool(x)
    a = R.choice(["t1", "t2", "t4"]); others = R.sample([k for k in p if k != a], R.choice([4, 5, 6]))
    sh = shared_for(exclude_outcond=True)
    cli = ["--bfile", panel(x), "--sum_stats1", p[a], "--sum_stats2"] + [p[k] for k in others] + ["--out", "res", "--log", "log"] + sh + (["--threads", R.choice(["1", "2", "4"])] if R.random() < 0.6 else [])
    batch_call(f"batch one vs many on {x}", cli, [{"ds1": p[a], "ds2": p[k], "panel": panel(x)} for k in others], sh)
# 10b many against many
for i in range(8):
    x = R.choice(COH); p = pool(x)
    ks = R.sample(list(p), 6); A, Bk = ks[:R.choice([2, 3])], ks[3:3 + R.choice([3, 4])]
    sh = shared_for(exclude_outcond=True)
    cli = ["--bfile", panel(x), "--sum_stats1"] + [p[k] for k in A] + ["--sum_stats2"] + [p[k] for k in Bk] + ["--out", "res", "--log", "log"] + sh
    pairs = [{"ds1": p[a], "ds2": p[b], "panel": panel(x)} for a in A for b in Bk if p[a] != p[b]]
    batch_call(f"batch many vs many on {x}", cli, pairs, sh)
# 10c public: one GWAS against all genes of a locus, and many-vs-many
for t in tags:
    gs = gw[t]; qs = eq[t]
    if len(qs) < 2:
        continue
    g = R.choice(gs)
    sh = ["--init_h4", "100", "--p_cutoff", "1e-5"] + (["--maf", "0.05"] if R.random() < 0.3 else [])
    cli = ["--bfile", ppanel(t), "--sum_stats1", pub(g, t), "--sum_stats2"] + [pub(q, t) for q in qs] + ["--out", "res", "--log", "log", "--threads", "2"] + sh
    batch_call(f"batch public one vs many {t}", cli, [{"ds1": pub(g, t), "ds2": pub(q, t), "panel": ppanel(t)} for q in qs], sh)
for t in R.sample(tags, 6):
    g2 = R.sample(gw[t], 2); qs = eq[t][:4]
    sh = ["--init_h4", "100", "--p_cutoff", "1e-6"]
    cli = ["--bfile", ppanel(t), "--sum_stats1", pub(g2[0], t), pub(g2[1], t), "--sum_stats2"] + [pub(q, t) for q in qs] + ["--out", "res", "--log", "log"] + sh
    batch_call(f"batch public many vs many {t}", cli, [{"ds1": pub(g, t), "ds2": pub(q, t), "panel": ppanel(t)} for g in g2 for q in qs], sh)
# 10d list files
os.makedirs(f"{IN}/lists", exist_ok=True)
for i in range(6):
    x = R.choice(COH); p = pool(x)
    ks = R.sample(list(p), 7); A, Bk = ks[:2], ks[2:6]
    open(f"{IN}/lists/l{i}_1.txt", "w").write("\n".join("../" + p[k][3:] for k in A) + "\n")
    open(f"{IN}/lists/l{i}_2.txt", "w").write(("﻿" if i == 1 else "") + ("\r\n" if i == 2 else "\n").join(("\n" if i == 3 else "") + "../" + p[k][3:] for k in Bk) + "\n")
    sh = ["--init_h4", "100"]
    extra_direct = []
    pairs_a = [p[k] for k in A]
    if i == 4:   # one file directly, the rest from the list: the list is added after
        extra_direct = ["--sum_stats1", p[ks[6]]]
        pairs_a = [p[ks[6]]] + pairs_a
    cli = ["--bfile", panel(x)] + extra_direct + ["--sum_stats1_list", f"in/lists/l{i}_1.txt", "--sum_stats2_list", f"in/lists/l{i}_2.txt", "--out", "res", "--log", "log"] + sh
    if i == 5:
        cli = ["--bfile", panel(x), "--sum_stats1", p[A[0]], "--sum_stats2_list", f"in/lists/l{i}_2.txt", "--out", "res", "--log", "log"] + sh
        pairs_a = [p[A[0]]]
    batch_call(f"batch with list files {i} on {x}", cli, [{"ds1": a, "ds2": p[b], "panel": panel(x)} for a in pairs_a for b in Bk], sh)
# 10e job tables
def table(name, header, rows, eol="\n", bom=False, trailing=True):
    os.makedirs(f"{IN}/batch/{name}", exist_ok=True)
    txt = eol.join("\t".join(r) for r in [header] + rows) + (eol if trailing else "")
    open(f"{IN}/batch/{name}/jobs.tsv", "w", newline="").write(("﻿" if bom else "") + txt)
    return [{"copy": [f"in/batch/{name}", f"jobs/{name}"]}], f"jobs/{name}/jobs.tsv"
rel = lambda path: "../../" + path          # table in jobs/<name>/ : paths of the inputs
T = []
for ti in range(14):
    x = R.choice(COH); p = pool(x); name = f"b{ti:02d}"
    ks = R.sample(list(p), 5)
    cols = ["sum_stats1", "sum_stats2"]
    extra_cols = R.sample(["n1", "n2", "p_cutoff1", "p_cutoff2", "out", "chr", "pve1", "pve2", "n1_case", "n2_case"], R.choice([0, 1, 2, 3]))
    if ti == 0: extra_cols = []
    if ti == 1: extra_cols = ["out"]
    if ti == 2: extra_cols = ["bfile"]
    if ti == 3: extra_cols = ["bfile", "out"]
    header = cols + extra_cols
    rows, pairs = [], []
    for j in range(R.choice([4, 5, 6])):
        a, b = R.choice(ks), R.choice(ks)
        if a == b: b = [k for k in ks if k != a][0]
        if any(r[0] == rel(p[a]) and r[1] == rel(p[b]) and (("out" not in extra_cols) or r[header.index("out")] == "") for r in rows) and "out" not in extra_cols:
            continue
        rowd = {}
        r = [rel(p[a]), rel(p[b])]
        for c in extra_cols:
            if c == "n1": v = R.choice(["300", "900", ""])
            elif c == "n2": v = R.choice(["300", "900", ""])
            elif c == "p_cutoff1": v = R.choice(["1e-6", "1e-10", ""])
            elif c == "p_cutoff2": v = R.choice(["1e-6", "1e-10", ""])
            elif c == "chr": v = R.choice(["1", ""])
            elif c in ("pve1", "pve2"): v = R.choice(["0.5", "1.5", ""])
            elif c in ("n1_case", "n2_case"): v = R.choice(["100", ""])
            elif c == "out": v = R.choice(["r_a", "r_b", "r_a", ""])
            elif c == "bfile": v = rel(panel(x)) if R.random() < 0.6 else ""
            r.append(v); rowd[c] = v
        rows.append(r)
        outv = rowd.get("out", "")
        pairs.append({"ds1": p[a], "ds2": p[b], "panel": panel(x), "row": rowd, "out_rel": (f"jobs/{name}/{outv}" if outv else "res")})
    # duplicates of the same pair under the same out are refused: drop those
    seen, rows2, pairs2 = set(), [], []
    for r, pr in zip(rows, pairs):
        k = (pr["ds1"], pr["ds2"], pr["out_rel"])
        if k in seen: continue
        seen.add(k); rows2.append(r); pairs2.append(pr)
    # the same <name> written twice only if the same file: fine
    setup, tpath = table(name, header, rows2, eol=("\r\n" if ti == 4 else "\n"), bom=(ti == 5), trailing=(ti != 6))
    sh = ["--init_h4", "100"] + (["--maf", "0.05"] if ti in (7, 8) else [])
    cli = ["--bfile", panel(x), "--batch", tpath, "--out", "res", "--log", "log"] + sh + (["--threads", "3"] if ti % 3 == 0 else [])
    batch_call(f"batch table {name} on {x} columns {header}", cli, pairs2, sh, setup=setup)
# a table with comma-lists and @file cells
x = "S2"; p = pool(x)
os.makedirs(f"{IN}/batch/bl", exist_ok=True)
open(f"{IN}/batch/bl/set_b.txt", "w").write("\n".join(rel(p[k]) for k in ("t3", "t4")) + "\n")
setup, tpath = table("bl", ["sum_stats1", "sum_stats2"], [[rel(p["t1"]) + "," + rel(p["t2"]), "@set_b.txt"], [rel(p["d1"]), rel(p["t5"]) + "," + rel(p["t6"])]])
shutil.copy(f"{IN}/batch/bl/set_b.txt", f"{IN}/batch/bl/set_b.txt") if False else None
pairs = [{"ds1": p[a], "ds2": p[b], "panel": panel(x)} for a in ("t1", "t2") for b in ("t3", "t4")] + [{"ds1": p["d1"], "ds2": p[b], "panel": panel(x)} for b in ("t5", "t6")]
batch_call("batch table with comma lists and @file", ["--bfile", panel(x), "--batch", tpath, "--out", "res", "--log", "log", "--init_h4", "100"], pairs, ["--init_h4", "100"], setup=[{"copy": ["in/batch/bl", "jobs/bl"]}])
# a table whose cells take the command line's files
x = "S1"; p = pool(x)
setup, tpath = table("bc", ["sum_stats2", "n2"], [[rel(p["t2"]), "400"], [rel(p["t3"]), ""], [rel(p["t4"]), "700"]])
batch_call("batch table with files from the command line", ["--bfile", panel(x), "--sum_stats1", p["t1"], "--batch", tpath, "--out", "res", "--log", "log", "--init_h4", "100"],
           [{"ds1": p["t1"], "ds2": p[b], "panel": panel(x), "row": {"n2": n}} for b, n in (("t2", "400"), ("t3", ""), ("t4", "700"))], ["--init_h4", "100"], setup=setup)

# 10f failing pairs, refusals, other batch rules
x = "S1"; p = pool(x)
miss = "in/sim/S1.missing.txt"
sh = ["--init_h4", "100"]
pl = [(p["t1"], p["t2"]), (p["t1"], miss), (p["t1"], p["t3"])]
def failing(tag, stop=False):
    cli = ["--bfile", panel(x), "--sum_stats1", p["t1"], "--sum_stats2", p["t2"], miss, p["t3"], "--out", "res", "--log", "log"] + sh + (["--batch-stop-on-error"] if stop else [])
    pairs = [{"ds1": p["t1"], "ds2": p["t2"], "panel": panel(x)}, {"ds1": p["t1"], "ds2": miss, "panel": panel(x), "fail": True}, {"ds1": p["t1"], "ds2": p["t3"], "panel": panel(x)}]
    plist = [{"run": pair_run(q["panel"], q["ds1"], q["ds2"], sh), "ds1": os.path.basename(q["ds1"]), "ds2": os.path.basename(q["ds2"]), "out_rel": "res"} for q in pairs]
    ex = {"type": "batch", "pairs": plist, "order": "given", "exit_expect": "1", "stop_on_error": stop, "allowed_exit": [1] if stop else [1]}
    de = {"type": "batch", "pairs": plist, "order": "given", "exit_expect": "1", "stop_on_error": stop, "allowed_exit": [1, 4] if stop else [1]}
    add_call("batch", tag, cli, None, ex, de, "a pair whose data set cannot be read (exit 1 in the original)")
failing("batch with an unreadable data set"); failing("batch with an unreadable data set, stop on error", stop=True)
# duplicates and name clashes: refused before anything runs (exit 2)
os.makedirs(f"{IN}/dup/a", exist_ok=True); os.makedirs(f"{IN}/dup/b", exist_ok=True)
shutil.copy(f"{IN}/sim/S1.t2.txt", f"{IN}/dup/a/same.txt"); shutil.copy(f"{IN}/sim/S1.t3.txt", f"{IN}/dup/b/same.txt")
add_call("batch", "batch refuses: the same file listed twice", ["--bfile", panel(x), "--sum_stats1", p["t1"], "--sum_stats2", p["t2"], p["t2"], "--out", "res", "--log", "log"] + sh, None,
         {"type": "refuse", "exit": 2, "why": "duplicate jobs"}, {"type": "refuse", "exit": 2, "why": "duplicate jobs"})
add_call("batch", "batch refuses: the same name from two files", ["--bfile", panel(x), "--sum_stats1", p["t1"], "--sum_stats2", "in/dup/a/same.txt", "in/dup/b/same.txt", "--out", "res", "--log", "log"] + sh, None,
         {"type": "refuse", "exit": 2, "why": "same name, different files, one out"}, {"type": "refuse", "exit": 2, "why": "same name, different files, one out"})
os.makedirs(f"{IN}/batch/bx", exist_ok=True)
setup, tpath = table("bx", ["sum_stats1", "colour"], [[rel(p["t1"]), "red"]])
add_call("batch", "batch refuses: unknown table column", ["--bfile", panel(x), "--batch", tpath, "--sum_stats2", p["t2"], "--out", "res", "--log", "log"] + sh, setup,
         {"type": "refuse", "exit": 2, "why": "unknown column"}, {"type": "refuse", "exit": 2, "why": "unknown column"})
setup, tpath = table("by", ["sum_stats1"], [[rel(p["t1"])]])
add_call("batch", "batch refuses: a table row with no data set 2", ["--bfile", panel(x), "--batch", tpath, "--out", "res", "--log", "log"] + sh, setup,
         {"type": "refuse", "exit": 2, "why": "no sum_stats2 anywhere"}, {"type": "refuse", "exit": 2, "why": "no sum_stats2 anywhere"})
# exact: data set 1's .cojo files depend on the partner (bug 2): one data set 1 against several, same out, out_cond
p3 = pool("S1")
sh = ["--init_h4", "100", "--out_cond"]
cli = ["--bfile", panel("S1"), "--sum_stats1", p3["t1"], "--sum_stats2", p3["t2"], p3["t3"], p3["t4"], "--out", "res", "--log", "log"] + sh
batch_call("batch out_cond, one data set 1 against several (cojo files of data set 1 may depend on the partner in the original)", cli,
           [{"ds1": p3["t1"], "ds2": p3[k], "panel": panel("S1")} for k in ("t2", "t3", "t4")], sh,
           exact_rule={"conflict_rule": "cojo_of_ds1_differs_between_pairs_then_exit_2"})
cli = ["--bfile", panel("S2"), "--sum_stats1", pool("S2")["t1"], pool("S2")["t2"], "--sum_stats2", pool("S2")["t3"], pool("S2")["t4"], "--out", "res", "--log", "log", "--init_h4", "100", "--verbose"]
batch_call("batch verbose, two against two", cli, [{"ds1": pool("S2")[a], "ds2": pool("S2")[b], "panel": panel("S2")} for a in ("t1", "t2") for b in ("t3", "t4")], ["--init_h4", "100", "--verbose"],
           exact_rule={"conflict_rule": "cojo_of_ds1_differs_between_pairs_then_exit_2"})
# two panels in one table, same out
x1, x2 = "S1", "S3"
setup, tpath = table("bp", ["sum_stats1", "sum_stats2", "bfile"], [[rel(pool(x1)["t1"]), rel(pool(x1)["t2"]), rel(panel(x1))], [rel(pool(x2)["t1"]), rel(pool(x2)["t2"]), rel(panel(x2))], [rel(pool(x1)["t3"]), rel(pool(x1)["t4"]), rel(panel(x1))]])
batch_call("batch table with two panels", ["--bfile", panel("S1"), "--batch", tpath, "--out", "res", "--log", "log", "--init_h4", "100"],
           [{"ds1": pool(x1)["t1"], "ds2": pool(x1)["t2"], "panel": panel(x1)}, {"ds1": pool(x2)["t1"], "ds2": pool(x2)["t2"], "panel": panel(x2)}, {"ds1": pool(x1)["t3"], "ds2": pool(x1)["t4"], "panel": panel(x1)}], ["--init_h4", "100"], setup=setup)
# appending to an existing .coloc in a batch
cli = ["--bfile", panel("S1"), "--sum_stats1", p3["t1"], "--sum_stats2", p3["t2"], p3["t3"], "--out", "res", "--log", "log", "--init_h4", "100"]
batch_call("batch appends to an existing coloc", cli, [{"ds1": p3["t1"], "ds2": p3[k], "panel": panel("S1")} for k in ("t2", "t3")], ["--init_h4", "100"],
           setup=[{"copy": ["in/fixtures/prior_with_header.coloc", "res.coloc"]}], exact_rule={"prior": "in/fixtures/prior_with_header.coloc"}, default_rule={"prior": "in/fixtures/prior_with_header.coloc"})
# early-stop pairs and pairs without signals mixed in
cli = ["--bfile", panel("S4"), "--sum_stats1", pool("S4")["t1"], "--sum_stats2", pool("S4")["d1"], pool("S4")["t2"], pool("S4")["d2"], pool("S4")["t3"], "--out", "res", "--log", "log"]
batch_call("batch default init_h4: colocalising pairs stop early, others go on", cli, [{"ds1": pool("S4")["t1"], "ds2": pool("S4")[k], "panel": panel("S4")} for k in ("d1", "t2", "d2", "t3")], [])
# hard files inside a batch (failed reads are avoided: these parse)
ed = ["na_se", "dot_values", "crlf", "bom", "lowercase_alleles", "snp_dups", "reversed", "se_zero"]
cli = ["--bfile", panel("S1"), "--sum_stats1", pool("S1")["t1"], "--sum_stats2"] + [f"in/edge/{e}.txt" for e in ed] + ["--out", "res", "--log", "log", "--init_h4", "100"]
batch_call("batch of hard input files", cli, [{"ds1": pool("S1")["t1"], "ds2": f"in/edge/{e}.txt", "panel": panel("S1")} for e in ed], ["--init_h4", "100"])
# big many-vs-many on S1 and S2 pools
for x in ("S1", "S2", "S3"):
    p = pool(x); A = ["t1", "t2", "t3", "t4"]; Bk = ["d1", "d2", "d3", "m12", "t5", "t6"]
    sh = ["--init_h4", "100"]
    cli = ["--bfile", panel(x), "--sum_stats1"] + [p[a] for a in A] + ["--sum_stats2"] + [p[b] for b in Bk] + ["--out", "res", "--log", "log", "--threads", "4"] + sh
    batch_call(f"batch 4 x 6 on {x}", cli, [{"ds1": p[a], "ds2": p[b], "panel": panel(x)} for a in A for b in Bk], sh)

json.dump(runs, open(f"{PLAN}/runs.json", "w"), indent=0, sort_keys=True)
json.dump(calls, open(f"{PLAN}/calls.json", "w"), indent=0, sort_keys=True)
byk = {}
for c in calls: byk[c["kind"]] = byk.get(c["kind"], 0) + 1
print("calls", len(calls), byk, "runs", len(runs), "batch pairs", sum(len(c["exact"].get("pairs", [])) for c in calls if c["kind"] == "batch"))
