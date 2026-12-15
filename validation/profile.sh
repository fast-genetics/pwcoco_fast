#!/bin/bash
# Profile the port on campaign cases with perf where the kernel allows it, else callgrind.
# Usage: validation/profile.sh BINARY INPUTS CASES_TSV OUTDIR CASE [CASE ...]
#   BINARY     pwcoco_fast built with debug symbols (CARGO_PROFILE_RELEASE_DEBUG=true)
#   INPUTS     folder the campaign's relative paths start from
#   CASES_TSV  the campaign's cases table (case, group, panel, sum_stats1, sum_stats2, options, ...)
#   CASE       a case name, or group:NAME for one set as a batch (gwas.txt against every data set)
# Writes OUTDIR/<case>.perf.txt (perf report, top symbols) and the wall/CPU time of each run.
set -u
exe=$1; inputs=$2; cases=$3; out=$4; shift 4
mkdir -p "$out"
for c in "$@"; do
  w=$(mktemp -d)
  ln -s "$inputs" "$w/in"
  if [[ $c == group:* ]]; then
    g=${c#group:}
    awk -F'\t' -v g="$g" '$2==g {print "in/" $5}' "$cases" > "$w/list.txt"
    first=$(awk -F'\t' -v g="$g" '$2==g {print; exit}' "$cases")
    panel=$(cut -f3 <<< "$first"); s1=$(cut -f4 <<< "$first")
    args=(--bfile "in/$panel" --sum_stats1 "in/$s1" --sum_stats2_list list.txt --out res --log log --threads 1 --exact)
    name=$g
  else
    row=$(awk -F'\t' -v c="$c" '$1==c' "$cases")
    panel=$(cut -f3 <<< "$row"); s1=$(cut -f4 <<< "$row"); s2=$(cut -f5 <<< "$row"); opt=$(cut -f6 <<< "$row")
    args=(--bfile "in/$panel" --sum_stats1 "in/$s1" --sum_stats2 "in/$s2" $opt --out res --log log --threads 1 --exact)
    name=$c
  fi
  ( cd "$w" && /usr/bin/time -f "$name wall %e user %U sys %S maxrss_kb %M" "$exe" "${args[@]}" > /dev/null 2>> "$out/times.txt" )
  if perf stat -e task-clock true > /dev/null 2>&1; then
    ( cd "$w" && perf record -F 999 -g -o "$w/perf.data" "$exe" "${args[@]}" > /dev/null 2>&1 \
      && perf report -i "$w/perf.data" --no-children --percent-limit 0.5 --stdio 2>/dev/null | grep -v '^$' | head -150 > "$out/$name.perf.txt" )
  elif command -v valgrind > /dev/null; then
    # no perf events (e.g. in a sandboxed container): callgrind, instructions per function
    ( cd "$w" && valgrind --tool=callgrind --callgrind-out-file="$w/cg.out" "$exe" "${args[@]}" > /dev/null 2>&1; \
      callgrind_annotate --inclusive=no "$w/cg.out" 2>/dev/null | head -60 > "$out/$name.callgrind.txt"; \
      callgrind_annotate --inclusive=yes "$w/cg.out" 2>/dev/null | head -60 > "$out/$name.callgrind_incl.txt" )
  fi
  rm -rf "$w"
done
