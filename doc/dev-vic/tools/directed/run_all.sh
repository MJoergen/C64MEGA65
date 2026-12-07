#!/bin/bash
# Build the two benches, run every directed experiment and print the results.
# Usage: run_all.sh <out_dir> [<folder with vic_fix1.vhd and vic_fix2.vhd>]
# Runs one simulator process at a time.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$1
VIC=${2:-$HERE/../../../vic}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
VIC=$(cd "$VIC" && pwd)

# Fix 2 with the DEN sample of the rasterEnable process at dot phase 5.
sed '606s/rasterX(2 downto 0) = "111"/rasterX(2 downto 0) = "101"/' \
    "$VIC/vic_fix2.vhd" > "$OUT/vic_fix2_den5.vhd"
n=$(diff "$VIC/vic_fix2.vhd" "$OUT/vic_fix2_den5.vhd" | grep -c '^>' || true)
[ "$n" = 1 ] || { echo "den5 variant: expected one changed line, got $n"; exit 1; }

if [ -z "$SKIP_BUILD" ]; then
  "$HERE/build.sh" "$VIC/vic_fix1.vhd" "$VIC/vic_fix2.vhd" "$OUT/build_f1f2" > "$OUT/build_f1f2.log" 2>&1
  "$HERE/build.sh" "$VIC/vic_fix2.vhd" "$OUT/vic_fix2_den5.vhd" "$OUT/build_f2den5" > "$OUT/build_f2den5.log" 2>&1
fi

python3 "$HERE/dgen.py" "$OUT/runs_f1f2" D1_ D1c_ D2_ D3_ D5_ D6_ D7_ D8_ D9_ D10_ D11_
python3 "$HERE/dgen.py" "$OUT/runs_f2den5" D1_ D1c_ D2_ D4_

run_set() {
  for r in "$2"/*/; do
    [ -f "$r/log.txt" ] && grep -q '^END' "$r/log.txt" && continue
    "$HERE/run.sh" "$1" "$r" > "$r/sim.log" 2>&1 || echo "run failed: $r"
  done
}
run_set "$OUT/build_f1f2" "$OUT/runs_f1f2"
run_set "$OUT/build_f2den5" "$OUT/runs_f2den5"

python3 "$HERE/deval.py" "$OUT/runs_f1f2" --sides Fix1,Fix2 > "$OUT/results_f1f2.txt"
python3 "$HERE/deval.py" "$OUT/runs_f2den5" --sides Fix2,den5 > "$OUT/results_f2den5.txt"
cat "$OUT/results_f1f2.txt" "$OUT/results_f2den5.txt"
