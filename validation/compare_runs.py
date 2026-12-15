#!/usr/bin/env python3
"""Compare the runs that run_cases.sh made, file by file, byte for byte.

    compare_runs.py RUNS_DIR [REFERENCE]

For every case (RUNS_DIR/<case>/), every run is compared with the reference run (default
pwcoco_t1_a, the README build, one thread, first repeat). Compared: every file PWCoCo wrote
(res.*), byte for byte, and its log (log.txt) after these lines are normalised:
  * the time stamp at the start of each line ("[2026-12-14 15:00:00.123] ") is removed;
  * the line "Analysis finished. Computational time: ... secs" is removed;
  * the lines that echo the thread count ("--threads N." and "OpenMP will attempt to use up
    to N threads.") are removed, as they differ by design between thread counts and builds.
Not compared: stdout.txt (the log again, with colours) and time.txt.

Writes RUNS_DIR/compare.tsv (case, run, file, status, first differing line and both texts)
and prints, per case, the classes of runs whose files are all identical.
"""
import hashlib
import os
import re
import sys

SKIP = {"stdout.txt", "time.txt"}
STAMP = re.compile(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}\] ")
DROP = re.compile(r"(Analysis finished\. Computational time|\] --threads \d+\.$|OpenMP will attempt to use up to)")


def lines_of(path, name):
    with open(path, "rb") as f:
        data = f.read()
    if name != "log.txt":
        return data.split(b"\n")
    out = []
    for line in data.decode(errors="replace").split("\n"):
        line = STAMP.sub("", line)
        if DROP.search(line):
            continue
        out.append(line.encode())
    return out


def main():
    runs = sys.argv[1]
    ref_name = sys.argv[2] if len(sys.argv) > 2 else "pwcoco_t1_a"
    rows = []
    for case in sorted(os.listdir(runs)):
        cdir = os.path.join(runs, case)
        if not os.path.isdir(cdir):
            continue
        configs = sorted(os.listdir(cdir))
        sig = {}
        content = {}
        for c in configs:
            files = sorted(f for f in os.listdir(os.path.join(cdir, c)) if f not in SKIP)
            content[c] = {f: lines_of(os.path.join(cdir, c, f), f) for f in files}
            h = hashlib.sha256()
            for f in files:
                h.update(f.encode() + b"\0" + b"\n".join(content[c][f]) + b"\0")
            sig[c] = h.hexdigest()[:12]
        ref = content.get(ref_name)
        if ref is None:
            print(f"{case}: no run {ref_name}")
            continue
        for c in configs:
            if c == ref_name:
                continue
            cur = content[c]
            for f in sorted(set(ref) | set(cur)):
                if f not in cur:
                    rows.append((case, c, f, "missing", "", "", ""))
                elif f not in ref:
                    rows.append((case, c, f, "extra", "", "", ""))
                elif ref[f] != cur[f]:
                    a, b = ref[f], cur[f]
                    k = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
                    ta = a[k].decode(errors="replace")[:300] if k < len(a) else "<end>"
                    tb = b[k].decode(errors="replace")[:300] if k < len(b) else "<end>"
                    rows.append((case, c, f, "differs", str(k + 1), ta, tb))
        classes = {}
        for c in configs:
            classes.setdefault(sig[c], []).append(c)
        nfiles = len(ref)
        print(f"{case}: {len(configs)} runs, {nfiles} files each in the reference, {len(classes)} class(es) of identical output")
        if len(classes) > 1:
            for s, cs in classes.items():
                print(f"    {s}: {' '.join(cs)}")
    with open(os.path.join(runs, "compare.tsv"), "w") as f:
        f.write("case\trun\tfile\tstatus\tline\treference\tthis_run\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(f"{len(rows)} differing files; details in {os.path.join(runs, 'compare.tsv')}")


if __name__ == "__main__":
    main()
