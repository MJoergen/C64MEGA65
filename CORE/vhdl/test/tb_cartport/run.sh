#!/usr/bin/env bash
# DMA and dot clock benches of the Expansion Port (GitHub issue #259)
#
#   CORE/vhdl/test/tb_cartport/run.sh
#
# gen_tb.py cuts the real processes out of CORE/vhdl/main.vhd (cart_dotclk_shape_proc,
# cart_dma_ba_proc, the DMA branch of handle_hardware_expansion_proc) and out of fpga64_sid_iec.vhd
# (sysCycle, pixel enable, PHI2, the cpuHasBus grant) and builds two self-checking benches:
#
#   tb_dotclk   the dot clock is a 50% square wave, every PHI2 edge is one tick away from a dot
#               clock edge
#   tb_dma_ba   grace cycles and BA recharge under badline and sprite stalls, reads, addresses
#               that do not fit, repeated stalls, release of /DMA
#
# mutants.py next to this script runs the bench against small changes of main.vhd.
# Environment: GHDL (default /usr/local/bin/ghdl). Ends with "RESULT: PASS" (exit status 0) or
# "RESULT: FAIL ...". Details: doc/developers/expansion-port.md, section "DMA cartridges and the VIC-II"
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
FLAGS=(--std=08 -frelaxed)
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_cartport.XXXXXX")"
trap 'rm -rf "$BUILD"' EXIT
fail() { echo "RESULT: FAIL $*"; exit 1; }
python3 -I "$HERE/gen_tb.py" "$REPO/CORE/vhdl/main.vhd" "$REPO/CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd" "$BUILD" || fail "bench generation"
cd "$BUILD" || exit 2
for tb in tb_dotclk tb_dma_ba; do
  "$GHDL" -a "${FLAGS[@]}" "$tb.vhd" || fail "ghdl analysis $tb"
  "$GHDL" -e "${FLAGS[@]}" "$tb" || fail "elaboration $tb"
  "./$tb" > "$tb.log" 2>&1
  sed -E 's/^[^:]*:[0-9]+:[0-9]+:@[0-9a-z.]+:\(report (note|error)\): //' "$tb.log"
  grep -q "ALL CHECKS PASSED" "$tb.log" || fail "$tb"
done
echo "RESULT: PASS"
