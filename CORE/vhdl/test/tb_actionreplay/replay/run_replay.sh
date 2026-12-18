#!/usr/bin/env bash
# Replays a recorded CPU bus log against the real logic of the simulated cartridge (see README.md)
#
#   run_replay.sh <log prefix> <cartridge .crt> [more generics of the bench, e.g. -gG_LAST=2000000 -gG_DEBUG=true]
#
# <log prefix>.bin is the bus log, <log prefix>.ram_at_reset.bin the 64 kB of C64 RAM and
# <log prefix>.cartram_at_reset.bin the 8 kB of cartridge RAM at its first record, as make_logs.sh
# writes them (bus_main, bus_dir, bus_freeze). The .crt must be the one of the recording (four CHIP packets of
# 8 kB). Environment: REPO (the tree with the RTL, default: the tree of this script), MAIN_VHD, CART_VHD,
# WRAPPER_VHD (other versions of these files), GHDL (default /usr/local/bin/ghdl), BUILD, KEEP=1.
# Prints the first mismatches, a line "REPLAY: ..." and ends with "RESULT: PASS" (exit status 0) or
# "RESULT: FAIL".
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="${REPO:-$(cd "$HERE/../../../../.." && pwd -P)}"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
MAIN_VHD="${MAIN_VHD:-$REPO/CORE/vhdl/main.vhd}"
CART_VHD="${CART_VHD:-$REPO/CORE/vhdl/cartridge.vhd}"
WRAPPER_VHD="${WRAPPER_VHD:-$REPO/CORE/vhdl/sw_cartridge_wrapper.vhd}"
[ $# -ge 2 ] || { echo "usage: $0 <log prefix> <cartridge .crt> [generics]"; exit 2; }
LOG="$1"; CRT="$2"; shift 2
RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
FLAGS=(--std=08 -frelaxed -fsynopsys)
if [ -n "${BUILD:-}" ]; then mkdir -p "$BUILD"; KEEP=1; else BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_replay.XXXXXX")"; fi
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }
for f in "$LOG.bin" "$LOG.ram_at_reset.bin" "$LOG.cartram_at_reset.bin" "$CRT"; do [ -f "$f" ] || fail "file not found: $f"; done
# the ROM of the cartridge as a plain binary, bank n at n * 8192
ROM="$BUILD/cartridge_rom.bin"
python3 -I - "$CRT" "$ROM" <<'EOF' || fail "the .crt could not be read"
import sys
d = open(sys.argv[1], 'rb').read()
assert d[:16] == b'C64 CARTRIDGE   ', "no CRT signature"
rom = bytearray(32768)
p = int.from_bytes(d[0x10:0x14], 'big')
n = 0
while p + 16 <= len(d):
    assert d[p:p + 4] == b'CHIP', "no CHIP signature"
    ln, bank, size = (int.from_bytes(d[p + a:p + b], 'big') for a, b in ((4, 8), (10, 12), (14, 16)))
    assert bank < 4 and size == 8192, "the bench takes four banks of 8 kB"
    rom[bank * 8192:(bank + 1) * 8192] = d[p + 16:p + 16 + size]
    p += ln
    n += 1
assert n == 4, "the bench takes four banks of 8 kB"
open(sys.argv[2], 'wb').write(rom)
EOF
python3 "$HERE/gen_replay.py" "$MAIN_VHD" "$WRAPPER_VHD" "$HERE/tb_replay.vhd.in" "$BUILD/tb_replay.vhd" || fail "bench generation"
mkdir -p "$BUILD/roms" && cp "$RTL"/roms/*.hex "$BUILD/roms/" || fail "ROM files of the core"
cd "$BUILD" || exit 2
for f in "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" "$RTL/dprom.vhd" "$RTL/fpga64_buslogic.vhd" \
         "$CART_VHD" tb_replay.vhd; do
  "$GHDL" -a "${FLAGS[@]}" "$f" > "ana_$(basename "$f").log" 2>&1 || { cat "ana_$(basename "$f").log"; fail "analysis of $f"; }
done
"$GHDL" -e "${FLAGS[@]}" tb_replay > elab.log 2>&1 || { cat elab.log; fail "elaboration"; }
"$GHDL" -r "${FLAGS[@]}" tb_replay --max-stack-alloc=0 --ieee-asserts=disable \
   "-gG_LOG=$LOG.bin" "-gG_RAM=$LOG.ram_at_reset.bin" "-gG_CARTRAM=$LOG.cartram_at_reset.bin" "-gG_ROM=$ROM" "$@" > run.log 2>&1
RC=$?
grep -E "MISMATCH|records,|REPLAY:|RESULT:|error|failure" run.log | head -80
grep -q "RESULT: PASS" run.log && [ $RC -eq 0 ] && exit 0
exit 1
