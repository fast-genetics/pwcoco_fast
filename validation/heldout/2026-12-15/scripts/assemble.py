#!/usr/bin/env python3
"""Held-out set for pwcoco_fast, stage 4: the expected output of every call, the manifest.
   assemble.py ROOT OUTDIR      ROOT holds in/, plan/, expected/{main,again,o2,threads,readme}; OUTDIR gets manifest.json etc."""
import json, os, sys, hashlib, re, collections, shutil, glob

ROOT, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
IN = f"{ROOT}/in"; DATA = os.environ["HELD_DATA"]
calls = json.load(open(f"{ROOT}/plan/calls.json")); runs = json.load(open(f"{ROOT}/plan/runs.json"))
def load(stage):
    d = {}
    for p in glob.glob(f"{ROOT}/expected/{stage}/*/result.json"):
        j = json.load(open(p)); d[j["id"]] = j
    return d
M, A2, O2 = load("main"), load("again"), load("o2")
TH, RD = load("threads"), load("readme")

def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()
def sha_text(t):
    return hashlib.sha256(t.encode("utf-8", "surrogateescape") if isinstance(t, str) else t).hexdigest()

def canon(res, stage="main"):
    """files of a run, by name; a log by its text without time stamps"""
    files = {}
    for k, v in res["files"].items():
        if k.endswith(".norm"):
            continue
        b = os.path.basename(k)
        if k.endswith(".txt") and "log" in b and (k + ".norm") in res["files"]:
            files[k] = res["files"][k + ".norm"]["sha256"]
        else:
            files[k] = v["sha256"]
    return files
def same(a, b):
    return a["exit"] == b["exit"] and canon(a) == canon(b) and a["stdout_norm_sha256"] == b["stdout_norm_sha256"] and a["stderr_sha256"] == b["stderr_sha256"]
def reached_panel(rid):
    return "Reading data from bim file" in open(f"{ROOT}/expected/main/{rid}/stdout.txt", errors="replace").read()

# ---- reproducibility of the original, per run
repro = {}
for rid in runs:
    a, b = M.get(rid), A2.get(rid)
    repro[rid] = bool(a and b and same(a, b) and not a["timeout"])
nonrep = sorted(r for r in runs if not repro[r])
o2same = {rid: bool(M.get(rid) and O2.get(rid) and M[rid]["exit"] == O2[rid]["exit"] and canon(M[rid]) == canon(O2[rid]) and M[rid]["stdout_norm_sha256"] == O2[rid]["stdout_norm_sha256"]) for rid in runs}

THREAD_LINE = re.compile(r"--threads|OpenMP will attempt")
def canon_nothreads(res, rid):
    out = {}
    for k, v in canon(res).items():
        out[k] = v
    # log: recompute without the thread lines
    for k in list(out):
        if k.endswith(".txt") and "log" in os.path.basename(k):
            p = f"{ROOT}/expected/{res_stage[id(res)]}/{res['id']}/files/{k}.norm"
            t = "\n".join(l for l in open(p, errors="replace").read().split("\n") if not THREAD_LINE.search(l))
            out[k] = sha_text(t)
    return out
res_stage = {}
for st, d in (("main", M), ("threads", TH)):
    for v in d.values(): res_stage[id(v)] = st
thread_check = []
for tid, r in TH.items():
    rid = tid.rsplit("_th", 1)[0]
    if rid in M:
        thread_check.append((tid, M[rid]["exit"] == r["exit"] and canon_nothreads(M[rid], rid) == canon_nothreads(r, tid), M[rid]["exit"], r["exit"]))

# ---- README build against the 16 settings of build P
readme_rows = []
for rid in sorted(set(k.rsplit("_readme", 1)[0] for k in RD if k.endswith("_readme"))):
    r = RD.get(rid + "_readme")
    if not r or rid not in M: continue
    fr = canon(r)
    fr_files = {k: v for k, v in fr.items() if not (k.endswith(".txt") and "log" in os.path.basename(k))}
    matches = []
    for k in range(16):
        bits = f"{(k >> 3) & 1}{(k >> 2) & 1}{(k >> 1) & 1}{k & 1}"
        p = RD.get(f"{rid}_P{bits}")
        if p and p["exit"] == r["exit"] and canon(p) == fr:
            matches.append(bits)
    readme_rows.append({"run": rid, "readme_exit": r["exit"], "equals_build_A": bool(M[rid]["exit"] == r["exit"] and canon(M[rid]) == fr), "settings_matching": matches})

# ---- expected output of a call
def expect_run(rid):
    r = M[rid]
    se = os.path.getsize(f"{ROOT}/expected/main/{rid}/stderr.txt")
    return {"exit": r["exit"], "stdout_norm_sha256": r["stdout_norm_sha256"], "stderr_empty": se == 0, "files": canon(r)}

def pair_files(rid, out_rel):
    r = M[rid]; out = {}
    for k, v in canon(r).items():
        b = os.path.basename(k)
        if k.startswith("res.") and not (k.endswith(".txt") and "log" in b) and not k.startswith("res.batch"):
            out[out_rel + k[3:]] = (k, v)
    return out

def rows_of(rid):
    p = f"{ROOT}/expected/main/{rid}/files/res.coloc"
    if not os.path.exists(p): return None
    txt = open(p).read()
    lines = txt.split("\n")
    hdr = lines[0] + "\n"
    body = txt[len(hdr):]
    return hdr, body

def expect_batch(e, mode):
    pairs = e["pairs"]
    if e.get("order") == "name": pass
    plist, notrun = [], []
    failed_seen = False
    anyfail, fail_exit = False, None
    for i, q in enumerate(pairs):
        rid = q["run"]; r = M[rid]
        if failed_seen and e.get("stop_on_error"):
            notrun.append(i); continue
        plist.append(q)
        if r["exit"] != 0 and not failed_seen:
            anyfail = True; fail_exit = r["exit"]
            if e.get("stop_on_error"): failed_seen = True
        elif r["exit"] != 0:
            anyfail = True
    groups = collections.OrderedDict()
    conflicts = []
    for q in plist:
        g = groups.setdefault(q["out_rel"], {"hdr": None, "body": "", "files": {}})
        rb = rows_of(q["run"]) if M[q["run"]]["exit"] == 0 else None
        if rb:
            g["hdr"] = rb[0]; g["body"] += rb[1]
        for name, (src, sha) in pair_files(q["run"], q["out_rel"]).items():
            if name.endswith(".coloc"): continue
            if name in g["files"] and g["files"][name][1] != sha:
                conflicts.append(name)
            g["files"].setdefault(name, (q["run"], sha, src))
    files = {}
    prior = e.get("prior")
    for out_rel, g in groups.items():
        if g["hdr"] is not None:
            txt = g["hdr"] + g["body"]
            if prior:
                pt = open(f"{ROOT}/{prior}").read()
                txt = (pt + g["body"]) if pt.strip() else txt
            files[out_rel + ".coloc"] = {"sha256": sha_text(txt), "text": txt}
        for name, (rid, sha, src) in g["files"].items():
            files[name] = {"sha256": sha}
    exp = {"type": "batch", "files": files, "rows": {}, "jobs": [], "conflicting_file_names": sorted(set(conflicts))}
    for i, q in enumerate(pairs):
        if i in notrun:
            exp["jobs"].append({"job": i + 1, "status": "not_run"}); continue
        r = M[q["run"]]
        rb = rows_of(q["run"]) if r["exit"] == 0 else None
        exp["jobs"].append({"job": i + 1, "status": "ok" if r["exit"] == 0 else "failed", "original_exit": r["exit"], "rows": (rb[1].count("\n") if rb else 0), "out": q["out_rel"]})
    exp["exit"] = 0 if not anyfail else 1
    if anyfail and e.get("stop_on_error"):
        exp["exit"] = fail_exit if mode == "exact" else None
        exp["exit_allowed"] = [fail_exit] if mode == "exact" else [1, 4]
    rule = e.get("conflict_rule")
    if mode == "exact" and conflicts and rule:
        cj = [c for c in conflicts if c.endswith(".cojo")]
        if cj:
            return {"type": "refuse", "exit": 2, "why": "two jobs would write different contents to one .cojo file in --exact (bug 2): " + ", ".join(sorted(set(cj))[:3])}
    exp["unlisted_conflict"] = bool(conflicts) and not (rule and mode == "exact")
    return exp

def expect_folder_exact(e):
    runs_reach = [reached_panel(c["run"]) for c in e["combos"] if c["run"] in M]
    n_reach = sum(runs_reach)
    r = M[e["run"]]
    ex = expect_run(e["run"])
    if n_reach >= 2:
        return {"type": "stop", "exit": 3, "why": f"{n_reach} pairs reach the panel: the second one reads undefined results", "original_exit": r["exit"], "pairs_reaching_panel": n_reach}
    ex["type"] = "folder_exact"; ex["pairs_reaching_panel"] = n_reach; ex["coloc_row_order_free"] = True
    return ex

thread_dep = set(t[0].rsplit("_th", 1)[0] for t in thread_check if not t[1] and not M[t[0].rsplit("_th", 1)[0]]["timeout"])
issues = []
final = []
for c in calls:
    entry = {k: c[k] for k in ("id", "kind", "tag", "args", "setup")}
    for mode in ("exact", "default"):
        e = c[mode]
        if e is None: continue
        t = e["type"]
        if t == "run":
            x = expect_run(e["run"]); x["type"] = "run"; x["run"] = e["run"]
            x["original_reproducible"] = repro[e["run"]]
            x["original_o2_identical"] = o2same[e["run"]]
            if M[e["run"]]["exit"] >= 128 or M[e["run"]]["exit"] < 0:
                x["exact_stop_expected"] = True
        elif t == "folder_exact":
            x = expect_folder_exact(e); x["run"] = e["run"]; x["original_reproducible"] = repro[e["run"]]
            if x["type"] == "folder_exact" and M[e["run"]]["exit"] >= 128:
                x["exact_stop_expected"] = True
        elif t == "batch":
            x = expect_batch(e, mode)
            x["original_reproducible"] = all(repro[q["run"]] for q in e["pairs"])
            for q in e["pairs"]:
                if M[q["run"]]["exit"] not in (0, 1):
                    issues.append((c["id"], mode, "pair run exit", M[q["run"]]["exit"]))
        elif t == "refuse":
            x = dict(e)
        else:
            x = dict(e)
        entry[mode] = x
    inv = set()
    for mode in ("exact", "default"):
        e = c[mode]
        if not e: continue
        if e.get("run"): inv.add(e["run"])
        for q in e.get("pairs", []) + e.get("combos", []):
            if q.get("run"): inv.add(q["run"])
    tdep = sorted(r for r in inv if r in thread_dep)
    bad = sorted(r for r in inv if M[r]["timeout"] or (A2.get(r) or {}).get("timeout"))
    nr = sorted(r for r in inv if not repro[r] and r not in bad)
    pairexit = [r for r in inv if M[r]["exit"] not in (0, 1) and c["kind"] == "batch"]
    if tdep: entry["excluded"] = "the original's result depends on --threads (runs: " + ",".join(tdep) + ")"
    elif pairexit: entry["excluded"] = "a batch pair on which the original crashes: a batch of such pairs is not defined by the documents (runs: " + ",".join(pairexit) + ")"
    elif bad: entry["excluded"] = "the original did not finish within 150 s (runs: " + ",".join(bad) + ")"
    elif nr: entry["excluded"] = "the original does not give the same result twice (runs: " + ",".join(nr) + ")"
    final.append(entry)

# ---- inputs of every call
inhash = {}
def hpath(p):
    full = os.path.join(IN, p[3:]) if p.startswith("in/") else os.path.join(DATA, p[len("panel/"):]) if p.startswith("panel/") else None
    if full is None: return None
    if full in inhash: return inhash[full]
    if os.path.isfile(full): inhash[full] = sha_file(full)
    else: inhash[full] = None
    return inhash[full]
def call_inputs(c):
    paths = set()
    toks = list(c["args"])
    for op in c["setup"]:
        if "copy" in op: toks.append(op["copy"][0])
    for i, t in enumerate(c["args"]):
        if t == "--bfile" and i + 1 < len(c["args"]):
            b = c["args"][i + 1]
            if b.endswith(".bfile"): b = b[:-6]
            for ext in (".bed", ".bim", ".fam"): paths.add(b + ext)
    def addtree(p):
        full = os.path.join(IN, p[3:]) if p.startswith("in/") else None
        if full and os.path.isdir(full):
            for r, ds, fs in os.walk(full):
                for f in fs: paths.add(os.path.relpath(os.path.join(r, f), IN).join(["in/", ""]))
        else:
            paths.add(p)
    def follow_list(lp, base_dir):   # a list or table file: files named in it, relative to its folder
        full = os.path.normpath(os.path.join(IN, os.path.relpath(base_dir, "in"), os.path.basename(lp))) if False else None
    for t in toks:
        if isinstance(t, str) and (t.startswith("in/") or t.startswith("panel/")):
            addtree(t)
    # tables and lists: the data sets they name
    extra = set()
    for p in list(paths):
        if p.startswith("in/") and os.path.isfile(os.path.join(IN, p[3:])) and (p.startswith("in/batch/") or p.startswith("in/lists/")):
            base = os.path.dirname(p)
            try: txt = open(os.path.join(IN, p[3:]), encoding="utf-8-sig").read()
            except Exception: continue
            cells = []
            if p.endswith("jobs.tsv"):
                for ln in txt.splitlines()[1:]:
                    for cell in ln.split("\t"):
                        cells += [x for x in cell.split(",") if x]
            else:
                cells = [x.strip() for x in txt.splitlines() if x.strip()]
            for cell in cells:
                cp = cell[1:] if cell.startswith("@") else cell
                n = os.path.normpath(os.path.join(base, cp))
                if n.startswith("in/") and os.path.isfile(os.path.join(IN, n[3:])): extra.add(n)
                if cell.startswith("@") and os.path.isfile(os.path.join(IN, n[3:])):
                    for l2 in open(os.path.join(IN, n[3:])).read().splitlines():
                        n2 = os.path.normpath(os.path.join(os.path.dirname(n), l2.strip()))
                        if l2.strip() and os.path.isfile(os.path.join(IN, n2[3:])): extra.add(n2)
    # data sets and panels of the pair runs
    for mode in ("exact", "default"):
        e = c[mode]
        if e and e.get("pairs"):
            for q in e["pairs"]:
                for k in ("src1", "src2"):
                    if q.get(k): paths.add(q[k])
                r = runs.get(q["run"]) if q.get("run") else None
                if r:
                    a = r["args"]
                    for i, t in enumerate(a):
                        if t == "--bfile":
                            for ext in (".bed", ".bim", ".fam"): paths.add(a[i + 1] + ext)
    paths |= extra
    out = {}
    for p in sorted(paths):
        h = hpath(p)
        if h: out[p] = h
    return out
for entry, c in zip(final, calls):
    entry["inputs"] = call_inputs(c)

# materialise the expected files of each call (batch .coloc), so that phase 2 can show the first difference
mat = f"{ROOT}/expected_calls"
shutil.rmtree(mat, ignore_errors=True)
for entry in final:
    for mode in ("exact", "default"):
        x = entry.get(mode)
        if not x: continue
        d = f"{mat}/{entry['id']}/{mode}"; os.makedirs(d, exist_ok=True)
        if x.get("type") == "batch":
            for name, f in x["files"].items():
                if "text" in f:
                    os.makedirs(os.path.dirname(f"{d}/{name}") or d, exist_ok=True); open(f"{d}/{name}", "w").write(f["text"])
                    del f["text"]
            json.dump(x, open(f"{d}/expect.json", "w"), indent=1, sort_keys=True)
        elif x.get("run") and x["run"] in M:
            json.dump({"source_run": x["run"], "folder": f"expected/main/{x['run']}"}, open(f"{d}/source.json", "w"))

# the manifest
man = {"set": "pwcoco_fast held-out set, phase 1", "calls": final,
       "inputs_note": "SHA-256 of every input file of each call; paths are relative to a working folder holding `in` (the inputs of this set) and `panel` (the public 1000 Genomes EUR panels)"}
txt = json.dumps(man, indent=1, sort_keys=True) + "\n"
open(f"{OUT}/manifest.json", "w").write(txt)
open(f"{OUT}/MANIFEST_SHA256.txt", "w").write(hashlib.sha256(txt.encode()).hexdigest() + "  manifest.json\n")
# global input hashes
allin = {}
for r, ds, fs in os.walk(IN):
    for f in fs:
        p = os.path.join(r, f); allin["in/" + os.path.relpath(p, IN)] = sha_file(p)
open(f"{OUT}/inputs_sha256.txt", "w").write("".join(f"{h}  {p}\n" for p, h in sorted(allin.items())))
# statistics
st = {"calls": len(final), "by_kind": collections.Counter(c["kind"] for c in calls), "runs": len(runs), "nonreproducible_runs": nonrep,
      "o2_identical": sum(o2same.values()), "o2_total": len(o2same),
      "thread_check_identical": sum(1 for t in thread_check if t[1]), "thread_check_total": len(thread_check),
      "thread_check_different": [t for t in thread_check if not t[1]][:20],
      "readme_total": len(readme_rows), "readme_equals_A": sum(1 for r in readme_rows if r["equals_build_A"]), "readme_matches_some_P": sum(1 for r in readme_rows if r["settings_matching"]),
      "readme_matches_no_P": [r["run"] for r in readme_rows if not r["settings_matching"]],
      "exits": collections.Counter(str(M[r]["exit"]) for r in runs if r in M),
      "issues": issues[:50]}
cpu = 0.0
for r in M.values():
    try:
        w, u, s, m = r["time_wall_user_sys_maxrsskb"].split(); cpu += float(u) + float(s)
    except Exception: pass
st["original_cpu_seconds_main"] = round(cpu, 1)
st["original_cpu_seconds_main_without_timeouts"] = round(sum(float(M[r]["time_wall_user_sys_maxrsskb"].split()[1]) + float(M[r]["time_wall_user_sys_maxrsskb"].split()[2]) for r in M if not M[r]["timeout"] and M[r]["time_wall_user_sys_maxrsskb"]), 1)
st["batch_pairs"] = sum(len(c["exact"]["pairs"]) for c in calls if c["kind"] == "batch" and c["exact"]["type"] == "batch")
st["exact_stop_calls"] = sum(1 for e in final if e["exact"].get("exact_stop_expected") or e["exact"].get("type") == "stop")
st["refuse_calls_exact"] = sum(1 for e in final if e["exact"].get("type") == "refuse")
st["o2_mismatch_not_timeout"] = [r for r in runs if not o2same[r] and not M[r]["timeout"]]
st["thread_dependent_runs"] = sorted(thread_dep)
st["excluded_calls"] = {e["id"]: e["excluded"][:60] for e in final if "excluded" in e}
st["calls_with_nonreproducible_original"] = [e["id"] for e in final if e["exact"].get("original_reproducible") is False]
json.dump(st, open(f"{OUT}/stats.json", "w"), indent=1, default=str)
json.dump(readme_rows, open(f"{OUT}/readme_build_vs_P.json", "w"), indent=1)
print(json.dumps(st, indent=1, default=str)[:6000])
print(open(f"{OUT}/MANIFEST_SHA256.txt").read())
