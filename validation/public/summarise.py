#!/usr/bin/env python3
"""Collect what run_campaign.py wrote into the campaign's manifest, its timings and its totals.

    summarise.py CASES.tsv OUT_DIR RESULT_DIR [RETIME_OUT_DIR]

Reads OUT_DIR/<case>/{result.tsv,manifest.tsv,command.txt,log.txt} for every case of CASES.tsv and writes, in RESULT_DIR:
  manifest.tsv      case, group, command line, file, SHA-256, bytes: every file of the reference run (build A, README
                    options), the log after the normalisation of run_campaign.py
  times.tsv         case, group, build, threads, exit status, wall, user and system seconds, peak memory, CPU family/model,
                    and "equal" or the files that differ from the reference run
  pair_signals.tsv  case, class, n1, n2, first H4: from the reference log (classes as classify.py: early_stop, no_snps,
                    no_signal, sig<N1>_<N2>), n1 and n2 = signals found in data set 1 and 2
and prints totals: cases per group, CPU seconds per build (all runs, and only those on AMD Zen 3: family 25 model 1),
the comparisons of the other builds with the reference, and cases that did not finish.
"""
import csv
import os
import re
import sys


def classify(log):
    t = open(log, errors="replace").read() if os.path.exists(log) else ""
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
    return cls, n1, n2, h4.group(1) if h4 else ""


def main():
    cases_f, out, res = sys.argv[1:4]
    retime = sys.argv[4] if len(sys.argv) > 4 else None     # a second run of the cases that first ran on another CPU
    os.makedirs(res, exist_ok=True)
    cases = list(csv.DictReader(open(cases_f), delimiter="\t"))
    man = open(os.path.join(res, "manifest.tsv"), "w")
    tim = open(os.path.join(res, "times.tsv"), "w")
    sig = open(os.path.join(res, "pair_signals.tsv"), "w")
    man.write("case\tgroup\tcommand\tfile\tsha256\tbytes\n")
    tim.write("case\tgroup\tbuild\tthreads\texit\twall_s\tuser_s\tsys_s\tmaxrss_kb\tcpu_family_model\tagainst_reference\n")
    sig.write("case\tclass\tn1\tn2\tfirst_h4\n")
    missing, groups = [], {}
    cpu = {}                                   # build -> [runs, cpu seconds, zen3 runs, zen3 cpu seconds]
    unequal = []
    for c in cases:
        d = os.path.join(out, c["case"])
        if not os.path.exists(os.path.join(d, "done")):
            missing.append(c["case"])
            continue
        groups[c["group"]] = groups.get(c["group"], 0) + 1
        command = open(os.path.join(d, "command.txt")).read().strip()
        for row in list(csv.reader(open(os.path.join(d, "manifest.tsv")), delimiter="\t"))[1:]:
            man.write("\t".join([c["case"], c["group"], command] + row) + "\n")
        rfile = os.path.join(d, "result.tsv")
        if retime and os.path.exists(os.path.join(retime, c["case"], "done")):
            r2 = list(csv.reader(open(os.path.join(retime, c["case"], "result.tsv")), delimiter="\t"))[1:]
            if all(x[7] == "25/1" for x in r2):
                rfile = os.path.join(retime, c["case"], "result.tsv")      # times from the Zen 3 run
        for row in list(csv.reader(open(rfile), delimiter="\t"))[1:]:
            tim.write("\t".join([c["case"], c["group"]] + row) + "\n")
            build, threads, status, wall, user, sysu, rss, cp, cmp = row
            s = cpu.setdefault(build + ":" + threads, [0, 0.0, 0, 0.0])
            s[0] += 1
            s[1] += float(user) + float(sysu)
            if cp == "25/1":
                s[2] += 1
                s[3] += float(user) + float(sysu)
            if cmp not in ("equal", "reference"):
                unequal.append((c["case"], build, threads, cmp))
        sig.write("\t".join([c["case"]] + list(classify(os.path.join(d, "log.txt")))) + "\n")
    for f in (man, tim, sig):
        f.close()
    print(f"cases: {len(cases)}; finished: {len(cases) - len(missing)}; not finished: {len(missing)}")
    for g, n in sorted(groups.items()):
        print(f"  group {g}: {n}")
    print("build:threads  runs  CPU seconds  runs on Zen 3  CPU seconds on Zen 3")
    for k, (n, t, nz, tz) in sorted(cpu.items()):
        print(f"  {k:24s} {n:5d} {t:12.0f} {nz:6d} {tz:12.0f}")
    print(f"runs that differ from the reference run: {len(unequal)}")
    for u in unequal[:40]:
        print("  ", *u)
    if missing:
        print("not finished:", " ".join(missing[:20]))


if __name__ == "__main__":
    main()
