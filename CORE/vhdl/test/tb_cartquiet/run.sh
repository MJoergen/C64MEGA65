#!/usr/bin/env bash
# Bench of the quiet Expansion Port in reset (GitHub issue #233)
#
#   CORE/vhdl/test/tb_cartquiet/run.sh
#
# gen_tb.py builds the bench from the real RTL: fpga64_sid_iec.vhd with stubs for the CPU, SID, CIAs and
# the RGB table (the CPU stub restarts its program from the reset state of the T65 while the sampled
# reset of the core is active), the real VIC-II, bus logic and C64 RAM, and the port and reset processes
# of CORE/vhdl/main.vhd. Next to them run the same processes of a reference text (default commit
# af35472, before the quiet port existed) on the same core. A model cartridge answers on the lines; a
# model of the start of the Kung Fu Flash 2 holds /RESET until it has seen 100 quiet PHI2 periods.
#
#   q2     reset_core_n falls and rises at each of the 32 ticks of a cycle, from the soft reset and from
#          a cartridge on /RESET, 1 to 250 ticks long, pulses that the core never samples, prevent_reset,
#          /DMA low across the edges of a reset
#   q3     random: 1400 resets of random source, position and length, random memory maps and /DMA
#          (about 15 minutes)
#   q4     the case of issue #233: the Kung Fu Flash 2 model (R6, Ultimax)
#   q5     the other reset sources on R6: start-up, soft reset of 64 ticks, the reset of a PAL/NTSC
#          switch (1024 ticks), hard reset, prevent_reset
#   q5r3   the same on R3 (/RESET of the cartridge not sensed) with the EF3 reset counter; q5r4 on R4
#   q6     report only: a cartridge holds the C64 in reset; how many port lines change at and next to
#          the PHI2 edges, for the code under test and for the reference
#   q7     the corner cases of q2 alone (prevent_reset, /DMA in and across a reset, the Expansion Port
#          mode switched in a reset): quick, for mutants.py
#   q8     live operation without resets (issue #259): every memory map, /DMA bursts from every tick and
#          right after writes to $DFxx, "Simulate cartridge" switched, PAL and NTSC
#
# The checker compares every tick. Outside the quiet window every port output and every signal of the
# processes equals the reference. Inside the window the port is quiet, also the registers in front of
# the pins, and PHI2, dot clock, BA, /RESET and the enables still equal the reference. The window is the
# sampled reset of the core, one tick late, from tick 1 to tick 1. The select rule of issue #259 is part
# of the expectation: the four selects of the reference become old(t) OR old(t-1) before they are
# compared with cart_pin_*_n_q of the code under test.
#
# DIFF=1 REF=a513108 (a reference with the quiet port) compares everything in every tick, with no
# exception inside the quiet window and only the transformation above. SELF=1 DIFF=1 REF=c1ddab15
# compares against a text that already has both rules, without any transformation. All checks sample
# once per tick; tb_idun checks what happens within a tick.
#
# A main.vhd with the turbo (issue #87) gets the turbo tied off, the expectations hold for the turbo off
# only. The checker also requires in every tick after the power-up cycle: core_cpu_deferred = '0',
# exp_port_we = c64_ram_we, io_enable = '1' while the CPU has the bus and at CYCLE_CPUC, turbo_m = "000"
# (line "STAT turbo off").
#
# Environment: GHDL (default /usr/local/bin/ghdl), JOBS (parallel simulations, default 4), MAIN (the
# main.vhd under test, default the one of this tree), REF (commit of the reference text, default af35472)
# or REF_FILE (a file), DIFF=1 and SELF=1 (see above; tb_cartsel uses SELF=1), RUNS (a subset, e.g.
# "q4 q5"; a board suffix runs a scenario on another board, e.g. q3r3), CORE_RTL (a folder with
# fpga64_sid_iec.vhd, fpga64_buslogic.vhd, video_vicII_656x.vhd, spram.vhd and dprom.vhd, default the rtl
# of the submodule), DUMP=1 (one line per tick in which a port output, the C64 RAM interface or the reset
# changes, into dump_<scenario>_<board>.txt in the build directory, to compare two trees), KEEP=1 keeps
# the build directory. REF needs a clone with history.
# Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ...".
# Details: doc/developers/expansion-port.md, section "Quiet port in reset"
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
JOBS="${JOBS:-4}"
MAIN="${MAIN:-$REPO/CORE/vhdl/main.vhd}"
REF="${REF:-af35472}"
RUNS="${RUNS:-q3 q2 q4 q5 q5r3 q5r4 q6 q7 q8}"
FLAGS=(--std=08 -frelaxed -fsynopsys)
RUNOPTS=(--max-stack-alloc=0 --ieee-asserts=disable)
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_cartquiet.XXXXXX")"
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }
RTL="${CORE_RTL:-$REPO/CORE/C64_MiSTerMEGA65/rtl}"   # CORE_RTL: the core files from another folder (fpga64_sid_iec, bus logic, VIC-II, spram, dprom)
if [ -n "${REF_FILE:-}" ]; then
  cp "$REF_FILE" "$BUILD/main_ref.vhd" || fail "reference file"
else
  git -C "$REPO" show "$REF:CORE/vhdl/main.vhd" > "$BUILD/main_ref.vhd" || fail "reference text $REF"
fi
python3 -I "$HERE/gen_tb.py" "$MAIN" "$BUILD/main_ref.vhd" "$RTL/fpga64_sid_iec.vhd" "$BUILD" || fail "bench generation"
cd "$BUILD" || exit 2
for f in "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" \
         "$RTL/fpga64_buslogic.vhd" video_vicII_656x_tb.vhd tb_cartquiet_pkg.vhd fpga64_sid_iec_tb.vhd \
         port_ref.vhd tb_cartquiet.vhd; do
  "$GHDL" -a "${FLAGS[@]}" "$f" > analysis.log 2>&1 || { cat analysis.log; fail "ghdl analysis $(basename "$f")"; }
done
"$GHDL" -e "${FLAGS[@]}" tb_cartquiet > elab.log 2>&1 || { cat elab.log; fail "elaboration"; }
run() { # tag
  local tag="$1" g=()
  case "$tag" in
    q2|q3|q4|q5|q6|q7|q8) g=("-gSCEN=$tag") ;;
    q5r3) g=("-gSCEN=q5" "-gG_BOARD=MEGA65_R3") ;;
    q5r4) g=("-gSCEN=q5" "-gG_BOARD=MEGA65_R4") ;;
    # any scenario on another board, e.g. q3r3. q2 and q6 fail their coverage on R3/R4: they need a
    # cartridge that pulls /RESET, and these boards cannot sense it
    q[2-8]r[3-6]) g=("-gSCEN=${tag%r?}" "-gG_BOARD=MEGA65_R${tag##*r}") ;;
    *) echo "unknown run $tag"; return ;;
  esac
  local t0; t0=$(date +%s)
  ./tb_cartquiet "${RUNOPTS[@]}" "${g[@]}" > "$tag.log" 2>&1
  echo "  simulated $tag ($(( $(date +%s) - t0 )) s)"
}
echo "simulating (JOBS=$JOBS) ..."
for r in $RUNS; do
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do sleep 1; done
  run "$r" &
done
wait
verdict=PASS; failed=""
for r in $RUNS; do
  echo "===== $r"
  sed -E 's/^[^:]*:[0-9]+:[0-9]+:@[0-9a-z.]+:\(report (note|error|failure)\): //' "$r.log" | grep -v "^TABLE" | grep -v "^EDGES" | head -60
  grep "^EDGES" "$r.log" | sed 's/^EDGES //'
  if ! grep -q "ALL CHECKS PASSED" "$r.log"; then verdict=FAIL; failed="$failed $r"; fi
done
if grep -q "^.*TABLE" q4.log 2>/dev/null; then
  echo "===== q4 tick tables"
  sed -E 's/^[^:]*:[0-9]+:[0-9]+:@[0-9a-z.]+:\(report (note|error|failure)\): //' q4.log | grep "^TABLE" | sed 's/^TABLE //'
fi
if [ "$verdict" = PASS ]; then echo "RESULT: PASS"; else echo "RESULT: FAIL$failed"; exit 1; fi
