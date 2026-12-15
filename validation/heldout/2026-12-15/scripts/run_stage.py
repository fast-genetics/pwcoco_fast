#!/usr/bin/env python3
"""run_stage.py STAGE : makes the spec of a stage of the original's runs and runs it (runner.py).
stages: main (every run, build A), again (every run a second time), o2 (every run, build A -O2),
        threads (sample of runs at two other --threads values), readme (README build and the 16 settings of build P on a sample)"""
import json, os, random, subprocess, sys, copy
STAGE = sys.argv[1]
ROOT = os.environ["HELD_ROOT"]   # the work area: in/, plan/, expected/
DATA = os.environ["HELD_DATA"]    # the public data
runs = json.load(open(f"{ROOT}/plan/runs.json"))
calls = json.load(open(f"{ROOT}/plan/calls.json"))
R = random.Random(424242)
spec = []
out = f"{ROOT}/expected/{STAGE}"
env = {"OMP_WAIT_POLICY": "PASSIVE"}
if STAGE in ("main", "again"):
    for r in runs.values():
        j = copy.deepcopy(r); j["env"] = {**j["env"], **env}; j["timeout"] = 150; spec.append(j)
elif STAGE == "o2":
    for r in runs.values():
        j = copy.deepcopy(r); j["exe"] = r["exe"].replace("pwcoco_A", "pwcoco_A_O2"); j["env"] = {**j["env"], **env}; j["timeout"] = 150; spec.append(j)
elif STAGE == "threads":
    ids = [c["exact"]["run"] for c in calls if c["kind"] == "two" and c["exact"]["type"] == "run"]
    for rid in R.sample(sorted(set(ids)), 120):
        for t in ("1", "4"):
            j = copy.deepcopy(runs[rid]); a = j["args"]
            if "--threads" in a:
                a[a.index("--threads") + 1] = t
            else:
                a += ["--threads", t]
            j["id"] = f"{rid}_th{t}"; j["env"] = {**j["env"], **env}; j["timeout"] = 150; spec.append(j)
elif STAGE == "readme":
    ids = [c["exact"]["run"] for c in calls if c["kind"] == "two" and c["exact"]["type"] == "run"]
    for rid in R.sample(sorted(set(ids)), 80):
        j = copy.deepcopy(runs[rid]); j["exe"] = "/opt/pwcoco/pwcoco"; j["id"] = f"{rid}_readme"; j["env"] = dict(env); j["timeout"] = 150; spec.append(j)
        for k in range(16):
            bits = [(k >> 3) & 1, (k >> 2) & 1, (k >> 1) & 1, k & 1]
            j = copy.deepcopy(runs[rid]); j["exe"] = "/opt/pwcoco/pwcoco_P_O2"; j["id"] = f"{rid}_P{bits[0]}{bits[1]}{bits[2]}{bits[3]}"
            j["env"] = {**env, "PW_CS1": str(bits[0]), "PW_CS2": str(bits[1]), "PW_V1": str(bits[2]), "PW_V2": str(bits[3])}; j["timeout"] = 150; spec.append(j)
json.dump(spec, open(f"/tmp/spec_{STAGE}.json", "w"))
print(STAGE, len(spec), "runs", flush=True)
subprocess.run([sys.executable, "scripts/runner.py", f"/tmp/spec_{STAGE}.json", out, f"{ROOT}/in", DATA, os.environ.get("WORKERS", "16")], check=True)

open(f"{out}/DONE", "w").write("done\n")
