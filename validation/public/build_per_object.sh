#!/bin/sh
# Build P outside the image (the image has it as /opt/pwcoco/pwcoco_P): the README build (-O0) with
# container/original/cond_per_object.patch applied. Environment: PW_CS1, PW_CS2 (cond_ssize of data set 1, 2),
# PW_V1, PW_V2 (verbose of data set 1, 2), "1" = on.        build_per_object.sh CHECKOUT_DIR OUT_EXE PATCH_FILE
set -e
src=$(mktemp -d)
cp -r "$1/." "$src"
cd "$src"
git apply "$3"
mkdir buildP
(cd buildP && cmake .. > /dev/null && make > /dev/null)
cp buildP/pwcoco "$2"
