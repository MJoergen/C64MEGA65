#!/usr/bin/env bash
# --------------------------------------------------------------------------------------------------
# Reset manager bench: a short press is ignored while a drive holds unsaved data (GitHub issue #277),
# see README.md
#
#   CORE/vhdl/test/tb_reset_manager/run.sh [equiv|random|rules|poweron|wiring|mutants|quick|all] [--keep]
#
#   equiv    input tied to '0': both rails equal those of the reset manager of the base commit in every
#            cycle, random presses with bounces, five seeds, two clock speeds, also with the start
#            values of the FPGA (rule 4)
#   random   random presses and a random input against the model of the rules
#   rules    directed tests of rules 1, 2, 3 and 5 and of the corner cases
#   poweron  with the start values of the FPGA: the power-on reset of both rails, with the input '0',
#            '1', 'U' or 'X' in the first cycles
#   wiring   i_main2sys and i_reset_manager copied out of framework.vhd and simulated, and a text check
#            of the path from main.vhd through mega65.vhd and the four board tops (wiring.py); seven
#            mutants of the files
#   mutants  17 broken copies of the reset manager, each must fail; for each it also lists the directed
#            tests that fail without the model checker
#   quick    one run of each part, without the mutants
#   all      everything (default)
#
# Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ..." (exit status 1).
# Requirements: GHDL 5.1.1 (/usr/local/bin/ghdl or $GHDL), python3, a clone with history (git).
# Runtime about 20 s (quick: 3 s).
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../../.." && pwd)
GHDL=${GHDL:-/usr/local/bin/ghdl}
GF="--std=08 -frelaxed"
BASE=70db9bcd       # the last commit before the input hold_core_reset_i

WHAT=all
KEEP=0
for a in "$@"; do
   case "$a" in
      equiv|random|rules|poweron|wiring|mutants|quick|all) WHAT=$a ;;
      --keep) KEEP=1 ;;
      *) echo "usage: $0 [equiv|random|rules|poweron|wiring|mutants|quick|all] [--keep]"; exit 2 ;;
   esac
done

BUILD=$(mktemp -d "${TMPDIR:-/tmp}/tb_reset_manager.XXXXXX") && [ -n "$BUILD" ] && [ -d "$BUILD" ] ||
   { echo "cannot create a build directory"; exit 1; }
FAILS=""
note_fail() { FAILS="$FAILS $1"; echo "  FAIL: $1"; }
want() { [ "$WHAT" = all ] || [ "$WHAT" = "$1" ] || { [ "$WHAT" = quick ] && [ "$1" != mutants ]; }; }
QUICK=0
[ "$WHAT" = quick ] && QUICK=1

RM="$REPO/M2M/vhdl/reset_manager.vhd"
DEB="$REPO/M2M/vhdl/debounce.vhd"
TB="$HERE/tb_reset_manager.vhd"

# the reset manager of the base commit as the entity reset_manager_ref
git -C "$REPO" show "$BASE:M2M/vhdl/reset_manager.vhd" > "$BUILD/ref_base.vhd" 2>/dev/null ||
   { echo "  base commit $BASE not found (the bench needs a clone with history)"; echo "RESULT: FAIL: base"; exit 1; }
python3 - "$BUILD/ref_base.vhd" "$BUILD/ref.vhd" <<'PYEOF' || { echo "RESULT: FAIL: ref"; exit 1; }
import re, sys
s, n = re.subn(r"\b(entity|end entity|architecture synthesis of)\s+reset_manager\b", r"\1 reset_manager_ref",
               open(sys.argv[1]).read())
if n != 3:
    print(f"  reference: {n} renames (expected 3)"); sys.exit(1)
open(sys.argv[2], "w").write(s)
PYEOF

# hwinit <deb|rm> <in> <out> [<held>]: a copy with the start values that the FPGA gives registers
# without an initial value ('0' or 0); core_reset_held starts at <held>
hwinit() {
   python3 - "$@" <<'PYEOF'
import re, sys
kind, src, out = sys.argv[1:4]
held = sys.argv[4] if len(sys.argv) > 4 else "0"
s = open(src).read()
if kind == "deb":
    for rx, new in ((r"(SIGNAL flipflops\s*:\s*STD_LOGIC_VECTOR\(1 DOWNTO 0\))\s*;", r'\1 := "00";'),
                    (r"(result\s*:\s*OUT\s+STD_LOGIC)\s*\)\s*;", r"\1 := '0');")):
        s, n = re.subn(rx, new, s, flags=re.I)
        if n != 1:
            print(f"  {src}: pattern found {n} times (expected once): {rx}"); sys.exit(1)
else:
    s, n = re.subn(r"(\w+_o\s*:\s*out\s+std_logic)(?=\s*(;|\)\s*;))", r"\1 := '0'", s, flags=re.I)
    if n != 2:
        print(f"  {src}: {n} outputs (expected 2)"); sys.exit(1)
    s = re.sub(r"^(\s*signal\s+core_reset_held\s*:\s*std_logic)\s*;", rf"\1 := '{held}';", s, flags=re.M | re.I)
    s = re.sub(r"^(\s*signal\s+\w+\s*:\s*std_logic)\s*;", r"\1 := '0';", s, flags=re.M | re.I)
    s = re.sub(r"^(\s*signal\s+\w+\s*:\s*natural)\s*;", r"\1 := 0;", s, flags=re.M | re.I)
    left = re.findall(r"^\s*signal\s+(\w+)\s*:[^;:]*;", s, re.M | re.I)
    if left:
        print(f"  {src}: signals without a start value: {left} (the bench needs an update)"); sys.exit(1)
open(out, "w").write(s)
PYEOF
}

# init_check <reset_manager.vhd>: reset_pressed is the only signal with an initial value, as the
# power-on reset needs it
init_check() {
   python3 - "$1" <<'PYEOF'
import re, sys
s = open(sys.argv[1]).read()
s = re.sub(r"--[^\n]*", "", s[s.lower().index("architecture"):])
init = re.findall(r"^\s*signal\s+(\w+)\s*:[^;]*:=", s, re.M | re.I)
if init != ["reset_pressed"]:
    print(f"    initial values: FAIL: signals with an initial value: {init} (only reset_pressed may have one)")
    sys.exit(1)
print("    initial values: PASS (only reset_pressed)")
PYEOF
}

# analyze <lib> <files...>
analyze() {
   local lib=$1; shift
   mkdir -p "$lib"
   "$GHDL" -a $GF --workdir="$lib" "$@" > "$lib/analyze.log" 2>&1 || { sed 's/^/    /' "$lib/analyze.log" | head -20; return 1; }
}

# build <lib> <reset_manager.vhd> <plain|hw0|hw1>: the bench with the given reset manager
build() {
   local lib=$1 rm=$2 var=$3
   mkdir -p "$lib"
   if [ "$var" = plain ]; then
      analyze "$lib" "$DEB" "$rm" "$BUILD/ref.vhd" "$TB" || return 1
   else
      hwinit deb "$DEB" "$lib/deb.vhd" && hwinit rm "$rm" "$lib/rm.vhd" "${var#hw}" &&
         hwinit rm "$BUILD/ref.vhd" "$lib/ref.vhd" || return 1
      analyze "$lib" "$lib/deb.vhd" "$lib/rm.vhd" "$lib/ref.vhd" "$TB" || return 1
   fi
   ( cd "$lib" && "$GHDL" -e $GF --workdir=. tb_reset_manager ) > "$lib/elab.log" 2>&1 ||
      { sed 's/^/    /' "$lib/elab.log" | head -20; return 1; }
}

# sim <lib> <label> <generics...>: run the bench (2 min timeout); prints one line; returns 0 only if it
# ran to the end with "TB: RESULT PASS"
sim() {
   local lib=$1 label=$2; shift 2
   python3 - "$GHDL" "$lib" "$label" "$@" <<'PYEOF'
import subprocess, sys
ghdl, lib, label = sys.argv[1:4]
gen = ["-g" + g for g in sys.argv[4:]]
try:
    r = subprocess.run([ghdl, "-r", "--std=08", "-frelaxed", "--workdir=.", "tb_reset_manager"] + gen,
                       cwd=lib, capture_output=True, text=True, timeout=120)
    out, rc = r.stdout + r.stderr, r.returncode
except subprocess.TimeoutExpired:
    out, rc = "TIMEOUT\n", 1
open(f"{lib}/{label.replace(' ', '_').replace('/', '_')}.log", "w").write(out)
lines = [l.split("): ", 1)[1] if "): " in l else l for l in out.splitlines()]
ok = rc == 0 and "TB: RESULT PASS" in out
first = next((l for l in lines if l.startswith("TB_ERROR") or l.startswith("TIMEOUT")), "")
info = next((l for l in lines if l.startswith("TB: ") and "edges;" in l), "")
pon = next((l for l in lines if l.startswith("TB: power-on")), "")
if ok:
    print(f"    {label}: PASS" + (f" ({pon[4:]})" if pon else "") +
          (f" ({info[4:].split(';', 1)[1].strip()})" if "random" in label and info else ""))
else:
    print(f"    {label}: FAIL: {first or lines[-1] if lines else 'no output'}")
sys.exit(0 if ok else 1)
PYEOF
}

# mutate <src> <dst> <old> <new> [<old> <new> ...]: copy src to dst with each old replaced, each exactly once
mutate() {
   python3 - "$@" <<'PYEOF'
import sys
src, dst = sys.argv[1:3]
s = open(src).read()
pairs = sys.argv[3:]
for old, new in zip(pairs[0::2], pairs[1::2]):
    if s.count(old) != 1:
        print(f"    mutant pattern found {s.count(old)} times (expected once): {old!r}")
        sys.exit(1)
    s = s.replace(old, new)
open(dst, "w").write(s)
PYEOF
}

# parts <prefix> <reset_manager.vhd> <quick 0|1> <stop 0|1>: builds the libraries and runs the parts that
# the arguments select. Returns 1 if a check failed, 2 if a build failed. With stop=1 (mutants) it runs
# every part and ends at the first failure.
parts() {
   local P=$1 rmf=$2 q=$3 stop=$4 bad=0 s
   run() { sim "$@" || { bad=1; [ "$stop" = 1 ] && return 1; }; return 0; }
   init_check "$rmf" || { bad=1; [ "$stop" = 1 ] && return 1; }
   build "$P/plain" "$rmf" plain || { echo "    BUILD FAILED: plain"; return 2; }
   if want rules || [ "$stop" = 1 ]; then
      run "$P/plain" "rules" G_PART=rules || return 1
      if [ "$q" = 0 ]; then
         run "$P/plain" "rules 7 kHz" G_PART=rules G_CLK_SPEED=7000 || return 1
         build "$P/hw0" "$rmf" hw0 || { echo "    BUILD FAILED: hw0"; return 2; }
         build "$P/hw1" "$rmf" hw1 || { echo "    BUILD FAILED: hw1"; return 2; }
         run "$P/hw0" "rules hw0" G_PART=rules || return 1
         run "$P/hw1" "rules hw1" G_PART=rules G_HELD_INIT=1 || return 1
      fi
   fi
   if want equiv || [ "$stop" = 1 ]; then
      for s in 1 2 3 4; do
         run "$P/plain" "equiv seed $s" G_PART=equiv G_SEED=$s || return 1
         [ "$q" = 1 ] && break
      done
      if [ "$q" = 0 ]; then
         [ -d "$P/hw1" ] || { build "$P/hw0" "$rmf" hw0 && build "$P/hw1" "$rmf" hw1; } ||
            { echo "    BUILD FAILED: hw0/hw1"; return 2; }
         run "$P/plain" "equiv seed 5 7 kHz" G_PART=equiv G_SEED=5 G_CLK_SPEED=7000 G_PRESSES=150 || return 1
         run "$P/hw0" "equiv hw0 seed 1" G_PART=equiv G_SEED=1 || return 1
         run "$P/hw1" "equiv hw1 seed 2" G_PART=equiv G_SEED=2 G_HELD_INIT=1 || return 1
      fi
   fi
   if want random || [ "$stop" = 1 ]; then
      for s in 1 2 3 4; do
         run "$P/plain" "random seed $s" G_PART=random G_SEED=$s || return 1
         [ "$q" = 1 ] && break
      done
      if [ "$q" = 0 ]; then
         [ -d "$P/hw1" ] || { build "$P/hw0" "$rmf" hw0 && build "$P/hw1" "$rmf" hw1; } ||
            { echo "    BUILD FAILED: hw0/hw1"; return 2; }
         run "$P/plain" "random seed 5 7 kHz" G_PART=random G_SEED=5 G_CLK_SPEED=7000 G_PRESSES=150 || return 1
         run "$P/hw0" "random hw0 seed 3" G_PART=random G_SEED=3 || return 1
      fi
   fi
   if want poweron || [ "$stop" = 1 ]; then
      [ -d "$P/hw1" ] || { build "$P/hw0" "$rmf" hw0 && build "$P/hw1" "$rmf" hw1; } ||
         { echo "    BUILD FAILED: hw0/hw1"; return 2; }
      for h in 0 1; do
         for v in 0 1 U X; do
            for len in 3 200; do
               if [ "$q" = 1 ] && ! { [ "$h$v$len" = "01200" ] || [ "$h$v$len" = "1X3" ]; }; then continue; fi
               run "$P/hw$h" "poweron hw$h input $v for $len" G_PART=poweron G_HELD_INIT=$h \
                   G_POWERON_HOLD=$v G_POWERON_LEN=$len || return 1
            done
         done
      done
   fi
   return $bad
}

# --------------------------------------------------------------------------------------------------
if want rules || want equiv || want random || want poweron; then
   echo "=== reset manager ($([ $QUICK = 1 ] && echo quick || echo complete)), against $BASE"
   parts "$BUILD/dut" "$RM" $QUICK 0 || note_fail reset_manager
fi

# --------------------------------------------------------------------------------------------------
if want mutants; then
   echo "=== mutants of reset_manager.vhd (each must fail; all parts, up to the first failure)"
   HELD="if core_reset_held = '0' then"
   SAMPLE="core_reset_held   <= hold_core_reset_i;"
   TRIGM2M="reset_m2m_n_o     <= '0';  -- the framework only resets if the trigger time is reached"
   TRIGCORE="               reset_core_n_o    <= '0';  -- and the core with it, also when the press left it alone so far"
   for m in nohold inverted always_held notlatched follow metavalue presssample tailsample tailend raw early late \
            notrigger m2mgated m2mlive pressed_init held_init; do
      M="$BUILD/mut_$m"
      mkdir -p "$M"
      case $m in
         nohold)       mutate "$RM" "$M/rm.vhd" "$HELD" "if true then" ;;
         inverted)     mutate "$RM" "$M/rm.vhd" "$SAMPLE" "core_reset_held   <= not hold_core_reset_i;" ;;
         always_held)  mutate "$RM" "$M/rm.vhd" "$SAMPLE" "core_reset_held   <= '1';" ;;
         notlatched)   mutate "$RM" "$M/rm.vhd" "$HELD" "if hold_core_reset_i = '0' then" ;;
         follow)       mutate "$RM" "$M/rm.vhd" "$HELD" \
                          "reset_core_n_o <= hold_core_reset_i; if hold_core_reset_i = '0' then" ;;
         metavalue)    mutate "$RM" "$M/rm.vhd" "$HELD" "if core_reset_held /= '1' then" ;;
         presssample)  mutate "$RM" "$M/rm.vhd" "reset_pressed        <= '1';" \
                          "reset_pressed        <= '1'; core_reset_held <= hold_core_reset_i;" ;;
         tailsample)   mutate "$RM" "$M/rm.vhd" "reset_duration <= reset_duration - 1;" \
                          "reset_duration <= reset_duration - 1; core_reset_held <= hold_core_reset_i;" ;;
         tailend)      mutate "$RM" "$M/rm.vhd" "reset_pressed  <= '0';" \
                          "reset_pressed  <= '0'; core_reset_held <= hold_core_reset_i;" ;;
         raw)          mutate "$RM" "$M/rm.vhd" "$SAMPLE" \
                          "if RESET_N = '1' then core_reset_held <= hold_core_reset_i; end if;" ;;
         early)        mutate "$RM" "$M/rm.vhd" "$HELD" \
                          "if (reset_pressed = '0' and hold_core_reset_i = '0') or (reset_pressed = '1' and core_reset_held = '0') then" \
                          "reset_pressed        <= '1';" \
                          "reset_pressed        <= '1'; if reset_pressed = '0' then core_reset_held <= hold_core_reset_i; end if;" ;;
         late)         mutate "$RM" "$M/rm.vhd" "signal core_reset_held        : std_logic;" \
                          "signal core_reset_held        : std_logic;"$'\n'"signal hold_d                 : std_logic;" \
                          "      if rising_edge(CLK) then" "      if rising_edge(CLK) then hold_d <= hold_core_reset_i;" \
                          "$SAMPLE" "core_reset_held   <= hold_d;" ;;
         notrigger)    mutate "$RM" "$M/rm.vhd" "$TRIGCORE" "" ;;
         m2mgated)     mutate "$RM" "$M/rm.vhd" "$TRIGM2M" "if core_reset_held = '0' then reset_m2m_n_o <= '0'; end if;" ;;
         m2mlive)      mutate "$RM" "$M/rm.vhd" "$TRIGM2M" "if hold_core_reset_i = '0' then reset_m2m_n_o <= '0'; end if;" ;;
         pressed_init) mutate "$RM" "$M/rm.vhd" "signal reset_pressed          : std_logic := '0';" \
                          "signal reset_pressed          : std_logic := '1';" ;;
         held_init)    mutate "$RM" "$M/rm.vhd" "signal core_reset_held        : std_logic;" \
                          "signal core_reset_held        : std_logic := '0';" ;;
      esac || { note_fail "mutant_${m}_pattern"; continue; }
      parts "$M" "$M/rm.vhd" 0 1 > "$M/out.txt" 2>&1
      case $? in
         0) note_fail "mutant_${m}_not_detected" ;;
         1) echo "  mutant '$m' rejected: $(grep -m1 'FAIL' "$M/out.txt" | sed 's/^ *//')"
            # the directed tests alone, without the model checker
            if [ -x "$M/plain/tb_reset_manager" ]; then
               sim "$M/plain" "directed" G_PART=rules G_MODEL=false > /dev/null 2>&1
               echo "      directed tests that fail without the model: $(sed -n -E 's/^.*TB_ERROR: ([^:]*):.*$/\1/p' \
                    "$M/plain/directed.log" | sed 's/ (bench timing)//' | sort -u | paste -s -d ';' - | sed 's/;/; /g')"
            fi ;;
         *) sed 's/^/  /' "$M/out.txt" | tail -5; note_fail "mutant_${m}_build" ;;
      esac
   done
fi

# --------------------------------------------------------------------------------------------------
# gen_fw <framework.vhd> <out>: the template with i_main2sys and i_reset_manager of framework.vhd
gen_fw() {
   python3 - "$1" "$HERE/tb_reset_manager_fw.vhd.in" "$2" <<'PYEOF'
import re, sys
fw, tmpl, out = sys.argv[1:4]
src = open(fw).read().splitlines()
blocks = []
for label in ("i_main2sys", "i_reset_manager"):
    s = [i for i, l in enumerate(src) if re.match(rf"\s*{label}\s*:", l)]
    e = [i for i, l in enumerate(src) if re.match(rf"\s*\)\s*;\s*--\s*{label}\s*$", l)]
    if len(s) != 1 or len(e) != 1 or not 0 < e[0] - s[0] < 30:
        print(f"    framework.vhd: instance {label} not found ({len(s)} starts, {len(e)} ends)")
        sys.exit(1)
    blocks += src[s[0]:e[0] + 1] + [""]
open(out, "w").write(open(tmpl).read().replace("-- @FRAMEWORK_INSTANCES@", "\n".join(blocks)))
PYEOF
}

# fw_sim <dir> <framework.vhd>: copy the instances and simulate them with the real reset manager
fw_sim() {
   local L=$1
   mkdir -p "$L/xpm"
   "$GHDL" -a $GF --work=xpm --workdir="$L/xpm" "$REPO/CORE/vhdl/test/common/stubs/xpm_vcomponents.vhd" \
      > "$L/xpm.log" 2>&1 || { sed 's/^/    /' "$L/xpm.log" | head; return 1; }
   gen_fw "$2" "$L/tb_reset_manager_fw.vhd" &&
   "$GHDL" -a $GF -P"$L/xpm" --workdir="$L" "$DEB" "$RM" "$L/tb_reset_manager_fw.vhd" > "$L/analyze.log" 2>&1 &&
   ( cd "$L" && "$GHDL" -e $GF -P"$L/xpm" --workdir=. tb_reset_manager_fw ) > "$L/elab.log" 2>&1 ||
      { cat "$L/analyze.log" "$L/elab.log" 2>/dev/null | sed 's/^/    /' | head -10; return 1; }
   ( cd "$L" && "$GHDL" -r $GF -P"$L/xpm" --workdir=. tb_reset_manager_fw ) > "$L/run.log" 2>&1
   grep -q "TB: RESULT PASS" "$L/run.log" || { grep -m3 TB_ERROR "$L/run.log" | sed -E 's/^.*\): /    /'; return 1; }
}

if want wiring; then
   echo "=== wiring: framework.vhd instances in simulation"
   if fw_sim "$BUILD/fw" "$REPO/M2M/vhdl/framework.vhd"; then
      echo "  i_main2sys and i_reset_manager: a short press is ignored with prevent_reset = '1', not with '0'"
   else
      note_fail fw_sim
   fi
   echo "=== wiring: text check (wiring.py)"
   python3 "$HERE/wiring.py" "$REPO" || note_fail wiring_text
   if [ $QUICK = 0 ]; then
      for m in fw_hold0 fw_srcin fw_srcclk fw_srcreg main_out mega_open top_r4; do
         M="$BUILD/wmut_$m"
         mkdir -p "$M"
         case $m in
            fw_hold0)  f=framework; mutate "$REPO/M2M/vhdl/framework.vhd" "$M/f.vhd" \
                          "hold_core_reset_i => sys_prevent_reset," "hold_core_reset_i => '0'," ;;
            fw_srcin)  f=framework; mutate "$REPO/M2M/vhdl/framework.vhd" "$M/f.vhd" \
                          "src_in   => main_prevent_reset_i," "src_in   => '0'," ;;
            fw_srcclk) f=framework; mutate "$REPO/M2M/vhdl/framework.vhd" "$M/f.vhd" \
                          "src_clk  => main_clk_i," "src_clk  => clk_i," ;;
            fw_srcreg) f=framework; mutate "$REPO/M2M/vhdl/framework.vhd" "$M/f.vhd" \
                          "SRC_INPUT_REG  => 1" "SRC_INPUT_REG  => 0" ;;
            main_out)  f=main; mutate "$REPO/CORE/vhdl/main.vhd" "$M/f.vhd" \
                          "prevent_reset_o   <= prevent_reset;" "prevent_reset_o   <= '0';" ;;
            mega_open) f=mega65; mutate "$REPO/CORE/vhdl/mega65.vhd" "$M/f.vhd" \
                          "prevent_reset_o        => main_prevent_reset_o," "prevent_reset_o        => open," ;;
            top_r4)    f=r4; mutate "$REPO/M2M/vhdl/top_mega65-r4.vhd" "$M/f.vhd" \
                          "main_prevent_reset_i    => main_prevent_reset," "main_prevent_reset_i    => '0'," ;;
         esac || { note_fail "wiring_mutant_${m}_pattern"; continue; }
         why=""
         python3 "$HERE/wiring.py" "$REPO" "$f=$M/f.vhd" > "$M/text.txt" 2>&1 || why="text: $(grep -m1 '^    ' "$M/text.txt" | sed 's/^ *//')"
         if [ "$f" = framework ]; then
            fw_sim "$M/sim" "$M/f.vhd" > "$M/sim.txt" 2>&1 || why="$why${why:+; }simulation: $(head -1 "$M/sim.txt" | sed 's/^ *//')"
         fi
         if [ -z "$why" ]; then
            note_fail "wiring_mutant_${m}_not_detected"
         else
            echo "  mutant '$m' rejected: $why"
         fi
      done
   fi
fi

# --------------------------------------------------------------------------------------------------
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
