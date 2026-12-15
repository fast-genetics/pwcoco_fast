set -u
W=/tmp/tw; rm -rf $W; mkdir -p $W; cd $W; ln -s $HELD_ROOT/in in
printf 'in/sim/S1.t2.txt\n' > l1.txt; printf 'sum_stats1\tsum_stats2\nin/sim/S1.t1.txt\tin/sim/S1.t2.txt\n' > j.tsv
B="--bfile in/sim/S1 --out res --log log --init_h4 100"
for m in "" "--exact"; do
  echo "== mode '$m'"
  $PW_BIN $m $B --sum_stats1 in/sim/S1.t1.txt --sum_stats2_list l1.txt --sum_stats2_list l1.txt >/dev/null 2>se; echo "list twice: exit $? $(head -c 140 se)"
  $PW_BIN $m $B --batch j.tsv --batch j.tsv >/dev/null 2>se; echo "batch twice: exit $? $(head -c 140 se)"
  $PW_BIN $m $B --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t2.txt --maf 0.2 --maf 0.3 >/dev/null 2>se; echo "maf twice: exit $?"; head -c 400 se
  $PW_BIN $m $B --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t2.txt --sum_stats2_list l1.txt --sum_stats2 in/sim/S1.t3.txt --sum_stats2 in/sim/S1.t2.txt >/dev/null 2>se; echo "s2 twice + list: exit $? $(head -c 160 se)"
done
