#!/usr/bin/env bash
cd "$(dirname "$0")"
for v in "v52 a69fc42" "v53a4 635cae8" "a1 b8d2971" "a2 71023b4" "a11 557e414" "a12 1d8ec1c" "a16 b2e2e45" "a16x1 fb08354" "a17 c556cdc" "today af35472"; do
  set -- $v
  REGEN=1 ./run_ver.sh $1 $2 0 300 70
  ./run_ver.sh $1 $2 1 300 70
done
