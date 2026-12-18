#!/usr/bin/env bash
# EasyFlash 3 reset bench (GitHub issue #233): the EF3 starts its cartridge modes on the real RTL (CPU,
# VIC-II, bus logic, the reset and Expansion Port processes of main.vhd), with the real VHDL of the CPLD
# of the EF3 at the port pins. The EF3 holds /GAME low during its own reset. Does it let go of /GAME
# before the CPU fetches the reset vector, at every raster position, so that the CPU reads the right one?
#
#   CORE/vhdl/test/tb_ef3reset/run.sh [smoke|default|extra|all|negative]
#
#   smoke     modes $07 and $00 on R6 and R3, 8 iterations each
#   default   modes $07 ("all cartridges off") and $00 (EasyFlash) on R6 (the EF3 pulls /RESET and the
#             core senses it) and on R3 (the reset of C_EF3_RESET_LEN cycles that the core makes itself):
#             the power-on start, then 252 iterations per board and mode (four phases of the EF3 clock)
#             whose first live cycle after the reset covers all 63 cycles of a PAL line
#   extra     modes $04 (AR) and $05 (SS5) on R6 and R3, and R6 with a slow (1000 ns) and a fast
#             (100 ns) rise of /RESET
#   all       default and extra
#   negative  negative control: MAIN_VHD with the quiet port held five cycles longer (needs
#             cart_quiet_proc); PASS when the bench sees mode $07 read a wrong vector
#
# Environment: GHDL (default /usr/local/bin/ghdl), JOBS (parallel simulations, default 2), MAIN_VHD
# (another main.vhd, default the one of this tree), EF3_SRC (required: the src folder of the EasyFlash 3
# core, https://gitlab.com/easyflash/easyflash3-core), EXPECT_QUIET=1 (also check that the port is quiet
# in the reset cycles of the core), SUMMARY (write the margins as JSON for "eval.py --compare base.json
# new.json"), KEEP=1, BUILD. Prints one line per iteration (IT ...) and the tables of eval.py, and ends
# with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ...".
# Details: doc/developers/expansion-port.md, section "Quiet port in reset"
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
MODE="${1:-default}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
JOBS="${JOBS:-2}"
MAIN_VHD="${MAIN_VHD:-$REPO/CORE/vhdl/main.vhd}"
EF3_SRC="${EF3_SRC:-}"
EXPECT_QUIET="${EXPECT_QUIET:-0}"
FLAGS=(--std=08 -frelaxed -fsynopsys)
RUNOPTS=(--max-stack-alloc=0 --ieee-asserts=disable)
if [ -n "${BUILD:-}" ]; then mkdir -p "$BUILD"; KEEP=1; else BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_ef3reset.XXXXXX")"; fi
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }
[ -n "$EF3_SRC" ] && [ -f "$EF3_SRC/reset_generator.vhdl" ] || fail "EF3_SRC must name the src folder of the EasyFlash 3 core (reset_generator.vhdl, ef3.vhdl, ...)"
RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
if [ "$MODE" = negative ]; then
  # negative control: cart_quiet_proc of MAIN_VHD holds the port quiet for five more cycles after the reset
  # of the core. Then the EF3 sees no /ROMH before the CPU fetches $FFFC, the vector comes from the
  # cartridge, and mode $07 has to fail. PASS: the bench catches it.
  python3 -I - "$MAIN_VHD" "$BUILD/main_negative.vhd" <<'EOF2' || fail "negative control: cart_quiet_proc not found in main.vhd (needs the quiet port)"
import sys
s = open(sys.argv[1]).read()
a = "        cart_quiet <= not reset_core_n;\n"
d = "  signal   cart_quiet_q "
if s.count(a) != 1 or s.count(d) != 1:
    sys.exit(1)
s = s.replace(a, "        tb_neg_q <= tb_neg_q(3 downto 0) & (not reset_core_n);\n"
                 "        cart_quiet <= (not reset_core_n) or tb_neg_q(0) or tb_neg_q(1) or tb_neg_q(2) or tb_neg_q(3) or tb_neg_q(4);\n")
s = s.replace(d, "  signal   tb_neg_q          : std_logic_vector(4 downto 0) := (others => '1');\n" + d)
open(sys.argv[2], 'w').write(s)
EOF2
  MAIN_VHD="$BUILD/main_negative.vhd"
fi
python3 -I "$HERE/gen_tb.py" "$MAIN_VHD" "$RTL/fpga64_sid_iec.vhd" "$EF3_SRC" "$BUILD" || fail "bench generation"
cd "$BUILD" || exit 2
for f in tb_ef3reset_pkg.vhd "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" \
         "$RTL/t65/T65_Pack.vhd" "$RTL/t65/T65_ALU.vhd" "$RTL/t65/T65_MCode.vhd" "$RTL/t65/T65.vhd" "$RTL/cpu_6510.vhd" \
         "$RTL/fpga64_buslogic.vhd" video_vicII_656x_tb.vhd fpga64_sid_iec_tb.vhd "$REPO/CORE/vhdl/cartridge_heuristics.vhd" \
         ef3/exp_bus_ctrl.vhdl ef3/reset_generator.vhdl ef3/freezer.vhdl ef3/cart_easyflash.vhdl ef3/cart_io2ram.vhdl \
         ef3/cart_kernal.vhdl ef3/cart_ar.vhdl ef3/cart_ss5.vhdl ef3/cart_usb.vhdl ef3/ef3.vhdl tb_ef3reset.vhd; do
  "$GHDL" -a "${FLAGS[@]}" "$f" > analysis.log 2>&1 || { cat analysis.log; fail "ghdl analysis $(basename "$f")"; }
done
"$GHDL" -e "${FLAGS[@]}" tb_ef3reset > elab.log 2>&1 || { cat elab.log; fail "elaboration"; }

QG=()
[ "$EXPECT_QUIET" = 1 ] && QG=(-gEXPECT_QUIET=true)
run() { # tag generics...
  local tag="$1"; shift
  ./tb_ef3reset "${RUNOPTS[@]}" "-gTAG=$tag" ${QG[@]+"${QG[@]}"} "$@" > "$tag.log" 2>&1
  echo "  simulated $tag: $(grep -c '^IT ' "$tag.log") iterations, $(grep -c '^IT .* FAIL' "$tag.log") failed"
}
batch() {
  local n=0 r
  for r in "$@"; do
    # shellcheck disable=SC2086
    run $r &
    n=$((n + 1)); if [ $((n % JOBS)) -eq 0 ]; then wait; fi
  done
  wait
}
cfg() { # board mode iterations phase_ps start_pos rc_ns
  local b="$1" m="$2" n="$3" ph="$4" sp="$5" rc="$6"
  echo "${b}_m${m}_p${ph}_s${sp}_rc${rc} -gG_BOARD=MEGA65_${b} -gMODE=$((16#$m)) -gRAM_FILE=ram_m${m}.hex -gN_ITER=$n -gEF3_PH_PS=$ph -gSTART_POS=$sp -gRC_NS=$rc"
}
RUNS=()
case "$MODE" in
  smoke)   for b in R6 R3; do for m in 07 00; do RUNS+=("$(cfg $b $m 8 0 0 300)"); done; done ;;
  negative) for b in R6 R3; do RUNS+=("$(cfg $b 07 63 0 0 300)"); done ;;
  default|extra|all) ;;
  *) fail "unknown mode $MODE" ;;
esac
if [ "$MODE" = default ] || [ "$MODE" = all ]; then
  # four start phases of the EF3's clock: whether the EF3 sees a one-tick /ROMH depends on it
  for b in R6 R3; do for m in 07 00; do
    RUNS+=("$(cfg $b $m 63 0 0 300)" "$(cfg $b $m 63 10000 31 300)" "$(cfg $b $m 63 20000 15 300)" "$(cfg $b $m 63 30000 47 300)")
  done; done
fi
if [ "$MODE" = extra ] || [ "$MODE" = all ]; then
  for b in R6 R3; do for m in 04 05; do RUNS+=("$(cfg $b $m 63 0 0 300)" "$(cfg $b $m 63 20000 31 300)"); done; done
  RUNS+=("$(cfg R6 07 63 9000 7 1000)" "$(cfg R6 00 63 9000 7 1000)" "$(cfg R6 07 63 31000 40 100)" "$(cfg R6 07 63 20000 40 100)")
fi
batch "${RUNS[@]}"
cat ./*_p*.log | grep -E '^(IT|END) ' > all_it.txt
grep -L '^END ' ./*.log | grep -v -e analysis.log -e elab.log > unfinished.txt
if [ "$MODE" = negative ]; then
  python3 -I "$HERE/eval.py" all_it.txt 0 > eval_negative.txt
  NV="$(grep -c 'FAIL.* vector ' all_it.txt)"
  sed -n '/^== /p' eval_negative.txt
  if [ "$NV" -gt 0 ]; then
    echo "RESULT: PASS (negative control: with the port quiet five cycles longer, $NV iterations of mode \$07 read a wrong reset vector)"
    exit 0
  fi
  fail "negative control: the bench did not catch a port that stays quiet five cycles too long"
fi
NEED_COVER=$([ "$MODE" = smoke ] && echo 0 || echo 1) python3 -I "$HERE/eval.py" all_it.txt "$EXPECT_QUIET" ${SUMMARY:+"$SUMMARY"} || { [ -s unfinished.txt ] && echo "unfinished: $(cat unfinished.txt)"; exit 1; }
[ -s unfinished.txt ] && fail "simulations without END line: $(cat unfinished.txt)"
exit 0
