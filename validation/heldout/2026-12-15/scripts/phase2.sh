set -u
# environment: HELD_ROOT (work area), HELD_DATA (public data), PW_SRC (the binary to test), PW_SHA (its SHA-256)
got=$(sha256sum "$PW_SRC" | cut -d' ' -f1)
echo "binary sha256 $got expected $PW_SHA"
[ "$got" = "$PW_SHA" ] || { echo "HASH MISMATCH"; exit 9; }
cp "$PW_SRC" /tmp/pwcoco_fast; chmod +x /tmp/pwcoco_fast
export PW_BIN=/tmp/pwcoco_fast HELD_OUT=/tmp/vout PERSIST=$OUT/verdict
/tmp/pwcoco_fast --version 2>&1 | head -2
ldd --version | head -1
nproc
TAMPER_CALL=c0001 python3 scripts/verdict.py exact_t1 exact 1
python3 scripts/verdict.py default_t1 default 1
python3 scripts/verdict.py exact_t8 exact 8 --batch-only
python3 scripts/verdict.py default_t8 default 8 --batch-only
