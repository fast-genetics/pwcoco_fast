set -u
W=/tmp/fd; rm -rf $W; mkdir -p $W/p; cd $W; ln -s $HELD_ROOT/in in
cp in/sim/S1.bed in/sim/S1.bim p/; cp in/sim/S1.fam p/ref.fam
python3 - <<'PY'
rows = [l.rstrip("\n").split("\t") for l in open("p/ref.fam")]
open("p/dec.fam", "w").write("".join("\t".join(r[:5] + ["%.2f" % (0.01 * (i % 100))]) + "\n" for i, r in enumerate(rows)))
open("p/na.fam", "w").write("".join("\t".join(r[:4] + ["NA", "-9"]) + "\n" for r in rows))
PY
for v in ref dec na; do cp p/S1.bed p/$v.bed; cp p/S1.bim p/$v.bim; done
for v in ref dec na; do
  for m in orig exact default; do
    mkdir -p r.$v.$m; ( cd r.$v.$m; ln -s ../in in; ln -s ../p p
      case $m in orig) timeout 100 $ORIG --bfile p/$v --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t2.txt --out res --log log --init_h4 100 >so 2>se; r=$?;;
        exact) $PW_BIN --exact --bfile p/$v --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t2.txt --out res --log log --init_h4 100 >so 2>se; r=$?;;
        default) $PW_BIN --bfile p/$v --sum_stats1 in/sim/S1.t1.txt --sum_stats2 in/sim/S1.t2.txt --out res --log log --init_h4 100 >so 2>se; r=$?;; esac
      echo "fam=$v $m exit=$r individuals: $(grep -o 'Successfully read [0-9]* individuals' so | head -1) $(grep -o 'pwcoco_fast: error.*' se | head -c 150)" )
  done
done
