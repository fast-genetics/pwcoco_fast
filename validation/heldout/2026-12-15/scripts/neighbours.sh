set -u
# small tests on neighbours of the failing calls; PW_BIN = tool, ORIG = /opt/pwcoco/pwcoco_A, HELD_ROOT, HELD_DATA
W=/tmp/nb; rm -rf $W; mkdir -p $W; cd $W; ln -s $HELD_ROOT/in in; ln -s $HELD_DATA panel
S1=in/sim/S1; A=in/sim/S1.t1.txt; B=in/sim/S1.t2.txt; C=in/sim/S1.t3.txt
t() {   # name, args...  : run original (A), tool --exact, tool default; print exits and whether result files agree
  n=$1; shift
  for m in orig exact default; do
    mkdir -p $n.$m; ( cd $n.$m; ln -s ../in in; ln -s ../panel panel
      case $m in orig) timeout 120 $ORIG "$@" > so 2> se; echo $? > rc;;
                 exact) $PW_BIN --exact "$@" > so 2> se; echo $? > rc;;
                 default) $PW_BIN "$@" > so 2> se; echo $? > rc;; esac )
  done
  printf "%-34s orig=%s exact=%s default=%s | " "$n" "$(cat $n.orig/rc)" "$(cat $n.exact/rc)" "$(cat $n.default/rc)"
  if diff -rq -x so -x se -x rc -x '*log*' -x in -x panel $n.orig $n.exact >/dev/null 2>&1; then printf "exact files =orig; "; else printf "exact files DIFFER; "; fi
  printf "exact-stderr: %s | default-stderr: %s\n" "$(head -c 110 $n.exact/se | tr '\n' ' ')" "$(grep -m1 -o 'pwcoco_fast: error.*' $n.default/se | head -c 110)"
}
O="--out res --log log --init_h4 100"
t rep_maf --bfile $S1 --sum_stats1 $A --sum_stats2 $B $O --maf 0.2 --maf 0.05
t rep_pcut --bfile $S1 --sum_stats1 $A --sum_stats2 $B $O --p_cutoff 1e-6 --p_cutoff 1e-3
t rep_phen --bfile $S1 --phen1_file $A --sum_stats1 $C --sum_stats2 $B $O
t rep_s2_multi --bfile $S1 --sum_stats1 $A --sum_stats2 $B $C --sum_stats2 $C $O
t rep_s1_multi_first --bfile $S1 --sum_stats1 $A $C --sum_stats1 $B --sum_stats2 $C $O
t rep_bfile --bfile in/nothing --bfile $S1 --sum_stats1 $A --sum_stats2 $B $O
t rep_out --bfile $S1 --sum_stats1 $A --sum_stats2 $B --out r1 --out r2 --log log --init_h4 100
t rep_coloc_pp --bfile $S1 --sum_stats1 $A --sum_stats2 $B $O --coloc_pp 1e-3 1e-3 1e-4 --coloc_pp 1e-2 1e-2 1e-3
t rep_flag --bfile $S1 --sum_stats1 $A --sum_stats2 $B $O --out_cond --out_cond
t rep_thr --bfile $S1 --sum_stats1 $A --sum_stats2 $B $O --threads 2 --threads 3
# damaged panels not in the set
vgc() { n=$1; shift; ( cd $W; mkdir -p vg.$n; cd vg.$n; ln -sf ../in in; valgrind -q --log-file=vg.log $ORIG "$@" >/dev/null 2>&1; echo "valgrind on original, $n: uninitialised=$(grep -c 'uninitialised' vg.log) invalid=$(grep -c 'Invalid' vg.log)"; ); }
for p in pan_fam_one_col pan_bed_empty pan_trunc_bed pan_bed_magic pan_fam_short pan_fam_long pan_bim_short pan_zero; do
  t panel_$p --bfile in/edge/$p --sum_stats1 $A --sum_stats2 $B $O --maf 0
  vgc $p --bfile in/edge/$p --sum_stats1 $A --sum_stats2 $B $O --maf 0 --out res --log log
done
# absent table columns (the tool only: the expected result is the two-file run of each pair)
mkdir -p tb; cd tb; ln -sf ../in in
TAB="printf"
printf 'sum_stats1\tn2\n../in/sim/S1.t1.txt\t300\n../in/sim/S1.t3.txt\t\n' > t_no_s2.tsv
printf 'n1\tn2\n300\t300\n\t400\n' > t_no_both.tsv
printf 'sum_stats2\tout\n../in/sim/S1.t2.txt\tra\n../in/sim/S1.t3.txt\trb\n' > t_no_s1_out.tsv
printf 'sum_stats1\tsum_stats2\n\t../in/sim/S1.t2.txt\n../in/sim/S1.t3.txt\t\n' > t_empty_cells.tsv
printf 'bfile\tsum_stats2\n../in/sim/S1\t../in/sim/S1.t2.txt\n' > t_bfile_only.tsv
for f in t_no_s2 t_no_both t_no_s1_out t_empty_cells t_bfile_only; do
  for m in exact default; do
    rm -rf r_$f.$m; mkdir r_$f.$m; ( cd r_$f.$m; ln -s ../in in; cp ../$f.tsv .; mkdir x; 
      args="--bfile in/sim/S1 --batch $f.tsv --out res --log log --init_h4 100"
      case $f in t_no_s2) args="$args --sum_stats1 in/sim/S1.t2.txt --sum_stats2 in/sim/S1.t2.txt";; t_no_both) args="$args --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t2.txt";; t_no_s1_out) args="$args --sum_stats1 in/sim/S1.t1.txt";; t_empty_cells) args="$args --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t3.txt";; t_bfile_only) args="$args --sum_stats1 in/sim/S1.t1.txt";; esac
      [ $m = exact ] && args="--exact $args"
      $PW_BIN $args > so 2> se; echo "table $f $m: exit $? rows=$(grep -c . res.coloc 2>/dev/null) $(head -c 130 se | tr '\n' ' ')"; )
  done
done
