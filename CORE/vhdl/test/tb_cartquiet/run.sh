#!/usr/bin/env bash
# Runner for the bench of the quiet Expansion Port in reset (issue #233).
#
#   CORE/vhdl/test/tb_cartquiet/run.sh
#
# gen_tb.py builds the bench from the real RTL: the whole fpga64_sid_iec.vhd (CPU, SID, CIAs and the RGB
# LUT replaced by stubs; the CPU stub restarts its program from the T65's reset state whenever the core's
# sampled reset is active), the real video_vicii_656x, fpga64_buslogic, spram and C64 RAM, the port and
# reset processes of CORE/vhdl/main.vhd spliced verbatim, and next to them the same processes of the
# reference text (default: the base commit af35472, before the rule existed) on the same core and the
# same port lines. A model cartridge answers on the lines; a model of the Kung Fu Flash 2's start holds
# /RESET until it has seen 100 quiet PHI2 periods.
#
#   q2     reset_core_n falling and rising at each of the 32 ticks of a cycle, from the soft reset and from
#          a cartridge on /RESET, lengths of 1 to 250 ticks, pulses the core never samples, pulses
#          released and asserted again within a cycle, prevent_reset, /DMA low across reset edges
#   q3     random: 1400 resets of random source, position and length, random memory maps, random /DMA
#          (the longest run, about 15 minutes on an idle machine)
#   q4     the scenario of issue #233: the Kung Fu Flash 2 model (R6, Ultimax)
#   q5     the other reset sources on R6: start-up reset, soft reset of 64 ticks, the 1024-tick mode reset
#          (PAL/NTSC), hard reset, prevent_reset
#   q5r3   the same on R3 (cartridge /RESET not sensed) with the EF3 reset counter
#   q5r4   the same on R4
#   q7     the corner part of q2 alone (prevent_reset, /DMA across reset edges and inside a reset,
#          the Expansion Port mode switched inside a reset): quick, for the mutant runner
#   q6     report: a cartridge holds the C64 in reset (Ultimax, then /GAME and /EXROM high); prints for
#          the code under test and the reference how many port lines change at and next to the PHI2 edges
#   q8     live operation without resets (issue #259): every memory map, /DMA bursts from every tick of a
#          cycle and right after CPU writes to $DFxx, "Simulate cartridge" switched outside a reset, PAL
#          and NTSC
#
# Checks in every tick of every run (see the checker process): outside the quiet window every port output
# and every signal of the spliced processes equals the reference; inside it PHI2, dot clock, BA, /RESET,
# the enables and all internal signals but the silenced ones equal the reference and the port is quiet,
# and so are all registers in front of the pins. The window must be the core's sampled reset, one tick
# late, from tick 1 to tick 1.
# The select rule of issue #259 (/ROML, /ROMH, /IO1, /IO2 asserted one tick after the address) is part of
# the expectation: the reference's four select pins are driven from its registered decode ORed with the
# same decode one tick older (taken as quiet where the window was open one tick before), below the
# unchanged overrides of handle_hardware_expansion_proc, and the pin registers under test
# (cart_pin_*_n_q) must equal that value. The main.vhd under test must have them.
#
# DIFF=1 with REF=a513108 (a reference that has the quiet port) is the differential proof of the select
# rule: no exception inside the quiet window, every output of the reference processes and the four pin
# registers are compared in every tick against the reference with exactly new(t) = old(t) or old(t-1)
# applied to the four select pins. Like every check of this bench it samples once per clk_main_i tick: it
# cannot tell a select that falls one tick after the address from one that falls half a tick after it
# (CORE/vhdl/test/tb_idun checks that property).
#
# The turbo mode (issue #87): in a main.vhd that has it, gen_tb.py splices exp_port_we (the write enable of
# the port: R/W register and data bus direction) and the turbo mode as the core gets it, and ties the turbo
# OFF (c64_turbo_mode_i = c64_turbo_speed_i = "00", EF3 heuristics and Smart detector idle). The expectations
# of this bench hold for the turbo off only, and the checker also requires, in every tick after the
# power-up cycle, core_cpu_deferred = '0' (no metavalue either), exp_port_we = c64_ram_we, io_enable = '1'
# while the CPU has the bus and at CYCLE_CPUC (so the io_enable gates of fpga64_buslogic.vhd and the CPUC
# clause of cpu_cyc are transparent) and turbo_m = "000" ("STAT turbo off" line, with the power-up cycle
# counted apart). Running it with the turbo on would need a reference that knows exp_port_we and a CPU stub
# with the turbo slots.
#
# SELF=1 DIFF=1 REF=c1ddab15 is the direct differential against a text that already has both rules
# (WIP-V6-A24X4): no transformation of the reference, no exception inside the quiet window, every output
# of the reference processes and the four pin registers compared in every tick.
#
# Environment: GHDL (default /usr/local/bin/ghdl); JOBS (parallel simulations, default 4); MAIN (the
# main.vhd under test, default the working tree's); REF (a commit for the reference text, default
# af35472) or REF_FILE (a file); DIFF=1 (see above); SELF=1 (no transformation of the reference, see
# tb_cartsel); RUNS (subset, e.g. "q4 q5"; any scenario takes a board suffix, e.g. q3r3 or q8r4); CORE_RTL
# (a folder with the core files fpga64_sid_iec.vhd, fpga64_buslogic.vhd, video_vicII_656x.vhd, spram.vhd,
# dprom.vhd, default the submodule's rtl); DUMP=1 (gen_tb.py writes a trace of the port, one line per tick
# in which a port output, the C64 RAM interface or the reset changes, to dump_<scenario>_<board>.txt in
# the build directory: for comparing two trees on the same stimulus); KEEP=1 keeps the build directory.
# Prints "RESULT: PASS" or "RESULT: FAIL ..."; exit status 0 only on PASS.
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
    # any scenario on another board, e.g. q3r3; q2 and q6 need a cartridge on /RESET, which R3/R4 do not sense
    # (on R3/R4 they fail their coverage by construction)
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
