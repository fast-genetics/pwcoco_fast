"""What phase 1 saw of the original itself: -O2 vs -O0 differences, runs that differ between two runs, the thread-dependent run."""
import os, json
ROOT = os.environ["HELD_ROOT"]; E = f"{ROOT}/expected"
def res(stage, rid):
    try: return json.load(open(f"{E}/{stage}/{rid}/result.json"))
    except Exception: return None
def show(rid, a, b, an, bn):
    ra, rb = res(a, rid), res(b, rid)
    print("==", rid, " ".join(ra["args"])[:260]); print("   exit", an, ra["exit"], bn, rb["exit"], "timeout", ra["timeout"], rb["timeout"])
    fa, fb = ra["files"], rb["files"]
    for k in sorted(set(fa) | set(fb)):
        if k.endswith(".norm"): continue
        if k not in fa or k not in fb: print("   file only in one:", k, "in", an if k in fa else bn)
        elif fa[k]["sha256"] != fb[k]["sha256"] and not (k.endswith(".txt") and "log" in k):
            pa, pb = f"{E}/{a}/{rid}/files/{k}", f"{E}/{b}/{rid}/files/{k}"
            x, y = open(pa, "rb").read(), open(pb, "rb").read(); i = 0
            while i < min(len(x), len(y)) and x[i] == y[i]: i += 1
            print(f"   {k}: first difference at byte {i}, line {x[:i].count(10) + 1}: {x[max(0,i-30):i+40]!r} vs {y[max(0,i-30):i+40]!r}")
    for k in ("log.txt", "pwcoco_log.txt"):
        pa, pb = f"{E}/{a}/{rid}/files/{k}.norm", f"{E}/{b}/{rid}/files/{k}.norm"
        if os.path.exists(pa) and os.path.exists(pb):
            x, y = open(pa).read().split("\n"), open(pb).read().split("\n")
            d = [(i, p, q) for i, (p, q) in enumerate(zip(x, y)) if p != q][:2]
            if d or len(x) != len(y): print("   log lines", len(x), len(y), d)
    sa, sb = open(f"{E}/{a}/{rid}/stdout.norm.txt", errors="replace").read(), open(f"{E}/{b}/{rid}/stdout.norm.txt", errors="replace").read()
    if sa != sb: print("   stdout differs: sizes", len(sa), len(sb))
    print("   stderr", repr(open(f"{E}/{a}/{rid}/stderr.txt", errors="replace").read()[:160]), "|", repr(open(f"{E}/{b}/{rid}/stderr.txt", errors="replace").read()[:160]))
for rid in ["r208c504eea", "rc3eb138494", "rcb4e441793", "rce60dc62d3", "rdd8d18029f"]: show(rid, "main", "o2", "O0", "O2")
for rid in ["r85dc244813", "r78066e1061"]: show(rid, "main", "again", "run1", "run2")
show("r059bac00b3", "main", "threads", "8thr", "1thr") if res("threads", "r059bac00b3") else show("r059bac00b3", "main", "again", "run1", "run2")
r = res("threads", "r059bac00b3_th1")
print("th1:", r["exit"] if r else None, "th4:", (res("threads", "r059bac00b3_th4") or {}).get("exit"), "default-thread main exit", res("main", "r059bac00b3")["exit"])
print(open(f"{E}/main/r059bac00b3/stderr.txt", errors="replace").read()[:300])
print(" ".join(res("main", "r059bac00b3")["args"]))
