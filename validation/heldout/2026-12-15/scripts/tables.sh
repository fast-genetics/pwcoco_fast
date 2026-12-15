set -u
W=/tmp/nb; rm -rf $W; mkdir -p $W; cd $W; ln -s $HELD_ROOT/in in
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
