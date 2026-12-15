"""Classes of difference between the default mode's log and the original's, over all two-file calls (reads the saved outputs)."""
import json, os, re, difflib, collections, sys
ROOT, V = os.environ["HELD_ROOT"], sys.argv[1]            # V: the verdict folder of the run, e.g. .../verdict/default_t1
man = {c["id"]: c for c in json.load(open(f"{ROOT}/manifest/manifest.json"))["calls"]}
res = json.load(open(f"{V}/verdict.json"))["results"]
pat = lambda s: re.sub(r"[0-9]+(\.[0-9]+)?(e[-+]?[0-9]+)?", "N", s)
cls = collections.Counter(); ex = {}; callcls = collections.defaultdict(set)
notes = collections.Counter(); nonote_calls = []
for r in res:
    c = man[r["id"]]; e = c["default"]
    if e["type"] != "run": continue
    log = next((k for k in e["files"] if k.endswith(".txt") and "log" in os.path.basename(k)), None)
    if not log: continue
    a = open(f"{ROOT}/expected/main/{e['run']}/files/{log}.norm", errors="replace").read().split("\n")
    p = f"{V}/{r['id']}/files/{log}.norm"
    if not os.path.exists(p): continue
    b = open(p, errors="replace").read().split("\n")
    nums = set(re.findall(r"Note: correction (\d+)", r["stderr"]))
    for n in nums: notes[n] += 1
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal": continue
        key = (op, " | ".join(pat(x)[:90] for x in a[i1:i2][:2]), " | ".join(pat(x)[:90] for x in b[j1:j2][:2]))
        cls[key] += 1; ex.setdefault(key, (r["id"], sorted(nums)))
        callcls[r["id"]].add(key)
    if not nums and any(op != "equal" for op, *_ in sm.get_opcodes()): nonote_calls.append(r["id"])
print("calls with Note, by correction:", dict(notes))
print("two-file calls with a log difference and no Note:", len(nonote_calls))
for k, v in cls.most_common(40):
    print(v, k[0], "|", k[1], "=>", k[2], "| e.g.", ex[k])
