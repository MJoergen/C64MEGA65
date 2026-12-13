#!/usr/bin/env bash
# Runner for the bench of the select rule of issue #259: /ROML, /ROMH, /IO1 and /IO2 are asserted one
# clk_main_i tick after the address and R/W of their access reach the Expansion Port, and released at the
# edge at which the address and R/W change again.
#
#   CORE/vhdl/test/tb_cartsel/run.sh [default|full]
#
# The bench is built by CORE/vhdl/test/tb_cartquiet/gen_tb.py (the real fpga64_sid_iec.vhd with the real
# VIC-II, bus logic and C64 RAM, a CPU stub, the port and reset processes of the main.vhd under test spliced
# verbatim, a model cartridge, a /DMA master, the stimulus scenarios) with SELF=1: the reference instance of
# that bench is the text under test itself, so its comparisons hold trivially, and the verdict rests on the
# reference-free checks of the process selchk, in every tick of the hardware slot mode, for every select
# while the FPGA drives it:
#   S1  /ROML, /IO1, /IO2 always, and /ROMH of a CPU access: the select falls one tick after the edge at
#       which the address and R/W of its access reached the pins, never at an edge at which an address pin
#       or R/W changes. The one exception, counted and printed: /ROMH of a VIC-II fetch in the PHI2-low half
#       (Ultimax) falls at the edge into tick 2 at which the fetch address replaces the stale VIC address of
#       tick 1, when that stale address decoded to ROMH too. /ROMH never falls one tick ahead of the fetch
#       address (edge into tick 1, the base's behavior). Not judged by S1 (counted and printed): falls in the
#       tick in which a /DMA begins or ends (the address on the port changes its source there) and falls
#       within 64 ticks after the model cartridge switched the memory map (/GAME, /EXROM) in the middle of
#       a cycle. Both are benign for the rule: outside /DMA the port address changes only at the edges into
#       ticks 1, 2 and 17 (or 18 when BA is low), and a fall at edge t needs the decode low in the two ticks
#       before it, one of which then belongs to the VIC-II, so only /ROMH can be concerned.
#   S2  the pin equals the registered decode (registered with the address and R/W pins) ORed with its value
#       one tick older: it falls one tick after the registered decode, rises with it, and a one-tick pulse
#       of the registered decode (counted) never reaches a pin; while a cartridge holds /DMA low the FPGA
#       drives /IO1 and /IO2 only high
#   S3  address or R/W changes under a low select are counted by tick (report); the registered decode (the
#       select of the base) must be low on both sides of such an edge, i.e. they occur exactly where the
#       base has them (a VIC /ROMH continuing into a CPU access of ROMH and the like)
#   S4  outside /DMA (and not in the tick in which it ends): the data bus is released from the tick before a
#       read select falls until it rises; a write has its byte driven from the tick before the fall until
#       the rise, except at tick 0 when the live decode of the next VIC-II fetch from the cartridge turns
#       the bus (as on the base; counted)
#   S5  (report) per kind of fall (CPU access, VIC /ROMH, /DMA): which other port lines change at the same
#       edge (address, R/W, data, data direction, PHI2, dot clock, BA, /RESET, other selects, /DMA, /GAME
#       or /EXROM)
# and on the tick table that selchk measures (SELTAB lines, PAL and NTSC; falls of the first 64 ticks after
# the model cartridge switched the memory map, and falls at the edges of a /DMA, are left out), checked by
# this script: PHI2 rises at the edge into tick 17 and falls into tick 31; outside /DMA /ROML, /IO1 and
# /IO2 fall only at the edge into tick 18, /ROMH only at 18 (CPU access), 19 (PHI2-high VIC fetch), 3 and
# 2 (PHI2-low VIC fetch, see S1); no select falls at 17 or 1; every select falls at 18 and /ROMH at 3, in
# PAL and in NTSC. The rises and lengths of the table are printed only, not checked: S2 already ties every
# release to the edge at which the registered decode rises (released as on the base); they also include
# the one-tick selects at the end of a /DMA released in the middle of a cycle.
#
# Resolution: the bench samples once per clk_main_i tick, so it cannot tell a select that falls one tick
# after the address from one that falls half a tick after it (a pin register on the falling clock edge
# would pass). That property is checked by the Idun bench (CORE/vhdl/test/tb_idun: address to select fall
# at least one full tick, with a mutant that uses falling-edge pin registers).
# The checks of tb_cartquiet run as well (quiet port in reset, coverage of the scenarios).
#
#   default  q8 (live operation: every memory map, /DMA bursts from every tick and right after CPU writes to
#            $DFxx, "Simulate cartridge" switched outside a reset, PAL then NTSC), q2 (resets at every tick),
#            q4 (Kung Fu Flash 2 start in Ultimax mode: the vector fetch $FFFC has /ROMH low for 15 ticks from
#            tick 18, or for 16 ticks from tick 17 when /ROMH of the VIC-II fetch before it continues, as it does
#            in this scenario), q5, q7
#   full     default plus q3 (random, about 7 minutes alone), q5r3, q5r4, q6
#
# With the turbo work (issue #87) in main.vhd, the generator splices exp_port_we and ties the turbo off
# (see the header of tb_cartquiet/run.sh); the bench holds for the turbo off only.
#
# Environment: GHDL (default /usr/local/bin/ghdl); JOBS (parallel simulations, default 2); MAIN (the
# main.vhd under test, default the working tree's); RUNS (overrides the scenario list; a board suffix
# runs a scenario on another board, e.g. q8r3); CORE_RTL (core files from another folder, see
# tb_cartquiet/run.sh); KEEP=1 keeps the build directory. Prints "RESULT: PASS" or "RESULT: FAIL ..."; exit status 0 only on PASS.
set -u
MODE="${1:-default}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
JOBS="${JOBS:-2}"
MAIN="${MAIN:-$REPO/CORE/vhdl/main.vhd}"
case "$MODE" in
  default) DEF="q8 q2 q4 q5 q7" ;;
  full)    DEF="q8 q3 q2 q4 q5 q5r3 q5r4 q6 q7" ;;
  *) echo "usage: run.sh [default|full]"; exit 2 ;;
esac
RUNS="${RUNS:-$DEF}"
FLAGS=(--std=08 -frelaxed -fsynopsys)
RUNOPTS=(--max-stack-alloc=0 --ieee-asserts=disable)
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_cartsel.XXXXXX")"
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }
RTL="${CORE_RTL:-$REPO/CORE/C64_MiSTerMEGA65/rtl}"   # CORE_RTL: the core files from another folder (fpga64_sid_iec, bus logic, VIC-II, spram, dprom)
SELF=1 python3 -I "$HERE/../tb_cartquiet/gen_tb.py" "$MAIN" "$MAIN" "$RTL/fpga64_sid_iec.vhd" "$BUILD" || fail "bench generation"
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
strip() { sed -E 's/^[^:]*:[0-9]+:[0-9]+:@[0-9a-z.]+:\(report (note|error|failure)\): //' "$1"; }
for r in $RUNS; do
  echo "===== $r"
  strip "$r.log" | grep -E "^(FAIL|SEL |KFF2 model: reset vector|STAT select rule|STAT live ticks|CHECKS FAILED|ALL CHECKS)" | head -40
  if ! grep -q "ALL CHECKS PASSED" "$r.log"; then verdict=FAIL; failed="$failed $r"; fi
done
# the tick table of q8 (live operation, PAL and NTSC), and its check
if [ -f q8.log ]; then
  echo "===== tick table (q8)"
  strip q8.log | grep "^SELTAB" | sed 's/^SELTAB //'
  strip q8.log | grep "^SELTAB" > seltab.txt
  python3 -I - seltab.txt <<'PYEOF' || { verdict=FAIL; failed="$failed tick-table"; }
import re, sys
std, tab = None, {}
for ln in open(sys.argv[1]):
    ln = ln.rstrip("\n")[len("SELTAB "):]
    if ln.startswith("====="):
        std = "NTSC" if "NTSC" in ln else "PAL"; tab[std] = {}
        continue
    name, _, rest = ln.partition(":")
    if name.startswith("/"):
        parts = rest.split("|")
        sel = name.split()[0]
        tab[std][sel + " falls"] = {int(p): int(c) for p, c in re.findall(r"(\d+)x(\d+)", parts[0])}   # rises: printed only (S2)
    else:
        tab[std][name] = {int(p): int(c) for p, c in re.findall(r"(\d+)x(\d+)", rest)}
bad = []
for s in ("PAL", "NTSC"):
    t = tab.get(s)
    if not t:
        bad.append(f"{s}: no tick table"); continue
    if set(t["PHI2 rises"]) != {17}: bad.append(f"{s}: PHI2 rises at {sorted(t['PHI2 rises'])}, expected 17")
    if set(t["PHI2 falls"]) != {31}: bad.append(f"{s}: PHI2 falls at {sorted(t['PHI2 falls'])}, expected 31")
    for x in ("/ROML", "/IO1", "/IO2"):
        f = t[x + " falls"]
        if set(f) - {18}: bad.append(f"{s}: {x} falls at {sorted(f)} outside /DMA, expected only 18")
        if f.get(18, 0) == 0: bad.append(f"{s}: {x} never falls at 18")
    f = t["/ROMH falls"]
    # 18: CPU access (or a PHI2-high VIC fetch whose address is on the pins from 17), 19: PHI2-high VIC fetch
    # (address from 18), 3: PHI2-low VIC fetch (address from 2), 2: PHI2-low VIC fetch whose decode was already
    # low for the address of tick 1 (selchk S1 judges whether the address changed at that edge)
    if set(f) - {2, 3, 18, 19}: bad.append(f"{s}: /ROMH falls at {sorted(f)} outside /DMA, expected only 2, 3, 18, 19")
    if f.get(18, 0) == 0 or f.get(3, 0) == 0: bad.append(f"{s}: /ROMH never falls at 18 or never at 3")
    for x in ("/ROML", "/ROMH", "/IO1", "/IO2"):
        if 17 in t[x + " falls"] or 1 in t[x + " falls"]: bad.append(f"{s}: {x} falls together with the PHI2 rise or with the VIC address of tick 1")
for b in bad:
    print("FAIL: tick table: " + b)
sys.exit(1 if bad else 0)
PYEOF
fi
if [ "$verdict" = PASS ]; then echo "RESULT: PASS"; else echo "RESULT: FAIL$failed"; exit 1; fi
