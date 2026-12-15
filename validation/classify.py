#!/usr/bin/env python3
"""What happened in each PWCoCo run, from its log: the first colocalisation's H4, whether the
run stopped early, and how many signals the stepwise selection found in each data set.

    classify.py RUNS_DIR RUN_NAME > classes.tsv

class is one of: early_stop (first H4 above --init_h4), no_snps (no common SNPs),
no_signal (neither data set has a SNP below the p-value cut-off), and otherwise
sig<N1>_<N2> with the numbers of selected SNPs of data set 1 and 2.
"""
import os
import re
import sys


def main():
    runs, name = sys.argv[1], sys.argv[2]
    print("case\tclass\tn1\tn2\tfirst_h4")
    for case in sorted(os.listdir(runs)):
        log = os.path.join(runs, case, name, "log.txt")
        if not os.path.exists(log):
            continue
        t = open(log, errors="replace").read()
        h4 = re.search(r"H4: ([0-9.]+);", t)
        m = re.search(r"There are (\d+) selected SNPs in the exposure dataset and (\d+) in", t)
        n1 = n2 = ""
        if "H4 for initial colocalisation analysis is already" in t:
            cls = "early_stop"
        elif "no SNPs included in initial colocalisation" in t:
            cls = "no_snps"
        elif "Both conditional analyses failed" in t:
            cls = "no_signal"
        elif m:
            n1, n2 = m.group(1), m.group(2)
            cls = f"sig{n1}_{n2}"
        else:
            cls = "other"
        print(f"{case}\t{cls}\t{n1}\t{n2}\t{h4.group(1) if h4 else ''}")


if __name__ == "__main__":
    main()
