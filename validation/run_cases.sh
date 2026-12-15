#!/bin/bash
# Run the original PWCoCo on a list of cases, in several configurations, one directory per run.
#
#   run_cases.sh CASES.tsv "CONFIGS" OUT_DIR
#
# CASES.tsv, tab-separated, no header:  case  bfile  sum_stats1  sum_stats2  [more options]
# CONFIGS: build:threads:repeat words, e.g. "pwcoco:1:a pwcoco:1:b pwcoco_O2:8:a"; build is a
#   program of /opt/pwcoco (the image of container/original/pwcoco_1.1.1.def).
# Every run is OUT_DIR/<case>/<build>_t<threads>_<repeat>/, run in that directory with
#   --out res --log log --threads <threads> [more options]
# so it holds PWCoCo's own files (res.*, log.txt), its standard output (stdout.txt) and
# /usr/bin/time's "wall user sys maxrss_kb" (time.txt). Runs one after the other.
set -euo pipefail
cases=$1; configs=$2; out=$3
BIN=${PWCOCO_DIR:-/opt/pwcoco}
mkdir -p "$out"
while IFS=$'\t' read -r case bfile s1 s2 more; do
  [ -z "$case" ] && continue
  for cfg in $configs; do
    IFS=: read -r build threads rep <<< "$cfg"
    d="$out/$case/${build}_t${threads}_$rep"
    rm -rf "$d"; mkdir -p "$d"
    # shellcheck disable=SC2086
    (cd "$d" && /usr/bin/time -f "%e %U %S %M" -o time.txt "$BIN/$build" --bfile "$bfile" \
        --sum_stats1 "$s1" --sum_stats2 "$s2" --out res --log log --threads "$threads" $more \
        > stdout.txt 2>&1) || echo "exit $? in $d" >> "$out/failures.txt"
  done
done < "$cases"
