#!/bin/bash
# The original against itself (step 3 of the port-tool method): every case twice, with
# --threads 1, 2 and 8, in the three builds of container/original/pwcoco_1.1.1.def, then a
# byte-for-byte comparison of every output file and of the normalised log (compare_runs.py).
#
#   self_check.sh INPUTS_DIR CASE_LIST WORK_DIR [PARALLEL]
#
# INPUTS_DIR is what make_inputs.py and make_example.py wrote. CASE_LIST (self_check_cases.tsv)
# names one case per line: a pair directory of INPUTS_DIR (pairs/<id>, cands/<id>) or
# "example" (the wiki's example with the wiki's options), and optionally a list of
# configurations (build:threads:repeat) that replaces the full set for that case.
# PARALLEL cases run side by side (default 1); each run is still one process with its own
# --threads. Runs inside the image of the original (python3 is needed for the comparison).
set -euo pipefail
in=$1; list=$2; work=$3; par=${4:-1}
FULL="pwcoco:1:a pwcoco:1:b pwcoco:2:a pwcoco:2:b pwcoco:8:a pwcoco:8:b \
pwcoco_O2:1:a pwcoco_O2:1:b pwcoco_O2:2:a pwcoco_O2:2:b pwcoco_O2:8:a pwcoco_O2:8:b \
pwcoco_noomp:1:a pwcoco_noomp:1:b pwcoco_noomp:8:a"
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work/cases"
jobs=$work/jobs.txt; : > "$jobs"
while IFS=$'\t' read -r name configs; do
  [ -z "$name" ] || [ "${name:0:1}" = "#" ] && continue
  id=$(basename "$name"); f=$work/cases/$id.tsv
  if [ "$name" = example ]; then
    # the wiki's example, with the wiki's options (its panel is not public: 1000 Genomes EUR here)
    printf 'example\t%s\t%s\t%s\t%s\n' "$in/example/panel" "$in/example/atp1a4_test.out.txt" \
      "$in/example/atp1a4_test.exp.txt" "--chr 1 --maf 0.01 --out_cond" > "$f"
  else
    d=$in/$name; win=$(cut -f7 "$d/pair.txt")
    printf '%s\t%s\t%s\t%s\t%s\n' "$id" "$in/panels/$win" "$d/gwas.txt" "$d/eqtl.txt" "--out_cond" > "$f"
  fi
  printf 'bash %q %q %q %q\n' "$here/run_cases.sh" "$f" "${configs:-$FULL}" "$work/runs" >> "$jobs"
done < "$list"
xargs -d '\n' -P "$par" -I CMD bash -c CMD < "$jobs"
python3 "$here/compare_runs.py" "$work/runs"
