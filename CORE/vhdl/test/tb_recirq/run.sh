#!/usr/bin/env bash
# Runner for the REC interrupt bench (issue #259): the "Interrupt Register" step of the CMD
# 1750/1750XL REU test on the real RTL (CPU, VIC-II, bus logic, the Expansion Port processes of
# main.vhd) against a behavioral MOS 8726 REC with interrupt logic at the port pins, at every
# alignment of the test to the raster.
#
#   CORE/vhdl/test/tb_recirq/run.sh [default|controls|release|a24x2|variants|all|smoke]
#
#   default    display on, no sprites, the REC timing of tb_vicdma: one iteration of the test for
#              each of the 461 cycle positions of a badline-to-badline block in which the CPU runs
#              (three simulations, one third of the positions each), plus iterations in the border
#   controls   display on with eight sprites (the same sweep) and display off
#   release    how the core lets go of BA, R/W, /IO1 and /IO2 at the start of a DMA (228 short runs,
#              display off: the effect does not depend on the raster). The matrix varies the tick
#              from which /DMA is low after the command write (N = 31, 0, 1, 2, 3), how long a line
#              that nobody drives keeps its last level before the pull-up wins (K = 0, 8, 16, 24, 40
#              ticks, forever), when the REC clears its status after a read of register 0 (on the
#              PHI2 edge, on the /IO2 edge, unclocked), whether it honors register accesses during
#              its own DMA, and when it sets status and /IRQ. Measured: nothing of this. N, K and
#              the REC's reaction to /IO2 outside a clocked read are assumptions about the 8726
#              and the board; the matrix shows what the core does for each and what would follow.
#              PASS: the core never releases /IO1, /IO2 or R/W at a low level and the test returns
#              0 in every configuration. FAIL names the configurations.
#   a24x2      negative control of the release matrix: the same 228 runs on a main.vhd from which
#              the hand-over at the start of a DMA is taken out by a text substitution (the
#              behavior of WIP-V6-A24X2). The matrix has to fail there, with control lines
#              released at a low level and configurations that return 1 (about 7 minutes).
#   variants   the other REC timing assumptions nobody has measured, one changed per run: 25 quick
#              runs with the display off, 7 of them again with a reduced sweep and the display on
#   all        default + controls + release + variants
#   turbo      the test with the turbo mode (issue #87) Smart at 2x, 3x and 4x and with it off: display off, display
#              on, eight sprites, and the REC timings a0, a31, a10n, r10, r20 of the variants; evaluated by
#              eval_turbo.py (the REC sees the same events as with the turbo mode off, the monitors of the bench
#              find no access that waits during a DMA, no /IO1 or /IO2 after a turbo slot, no R/W low for an
#              access that waits). Not part of all.
#   smoke      a quick check of the bench itself (a few iterations)
#
# Environment: GHDL (default /usr/local/bin/ghdl), JOBS (parallel simulations, default 3),
# MAIN_VHD (another main.vhd to splice, default the one of this tree), SID_VHD (another
# fpga64_sid_iec.vhd, default the one of this tree; for mutants), KEEP=1 (keep the build
# directory and print it), BUILD (use this build directory).
# Prints "RESULT: PASS" or "RESULT: FAIL ..."; exit status 0 only on PASS. PASS means: the runs
# with the default REC model (default, controls, smoke) show no anomaly, and the release matrix
# meets the condition above (a24x2: fails in the expected way). The variants runs are findings,
# listed in a table.
set -u
MODE="${1:-default}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
JOBS="${JOBS:-3}"
MAIN_VHD="${MAIN_VHD:-$REPO/CORE/vhdl/main.vhd}"
# -fsynopsys: the MiSTer files use ieee.std_logic_unsigned
FLAGS=(--std=08 -frelaxed -fsynopsys)
RUNOPTS=(--max-stack-alloc=0 --ieee-asserts=disable)
if [ -n "${BUILD:-}" ]; then mkdir -p "$BUILD"; KEEP=1; else BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_recirq.XXXXXX")"; fi
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }
if [ "$MODE" = a24x2 ]; then
  # the release matrix once more, by this script itself, on the main.vhd without the hand-over
  python3 -I - "$MAIN_VHD" "$BUILD/main_a24x2.vhd" <<'EOF' || fail "negative control: the hand-over was not found in main.vhd"
import sys
s = open(sys.argv[1]).read()
old = "        cart_ba_recharge     <= '1';\n        cart_ba_drive_high   <= core_ba;\n"
new = "        cart_ba_recharge     <= '0';\n        cart_ba_drive_high   <= '0';\n"
if s.count(old) != 1:
    sys.exit(1)
open(sys.argv[2], 'w').write(s.replace(old, new))
EOF
  MAIN_VHD="$BUILD/main_a24x2.vhd" BUILD="$BUILD/matrix" KEEP=1 "${BASH_SOURCE[0]}" release > "$BUILD/a24x2.log" 2>&1
  RC=$?
  sed -n '/^== release/,$p' "$BUILD/a24x2.log"
  LOW="$(sed -n 's/^RESULT: FAIL .*release matrix: \([0-9][0-9]*\) releases of the control transceiver with \/IO1, \/IO2 or R\/W low.*/\1/p' "$BUILD/a24x2.log")"
  ERR1="$(grep -c '^RESULT: FAIL .*configurations do not return 0' "$BUILD/a24x2.log")"
  if [ "$RC" -ne 0 ] && [ -n "$LOW" ] && [ "$LOW" -gt 0 ] && [ "$ERR1" -gt 0 ]; then
    echo "RESULT: PASS (negative control: without the hand-over the release matrix fails, $LOW releases of the control transceiver with a line low)"
    exit 0
  fi
  fail "negative control: the release matrix did not fail in the expected way without the hand-over (see the output above)"
fi
RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
DIS="$REPO/doc/fix-issue-259/decoded/cmd-reutest-ml-3000.dis"
python3 -I "$HERE/gen_tb.py" "$MAIN_VHD" "${SID_VHD:-$RTL/fpga64_sid_iec.vhd}" "$DIS" "$BUILD" || fail "bench generation"
cd "$BUILD" || exit 2
for f in "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" \
         "$RTL/t65/T65_Pack.vhd" "$RTL/t65/T65_ALU.vhd" "$RTL/t65/T65_MCode.vhd" "$RTL/t65/T65.vhd" "$RTL/cpu_6510.vhd" \
         "$RTL/fpga64_buslogic.vhd" "$RTL/video_vicII_656x.vhd" tb_recirq_pkg.vhd fpga64_sid_iec_tb.vhd tb_recirq.vhd; do
  "$GHDL" -a "${FLAGS[@]}" "$f" > analysis.log 2>&1 || { cat analysis.log; fail "ghdl analysis $(basename "$f")"; }
done
"$GHDL" -e "${FLAGS[@]}" tb_recirq > elab.log 2>&1 || { cat elab.log; fail "elaboration"; }

QUIET=0
run() { # tag generics...
  local tag="$1"; shift
  printf '%s\n' "$@" > "$tag.args"
  ./tb_recirq "${RUNOPTS[@]}" "-gTAG=$tag" "$@" > "$tag.log" 2>&1
  [ "$QUIET" = 1 ] || echo "  simulated $tag ($*) $(grep -c ' END ' "$tag.log") iterations"
}
# run the given "tag generics..." lines, JOBS at a time
batch() {
  local n=0 r
  for r in "$@"; do
    # shellcheck disable=SC2086
    run $r &
    n=$((n + 1)); if [ $((n % JOBS)) -eq 0 ]; then wait; fi
  done
  wait
}
# mask files: the block positions (0..503) a run has to cover
mask() { # file python-expression-in-p
  python3 -I -c "
import sys
open(sys.argv[1], 'w').write(''.join('1\n' if ($2) else '0\n' for p in range(504)))" "$1"
}
learn() { # cfg: BA of every cycle of a frame
  [ -s "bamap_$1.txt" ] && return
  run "learn_$1" "-gRAM_FILE=ram_$1.hex" -gLEARN_ONLY=true
  mv "learn_$1.bamap" "bamap_$1.txt" || fail "no BA map for $1"
}
sweep() { # tag cfg [generics]: the full sweep in three simulations
  local k x="${3:-}"
  learn "$2"
  for k in 0 1 2; do mask "mask_m3_$k.txt" "p % 3 == $k"; done
  batch "${1}0 -gRAM_FILE=ram_$2.hex -gBAMAP_FILE=bamap_$2.txt -gMASK_FILE=mask_m3_0.txt $x" \
        "${1}1 -gRAM_FILE=ram_$2.hex -gBAMAP_FILE=bamap_$2.txt -gMASK_FILE=mask_m3_1.txt $x" \
        "${1}2 -gRAM_FILE=ram_$2.hex -gBAMAP_FILE=bamap_$2.txt -gMASK_FILE=mask_m3_2.txt $x"
  RUNS+=("${1}0" "${1}1" "${1}2")
}
DOFF="-gRAM_FILE=ram_doff.hex -gNO_MAP=true -gFILL_PER_FRAME=1000"

RUNS=()
if [ "$MODE" = smoke ]; then
  learn don
  mask mask_smoke.txt "p in (43, 100, 200, 300, 400, 465, 470, 475, 480, 485, 490, 495, 500, 503)"
  batch "smoke -gRAM_FILE=ram_don.hex -gBAMAP_FILE=bamap_don.txt -gMASK_FILE=mask_smoke.txt -gTT_FROM=0 -gTT_TO=1"
  RUNS+=(smoke)
fi
if [ "$MODE" = default ] || [ "$MODE" = all ]; then
  echo "default sweep (about 4 minutes) ..."
  sweep don don
fi
if [ "$MODE" = controls ] || [ "$MODE" = all ]; then
  echo "controls: sprites (about 6 minutes), display off ..."
  # block positions are counted from the badlines: take their place from the map without sprites
  # (a sprite stall next to a badline stall would shift it)
  learn don
  FB="$(sed -n 's/.*STAT learn_don fb //p' learn_don.log)"; LB="$(sed -n 's/.*STAT learn_don lb //p' learn_don.log)"
  [ -n "$FB" ] && [ -n "$LB" ] || fail "no badline position in learn_don.log"
  sweep spr spr "-gFB_OVERRIDE=$FB -gLB_OVERRIDE=$LB -gMAX_FRAMES=40"
  batch "doff $DOFF -gMAX_ITER=64"
  RUNS+=(doff)
fi
if [ "$MODE" = release ] || [ "$MODE" = all ]; then
  echo "release matrix (228 short runs, about 5 minutes) ..."
  QUIET=1
  LIST=()
  for n in 31 0 1 2 3; do for k in 0 8 16 24 40 1000000; do for s in 0 1 2; do for d in false true; do
    for q in 0 1 2; do
      # the interrupt timing only matters where the lines are released low and stay low
      if [ "$q" != 1 ] && { [ "$n" -gt 0 ] && [ "$n" != 31 ] || [ "$k" -lt 40 ]; }; then continue; fi
      t="rl_n${n}_k${k}_s${s}_d${d:0:1}_q${q}"
      LIST+=("$t $DOFF -gMAX_ITER=3 -gDMA_ASSERT_TICK=$n -gFLOAT_TICKS=$k -gSTATUS_CLEAR=$s -gREC_DMA_REGS=$d -gIRQ_MODE=$q")
      RUNS+=("$t")
    done
  done; done; done; done
  batch "${LIST[@]}"
  QUIET=0
fi
if [ "$MODE" = variants ] || [ "$MODE" = all ]; then
  echo "variants (25 quick runs with the display off, 7 with a reduced sweep; about 7 minutes) ..."
  QUIET=1
  LIST=()
  for v in "a31 -gDMA_ASSERT_TICK=31" "a0 -gDMA_ASSERT_TICK=0" "a2 -gDMA_ASSERT_TICK=2" "a3 -gDMA_ASSERT_TICK=3" \
           "a4 -gDMA_ASSERT_TICK=4" "a8 -gDMA_ASSERT_TICK=8" "a10 -gDMA_ASSERT_TICK=10" "a14 -gDMA_ASSERT_TICK=14" \
           "next -gFIRST_ACC_NEXT=true" "a10next -gDMA_ASSERT_TICK=10 -gFIRST_ACC_NEXT=true" \
           "a14next -gDMA_ASSERT_TICK=14 -gFIRST_ACC_NEXT=true" \
           "r31 -gDMA_RELEASE_TICK=31" "r0 -gDMA_RELEASE_TICK=0" "r1 -gDMA_RELEASE_TICK=1" "r4 -gDMA_RELEASE_TICK=4" \
           "r8 -gDMA_RELEASE_TICK=8" "r10 -gDMA_RELEASE_TICK=10" "r20 -gDMA_RELEASE_TICK=20" \
           "q0 -gIRQ_MODE=0" "q2 -gIRQ_MODE=2" "s1 -gSTATUS_CLEAR=1" "s2 -gSTATUS_CLEAR=2" \
           "d1 -gREC_RD_DELAY=1" "d2 -gREC_RD_DELAY=2" "khold -gFLOAT_TICKS=1000000"; do
    LIST+=("v_${v%% *} $DOFF -gMAX_ITER=6 ${v#* }")
    RUNS+=("v_${v%% *}")
  done
  batch "${LIST[@]}"
  QUIET=0
  # display on: the alignments in which a command write, a REC access, an interrupt sequence or a
  # status read falls within a few cycles of a stall boundary (taken from the default sweep), every other one
  learn don
  mask mask_red.txt "((188 <= p <= 199 or 221 <= p <= 244 or 319 <= p <= 330 or 352 <= p <= 375) and p % 2 == 0) or p in (239, 325)"
  V="-gRAM_FILE=ram_don.hex -gBAMAP_FILE=bamap_don.txt -gMASK_FILE=mask_red.txt"
  LIST=()
  for v in "a8 -gDMA_ASSERT_TICK=8" "a10next -gDMA_ASSERT_TICK=10 -gFIRST_ACC_NEXT=true" "r10 -gDMA_RELEASE_TICK=10" \
           "q2 -gIRQ_MODE=2" "s2 -gSTATUS_CLEAR=2" "khold -gFLOAT_TICKS=1000000" \
           "a0k40s1 -gDMA_ASSERT_TICK=0 -gFLOAT_TICKS=40 -gSTATUS_CLEAR=1"; do
    LIST+=("v_${v%% *}_don $V ${v#* }")
    RUNS+=("v_${v%% *}_don")
  done
  batch "${LIST[@]}"
fi
if [ "$MODE" = turbo ]; then
  echo "turbo: the test with the turbo mode Smart at 2x, 3x and 4x and with it off (36 runs, about 6 minutes) ..."
  QUIET=1
  LIST=()
  DONT="-gNO_MAP=true -gFILL_PER_FRAME=1000 -gMAX_ITER=100 -gMAX_FRAMES=12"
  for sp in off 0 1 2; do
    if [ "$sp" = off ]; then T="-gTURBO_MODE=0"; else T="-gTURBO_MODE=2 -gTURBO_SPEED=$sp"; fi
    for v in "doff $DOFF -gMAX_ITER=64" "don -gRAM_FILE=ram_don.hex $DONT" "spr -gRAM_FILE=ram_spr.hex $DONT" \
             "a0 $DOFF -gMAX_ITER=32 -gDMA_ASSERT_TICK=0" "a31 $DOFF -gMAX_ITER=32 -gDMA_ASSERT_TICK=31" \
             "a10n $DOFF -gMAX_ITER=32 -gDMA_ASSERT_TICK=10 -gFIRST_ACC_NEXT=true" "r10 $DOFF -gMAX_ITER=32 -gDMA_RELEASE_TICK=10" \
             "r20 $DOFF -gMAX_ITER=32 -gDMA_RELEASE_TICK=20" "r20don -gRAM_FILE=ram_don.hex $DONT -gDMA_RELEASE_TICK=20"; do
      LIST+=("tu_${v%% *}_$sp ${v#* } $T")
      RUNS+=("tu_${v%% *}_$sp")
    done
  done
  batch "${LIST[@]}"
  QUIET=0
  python3 -I "$HERE/eval_turbo.py" "$BUILD" "${RUNS[@]}"
  exit $?
fi
python3 -I "$HERE/eval.py" "$BUILD" "$MODE" "${RUNS[@]}"
