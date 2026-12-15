#!/bin/bash
# Build bin/pwcoco_fast. Needs a Rust toolchain (https://rustup.rs); CARGO can point at cargo.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
CARGO=${CARGO:-cargo}
cd "$HERE"
"$CARGO" build --release
mkdir -p bin
# copy, then rename: a binary that is running somewhere keeps working
cp "${CARGO_TARGET_DIR:-target}/release/pwcoco_fast" bin/pwcoco_fast.new
mv -f bin/pwcoco_fast.new bin/pwcoco_fast
bin/pwcoco_fast selftest
