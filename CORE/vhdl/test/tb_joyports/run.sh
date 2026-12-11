#!/usr/bin/env bash
# --------------------------------------------------------------------------------------------------
# Bi-directional joystick ports (GitHub issue #98), see README.md and doc/dev-joyports/SPEC.md
#
#   CORE/vhdl/test/tb_joyports/run.sh [cond|keyb|chain|wiring|synth|all] [--quick] [--keep]
#                                     [--jobs N] [--no-mutants]
#
#   cond     M2M/vhdl/debouncer.vhd alone (tb_cond.vhd), SPEC.md section 7 items 1 to 5: identity of
#            the Amiga mode and the paddles with the entity of commit 8398d05, the pin outputs, the
#            inputs against a model of section 4.2 (random, and the first and the last masked cycle for
#            G_GUARD 96, 1 and 150), no echo with pin models, power-up
#   keyb     CORE/vhdl/keyboard.vhd alone (tb_keyboard.vhd): the guard of section 3 (directed, item 6)
#            and the other outputs identical to the entity of commit 8398d05 (section 6)
#   chain    the CIA model, keyboard.vhd, debouncer.vhd, pin and device models (tb_chain.vhd), items 6
#            to 12: the guard with the CIA, a SNES pad (Trap Them), MultiJoy, the keypad, the Protopad,
#            the KERNAL's keyboard scan with a joystick, the case of the 1 ms filter; the numbers of
#            RESEARCH-board.md section 10 at the PAL and the NTSC clock
#   wiring   wiring.py: GHDL analysis and elaboration of the board files, differential analysis of
#            framework.vhd, main.vhd, mega65.vhd and the board files against 8398d05, the static path
#            of the ten outputs from keyboard.vhd to the pins; plus its mutants
#   synth    ghdl synth of debouncer and keyboard and of their versions of 8398d05: no error, no latch,
#            the number of flip-flops
#   all      everything (default)
#
#   --quick       one seed per run and shorter runs
#   --no-mutants  only the runs that have to pass
#   --jobs N      simulations in parallel (default 4, or $JOBS)
#   --keep        keep the build directory
#
# Before anything is built, the blocks of the CIA model that are copied out of fpga64_sid_iec.vhd,
# mos6526.v and main.vhd (VERBATIM-BEGIN/END and --SRC lines in tb_cia_model.vhd and tb_chain.vhd)
# are checked against the sources. Every simulation runs with a timeout of 15 minutes. A mutant is an
# exact text replacement in a copy of a source (mutants.py, wiring.py); its bench run must not report
# "TB: RESULT PASS".
#
# Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ..." (exit status 1).
# Requirements: GHDL 5.1.1 ($GHDL, or ghdl on the PATH), python3, git. The build directory is created
# in $TMPDIR (or /tmp).
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../../.." && pwd)
GHDL=${GHDL:-$(command -v ghdl || echo /usr/local/bin/ghdl)}
GF="--std=08 -frelaxed"
BASE=8398d05        # WIP-V6-A29: the last commit before the bi-directional joystick ports

WHAT=all
KEEP=0
MUTANTS=1
QUICK=0
JOBS=${JOBS:-4}
while [ $# -gt 0 ]; do
   case "$1" in
      cond|keyb|chain|wiring|synth|all) WHAT=$1 ;;
      --keep) KEEP=1 ;;
      --quick) QUICK=1 ;;
      --no-mutants) MUTANTS=0 ;;
      --jobs) shift; JOBS=$1 ;;
      *) echo "usage: $0 [cond|keyb|chain|wiring|synth|all] [--quick] [--keep] [--jobs N] [--no-mutants]"; exit 2 ;;
   esac
   shift
done

BUILD=$(mktemp -d "${TMPDIR:-/tmp}/tb_joyports.XXXXXX") && [ -n "$BUILD" ] && [ -d "$BUILD" ] ||
   { echo "cannot create a build directory"; exit 1; }
FAILS=""
note_fail() { FAILS="$FAILS $1"; echo "  FAIL: $1"; }
want() { [ "$WHAT" = all ] || [ "$WHAT" = "$1" ]; }
T0=$(date +%s)

# analyze files into a library directory; prints the diagnostics on failure
analyze() {
   local lib=$1; shift
   mkdir -p "$lib"
   "$GHDL" -a $GF --workdir="$lib" "$@" > "$lib/analyze.log" 2>&1 || { sed 's/^/    /' "$lib/analyze.log" | head -20; return 1; }
}

# elaborate <lib> <unit>...
elaborate() {
   local lib=$1; shift
   for u in "$@"; do
      ( cd "$lib" && "$GHDL" -e $GF --workdir=. "$u" ) >> "$lib/elab.log" 2>&1 || { sed 's/^/    /' "$lib/elab.log" | head -20; return 1; }
   done
}

# old_entity <commit> <file> <entity> <new name> <out>: the entity of an older commit, renamed
old_entity() {
   git -C "$REPO" show "$1:$2" > "$5.orig" 2>/dev/null || { echo "    $1:$2 not found"; return 1; }
   python3 - "$5.orig" "$5" "$3" "$4" <<'PYEOF'
import re, sys
src, out, ent, new = sys.argv[1:5]
s = open(src).read()
n = len(re.findall(rf"\bentity {ent} is\b", s))
m = len(re.findall(rf"\bof {ent} is\b", s))
if n != 1 or m != 1:
    print(f"    {ent}: entity or architecture not found exactly once in the old version")
    sys.exit(1)
s = re.sub(rf"\bentity {ent} is\b", f"entity {new} is", s)
s = re.sub(rf"\bend {ent};", f"end {new};", s)
s = re.sub(rf"\bend entity {ent};", f"end entity {new};", s)
s = re.sub(rf"\bof {ent} is\b", f"of {new} is", s)
open(out, "w").write(s)
PYEOF
}

# --------------------------------------------------------------------------------------------------
# the sources are copied first, so that a run is not disturbed by edits while it runs
SRC="$BUILD/src"
mkdir -p "$SRC"
cp "$REPO/M2M/vhdl/debounce.vhd" "$REPO/M2M/vhdl/amiga_mouse.vhd" "$REPO/M2M/vhdl/debouncer.vhd" \
   "$REPO/CORE/vhdl/keyboard.vhd" "$HERE"/*.vhd "$HERE/mutants.py" "$HERE/wiring.py" "$SRC/" ||
   { echo "cannot copy the sources"; exit 1; }

echo "=== sources"
# the reference entities of the base commit; their sub-entities must be those of the base
if git -C "$REPO" diff --quiet "$BASE" -- M2M/vhdl/debounce.vhd M2M/vhdl/amiga_mouse.vhd; then
   echo "  debounce.vhd and amiga_mouse.vhd are those of $BASE (debouncer_ref uses them)"
else
   note_fail "debounce.vhd or amiga_mouse.vhd changed since $BASE: debouncer_ref would not be the entity of $BASE"
fi
old_entity "$BASE" M2M/vhdl/debouncer.vhd debouncer debouncer_ref "$BUILD/debouncer_ref.vhd" &&
old_entity "$BASE" CORE/vhdl/keyboard.vhd keyboard keyboard_ref "$BUILD/keyboard_ref.vhd" &&
   echo "  debouncer_ref and keyboard_ref: the entities of $BASE" ||
   note_fail "cannot extract the entities of $BASE"

# the blocks that the CIA model copies out of the sources
python3 - "$REPO" "$SRC/tb_cia_model.vhd" "$SRC/tb_chain.vhd" <<'PYEOF' || note_fail verbatim
import re, sys
repo = sys.argv[1]
srcs = {"fpga64_sid_iec.vhd": "CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd",
        "mos6526.v": "CORE/C64_MiSTerMEGA65/rtl/mos6526.v",
        "main.vhd": "CORE/vhdl/main.vhd"}
norm = lambda s: re.sub(r"\s+", " ", s).strip()
text = {k: norm(open(repo + "/" + v).read()) for k, v in srcs.items()}
ok, n = True, 0
for f in sys.argv[2:]:
    t = open(f).read()
    blocks = re.findall(r"--VERBATIM-BEGIN (\S+)\n(.*?)--VERBATIM-END", t, re.S)
    # consecutive --SRC lines of one file form a block
    cur, curf = [], None
    def flush():
        global cur, curf
        if cur:
            blocks.append((curf, "\n".join(cur)))
        cur, curf = [], None
    for line in t.splitlines():
        m = re.match(r"\s*--SRC (\S+?)\|(.*)$", line)
        if m and (curf is None or curf == m.group(1)):
            curf = m.group(1)
            cur.append(m.group(2))
        else:
            flush()
            if m:
                curf = m.group(1)
                cur.append(m.group(2))
    flush()
    for name, body in blocks:
        n += 1
        if name not in text:
            print(f"    {f.split('/')[-1]}: unknown source {name}")
            ok = False
        elif norm(body) not in text[name]:
            print(f"    {f.split('/')[-1]}: a block of {name} is not in the source: {norm(body)[:120]}")
            ok = False
print(f"  {n} blocks of fpga64_sid_iec.vhd, mos6526.v and main.vhd in the CIA model and in tb_chain.vhd: "
      + ("all found in the sources" if ok else "NOT all found"))
sys.exit(0 if ok else 1)
PYEOF

# the interrupt and the keyboard scan of the KERNAL in tb_chain.vhd against the ROM of the core: every
# line marked "--ROM $<address> <bytes>" has the bytes of the ROM at that address, as many as its
# instruction has, and the cycles of its statement are those of the 6502 (idle(n); sta, lda and lda_cmp
# are instructions with absolute addressing of 4 cycles; a branch 2 when not taken, 3 when taken, 4 when
# taken to another page); every constant C_ROM_<address> holds the bytes of the ROM at that address
python3 - "$REPO/CORE/C64_MiSTerMEGA65/rtl/roms/std_C64.mif" "$SRC/tb_chain.vhd" <<'PYEOF' || note_fail rom
import re, sys
mem = {}
for line in open(sys.argv[1]):
    m = re.match(r"\s*\[([0-9A-Fa-f]+)\.\.([0-9A-Fa-f]+)\]\s*:\s*([0-9A-Fa-f]+);", line)
    if m:
        for a in range(int(m.group(1), 16), int(m.group(2), 16) + 1):
            mem[a] = int(m.group(3), 16)
        continue
    m = re.match(r"\s*([0-9A-Fa-f]+)\s*:\s*([0-9A-Fa-f]+);", line)
    if m:
        mem[int(m.group(1), 16)] = int(m.group(2), 16)
rom = lambda a: mem.get(0x2000 + a - 0xE000)          # the KERNAL from $E000 at offset $2000
# opcode: (length, cycles) of the instructions that the model uses
OPS = {0x48: (1, 3), 0x68: (1, 4), 0x8a: (1, 2), 0x98: (1, 2), 0xa8: (1, 2), 0xaa: (1, 2), 0xba: (1, 2),
       0x38: (1, 2), 0xc8: (1, 2), 0xca: (1, 2), 0x88: (1, 2), 0xe8: (1, 2), 0x0a: (1, 2), 0x2a: (1, 2),
       0x4a: (1, 2), 0x60: (1, 6), 0x40: (1, 6), 0xa9: (2, 2), 0xa0: (2, 2), 0xa2: (2, 2), 0xc9: (2, 2),
       0xc0: (2, 2), 0xe0: (2, 2), 0x29: (2, 2), 0x09: (2, 2), 0x49: (2, 2), 0xe9: (2, 2), 0x85: (2, 3),
       0x84: (2, 3), 0x86: (2, 3), 0xa5: (2, 3), 0xa4: (2, 3), 0xa6: (2, 3), 0xc4: (2, 3), 0xe6: (2, 5),
       0xb1: (2, 5), 0x8d: (3, 4), 0x8c: (3, 4), 0x8e: (3, 4), 0xad: (3, 4), 0xac: (3, 4), 0xae: (3, 4),
       0xcd: (3, 4), 0xec: (3, 4), 0x0d: (3, 4), 0x2c: (3, 4), 0xce: (3, 6), 0xbd: (3, 4), 0x9d: (3, 5),
       0x4c: (3, 3), 0x6c: (3, 5), 0x20: (3, 6)}
BRANCH = {0x10, 0x30, 0x50, 0x70, 0x90, 0xb0, 0xd0, 0xf0}
ABS_ACCESS = {0x8d, 0x8e, 0xad, 0xae, 0xcd, 0xec}       # sta, lda and lda_cmp of the bench
text = open(sys.argv[2]).read()
ok, n, nb = True, 0, 0
def bad(msg):
    global ok
    ok = False
    print("    tb_chain.vhd: " + msg)
for line in text.splitlines():
    m = re.match(r"(.*?)--ROM \$([0-9A-F]{4})((?: [0-9a-f]{2})+)\s+(.*)$", line)
    if not m:
        continue
    code, addr, rest = m.group(1), int(m.group(2), 16), m.group(4)
    bts = [int(x, 16) for x in m.group(3).split()]
    n += 1
    if [rom(addr + i) for i in range(len(bts))] != bts:
        bad(f"${addr:04X}: {' '.join('%02x' % b for b in bts)} is not in the ROM "
            f"({' '.join('%02x' % (rom(addr + i) or 0) for i in range(len(bts)))})")
        continue
    op = bts[0]
    if op not in OPS and op not in BRANCH:
        bad(f"${addr:04X}: opcode {op:02x} not in the table of the check")
        continue
    length, cyc = OPS[op] if op not in BRANCH else (2, None)
    if len(bts) != length:
        bad(f"${addr:04X}: {len(bts)} bytes, the instruction has {length}")
    if op in BRANCH:
        target = (addr + 2 + (bts[1] - 256 if bts[1] > 127 else bts[1])) & 0xFFFF
        if "(not taken)" in rest:
            cyc = 2
        elif "(taken)" in rest:
            cyc = 3 + int((addr + 2) >> 8 != target >> 8)
        else:
            bad(f"${addr:04X}: a branch without (taken) or (not taken)")
            continue
        nb += 1
    c = code.strip()
    mi = re.match(r"idle\((\d+)\);$", c)
    if mi:
        got = int(mi.group(1))
    elif re.match(r"(sta|lda|lda_cmp)\(", c):
        got = 4
        if op not in ABS_ACCESS:
            bad(f"${addr:04X}: an access to the CIA on an instruction that is not absolute: {op:02x}")
    elif c.startswith("idle(ind_cycles("):
        got = cyc                                   # 5, or 6 across a page: computed by the bench
        if op != 0xb1:
            bad(f"${addr:04X}: ind_cycles on opcode {op:02x}")
    else:
        bad(f"${addr:04X}: no statement of the bench on the line: {c!r}")
        continue
    if got != cyc:
        bad(f"${addr:04X} ({rest.strip()}): {got} cycles in the bench, {cyc} on the 6502")
nc = 0
for name, hexs in re.findall(r"constant C_ROM_([0-9A-F]{4})\s*:\s*string\s*:=\s*\"([0-9a-f]+)\"", text):
    nc += 1
    a = int(name, 16)
    want = "".join("%02x" % (rom(a + i) or 0) for i in range(len(hexs) // 2))
    if hexs != want:
        bad(f"constant C_ROM_{name} differs from the ROM")
if n < 150 or nc < 5:
    bad(f"only {n} lines and {nc} tables marked")
print(f"  the interrupt and the keyboard scan of the KERNAL in tb_chain.vhd: {n} instructions ({nb} branches) and "
      f"{nc} tables against std_C64.mif: " + ("bytes and cycles as in the ROM" if ok else "NOT as in the ROM"))
sys.exit(0 if ok else 1)
PYEOF

lib_sources() {        # lib_sources <debouncer.vhd> <keyboard.vhd>
   echo "$SRC/debounce.vhd $SRC/amiga_mouse.vhd $1 $BUILD/debouncer_ref.vhd $2 $BUILD/keyboard_ref.vhd" \
        "$SRC/tb_pin.vhd $SRC/tb_cia_model.vhd $SRC/tb_cond.vhd $SRC/tb_keyboard.vhd $SRC/tb_chain.vhd"
}

# --------------------------------------------------------------------------------------------------
# simulation runs: one line per run in $BUILD/jobs.txt: name|kind|lib|unit|args
JOBFILE="$BUILD/jobs.txt"
: > "$JOBFILE"
job() { echo "$1|$2|$3|$4|$5" >> "$JOBFILE"; }

M="$BUILD/main"
BUILT=0
if want cond || want keyb || want chain; then
   echo "=== build"
   if analyze "$M" $(lib_sources "$SRC/debouncer.vhd" "$SRC/keyboard.vhd") &&
      elaborate "$M" tb_cond tb_keyboard tb_chain; then
      echo "  debouncer, keyboard, debouncer_ref and keyboard_ref ($BASE), the models and the three benches analyzed and elaborated"
      BUILT=1
   else
      note_fail build
   fi
fi

TENTH="-gG_FREQ=3152778"        # the 1 ms filter and the mice count a tenth of the clock cycles
if [ $QUICK -eq 1 ]; then
   NC=200000; NI=400000; NK=100000; R=6; RK=60; RF=3
else
   NC=1000000; NI=2000000; NK=500000; R=40; RK=400; RF=10
fi
if want cond; then
   job cond_identity_1    run "$M" tb_cond "-gG_PART=identity $TENTH -gG_SEED=1 -gG_CYCLES=$NI"
   job cond_outputs_1     run "$M" tb_cond "-gG_PART=outputs -gG_SEED=1 -gG_CYCLES=$NC"
   job cond_inputs_1      run "$M" tb_cond "-gG_PART=inputs -gG_SEED=1 -gG_CYCLES=$NC"
   job cond_edges_96      run "$M" tb_cond "-gG_PART=edges -gG_SEED=1"
   job cond_edges_1       run "$M" tb_cond "-gG_PART=edges -gG_SEED=2 -gG_GUARD=1 -gG_DEFAULT=false"
   job cond_edges_150     run "$M" tb_cond "-gG_PART=edges -gG_SEED=3 -gG_GUARD=150 -gG_DEFAULT=false"
   job cond_echo_96       run "$M" tb_cond "-gG_PART=echo -gG_SEED=1 -gG_CYCLES=$NC"
   job cond_powerup_1     run "$M" tb_cond "-gG_PART=powerup -gG_SEED=1"
   job cond_powerup_2     run "$M" tb_cond "-gG_PART=powerup -gG_SEED=2"
   job cond_powerup_3     run "$M" tb_cond "-gG_PART=powerup -gG_SEED=3"
   if [ $QUICK -eq 0 ]; then
      job cond_identity_2    run "$M" tb_cond "-gG_PART=identity $TENTH -gG_SEED=2 -gG_CYCLES=$NI"
      job cond_identity_pal  run "$M" tb_cond "-gG_PART=identity -gG_SEED=3 -gG_CYCLES=$((NI * 4))"
      job cond_outputs_2     run "$M" tb_cond "-gG_PART=outputs -gG_SEED=2 -gG_CYCLES=$NC"
      job cond_inputs_2      run "$M" tb_cond "-gG_PART=inputs -gG_SEED=2 -gG_CYCLES=$NC"
      job cond_inputs_g1     run "$M" tb_cond "-gG_PART=inputs -gG_SEED=3 -gG_CYCLES=$NC -gG_GUARD=1 -gG_DEFAULT=false"
      job cond_inputs_g150   run "$M" tb_cond "-gG_PART=inputs -gG_SEED=4 -gG_CYCLES=$NC -gG_GUARD=150 -gG_DEFAULT=false"
      job cond_edges_96b     run "$M" tb_cond "-gG_PART=edges -gG_SEED=4"
      job cond_echo_10       run "$M" tb_cond "-gG_PART=echo -gG_SEED=2 -gG_CYCLES=$NC -gG_GUARD=10 -gG_DEFAULT=false"
   fi
fi
if want keyb; then
   job keyb_guard_1       run "$M" tb_keyboard "-gG_PART=guard -gG_SEED=1"
   job keyb_ident_1       run "$M" tb_keyboard "-gG_PART=ident -gG_SEED=1 -gG_CYCLES=$NK"
   if [ $QUICK -eq 0 ]; then
      job keyb_guard_2    run "$M" tb_keyboard "-gG_PART=guard -gG_SEED=2"
      job keyb_ident_2    run "$M" tb_keyboard "-gG_PART=ident -gG_SEED=2 -gG_CYCLES=$NK"
   fi
fi
if want chain; then
   job chain_guard_1      run "$M" tb_chain "-gG_PART=guard -gG_SEED=1"
   job chain_guard_2      run "$M" tb_chain "-gG_PART=guard -gG_SEED=2"
   for p in 2 1; do for f in 0 1; do
      job chain_snes_p${p}_f$f     run "$M" tb_chain "-gG_PART=snes -gG_PORT=$p -gG_FLIP=$f -gG_ROUNDS=$R"
      job chain_protopad_p${p}_f$f run "$M" tb_chain "-gG_PART=protopad -gG_PORT=$p -gG_FLIP=$f -gG_ROUNDS=$((R * 2))"
   done; done
   for v in 0 1; do for f in 0 1; do
      job chain_multijoy_v${v}_f$f run "$M" tb_chain "-gG_PART=multijoy -gG_VARIANT=$v -gG_FLIP=$f -gG_ROUNDS=$R"
   done; done
   for f in 0 1; do
      job chain_keypad_f$f   run "$M" tb_chain "-gG_PART=keypad -gG_PORT=1 -gG_FLIP=$f -gG_ROUNDS=$R"
      job chain_kernal_f$f   run "$M" tb_chain "-gG_PART=kernal -gG_FLIP=$f -gG_SEED=$((f + 1)) -gG_ROUNDS=$RK"
      job chain_filter_f$f   run "$M" tb_chain "-gG_PART=filter -gG_FLIP=$f -gG_ROUNDS=$RF"
   done
   job chain_timing_pal   run "$M" tb_chain "-gG_PART=timing"
   job chain_timing_ntsc  run "$M" tb_chain "-gG_PART=timing -gG_CLK_HZ=32727273"
fi

# --------------------------------------------------------------------------------------------------
# mutants: name|kind|file|unit|args (mutants.py)
if [ $MUTANTS -eq 1 ] && [ $BUILT -eq 1 ]; then
   echo "=== build mutants"
   python3 "$SRC/mutants.py" list "$WHAT" > "$BUILD/mutants.txt" || note_fail mutant_table
   # one build per mutant, $JOBS in parallel; each writes its job line or a failure mark
   build_mutant() {
      local name kind file unit args D DB KB S
      IFS='|' read -r name kind file unit args <<< "$1"
      D="$BUILD/mut_$name"
      mkdir -p "$D"
      DB="$SRC/debouncer.vhd"
      KB="$SRC/keyboard.vhd"
      case $file in
         debouncer) DB="$D/debouncer.vhd"; S="$SRC/debouncer.vhd" ;;
         keyboard)  KB="$D/keyboard.vhd";  S="$SRC/keyboard.vhd" ;;
      esac
      if python3 "$SRC/mutants.py" make "$name" "$S" "$D/$file.vhd" > "$D/make.log" 2>&1 &&
         analyze "$D" $(lib_sources "$DB" "$KB") > /dev/null && elaborate "$D" "$unit" > /dev/null; then
         echo "mutant_$name|$kind|$D|$unit|$args -gG_STOP=true" > "$D/job.txt"
      else
         cat "$D/make.log"
         touch "$D/build_failed"
      fi
   }
   export -f build_mutant analyze elaborate lib_sources
   export GHDL GF SRC BUILD
   cut -d'|' -f1-5 "$BUILD/mutants.txt" | tr '\n' '\0' | xargs -0 -P "$JOBS" -I{} bash -c 'build_mutant "$1"' _ {}
   while IFS='|' read -r name rest; do
      if [ -f "$BUILD/mut_$name/job.txt" ]; then
         cat "$BUILD/mut_$name/job.txt" >> "$JOBFILE"
      else
         note_fail "mutant_${name}_build"
      fi
   done < "$BUILD/mutants.txt"
   echo "  $(wc -l < "$BUILD/mutants.txt" | tr -d ' ') mutants built"
fi

if [ -s "$JOBFILE" ] && [ $BUILT -eq 1 ]; then
   echo "=== simulations ($(wc -l < "$JOBFILE" | tr -d ' ') runs on $JOBS processes)"
   python3 - "$GHDL" "$JOBFILE" "$JOBS" "$BUILD/sim_fails.txt" <<'PYEOF'
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
ghdl, jobfile, njobs, failfile = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
jobs = [l.rstrip("\n").split("|", 4) for l in open(jobfile) if l.strip()]
# the long runs first
cost = {"cond_identity_pal": 9, "chain_kernal": 8, "cond_identity": 6, "chain_keypad": 5, "chain_snes": 5,
        "chain_protopad": 4, "cond_inputs": 3, "cond_outputs": 3, "cond_echo": 3}
def weight(j):
    return max([v for k, v in cost.items() if j[0].startswith(k)] + [1 if j[1] == "run" else 0])
order = sorted(range(len(jobs)), key=lambda i: -weight(jobs[i]))
def run(i):
    name, kind, lib, unit, args = jobs[i]
    t = time.time()
    try:
        r = subprocess.run(["./" + unit] + args.split(), cwd=lib, capture_output=True, text=True, timeout=900,
                           stdin=subprocess.DEVNULL)
        out, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        out, rc = "TIMEOUT\n", 1
    open(f"{lib}/{name}.log", "w").write(out)
    lines = []
    for l in out.splitlines():
        for tag in ("(report note): ", "(report error): "):
            if tag in l:
                l = l.split(tag, 1)[1]
        if l.startswith("TB") or "error" in l.lower() or l.startswith("TIMEOUT"):
            lines.append(l)
    passed = rc == 0 and "TB: RESULT PASS" in out and "TB: RESULT FAIL" not in out
    return i, time.time() - t, passed, lines
fails = []
with ThreadPoolExecutor(njobs) as ex:
    futs = [ex.submit(run, i) for i in order]
    for f in as_completed(futs):
        i, dt, passed, lines = f.result()
        name, kind = jobs[i][0], jobs[i][1]
        if kind == "run":
            print(f"  --- {name} ({dt:.0f} s)")
            for l in lines:
                print("    " + l[:400])
            if not passed:
                fails.append(name)
        else:
            first = next((l for l in lines if "TB_ERROR" in l or "error" in l.lower() or "TIMEOUT" in l),
                         "no error reported")
            first = first.replace("TB_ERROR: ", "")
            if kind == "survivor":
                state = "survives as expected (equivalent)" if passed else "rejected (expected to survive): " + first[:150]
                print(f"  mutant {name[7:]}: {state}")
            elif passed:
                print(f"  {'starved run' if kind == 'starved' else 'mutant'} {name[7:]}: SURVIVED ({dt:.0f} s)")
                fails.append(name + "_survived")
            else:
                print(f"  {'starved run' if kind == 'starved' else 'mutant'} {name[7:]}: rejected ({dt:.0f} s): {first[:200]}")
        sys.stdout.flush()
open(failfile, "w").write(" ".join(fails))
PYEOF
   for f in $(cat "$BUILD/sim_fails.txt" 2>/dev/null); do
      note_fail "$f"
   done
fi

# --------------------------------------------------------------------------------------------------
if want wiring; then
   echo "=== wiring (wiring.py)"
   python3 "$SRC/wiring.py" check "$REPO" "$BUILD/wiring" "$GHDL" "$BASE" || note_fail wiring
   if [ $MUTANTS -eq 1 ]; then
      python3 "$SRC/wiring.py" mutants "$REPO" "$BUILD/wiring_mut" "$GHDL" "$BASE" "$JOBS" || note_fail wiring_mutants
   fi
fi

# --------------------------------------------------------------------------------------------------
# synth <lib> <unit> [<generic>]: ghdl synth; no error, no latch; number of flip-flops of the netlist
# (written to <lib>/<unit>.ff as "<total> <own>")
synth() {
   local lib=$1 unit=$2 gen=${3:-}
   if ! "$GHDL" --synth --std=08 --workdir="$lib" $gen "$unit" > "$lib/$unit.net.vhd" 2> "$lib/$unit.synth.log"; then
      sed 's/^/    /' "$lib/$unit.synth.log" | grep -v async_reg | head -10
      return 1
   fi
   if grep -i -q latch "$lib/$unit.synth.log" "$lib/$unit.net.vhd"; then
      echo "    $unit: a latch was inferred"
      return 1
   fi
   python3 - "$lib/$unit.net.vhd" "$unit" "$lib/$unit.synth.log" "$lib/$unit.ff" <<'PYEOF'
import re, sys
s = open(sys.argv[1]).read()
# the netlist defines every entity once; count the flip-flops per architecture and multiply them up
# through the instantiations
parts = re.split(r"^architecture rtl of (\w+) is", s, flags=re.M)
own, inst = {}, {}
for name, body in zip(parts[1::2], parts[2::2]):
    decl = {m.group(1): (int(m.group(3)) - int(m.group(4)) + 1 if m.group(3) else 1)
            for m in re.finditer(r"signal (\w+) : (std_logic_vector \((\d+) downto (\d+)\)|std_logic)", body)}
    own[name] = sum(decl.get(r, 0) for r in re.findall(r"if rising_edge \(\w+\) then\s+(\w+) <=", body))
    inst[name] = re.findall(r":\s*entity work\.(\w+)", body)
def total(n):
    return own.get(n, 0) + sum(total(c) for c in inst.get(n, []))
top = sys.argv[2]
subs = ", ".join(f"{len([c for c in inst[top] if c == k])} x {k} ({total(k)})" for k in sorted(set(inst[top])))
warn = [l for l in open(sys.argv[3]) if "warning" in l and "async_reg" not in l]
print(f"  {top}: ghdl synth without error and without a latch, {total(top)} flip-flops"
      + (f" ({own[top]} own; {subs})" if inst[top] else "") + (f", {len(warn)} warnings" if warn else ""))
open(sys.argv[4], "w").write(f"{total(top)} {own[top]}\n")
with open(sys.argv[4][:-3] + ".sub", "w") as f:
    for k in sorted(set(inst[top])):
        f.write(f"{k.split('_')[0]} {total(k)}\n")
PYEOF
}

# ff_delta <lib> <new unit> <old unit> <expected difference> <what>
ff_delta() {
   local a b
   a=$(cut -d' ' -f1 "$1/$2.ff" 2>/dev/null) && b=$(cut -d' ' -f1 "$1/$3.ff" 2>/dev/null) || return 1
   if [ "$((a - b))" -ne "$4" ]; then
      echo "    $5: $a flip-flops, $3 ($BASE) $b: expected a difference of $4"
      return 1
   fi
   echo "  $5: $a flip-flops, $b in $BASE (difference $4)"
}

if want synth; then
   echo "=== synthesis (ghdl synth)"
   S="$BUILD/synth"
   mkdir -p "$S"
   if "$GHDL" -a --std=08 --workdir="$S" "$SRC/debounce.vhd" "$SRC/amiga_mouse.vhd" "$SRC/debouncer.vhd" \
         "$BUILD/debouncer_ref.vhd" "$SRC/keyboard.vhd" "$BUILD/keyboard_ref.vhd" > "$S/analyze.log" 2>&1; then
      synth "$S" debouncer "-gCLK_FREQ=31527778" || note_fail synth_debouncer
      synth "$S" debouncer_ref "-gCLK_FREQ=31527778" || note_fail synth_debouncer_ref
      synth "$S" keyboard || note_fail synth_keyboard
      synth "$S" keyboard_ref || note_fail synth_keyboard_ref
      # debouncer: eight debouncers of 1 ms go; 20 synchronizer flip-flops, 10 pin registers, 10 held
      # values and 10 counters of 7 bits (0 to 96) come
      D1=$(awk '$1 == "debounce" { print $2 }' "$S/debouncer_ref.sub" 2>/dev/null)
      D1=${D1:-0}
      ff_delta "$S" debouncer debouncer_ref $((20 + 10 + 10 + 10 * 7 - 8 * D1)) \
         "debouncer (8 x $D1 flip-flops of the 1 ms debouncers go, 110 come)" || note_fail synth_debouncer_ff
      ff_delta "$S" keyboard keyboard_ref 1 "keyboard (the flag of the guard)" || note_fail synth_keyboard_ff
   else
      sed 's/^/    /' "$S/analyze.log" | head -10
      note_fail synth_analyze
   fi
fi

# --------------------------------------------------------------------------------------------------
echo "=== $(( $(date +%s) - T0 )) s"
if [ $KEEP -eq 1 ]; then
   echo "build directory kept: $BUILD"
else
   rm -rf "$BUILD"
fi
if [ -z "$FAILS" ]; then
   echo "RESULT: PASS"
   exit 0
fi
echo "RESULT: FAIL:$FAILS"
exit 1
