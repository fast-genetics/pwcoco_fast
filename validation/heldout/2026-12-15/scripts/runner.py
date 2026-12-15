#!/usr/bin/env python3
"""Runs the original (a build in the pinned image) on a list of runs, in parallel, and records for each:
exit status, standard output and error, every file written, their SHA-256, the log without its time stamps.
   runner.py SPEC.json OUTROOT INDIR [DATADIR] [WORKERS]
SPEC: list of {"id", "exe", "args", "env", "setup", "timeout"}; exe is a path under /opt/pwcoco.
A run happens in a fresh folder with `in` (the inputs) and `panel` (the public data) as links."""
import os, sys, json, re, shutil, subprocess, hashlib, time, resource, signal
from concurrent.futures import ThreadPoolExecutor

SPEC, OUTROOT, INDIR = sys.argv[1:4]
DATADIR = sys.argv[4]
WORKERS = int(sys.argv[5]) if len(sys.argv) > 5 else os.cpu_count()
TS = re.compile(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+\] ")
ANSI = re.compile(r"\x1b\[[0-9;]*m")

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()

def norm(text, ansi=False):
    out = []
    for line in text.split("\n"):
        if ansi:
            line = ANSI.sub("", line)
        line = TS.sub("", line)
        if "Analysis finished. Computational time" in line:
            continue
        out.append(line)
    return "\n".join(out)

def one(job):
    rid = job["id"]
    try:
        old = json.load(open(f"{OUTROOT}/{rid}/result.json"))
        if old["exit"] != 130 and (old["exit"] != 137 or old["timeout"]):   # 130: a run cut by an interrupted job
            return rid, old["exit"], 0.0
    except Exception:
        pass
    w = f"/tmp/w/{rid}"
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w)
    os.symlink(INDIR, f"{w}/in"); os.symlink(DATADIR, f"{w}/panel")
    for op in job.get("setup", []):
        if "copy" in op:
            src, dst = op["copy"]
            os.makedirs(os.path.dirname(os.path.join(w, dst)) or w, exist_ok=True)
            if os.path.isdir(os.path.join(w, src)):
                shutil.copytree(os.path.join(w, src), os.path.join(w, dst), symlinks=True)
            else:
                shutil.copy(os.path.join(w, src), os.path.join(w, dst))
        elif "mkdir" in op:
            os.makedirs(os.path.join(w, op["mkdir"]), exist_ok=True)
    before = {}
    for root, ds, fs in os.walk(w, followlinks=False):
        for f in fs:
            p = os.path.join(root, f)
            if not os.path.islink(p):
                before[os.path.relpath(p, w)] = sha(p)
    env = {**os.environ, "LC_ALL": "C.UTF-8", **job.get("env", {})}
    t0 = time.time()
    try:
        tf = f"/tmp/w/{rid}.time"
        pr = subprocess.Popen(["/usr/bin/time", "-f", "%e %U %S %M", "-o", tf, job["exe"], *job["args"]], cwd=w, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
        try:
            so, se = pr.communicate(timeout=job.get("timeout", 3000))
            to = False
        except subprocess.TimeoutExpired:
            os.killpg(pr.pid, 9); so, se = pr.communicate(); to = True
        rc = pr.returncode
    except Exception as e:
        so, se, rc, to = b"", str(e).encode(), 127, False
    wall = time.time() - t0
    exit_code = 128 - rc if rc is not None and rc < 0 else rc
    od = f"{OUTROOT}/{rid}"
    shutil.rmtree(od, ignore_errors=True)
    os.makedirs(od + "/files")
    files = {}
    for root, ds, fs in os.walk(w, followlinks=False):
        ds[:] = [d for d in ds if not os.path.islink(os.path.join(root, d))]
        for f in fs:
            p = os.path.join(root, f)
            if os.path.islink(p):
                continue
            rel = os.path.relpath(p, w)
            h = sha(p)
            if rel in before and before[rel] == h and not job.get("keep_unchanged"):
                continue
            files[rel] = {"sha256": h, "size": os.path.getsize(p)}
            dst = f"{od}/files/{rel}"
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if rel.endswith(".txt") and ("log" in os.path.basename(rel)):
                open(dst + ".norm", "w").write(norm(open(p, errors="replace").read()))
                files[rel + ".norm"] = {"sha256": hashlib.sha256(open(dst + ".norm", "rb").read()).hexdigest(), "size": os.path.getsize(dst + ".norm")}
            shutil.copy(p, dst)
    sot = so.decode("utf-8", "replace")
    open(od + "/stdout.txt", "w").write(sot)
    open(od + "/stdout.norm.txt", "w").write(norm(sot, ansi=True))
    open(od + "/stderr.txt", "wb").write(se)
    res = {"id": rid, "exe": job["exe"], "args": job["args"], "exit": exit_code, "timeout": to, "wall_s": round(wall, 2), "time_wall_user_sys_maxrsskb": (open(tf).read().strip().splitlines() or [""])[-1] if os.path.exists(tf) else "",
           "stdout_norm_sha256": hashlib.sha256(open(od + "/stdout.norm.txt", "rb").read()).hexdigest(),
           "stderr_sha256": hashlib.sha256(se).hexdigest(), "files": files}
    json.dump(res, open(od + "/result.json", "w"), indent=1, sort_keys=True)
    shutil.rmtree(w, ignore_errors=True)
    return rid, exit_code, wall

if __name__ == "__main__":
    jobs = json.load(open(SPEC))
    os.makedirs(OUTROOT, exist_ok=True)
    cpu0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as ex:
        for rid, rc, wall in ex.map(one, jobs):
            print(f"{rid}\t{rc}\t{wall:.1f}", flush=True)
    cpu1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(f"TOTAL wall {time.time() - t0:.0f} s, children user {cpu1.ru_utime - cpu0.ru_utime:.0f} s sys {cpu1.ru_stime - cpu0.ru_stime:.0f} s, runs {len(jobs)}")
