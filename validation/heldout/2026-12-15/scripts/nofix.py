"""Are the default mode's differences in result files explained by the corrections its Notes name?
For every two-file call where the original ran to the end (exit 0) and the default mode's result files differ from the original's:
run again with --no-fix <the noted numbers>; if the files are then still not the original's, find which un-noted corrections are needed.
   nofix.py     (HELD_ROOT, HELD_DATA, PW_BIN)"""
import os, sys, json, re, shutil, subprocess, hashlib
from concurrent.futures import ThreadPoolExecutor
ROOT, DATA, BIN = os.environ["HELD_ROOT"], os.environ["HELD_DATA"], os.environ["PW_BIN"]
man = [c for c in json.load(open(f"{ROOT}/manifest/manifest.json"))["calls"] if "excluded" not in c and c["kind"] == "two" and c["default"]["type"] == "run" and c["default"]["exit"] == 0]
ALL = [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 13, 16, 23]
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def is_log(k): return k.endswith(".txt") and "log" in os.path.basename(k)
def go(c, extra, tag):
    w = f"/tmp/nf/{c['id']}_{tag}"; shutil.rmtree(w, ignore_errors=True); os.makedirs(w)
    os.symlink(f"{ROOT}/in", f"{w}/in"); os.symlink(DATA, f"{w}/panel")
    for op in c["setup"]:
        if "copy" in op:
            s, d = op["copy"]; os.makedirs(os.path.dirname(os.path.join(w, d)) or w, exist_ok=True); shutil.copy(os.path.join(w, s), os.path.join(w, d))
        elif "mkdir" in op: os.makedirs(os.path.join(w, op["mkdir"]), exist_ok=True)
    before = {os.path.relpath(os.path.join(r, f), w): sha(os.path.join(r, f)) for r, ds, fs in os.walk(w) for f in fs if not os.path.islink(os.path.join(r, f))}
    pr = subprocess.run(["taskset", "-c", "0", BIN, *extra, *c["args"]], cwd=w, capture_output=True, timeout=300)
    files = {}
    for r, ds, fs in os.walk(w):
        ds[:] = [d for d in ds if not os.path.islink(os.path.join(r, d))]
        for f in fs:
            p = os.path.join(r, f)
            if os.path.islink(p): continue
            rel = os.path.relpath(p, w)
            if rel in before and before[rel] == sha(p): continue
            if not is_log(rel): files[rel] = sha(p)
    shutil.rmtree(w, ignore_errors=True)
    return pr.returncode, files, pr.stderr.decode("utf-8", "replace")
def one(c):
    want = {k: v for k, v in c["default"]["files"].items() if not is_log(k)}
    rc, files, err = go(c, [], "d")
    if rc != 0 or files == want: return None
    notes = sorted(set(int(x) for x in re.findall(r"Note: correction (\d+)", err)))
    rc2, f2, _ = go(c, ["--no-fix", ",".join(map(str, notes))] if notes else [], "n")
    if rc2 == 0 and f2 == want: return (c["id"], "explained by the noted corrections", notes, [])
    rc3, f3, _ = go(c, ["--no-fix", ",".join(map(str, ALL))], "a")
    if not (rc3 == 0 and f3 == want): return (c["id"], "not reproduced even with every correction off", notes, [k for k in set(want) | set(f3) if want.get(k) != f3.get(k)][:4])
    need = set(ALL)
    for k in sorted(need):
        t = need - {k}
        r4, f4, _ = go(c, ["--no-fix", ",".join(map(str, sorted(t)))], "m")
        if r4 == 0 and f4 == want: need = t
    return (c["id"], "NEEDS UN-NOTED corrections", notes, sorted(need - set(notes)))
if __name__ == "__main__":
    with ThreadPoolExecutor(8) as ex: res = [r for r in ex.map(one, man) if r]
    import collections
    print("calls with a difference in result files:", len(res), collections.Counter(r[1] for r in res))
    for r in res:
        if r[1] != "explained by the noted corrections": print(r)
    print("noted sets of the explained:", collections.Counter(tuple(r[2]) for r in res if r[1].startswith("explained")).most_common(12))
