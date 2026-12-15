"""Does the original (build A) read undefined memory on a call? valgrind on the run; prints the first error of each.
   vg.py CALLID...   (HELD_ROOT, HELD_DATA)"""
import os, sys, json, subprocess, shutil, re
from concurrent.futures import ThreadPoolExecutor
ROOT, DATA = os.environ["HELD_ROOT"], os.environ["HELD_DATA"]
runs = json.load(open(f"{ROOT}/plan/runs.json")); calls = {c["id"]: c for c in json.load(open(f"{ROOT}/plan/calls.json"))}
def one(cid):
    c = calls[cid]; rid = (c["exact"] or {}).get("run")
    r = runs[rid]; w = f"/tmp/vg/{cid}"
    shutil.rmtree(w, ignore_errors=True); os.makedirs(w)
    os.symlink(f"{ROOT}/in", f"{w}/in"); os.symlink(DATA, f"{w}/panel")
    for op in r["setup"]:
        if "copy" in op:
            s, d = op["copy"]; os.makedirs(os.path.dirname(os.path.join(w, d)) or w, exist_ok=True); shutil.copy(os.path.join(w, s), os.path.join(w, d))
        elif "mkdir" in op: os.makedirs(os.path.join(w, op["mkdir"]), exist_ok=True)
    try:
        subprocess.run(["valgrind", "-q", "--error-limit=no", "--log-file=vg.log", r["exe"], *r["args"]], cwd=w, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900, env={**os.environ, "OMP_NUM_THREADS": "1"})
    except subprocess.TimeoutExpired:
        return cid, "timeout", ""
    t = open(f"{w}/vg.log", errors="replace").read() if os.path.exists(f"{w}/vg.log") else ""
    n_un = len(re.findall(r"uninitialised", t)); n_inv = len(re.findall(r"Invalid (read|write)", t))
    first = ""
    m = re.search(r"==\d+== (Conditional jump.*|Use of uninit.*|Invalid .*)\n((?:==\d+==\s+(?:at|by) .*\n){1,3})", t)
    if m: first = m.group(1) + " | " + " / ".join(x.split(": ", 1)[-1][:70] for x in m.group(2).strip().split("\n"))
    return cid, f"uninit={n_un} invalid={n_inv}", first
if __name__ == "__main__":
    ids = sys.argv[1:]
    if ids and ids[0] == "--sample":
        import random
        man = json.load(open(f"{ROOT}/manifest/manifest.json"))["calls"]; n = int(ids[1]); ids = ids[2:]
        pool = []
        for c in man:
            e = c["exact"]
            if "excluded" in c or c["kind"] != "two" or e["type"] != "run" or e["exit"] != 0 or c["id"] in ids: continue
            try: wall = json.load(open(f"{ROOT}/expected/main/{e['run']}/result.json"))["wall_s"]
            except Exception: continue
            if wall < 1.5 and any(k.endswith(".included") for k in e["files"]): pool.append(c["id"])
        ids = ids + random.Random(5).sample(pool, n)
    with ThreadPoolExecutor(8) as ex:
        for cid, st, first in ex.map(one, ids):
            print(cid, calls[cid]["tag"][:50], "|", st, "|", first[:300], flush=True)
