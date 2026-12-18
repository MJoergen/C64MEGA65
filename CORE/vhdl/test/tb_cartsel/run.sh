#!/usr/bin/env bash
# Bench of the select rule (GitHub issue #259): /ROML, /ROMH, /IO1 and /IO2 fall one tick after the
# address and R/W of their access reach the Expansion Port, and rise at the edge at which the address
# and R/W change again.
#
#   CORE/vhdl/test/tb_cartsel/run.sh [default|full]
#
# The bench is the one of tb_cartquiet (the real fpga64_sid_iec.vhd, VIC-II, bus logic and C64 RAM, a
# CPU stub, the port and reset processes of main.vhd, a model cartridge, a /DMA master), generated with
# SELF=1: the reference is the text under test itself, so the comparisons with it always pass. The
# verdict comes from the process selchk, which looks at every tick in the hardware slot mode:
#
#   S1  a select falls one tick after the edge at which its address and R/W reached the pins, never at
#       an edge at which an address pin or R/W changes. Exception (counted): /ROMH of a PHI2-low VIC-II
#       fetch (Ultimax) may fall at the edge into tick 2, if the old VIC-II address of tick 1 decoded to
#       ROMH as well. Not judged: falls at the start or end of a /DMA, and in the first 64 ticks after
#       the cartridge switched /GAME or /EXROM in the middle of a cycle
#   S2  the pin is the registered decode ORed with its value one tick older, so a one-tick pulse of the
#       decode never reaches a pin; during /DMA the FPGA drives /IO1 and /IO2 only high
#   S3  an address or R/W change under a low select only where the registered decode is low on both
#       sides of the edge
#   S4  outside /DMA the data bus is released from the tick before a read select falls until it rises,
#       and a write drives its byte for the same time (exception, counted: tick 0, where the next VIC-II
#       fetch from the cartridge turns the bus)
#   S5  report only: which other port lines change at the same edge as a select
#
# Then this script checks the tick table of q8 (SELTAB lines, PAL and NTSC): PHI2 rises into tick 17 and
# falls into tick 31; outside /DMA /ROML, /IO1 and /IO2 fall only at 18, /ROMH at 18 (CPU), 19 (PHI2-high
# VIC-II fetch), 3 and 2 (PHI2-low VIC-II fetch), and nothing falls at 17 or 1. The checks of
# tb_cartquiet (quiet port in reset, coverage) run as well. The bench samples once per tick and cannot
# tell a fall one tick after the address from one half a tick after it: tb_idun checks that.
#
#   default  q8 (every memory map, /DMA bursts from every tick and right after writes to $DFxx,
#            "Simulate cartridge" switched outside a reset, PAL then NTSC), q2 (resets at every tick),
#            q4 (start of the Kung Fu Flash 2 in Ultimax mode), q5, q7
#   full     default plus q3 (random, about 7 minutes alone), q5r3, q5r4, q6
#
# The rule is checked with the turbo off only (the generator ties it off).
#
# Environment: GHDL (default /usr/local/bin/ghdl), JOBS (parallel simulations, default 2), MAIN (the
# main.vhd under test, default the one of this tree), RUNS (overrides the list of scenarios; a board
# suffix runs a scenario on another board, e.g. q8r3), CORE_RTL (core files from another folder),
# KEEP=1 keeps the build directory. Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ...".
# Details: doc/developers/expansion-port.md, section "Address before select"
#
# done by sy2002 in 2026 and licensed under GPL v3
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
