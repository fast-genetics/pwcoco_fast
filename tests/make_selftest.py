#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the bundled cases of `pwcoco_fast selftest`, and examples/expected, from the answer key.

    python3 tests/make_selftest.py

Reads tests/cases.tsv (the arguments) and tests/expected (what PWCoCo 1.1.1 wrote), and writes
src/selftest_cases.rs, the expected files under src/selftest_expected/, and the expected files
of the worked example (examples/expected/). Nothing in them is typed by hand: to change the
cases, change CASES, BATCH or EXAMPLES below and run this again.

Only result files are compared (.coloc, .included, .cojo): the log has time stamps. The cases of
CASES run with --exact against the original's files; those of DEFAULT_CASES run in the default
mode against its reviewed files (tests/expected_default/, tests/default.rs).
"""
import gzip
import os
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
EXP = os.path.join(SRC, "selftest_expected")

# (case of tests/cases.tsv, also run in the default mode)
CASES = [
    ("sig_t3a_t0", False),
    ("sig_t3a_t0_outcond", False),
    ("sig_t3a_t3b", False),
]
# The default mode (cojo_fast and coloc_fast) against its reviewed files (tests/default_cases.tsv
# and tests/expected_default/), not against the original's: the two modes' files differ.
DEFAULT_CASES = ["c04_hypotheses", "m_cojo_files"]
# One batch: data set 1 against two data sets 2, --exact. Its expected files are those of the
# two-file cases, the .coloc rows in job order under one header.
BATCH = ("batch_t3a_t0_t3b", ["sig_t3a_t0", "sig_t3a_t3b"],
         "--bfile panel --sum_stats1 gwas_t3a.txt --sum_stats2 gwas_t0.txt gwas_t3b.txt --init_h4 100")
# examples/README.md: a two-file run (prefix pair) and a batch of examples/jobs.tsv (prefix batch),
# both --exact --init_h4 100; the key cases whose files they give.
EXAMPLES = [("pair", ["sig_t3a_t3b"]), ("batch", ["sig_t3a_t0", "sig_t3a_t3b", "sig_t3a_t1a"])]
PANEL = ["panel.bed", "panel.bim", "panel.fam"]
RESULT = (".coloc", ".included", ".cojo")


def cases():
    out = {}
    with open(os.path.join(HERE, "cases.tsv")) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            c = line.rstrip("\n").split("\t")
            out[c[0]] = (c[2], c[3] if len(c) > 3 else "")
    return out


def manifest():
    rows = {}
    with open(os.path.join(HERE, "expected", "manifest.tsv")) as f:
        next(f)
        for line in f:
            case, kind, name, sha, size = line.rstrip("\n").split("\t")
            rows.setdefault(case, []).append((kind, name, sha, size))
    return rows


def blob(sha):
    with gzip.open(os.path.join(HERE, "expected", "blobs", sha + ".gz")) as f:
        return f.read()


def result_files(rows, case):
    got = {}
    exit_status = None
    for kind, name, sha, size in rows[case]:
        if kind == "exit":
            exit_status = sha
        elif kind == "file" and name.endswith(RESULT):
            b = blob(sha)
            assert len(b) == int(size), case + " " + name
            got[name] = b
    if exit_status != "0":
        sys.exit(f"{case}: the original's exit status is {exit_status}, not 0")
    return got


def joined(rows, parts):
    """The result files of a batch of the two-file cases `parts` (one out): the .coloc rows in job
    order under one header; every other file is the same in each case that writes it."""
    files = {}
    for p in parts:
        for name, b in result_files(rows, p).items():
            if name == "res.coloc":
                header, _, body = b.partition(b"\n")
                files[name] = files.get(name, header + b"\n") + body
            else:
                assert files.get(name, b) == b, name
                files[name] = b
    return files


def rust_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    cs, rows = cases(), manifest()
    os.makedirs(EXP, exist_ok=True)
    inputs = set(PANEL)
    entries = []  # (label, args, [(file, path under src)])

    stored = {}  # bytes -> path under src: a file that several runs expect is stored once

    def store(label, files):
        listed = []
        for name in sorted(files):
            if files[name] not in stored:
                rel = f"selftest_expected/{label}.{name}"
                with open(os.path.join(SRC, rel), "wb") as f:
                    f.write(files[name])
                stored[files[name]] = rel
            listed.append((name, stored[files[name]]))
        return listed

    for case, default_too in CASES:
        args, copied = cs[case]
        if copied:
            sys.exit(f"{case}: cases that copy files first are not supported here")
        a = shlex.split(args)
        inputs.update(a[i + 1] for i, x in enumerate(a) if x in ("--sum_stats1", "--sum_stats2"))
        listed = store(case, result_files(rows, case))
        entries.append((case + " --exact", a + ["--exact", "--out", "res"], listed))
        if default_too:
            entries.append((case + " (default mode)", a + ["--out", "res"], listed))

    dargs = {}
    with open(os.path.join(HERE, "default_cases.tsv")) as f:
        next(f)
        for line in f:
            c = line.rstrip("\n").split("\t")
            dargs[c[0]] = c[2]
    for case in DEFAULT_CASES:
        a = shlex.split(dargs[case])
        inputs.update(a[i + 1] for i, x in enumerate(a) if x in ("--sum_stats1", "--sum_stats2"))
        fd = os.path.join(HERE, "expected_default", case, "files")
        with open(os.path.join(HERE, "expected_default", case, "status.txt")) as f:
            assert f.readline().strip() == "exit 0", case
        files = {n: open(os.path.join(fd, n), "rb").read() for n in os.listdir(fd) if n.endswith(RESULT)}
        entries.append((case + " (default mode, against its reviewed files)", a + ["--out", "res"], store(case, files)))

    label, parts, args = BATCH
    files = joined(rows, parts)
    a = shlex.split(args)
    entries.append((label + " --exact (batch: " + ", ".join(parts) + ")", a + ["--exact", "--out", "res"], store(label, files)))

    o = ["// SPDX-License-Identifier: GPL-3.0-or-later",
         "// Written by tests/make_selftest.py from tests/cases.tsv and tests/expected (the files",
         "// PWCoCo 1.1.1 wrote). Do not edit: change that script and run it again.",
         "",
         "/// The inputs of the cases, written into the selftest's folder.",
         "pub const INPUTS: &[(&str, &[u8])] = &["]
    for name in sorted(inputs):
        o.append(f"    ({rust_str(name)}, include_bytes!(\"../tests/data/{name}\")),")
    o += ["];", "",
          "/// (what is checked, arguments, [(result file, the original's bytes)])",
          "pub type Case = (&'static str, &'static [&'static str], &'static [(&'static str, &'static [u8])]);",
          "pub const CASES: &[Case] = &["]
    for label, a, listed in entries:
        o.append(f"    ({rust_str(label)}, &[{', '.join(rust_str(x) for x in a)}], &[")
        for name, rel in listed:
            o.append(f"        ({rust_str(name)}, include_bytes!({rust_str(rel)})),")
        o.append("    ]),")
    o.append("];")
    with open(os.path.join(SRC, "selftest_cases.rs"), "w") as f:
        f.write("\n".join(o) + "\n")
    print(f"{len(entries)} runs, {sum(len(x[2]) for x in entries)} files compared")

    ex = os.path.join(ROOT, "examples", "expected")
    os.makedirs(ex, exist_ok=True)
    for prefix, parts in EXAMPLES:
        for name, b in joined(rows, parts).items():
            with open(os.path.join(ex, prefix + name[len("res"):]), "wb") as f:
                f.write(b)
    print("examples/expected:", " ".join(sorted(os.listdir(ex))))


if __name__ == "__main__":
    main()
