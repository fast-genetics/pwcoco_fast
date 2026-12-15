#!/bin/bash
# What the original costs: CPU time, wall time and peak memory (/usr/bin/time) of PWCoCo runs
# on a panel cut to the region and on the whole chromosome (with and without --chr), and of
# one GWAS region against 40 eQTL datasets as 40 runs and as one run in folder mode.
#
#   cost.sh INPUTS_DIR DATA_DIR WORK_DIR [BUILDS] [THREADS]
#
# INPUTS_DIR: what make_inputs.py and make_example.py wrote. DATA_DIR: the panels
# kg38_eur_chr<N>.{bed,bim,fam}. Every run is a directory of WORK_DIR/runs (run_cases.sh);
# phases.py then splits each run's time by the time stamps of its log.
set -euo pipefail
in=$1; data=$2; work=$3
builds=${4:-"pwcoco pwcoco_O2"}; threads=${5:-1}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
cfg=""; for b in $builds; do for t in $threads; do cfg="$cfg $b:$t:a"; done; done
cases=$work/cases.tsv; : > "$cases"
add () { printf '%s\t%s\t%s\t%s\t%s\n' "$@" >> "$cases"; }

# whole chromosomes, copied to local disk first
for c in 1 6 15 16; do
  for e in bed bim fam; do cp "$data/kg38_eur_chr$c.$e" "$work/chr$c.$e"; done
done
ex=$in/example
add example_region "$ex/panel" "$ex/atp1a4_test.out.txt" "$ex/atp1a4_test.exp.txt" "--chr 1 --maf 0.01 --out_cond"
add example_chr_withchr "$work/chr1" "$ex/atp1a4_test.out.txt" "$ex/atp1a4_test.exp.txt" "--chr 1 --maf 0.01 --out_cond"
add example_chr_nochr "$work/chr1" "$ex/atp1a4_test.out.txt" "$ex/atp1a4_test.exp.txt" "--maf 0.01 --out_cond"
for p in tc_15q21_b1:15 tg_mhc_ENSG00000137310:6; do
  id=${p%%:*}; c=${p##*:}; d=$in/pairs/$id; win=$(cut -f7 "$d/pair.txt")
  add "${id}_region" "$in/panels/$win" "$d/gwas.txt" "$d/eqtl.txt" "--out_cond"
  add "${id}_chr_withchr" "$work/chr$c" "$d/gwas.txt" "$d/eqtl.txt" "--chr $c --out_cond"
  add "${id}_chr_nochr" "$work/chr$c" "$d/gwas.txt" "$d/eqtl.txt" "--out_cond"
done

# one region against 40 datasets: 40 runs, region panel and whole chromosome with --chr
# (MANY_CHR_N: how many of the 40 run on the whole chromosome; default all 40)
win=$(cut -f7 "$(ls -d "$in"/many40/*/ | head -1)/pair.txt")
mkdir -p "$work/folder/gwas" "$work/folder/eqtl"
k=0
for d in "$in"/many40/*/; do
  g=$(cut -f6 "$d/pair.txt"); k=$((k + 1))
  cp "$d/gwas.txt" "$work/folder/gwas/ldl_16p13.txt"
  cp "$d/eqtl.txt" "$work/folder/eqtl/$g.txt"
  add "many40_file_region_$g" "$in/panels/$win" "$d/gwas.txt" "$d/eqtl.txt" ""
  if [ "$k" -le "${MANY_CHR_N:-40}" ]; then
    add "many40_file_chr_$g" "$work/chr16" "$d/gwas.txt" "$d/eqtl.txt" "--chr 16"
  fi
done
# ... and in folder mode (every file of folder 1 against every file of folder 2)
add many40_folder_region "$in/panels/$win" "$work/folder/gwas" "$work/folder/eqtl" ""
add many40_folder_chr "$work/chr16" "$work/folder/gwas" "$work/folder/eqtl" "--chr 16"

bash "$here/run_cases.sh" "$cases" "$cfg" "$work/runs"
python3 "$here/phases.py" "$work/runs" > "$work/phases.tsv"
