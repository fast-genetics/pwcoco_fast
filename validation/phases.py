#!/usr/bin/env python3
"""Split the time of PWCoCo runs into phases, from the time stamps of each run's log.

    phases.py RUNS_DIR > phases.tsv

RUNS_DIR is what run_cases.sh wrote. One row per run: /usr/bin/time's wall, user, system
time (s) and peak memory (kB), then the seconds between the first occurrences of these log
lines (millisecond stamps):
  sumstats   first log line -> "Reading data from bim file" (reading both files, the first
             colocalisation)
  bim_parse  -> "Number of SNPs read from .bim file"
  bim_match  -> "Number of SNPs matched from .bim file" (file mode) or "included" (folder
             mode: the whole .bim is kept)
  bed        -> "Finished reading .bed file" (the .fam and the genotypes)
  maf        -> "After filtering based on MAF"
  select     -> "There are N selected SNPs" / "Both conditional analyses failed" (matching
             each data set to the panel, its stepwise selection)
  rest       -> "Analysis finished" (the conditional analyses and colocalisations)
Folder mode repeats the steps per pair; its phases are those of the first pair, and "rest"
runs from there to the end. A phase whose line is missing is empty.
"""
import os
import re
import sys
from datetime import datetime

STAMP = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})\] ")
MARKS = [
    ("sumstats", r"Reading data from bim file"),
    ("bim_parse", r"Number of SNPs read from \.bim file"),
    ("bim_match", r"Number of SNPs (matched|included) from \.bim file"),
    ("bed", r"Finished reading \.bed file"),
    ("maf", r"After filtering based on MAF"),
    ("select", r"There are \d+ selected SNPs|Both conditional analyses failed"),
    ("rest", r"Analysis finished"),
]


def main():
    runs = sys.argv[1]
    print("case\trun\twall_s\tuser_s\tsys_s\tmaxrss_kb\t" + "\t".join(m for m, _ in MARKS))
    for case in sorted(os.listdir(runs)):
        cdir = os.path.join(runs, case)
        if not os.path.isdir(cdir):
            continue
        for run in sorted(os.listdir(cdir)):
            d = os.path.join(cdir, run)
            try:
                t = open(os.path.join(d, "time.txt")).read().split("\n")
                t = next(line for line in reversed(t) if line.strip()).split()
            except (OSError, StopIteration):
                t = ["", "", "", ""]
            stamps = []
            try:
                for line in open(os.path.join(d, "log.txt"), errors="replace"):
                    m = STAMP.match(line)
                    if m:
                        stamps.append((datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f"), line))
            except OSError:
                pass
            cols = []
            if stamps:
                prev = stamps[0][0]
                for _, pat in MARKS:
                    hit = next((s for s, line in stamps if re.search(pat, line) and s >= prev), None)
                    if hit is None:
                        cols.append("")
                        continue
                    cols.append(f"{(hit - prev).total_seconds():.3f}")
                    prev = hit
            else:
                cols = [""] * len(MARKS)
            print("\t".join([case, run] + t[:4] + cols))


if __name__ == "__main__":
    main()
