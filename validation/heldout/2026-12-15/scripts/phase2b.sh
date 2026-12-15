set -u
got=$(sha256sum "$PW_SRC" | cut -d' ' -f1)
echo "binary sha256 $got expected $PW_SHA"
[ "$got" = "$PW_SHA" ] || { echo "HASH MISMATCH"; exit 9; }
cp "$PW_SRC" /tmp/pwcoco_fast; chmod +x /tmp/pwcoco_fast
export PW_BIN=/tmp/pwcoco_fast HELD_OUT=/tmp/vout PERSIST=$OUT/verdict
TAMPER_CALL=c0001 python3 scripts/verdict.py exact_t1 exact 1
