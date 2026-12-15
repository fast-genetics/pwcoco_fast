#!/usr/bin/env python3
"""Phase 2, section 4: runs the tool under review on every call of the set and compares with the manifest.
   verdict.py RUNID MODE THREADS [--batch-only]
   MODE: exact | default.  THREADS: 1 (every call, one core each) or 8 (batch calls only, --threads 8, eight cores).
Needs HELD_ROOT (inputs, plan, manifest, expected), HELD_DATA (public data), PW_BIN (the binary), HELD_OUT (where results go)."""
import os, sys, json, re, shutil, subprocess, hashlib, time, queue, threading
from concurrent.futures import ThreadPoolExecutor

RUNID, MODE, TH = sys.argv[1], sys.argv[2], int(sys.argv[3])
BATCH_ONLY = "--batch-only" in sys.argv
ROOT, DATA, BIN, OUTD = os.environ["HELD_ROOT"], os.environ["HELD_DATA"], os.environ["PW_BIN"], os.environ["HELD_OUT"]
TS = re.compile(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+\] "); ANSI = re.compile(r"\x1b\[[0-9;]*m")
TAMPER = os.environ.get("TAMPER_CALL")            # show that the comparison can fail: one byte of one expected output is changed
man = json.load(open(f"{ROOT}/manifest/manifest.json"))["calls"]
plan = {c["id"]: c for c in json.load(open(f"{ROOT}/plan/calls.json"))}
calls = [c for c in man if "excluded" not in c and (not BATCH_ONLY or c["kind"] == "batch")]

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()
def norm(text, ansi=False):
    out = []
    for line in text.split("\n"):
        if ansi: line = ANSI.sub("", line)
        line = TS.sub("", line)
        if "Analysis finished. Computational time" in line: continue
        out.append(line)
    return "\n".join(out)
def is_log(k): return k.endswith(".txt") and "log" in os.path.basename(k)

slots = queue.Queue()
for i in range(int(os.environ.get("SLOTS", "8"))): slots.put(i)

def run_call(c):
    cid = c["id"]; w = f"/tmp/v/{RUNID}/{cid}"
    shutil.rmtree(w, ignore_errors=True); os.makedirs(w)
    os.symlink(f"{ROOT}/in", f"{w}/in"); os.symlink(DATA, f"{w}/panel")
    for op in c["setup"]:
        if "copy" in op:
            s, d = op["copy"]; os.makedirs(os.path.dirname(os.path.join(w, d)) or w, exist_ok=True)
            (shutil.copytree if os.path.isdir(os.path.join(w, s)) else shutil.copy)(os.path.join(w, s), os.path.join(w, d))
        elif "mkdir" in op: os.makedirs(os.path.join(w, op["mkdir"]), exist_ok=True)
    before = {}
    for r, ds, fs in os.walk(w):
        for f in fs:
            p = os.path.join(r, f)
            if not os.path.islink(p): before[os.path.relpath(p, w)] = sha(p)
    args = list(c["args"])
    if TH == 8:
        if "--threads" in args: args[args.index("--threads") + 1] = "8"
        else: args += ["--threads", "8"]
    elif c["kind"] == "batch" and TH == 1:
        if "--threads" in args: args[args.index("--threads") + 1] = "1"
        else: args += ["--threads", "1"]
    cmd = ([BIN, "--exact"] if MODE == "exact" else [BIN]) + args
    slot = slots.get()
    try:
        cpus = str(slot) if TH == 1 else "0-7"
        t0 = time.time()
        pr = subprocess.Popen(["taskset", "-c", cpus] + cmd, cwd=w, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, env={**os.environ, "LC_ALL": "C.UTF-8"})
        try: so, se = pr.communicate(timeout=300); to = False
        except subprocess.TimeoutExpired:
            os.killpg(pr.pid, 9); so, se = pr.communicate(); to = True
        wall = time.time() - t0
    finally:
        slots.put(slot)
    rc = pr.returncode; rc = 128 - rc if rc < 0 else rc
    files = {}; keep = f"{OUTD}/{RUNID}/{cid}"
    os.makedirs(keep, exist_ok=True)
    for r, ds, fs in os.walk(w):
        ds[:] = [d for d in ds if not os.path.islink(os.path.join(r, d))]
        for f in fs:
            p = os.path.join(r, f)
            if os.path.islink(p): continue
            rel = os.path.relpath(p, w); h = sha(p)
            if rel in before and before[rel] == h: continue
            if is_log(rel):
                t = norm(open(p, errors="replace").read()); h = hashlib.sha256(t.encode("utf-8", "surrogateescape")).hexdigest()
                dst = f"{keep}/files/{rel}.norm"; os.makedirs(os.path.dirname(dst), exist_ok=True); open(dst, "w").write(t)
            else:
                dst = f"{keep}/files/{rel}"; os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.getsize(p) < 3_000_000: shutil.copy(p, dst)
            files[rel] = h
    sot = norm(so.decode("utf-8", "replace"), ansi=True)
    open(f"{keep}/stdout.norm.txt", "w").write(sot); open(f"{keep}/stderr.txt", "wb").write(se)
    shutil.rmtree(w, ignore_errors=True)
    return {"id": cid, "exit": rc, "timeout": to, "wall": round(wall, 2), "stdout_norm_sha256": hashlib.sha256(sot.encode("utf-8", "surrogateescape")).hexdigest(),
            "stderr": se.decode("utf-8", "replace")[:3000], "stderr_empty": len(se) == 0, "files": files}

# ------------------------------------------------------------------ comparison
def first_diff(a, b):
    n = min(len(a), len(b)); i = 0
    while i < n and a[i] == b[i]: i += 1
    line = a[:i].count(b"\n") + 1
    return f"byte {i}, line {line}: expected {a[max(0, i - 20):i + 40]!r} got {b[max(0, i - 20):i + 40]!r}" + ("" if len(a) != len(b) or i < n else "") + f" (sizes {len(a)} / {len(b)})"
def exp_path(cid, mode, name, e):
    """where the original's bytes of an expected file are, if they are kept"""
    if e.get("type") == "run" or e.get("type") == "folder_exact":
        p = f"{ROOT}/expected/main/{e['run']}/files/{name}"
        return p + (".norm" if is_log(name) else "")
    pc = plan[cid][mode]
    if pc and pc.get("pairs"):
        for q in pc["pairs"]:
            if q.get("run") and name.startswith(q["out_rel"] + "."):
                p = f"{ROOT}/expected/main/{q['run']}/files/res." + name[len(q["out_rel"]) + 1:]
                if os.path.exists(p): return p
    p = f"{ROOT}/expected_calls/{cid}/{mode}/{name}"
    return p if os.path.exists(p) else None
def coloc_sorted(path):
    t = open(path, errors="replace").read().split("\n"); return hashlib.sha256(("\n".join([t[0]] + sorted(t[1:]))).encode()).hexdigest()

def compare(c, r, mode):
    """returns (status, [differences]) ; status: identical | allowed | violation | stop_ok"""
    cid = c["id"]; e = c[mode]; d = []
    se = r["stderr"]
    note = "Note:" in se; err = "pwcoco_fast: error:" in se
    typ = e["type"]
    if r["timeout"]: return "violation", ["tool did not finish in 300 s"]
    stop_expected = e.get("exact_stop_expected") or typ == "stop"
    if mode == "exact" and stop_expected:
        if r["exit"] == 3 and not r["stderr_empty"]: return "stop_ok", []
        return "violation", [f"expected a stop (exit 3 with a message), got exit {r['exit']}, stderr {'empty' if r['stderr_empty'] else 'not empty'}"]
    if typ == "refuse":
        bad = [k for k in r["files"] if k.endswith(".coloc") or k.endswith(".coloc.part")]
        if r["exit"] == e["exit"] and not bad: return "identical", []
        return "violation", [f"expected refusal (exit {e['exit']}, nothing written), got exit {r['exit']}, files {sorted(r['files'])[:4]}"]
    if mode == "default" and e.get("exact_stop_expected"):
        # the original crashed: the default mode may stop with an error or go on with a Note
        if (r["exit"] != 0 and err) or (r["exit"] == 0 and note): return "allowed", [f"original crashed (exit {e['exit']}); default: exit {r['exit']}, {'Note' if note else 'error'}"]
        return "violation", [f"original crashed; default mode exit {r['exit']} without an error or a Note"]
    exp_exit = e.get("exit"); allowed_exit = e.get("exit_allowed")
    if exp_exit is not None and r["exit"] != exp_exit and not (allowed_exit and r["exit"] in allowed_exit): d.append(f"exit: expected {exp_exit}, got {r['exit']}")
    if allowed_exit and e.get("exit") is None and r["exit"] not in allowed_exit: d.append(f"exit: expected one of {allowed_exit}, got {r['exit']}")
    if typ == "run":
        if e["stdout_norm_sha256"] != r["stdout_norm_sha256"]:
            p = f"{ROOT}/expected/main/{e['run']}/stdout.norm.txt"; q = f"{OUTD}/{RUNID}/{cid}/stdout.norm.txt"
            d.append("stdout: " + first_diff(open(p, "rb").read(), open(q, "rb").read()))
        if e["stderr_empty"] != r["stderr_empty"]: d.append(f"stderr empty: expected {e['stderr_empty']}, got {r['stderr_empty']}")
        exp_files = dict(e["files"])
    else:
        exp_files = {k: (v["sha256"] if isinstance(v, dict) else v) for k, v in e["files"].items()}
    got = {k: v for k, v in r["files"].items() if not (typ in ("batch", "folder_exact") and (k.endswith(".batch.tsv") or is_log(k)))}
    if typ in ("batch", "folder_exact"):
        exp_files = {k: v for k, v in exp_files.items() if not is_log(k)}
    if typ == "folder_exact":
        for k in list(got):
            if k.endswith(".coloc"):
                got[k] = coloc_sorted(f"{OUTD}/{RUNID}/{cid}/files/{k}") if os.path.exists(f"{OUTD}/{RUNID}/{cid}/files/{k}") else got[k]
        for k in list(exp_files):
            if k.endswith(".coloc") and os.path.exists(f"{ROOT}/expected/main/{e['run']}/files/{k}"): exp_files[k] = coloc_sorted(f"{ROOT}/expected/main/{e['run']}/files/{k}")
    for k in sorted(set(exp_files) | set(got)):
        if k not in got: d.append(f"missing file {k}")
        elif k not in exp_files: d.append(f"extra file {k}")
        elif exp_files[k] != got[k]:
            ep = exp_path(cid, mode, k, e); gp = f"{OUTD}/{RUNID}/{cid}/files/{k}" + (".norm" if is_log(k) else "")
            fd = ""
            if ep and os.path.exists(ep) and os.path.exists(gp): fd = first_diff(open(ep, "rb").read(), open(gp, "rb").read())
            d.append(f"file {k}: sha differs {fd}")
    if typ == "batch" and e.get("jobs") is not None and r["exit"] != 2:
        bt = f"{OUTD}/{RUNID}/{cid}/files/res.batch.tsv"
        if os.path.exists(bt):
            L = open(bt).read().split("\n"); H = L[0].split("\t"); rows = [x.split("\t") for x in L[1:] if x]
            ist, irw = H.index("status"), H.index("rows")
            for j, x in zip(e["jobs"], rows):
                if x[ist] != j["status"] or (j["status"] == "ok" and x[irw] != str(j["rows"])): d.append(f"batch.tsv job {j['job']}: expected {j['status']}/{j.get('rows')}, got {x[ist]}/{x[irw]}")
            if len(rows) != len(e["jobs"]): d.append(f"batch.tsv: {len(rows)} jobs, expected {len(e['jobs'])}")
        elif e["jobs"]: d.append("no batch.tsv")
    if not d:
        return "identical", (["Note present though identical"] if note and mode == "default" else [])
    if mode == "exact": return "violation", d
    onlyexit = all(x.startswith("exit") for x in d)
    if (note and not all(x.startswith("exit") for x in d)) or (err and r["exit"] in (2, 4, 5, 6, 7)) or (note and onlyexit):
        return "allowed", d
    return "violation", d

if __name__ == "__main__":
    os.makedirs(f"{OUTD}/{RUNID}", exist_ok=True)
    workers = int(os.environ.get("SLOTS", "8")) if TH == 1 else 1
    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex: results = list(ex.map(run_call, calls))
    summary = {"run": RUNID, "mode": MODE, "threads": TH, "calls": len(calls), "wall_s": round(time.time() - t0)}
    stat = {}; diffs = []
    for c, r in zip(calls, results):
        st, d = compare(c, r, MODE)
        stat[st] = stat.get(st, 0) + 1
        if st in ("violation", "allowed") or d: diffs.append({"id": c["id"], "kind": c["kind"], "tag": c["tag"], "status": st, "exit": r["exit"], "diff": d[:6], "stderr": r["stderr"][:400], "args": c["args"]})
    summary["status"] = stat
    summary["note_though_identical"] = sum(1 for x in diffs if x["status"] == "identical")
    json.dump({"summary": summary, "diffs": diffs, "results": results}, open(f"{OUTD}/{RUNID}/verdict.json", "w"), indent=0)
    print(json.dumps(summary))
    if TAMPER:
        # the comparison can fail: change one byte of the expected output of one call and compare again
        c = next(x for x in calls if x["id"] == TAMPER); r = next(x for x in results if x["id"] == TAMPER)
        e = c[MODE]
        k = next(iter(e["files"])); v = e["files"][k]
        if isinstance(v, dict): v["sha256"] = ("0" if v["sha256"][0] != "0" else "1") + v["sha256"][1:]
        else: e["files"][k] = ("0" if v[0] != "0" else "1") + v[1:]
        print("TAMPERED", TAMPER, k, "->", compare(c, r, MODE))

    P = os.environ.get("PERSIST")
    if P:
        os.makedirs(f"{P}/{RUNID}", exist_ok=True)
        shutil.copy(f"{OUTD}/{RUNID}/verdict.json", f"{P}/{RUNID}/verdict.json")
        for x in diffs:
            if x["status"] != "identical" or True:
                shutil.copytree(f"{OUTD}/{RUNID}/{x['id']}", f"{P}/{RUNID}/{x['id']}", dirs_exist_ok=True)
