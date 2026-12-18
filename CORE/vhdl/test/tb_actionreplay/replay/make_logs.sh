#!/usr/bin/env bash
# Records the reference runs of the Action Replay in VICE as CPU bus logs for the replay bench
# (run_replay.sh, GitHub issue #69)
#
#   make_logs.sh <Action Replay .crt> <output directory>
#
# Needs an x64sc of VICE 3.10 built headless with ar_trace.patch of this folder (README.md), and the c1541 and
# petcat of VICE. Environment: X64SC (default ~/.local/opt/vice-3.10-headless-trace/bin/x64sc), C1541 (default
# ~/.local/opt/vice-3.10-headless/bin/c1541), PETCAT (default petcat).
#
# Three runs on a PAL C64 with a 1541 (true drive emulation) and a test disk that this script makes, each from
# reset; F7 in the cartridge's start menu installs the fastloader:
#   main    LOAD"*",8,1 (a BASIC program of 7 blocks), then LOAD"PATTERN",8,1 (30 blocks to $2000)
#   dir     LOAD"$",8, then LIST
#   freeze  the freeze button, the freezer menu, F3 (RESTART), then PRINT 1+2
# Output per run: bus_<run>.bin (8 bytes per bus access of the CPU: u32 clock, u16 address, u8 data, u8 flags:
# bit 0 write, bit 1 a store from outside the CPU, bit 2 dummy access, bit 3 opcode fetch, bit 4 an event of the
# freeze button), bus_<run>.ram_at_reset.bin and bus_<run>.cartram_at_reset.bin (the RAM of the C64 and of the
# cartridge at the first record), mon_<run>.log (the monitor's log with the screens). The logs contain the
# bytes of the ROMs that the CPU reads: do not put them into a repository.
#
# The keys of the menus of the cartridge are stored into the keyboard buffer at $EA7E, the instruction after
# the keyboard scan of the KERNAL in the timer interrupt, which is where a real key press arrives. A key put
# into the buffer at any other time can let the timer interrupt hit the copy routine of the cartridge in
# Ultimax mode, and that interrupt ends in the freezer.
#
# done by sy2002 in 2026 and licensed under GPL v3
set -eu
[ $# -eq 2 ] || { echo "usage: $0 <Action Replay .crt> <output directory>"; exit 2; }
CRT="$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")"
mkdir -p "$2"
OUT="$(cd "$2" && pwd -P)"
X64SC="${X64SC:-$HOME/.local/opt/vice-3.10-headless-trace/bin/x64sc}"
C1541="${C1541:-$HOME/.local/opt/vice-3.10-headless/bin/c1541}"
PETCAT="${PETCAT:-petcat}"
[ -f "$CRT" ] || { echo "not found: $CRT"; exit 1; }
[ -x "$X64SC" ] || { echo "x64sc with the trace patch not found: $X64SC"; exit 1; }
# VICE 3.10 needs folders of its own for its log and settings when its output is not a terminal
XDG="$OUT/xdg"
mkdir -p "$XDG/state/vice" "$XDG/config/vice" "$XDG/cache/vice" "$XDG/data/vice"
export XDG_STATE_HOME="$XDG/state" XDG_CONFIG_HOME="$XDG/config" XDG_CACHE_HOME="$XDG/cache" XDG_DATA_HOME="$XDG/data"
export LC_ALL=C
cd "$OUT"

# the test disk
python3 - <<'EOF'
lines = ['10 rem first file of the test disk', '20 print "hello from the first file"', '30 for i=1 to 3:print i:next']
for n in range(40, 40 + 10 * 30, 10):
    lines.append('%d rem padding line %d abcdefghijklmnopqrstuvwxyz' % (n, n))
lines.append('999 end')
open('hello.txt', 'w').write('\n'.join(lines) + '\n')
n = 30 * 254 - 2
open('pattern.prg', 'wb').write(bytes([0x00, 0x20]) + bytes(((i * 7) ^ (i >> 8) ^ 0x5A) & 0xFF for i in range(n)))
n = 2 * 254 - 2 - 10
open('small.prg', 'wb').write(bytes([0x00, 0xC0]) + bytes(((255 - i) ^ 0xA5) & 0xFF for i in range(n)))
EOF
"$PETCAT" -w2 -o hello.prg -- hello.txt
rm -f test.d64
"$C1541" -format "issue69 ref,69" d64 test.d64 -write hello.prg hello -write pattern.prg pattern -write small.prg small > c1541.log 2>&1

# the monitor scripts: "until 813e" = the start menu waits for a key, "$0216" = the idle loop of BASIC with the
# fastloader installed, "$E178" = LOAD has returned, "$8804" = the freezer menu waits for a key
f7() { printf 'break ea7e\nx\nr\n> 0277 88\n> 00c6 01\ndelete\nuntil 0216\nr\nscreen\n'; }
{ echo 'logname "mon_main.log"'; echo 'log on'; echo 'until 8009'; echo 'until 813e'; echo 'r'; echo 'screen'; f7
  printf 'keybuf load"*",8,1\\x0d\nuntil e178\nr\nm 00ae 00af\nuntil 0216\nr\nscreen\n'
  printf 'keybuf load"pattern",8,1\\x0d\nuntil e178\nr\nm 00ae 00af\nuntil 0216\nr\nscreen\nquit\n'; } > main.mon
{ echo 'logname "mon_dir.log"'; echo 'log on'; echo 'until 813e'; echo 'r'; f7
  printf 'keybuf load"$",8\\x0d\nuntil e178\nr\nm 00ae 00af\nuntil 0216\nr\nscreen\n'
  printf 'keybuf list\\x0d\nuntil a69c\nr\nuntil 0216\nr\nscreen\nquit\n'; } > dir.mon
{ echo 'logname "mon_freeze.log"'; echo 'log on'; echo 'until 8009'; echo 'until 813e'; f7
  printf 'cartfreeze\nuntil 8804\nr\nscreen\nio de00\n'
  printf 'break ea7e\nx\nr\n> 0277 86\n> 00c6 01\ndelete\nuntil 0216\nr\nscreen\nio de00\n'
  printf 'keybuf print 1+2\\x0d\nuntil aaa0\nr\nuntil 0216\nr\nscreen\nquit\n'; } > freeze.mon

for r in main dir freeze; do
  rm -f "mon_$r.log" "bus_$r.bin" "bus_$r.ram_at_reset.bin" "bus_$r.cartram_at_reset.bin"
  AR_BUS_LOG="$OUT/bus_$r.bin" "$X64SC" -default -seed 1 -console +sound -warp -model c64 -pal -cartcrt "$CRT" \
    -limitcycles 300000000 -drive8type 1541 -drive8truedrive -8 "$OUT/test.d64" -moncommands "$OUT/$r.mon" \
    < /dev/null > "stdout_$r.txt" 2>&1 || true
  [ -s "bus_$r.bin" ] || { echo "no bus log for the run $r, see $OUT/stdout_$r.txt"; exit 1; }
done
shasum -a 256 test.d64 bus_*.bin
