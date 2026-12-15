"""Overlap of the set with the port's own key: input files identical by SHA-256, and calls whose option signature appears in the key."""
import os, json, hashlib, csv, re, collections, sys
ROOT = os.environ["HELD_ROOT"]
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()
theirs = {}
for r, ds, fs in os.walk(f"{ROOT}/portkey/data"):
    for f in fs:
        theirs[sha(os.path.join(r, f))] = os.path.join(r, f)
mine = {}
for line in open(f"{ROOT}/manifest/inputs_sha256.txt"):
    h, p = line.rstrip("\n").split("  ", 1); mine[p] = h
common = {p: theirs[h] for p, h in mine.items() if h in theirs}
print("their input files", len(theirs), "my input files", len(mine), "identical by content", len(common))
print(sorted(common.items())[:20])
man = json.load(open(f"{ROOT}/manifest/manifest.json"))["calls"]
inc = [c for c in man if "excluded" not in c]
common_names = set(common)
n_all_common = 0
for c in inc:
    ins = [p for p in c["inputs"] if not p.endswith((".bed", ".bim", ".fam"))]
    if ins and all(p in common_names for p in ins) and not any(p.endswith((".bed", ".bim", ".fam")) for p in c["inputs"]): n_all_common += 1
print("calls whose every input is in their data:", n_all_common)
# signature of options (without files, out, log)
SKIP = {"--bfile", "--sum_stats1", "--sum_stats2", "--phen1_file", "--phen2_file", "--out", "--log", "--pve_file1", "--pve_file2", "--sum_stats1_list", "--sum_stats2_list", "--batch"}
def sig(args):
    s, i = [], 0
    while i < len(args):
        a = args[i]
        if a in SKIP: i += 2; continue
        s.append(a); i += 1
    return tuple(s)
their_sigs = collections.Counter()
for row in csv.reader(open(f"{ROOT}/portkey/cases.tsv"), delimiter="\t"):
    if row and not row[0].startswith("#") and len(row) > 2:
        their_sigs[sig(row[2].split())] += 1
n = sum(1 for c in inc if c["kind"] == "two" and sig(c["args"]) in their_sigs)
print("two-file calls of the set whose option list (values included) occurs in their key, with other data:", n, "of", sum(1 for c in inc if c["kind"] == "two"))
print("their cases:", sum(their_sigs.values()), "with", len(their_sigs), "distinct option lists")
# classes of hard input: names of their input files
print(sorted(set(re.sub(r"_.*", "", os.path.basename(p)) for p in theirs.values()))[:40])
