#!/usr/bin/env python3
"""The README build's runs of the campaign against pwcoco_fast --exact-members.

    readme_port.py --binary BIN --inputs DIR --cases campaign/cases_pairs.tsv campaign/cases_sets.tsv \
                   --runs campaign/readme_members.tsv --manifest campaign/readme_members_manifest.tsv --out OUT.tsv

For each run of the original as its README builds it on the campaign (readme_members.tsv: case, build, thread
count and the settings CS1,CS2,V1,V2 of build P whose files it equals), the port is run as run_campaign.py runs the original
(scratch folder, link `in`, the case's options, --out res --log log --threads T) with `--exact --exact-members` set to the
first of those settings, and every file it writes (the log after run_campaign.py's normalisation) is compared with
the README build's (readme_members_manifest.tsv). Writes one row per run: case, build, threads, setting, identical
or differs, the files that differ. The rows of group `scoping` (earlier runs of the original outside the campaign's
case lists) are skipped here.
"""
import argparse
import csv
import hashlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_campaign  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--cases", nargs="+", required=True)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cases = {}
    for p in a.cases:
        for r in csv.DictReader(open(p), delimiter="\t"):
            cases[r["case"]] = r
    want = {}
    for r in csv.DictReader(open(a.manifest), delimiter="\t"):
        want.setdefault((r["case"], r["build"], r["threads"]), {})[r["file"]] = r["sha256"]
    runs = [r for r in list(csv.reader(open(a.runs), delimiter="\t"))[1:] if r[1] != "scoping"]
    same = 0
    with open(a.out, "w") as f:
        f.write("case\tbuild\tthreads\texact_members\tresult\tdiffers\n")
        for case, _group, build, threads, matches, _ in runs:
            setting = matches.split(";")[0]
            c = dict(cases[case])
            c["options"] = (c["options"] + " --exact --exact-members " + setting).strip()
            scratch, _cmd, status, _w, _ru, files = run_campaign.run_once(os.path.abspath(a.binary), c, os.path.abspath(a.inputs), int(threads), 900)
            shutil.rmtree(scratch)
            w = want[(case, build, threads)]
            got = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
            bad = sorted(k for k in set(w) | set(got) if w.get(k) != got.get(k))
            same += not bad
            f.write(f"{case}\t{build}\t{threads}\t{setting}\t{'differs' if bad else 'identical'}\t{','.join(bad)}\n")
    print(f"identical: {same}/{len(runs)}")


if __name__ == "__main__":
    main()
