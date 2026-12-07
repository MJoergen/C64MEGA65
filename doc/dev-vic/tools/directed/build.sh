#!/bin/bash
# Build the lockstep bench for two VIC-II sources.
# Usage: build.sh <vic_a.vhd> <vic_b.vhd> <build_dir>
# Side A is compiled into library vica, side B into library vicb. A source
# with a charRomBank port gets the wrapper that passes charRomBank on.
set -e
A=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
B=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

wrap_for() {
  if grep -q "charRomBank" "$1"; then
    echo "$HERE/vic_wrap_crb.vhd"
  else
    echo "$HERE/vic_wrap_nocrb.vhd"
  fi
}

nvc --std=2008 --work=vica:"$OUT/vica" -a "$A" "$(wrap_for "$A")"
nvc --std=2008 --work=vicb:"$OUT/vicb" -a "$B" "$(wrap_for "$B")"
nvc --std=2008 -L "$OUT" --work=work:"$OUT/work" -a "$HERE/tb_lockstep.vhd" -e tb_lockstep
echo "built $OUT (A = $A, B = $B)"
