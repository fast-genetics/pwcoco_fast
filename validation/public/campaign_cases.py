#!/usr/bin/env python3
"""Write the case lists of the public campaign (the input of run_campaign.py).

    campaign_cases.py INPUTS_DIR OUT_DIR [--seed 20261214] [--readme-sample 60] [--o0-threads8-sample 30] [--set-sample 5]

INPUTS_DIR holds what make_inputs.py wrote for select_pairs.py's pairs.tsv (INPUTS_DIR/campaign/<pair>/{gwas,eqtl}.txt,
INPUTS_DIR/panels/<window>.*) and, if make_sets.py ran, INPUTS_DIR/sets/. Writes OUT_DIR/cases_pairs.tsv and
OUT_DIR/cases_sets.tsv.

Pairs (group "pairs"): options "--out_cond"; runs: build A (the reference: its outputs are the key), build A with -O2
(its outputs must be the same; its time is the -O2 time), all at --threads 1; on a seeded sample of --readme-sample
pairs also the README build at 1 thread (time, and whether it gives the same files), and on a seeded sample of
--o0-threads8-sample pairs build A at 8 threads (must give the same files). The README build is timed on a sample
because all of them at -O0 take hours.
Sets (group = the region): no extra options; runs: build A with -O2 (the reference), at 1 thread; on a seeded sample of
--set-sample datasets per region also build A (-O0) and the README build at 1 thread.
"""
import argparse
import csv
import os
import random


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--readme-sample", type=int, default=60)
    ap.add_argument("--o0-threads8-sample", type=int, default=30)
    ap.add_argument("--set-sample", type=int, default=5)
    ap.add_argument("--times", default=None, help="times.tsv of summarise.py: also write cases_retime.tsv (the cases whose first run was not on AMD Zen 3, as first run) and cases_t8.tsv (build A at 1 and 8 threads, for the sampled cases)")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)
    head = "case\tgroup\tpanel\tsum_stats1\tsum_stats2\toptions\truns\n"

    camp = os.path.join(a.inputs, "campaign")
    pairs = sorted(d for d in os.listdir(camp) if os.path.exists(os.path.join(camp, d, "pair.txt")))
    readme = set(rng.sample(pairs, min(a.readme_sample, len(pairs))))
    t8 = set(rng.sample(pairs, min(a.o0_threads8_sample, len(pairs))))
    with open(os.path.join(a.out, "cases_pairs.tsv"), "w") as f:
        f.write(head)
        for p in pairs:
            win = open(os.path.join(camp, p, "pair.txt")).read().rstrip("\n").split("\t")[6]
            runs = ["pwcoco_A:1:keep", "pwcoco_A_O2:1"]
            if p in readme:
                runs.append("pwcoco:1")
            if p in t8:
                runs.append("pwcoco_A:8")
            f.write("\t".join([p, "pairs", f"panels/{win}", f"campaign/{p}/gwas.txt", f"campaign/{p}/eqtl.txt", "--out_cond", ",".join(runs)]) + "\n")
    print(f"{len(pairs)} pairs ({len(readme)} also with the README build, {len(t8)} also at 8 threads)")

    if a.times:
        wrong = {r["case"] for r in csv.DictReader(open(a.times), delimiter="\t") if r["cpu_family_model"] != "25/1"}
        allrows = [l.rstrip("\n").split("\t") for l in open(os.path.join(a.out, "cases_pairs.tsv"))]
        with open(os.path.join(a.out, "cases_retime.tsv"), "w") as f, open(os.path.join(a.out, "cases_t8.tsv"), "w") as g:
            f.write(head)
            g.write(head)
            for r in allrows[1:]:
                if r[0] in wrong:
                    f.write("\t".join(r) + "\n")
                if "pwcoco_A:8" in r[6]:
                    g.write("\t".join(r[:6] + ["pwcoco_A:1:keep,pwcoco_A:8"]) + "\n")
        print(f"{len(wrong)} cases to time again on Zen 3")

    sets_f = os.path.join(a.inputs, "sets", "sets.tsv")
    if os.path.exists(sets_f):
        rows = list(csv.DictReader(open(sets_f), delimiter="\t"))
        by = {}
        for r in rows:
            by.setdefault(r["region"], []).append(r)
        n = 0
        with open(os.path.join(a.out, "cases_sets.tsv"), "w") as f:
            f.write(head)
            for region in sorted(by):
                sample = {r["dataset"] for r in rng.sample(by[region], min(a.set_sample, len(by[region])))}
                for r in by[region]:
                    runs = ["pwcoco_A_O2:1:keep"] + (["pwcoco_A:1", "pwcoco:1"] if r["dataset"] in sample else [])
                    win = r["window"]
                    f.write("\t".join([f"{region}__{r['dataset']}", region, f"panels/{win}", f"sets/{region}/gwas.txt", r["file"], "", ",".join(runs)]) + "\n")
                    n += 1
        print(f"{n} set runs in {len(by)} regions")


if __name__ == "__main__":
    main()
