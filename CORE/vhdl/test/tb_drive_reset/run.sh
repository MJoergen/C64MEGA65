#!/usr/bin/env bash
# --------------------------------------------------------------------------------------------------
# Which reset unmounts the disk images (GitHub issue #275), see README.md
#
#   CORE/vhdl/test/tb_drive_reset/run.sh [quick|rule|directed|random|wiring|all] [--keep]
#
#   rule      tb_reset_rule: the reset logic of main.vhd (working tree and base commit) with random
#             resets of all sources, 4 seeds with the long press at power-on and 1 without
#   directed  tb_drive_reset: the reset logic with the real vdrives.vhd; the PRG loader alone for all
#             combinations of two drives, mixed cases, a pending write request, power-on
#   random    tb_drive_reset: random resets in which the reset button takes part, 3 seeds; the
#             working tree must agree with the wiring of the base commit in every signal
#   wiring    mega65.vhd: the actuals of reset_hard_i, reset_soft_i and drive_hard_reset_i (text),
#             and a differential GHDL analysis against the base commit with the real entity of main
#   quick     rule and random with one seed each, directed, wiring (about 1 min, used by mutants.py)
#   all       everything (default)
#   --keep    keep the build directory
#
# Environment: GHDL (default /usr/local/bin/ghdl), NVC (default /usr/local/bin/nvc), JOBS (parallel
# simulations, default 4), MAIN_VHD and MEGA65_VHD (other files under test, for the mutants).
# Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ..." (exit status 1).
# Requirements: nvc 1.21 (the benches look into vdrives with external names, which GHDL 5.1 does not
# run), GHDL 5.1.1 for the wiring part, python3, git. Runtime of "all" about 2 min with JOBS=4.
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../../.." && pwd)
GHDL=${GHDL:-/usr/local/bin/ghdl}
NVC=${NVC:-/usr/local/bin/nvc}
JOBS=${JOBS:-4}
GF="--std=08 -frelaxed"
BASE=70db9bcd       # the last commit before the fix of issue #275
MAIN_VHD=${MAIN_VHD:-$REPO/CORE/vhdl/main.vhd}
MEGA65_VHD=${MEGA65_VHD:-$REPO/CORE/vhdl/mega65.vhd}

WHAT=all
KEEP=0
for a in "$@"; do
   case "$a" in
      quick|rule|directed|random|wiring|all) WHAT=$a ;;
      --keep) KEEP=1 ;;
      *) echo "usage: $0 [quick|rule|directed|random|wiring|all] [--keep]"; exit 2 ;;
   esac
done
want() { [ "$WHAT" = all ] || [ "$WHAT" = "$1" ] || { [ "$WHAT" = quick ] && [ "$1" != quick ]; }; }

BUILD=$(mktemp -d "${TMPDIR:-/tmp}/tb_drive_reset.XXXXXX") && [ -n "$BUILD" ] && [ -d "$BUILD" ] ||
   { echo "cannot create a build directory"; exit 1; }
T0=$(date +%s)
FAILS=""
note_fail() { FAILS="$FAILS $1"; echo "  FAIL: $1"; }
finish() {
   echo "elapsed: $(( $(date +%s) - T0 )) s"
   if [ $KEEP -eq 1 ]; then echo "build directory kept: $BUILD"; else rm -rf "$BUILD"; fi
   if [ -z "$FAILS" ]; then echo "RESULT: PASS"; exit 0; fi
   echo "RESULT: FAIL:$FAILS"
   exit 1
}

# --------------------------------------------------------------------------------------------------
# the units under test and the library
if want rule || want directed || want random; then
   [ -x "$NVC" ] || { note_fail "nvc_not_found_at_$NVC"; finish; }
   S="$BUILD/src"
   mkdir -p "$S" "$BUILD/lib"
   git -C "$REPO" show "$BASE:CORE/vhdl/main.vhd" > "$S/main_base.vhd" || { note_fail base_missing; finish; }
   ok=1
   for k in full procs; do
      python3 "$HERE/gen_tb.py" "$MAIN_VHD" "drive_reset_${k}_new" $k "$S/${k}_new.vhd" &&
      python3 "$HERE/gen_tb.py" "$S/main_base.vhd" "drive_reset_${k}_base" $k "$S/${k}_base.vhd" || ok=0
   done
   python3 "$HERE/gen_tb.py" --vdrives "$REPO/M2M/vhdl/vdrives.vhd" "$S/vdrives_tb.vhd" || ok=0
   [ $ok -eq 1 ] || { note_fail generate; finish; }
   ( cd "$BUILD" &&
     "$NVC" --std=2008 -L "$BUILD/lib" --work=xpm:"$BUILD/lib/xpm" -a "$REPO/CORE/vhdl/test/common/stubs/xpm_vcomponents.vhd" &&
     "$NVC" --std=2008 -L "$BUILD/lib" --work=work:"$BUILD/lib/work" -a --relaxed \
        "$REPO/M2M/QNICE/vhdl/tools.vhd" "$REPO/M2M/vhdl/av_pipeline/video_modes_pkg.vhd" \
        "$REPO/CORE/vhdl/globals.vhd" "$S/vdrives_tb.vhd" "$S/full_new.vhd" "$S/full_base.vhd" \
        "$S/procs_new.vhd" "$S/procs_base.vhd" "$HERE/tb_reset_rule.vhd" "$HERE/tb_drive_reset.vhd" ) \
     > "$BUILD/analyze.log" 2>&1
   if grep -q "Error\|Fatal" "$BUILD/analyze.log" || [ ! -d "$BUILD/lib/work" ]; then
      grep -A4 "Error\|Fatal" "$BUILD/analyze.log" | head -30
      note_fail analyze
      finish
   fi

   # the simulations: name, top, generics
   : > "$BUILD/jobs.txt"
   if want rule; then
      seeds="1 2 3 4"; [ "$WHAT" = quick ] && seeds="1"
      for s in $seeds; do
         echo "rule_seed$s tb_reset_rule -gG_SEED=$s -gG_CYCLES=20000000" >> "$BUILD/jobs.txt"
      done
      [ "$WHAT" = quick ] ||
         echo "rule_seed5_no_power_on tb_reset_rule -gG_SEED=5 -gG_CYCLES=20000000 -gG_POWER_ON=false" >> "$BUILD/jobs.txt"
   fi
   want directed && echo "directed tb_drive_reset -gG_MODE=directed" >> "$BUILD/jobs.txt"
   if want random; then
      seeds="1 2 3"; [ "$WHAT" = quick ] && seeds="1"
      for s in $seeds; do
         echo "random_seed$s tb_drive_reset -gG_MODE=random -gG_SEED=$s -gG_CYCLES=4000000" >> "$BUILD/jobs.txt"
      done
   fi
   cat > "$BUILD/job.sh" <<EOF
#!/usr/bin/env bash
name=\$1; top=\$2; shift 2
R="$BUILD/run/\$name"; mkdir -p "\$R"; cd "\$R" || exit 1
cp -R "$BUILD/lib/work" work      # every simulation elaborates with its own generics
t0=\$(date +%s)
"$NVC" --ieee-warnings=off --std=2008 -L "$BUILD/lib" --work=work:"\$R/work" -e --jit "\$@" \$top -r > log.txt 2>&1
echo "\$? \$(( \$(date +%s) - t0 ))" > status.txt
EOF
   chmod +x "$BUILD/job.sh"
   echo "=== $(wc -l < "$BUILD/jobs.txt" | tr -d ' ') simulations, $JOBS at a time"
   xargs -P "$JOBS" -L 1 "$BUILD/job.sh" < "$BUILD/jobs.txt"
   while read -r name top rest; do
      L="$BUILD/run/$name/log.txt"
      read -r rc secs < "$BUILD/run/$name/status.txt" 2>/dev/null || { rc=1; secs=0; }
      echo "--- $name ($top $rest), $secs s"
      grep -o "TB.*" "$L" | grep -v "^TB: RESULT" | sed 's/^/    /' | head -40
      grep -E "Fatal|\*\* Error" "$L" | head -5 | sed 's/^/    /'
      if [ "$rc" = 0 ] && grep -q "TB: RESULT PASS" "$L" && ! grep -q "TB_ERROR" "$L"; then
         echo "    PASS"
      else
         note_fail "$name"
      fi
   done < "$BUILD/jobs.txt"
fi

# --------------------------------------------------------------------------------------------------
# the wiring in mega65.vhd
if want wiring; then
   echo "=== wiring: mega65.vhd"
   # text: the actuals of the three reset inputs of i_main
   python3 - "$MEGA65_VHD" <<'PYEOF' || note_fail wiring_text
import re, sys
src = open(sys.argv[1]).read()
m = re.search(r"i_main\s*:\s*entity\s+work\.main\b(.*?)\);\s*-- i_main", src, re.S)
if not m:
    print("    mega65.vhd: instance i_main not found"); sys.exit(1)
pm = re.sub(r"--[^\n]*", "", m.group(1))
want = {"reset_soft_i": "main_reset_core_i or main_reset_core",
        "reset_hard_i": "main_reset_m2m_i or main_reset_from_prgloader",
        "drive_hard_reset_i": "main_reset_m2m_i"}
ok = True
for formal, actual in want.items():
    a = [" ".join(x.split()) for x in re.findall(rf"(?<![A-Za-z0-9_]){formal}\s*=>\s*([^,]+),", pm)]
    if a != [actual]:
        print(f"    i_main: {formal} => {a} (expected ['{actual}'])"); ok = False
    else:
        print(f"  i_main: {formal} => {actual}")
sys.exit(0 if ok else 1)
PYEOF

   # differential analysis of mega65.vhd with the real entity of main (an empty architecture): GHDL
   # checks the port map of i_main, so a missing or a wrong association shows up as a new diagnostic
   D="$BUILD/wiring"
   mkdir -p "$D"
   PKGS="M2M/QNICE/vhdl/tools.vhd M2M/vhdl/av_pipeline/video_modes_pkg.vhd M2M/vhdl/controllers/HDMI/types_pkg.vhd
         CORE/vhdl/globals.vhd"
   # shell <file> <out>: the entity main with its context clause and an empty architecture
   shell() {
      python3 - "$@" <<'PYEOF'
import re, sys
src, out = sys.argv[1:3]
lines = open(src).read().splitlines()
s = next(i for i, l in enumerate(lines) if re.match(r"\s*entity\s+main\s+is\b", l, re.I))
e = next(i for i in range(s, len(lines)) if re.match(r"\s*end(\s+entity)?(\s+main)?\s*;", lines[i], re.I))
ctx = [l for l in lines[:s] if re.match(r"\s*(library|use)\b", l, re.I) and not re.search(r"\b(xpm|unisim)\b", l, re.I)]
open(out, "w").write("\n".join(ctx + lines[s:e + 1] + ["architecture shell of main is begin end architecture shell;", ""]))
PYEOF
   }
   # diags <lib> <file>: the normalized diagnostics of an analysis (positions removed), sorted
   diags() {
      grep -v -i -E "^\s*(library|use)\s+(xpm|unisim)\b" "$2" > "$1/mega65.nox.vhd"
      "$GHDL" -a $GF --workdir="$1" "$1/mega65.nox.vhd" 2>&1 | sed -E 's/^[^:]*:[0-9]+:[0-9]+:[ ]*//' | sort
   }
   ok=1
   for v in base new; do
      mkdir -p "$D/src_$v" "$D/lib_$v"
      files=""
      for p in $PKGS; do
         if [ $v = base ] && git -C "$REPO" cat-file -e "$BASE:$p" 2>/dev/null; then
            git -C "$REPO" show "$BASE:$p" > "$D/src_$v/$(basename "$p")"
         else
            cp "$REPO/$p" "$D/src_$v/$(basename "$p")"
         fi
         files="$files $D/src_$v/$(basename "$p")"
      done
      if [ $v = base ]; then
         git -C "$REPO" show "$BASE:CORE/vhdl/main.vhd" > "$D/src_$v/main.vhd"
         git -C "$REPO" show "$BASE:CORE/vhdl/mega65.vhd" > "$D/src_$v/mega65.vhd"
      else
         cp "$MAIN_VHD" "$D/src_$v/main.vhd"
         cp "$MEGA65_VHD" "$D/src_$v/mega65.vhd"
      fi
      ( echo "library ieee;"; echo "use ieee.std_logic_1164.all;"; echo "use ieee.numeric_std.all;"
        awk '/^package vdrives_pkg is/{p=1} p{print} p&&/^end package/{exit}' "$REPO/M2M/vhdl/vdrives.vhd" ) > "$D/src_$v/vdrives_pkg.vhd"
      shell "$D/src_$v/main.vhd" "$D/src_$v/main_shell.vhd" &&
      "$GHDL" -a $GF --workdir="$D/lib_$v" $files "$D/src_$v/vdrives_pkg.vhd" "$D/src_$v/main_shell.vhd" \
         > "$D/lib_$v.log" 2>&1 || { sed 's/^/    /' "$D/lib_$v.log" | head -10; ok=0; }
   done
   if [ $ok -eq 1 ]; then
      diags "$D/lib_base" "$D/src_base/mega65.vhd" > "$D/base.txt"
      diags "$D/lib_new" "$D/src_new/mega65.vhd" > "$D/new.txt"
      if grep -q 'unit "main" not found' "$D/base.txt" "$D/new.txt"; then
         note_fail wiring_entity_main_not_bound
      elif diff "$D/base.txt" "$D/new.txt" > "$D/diff.txt"; then
         echo "  mega65.vhd: $(wc -l < "$D/new.txt" | tr -d ' ') diagnostics, identical to $BASE (no new ones)"
      else
         sed 's/^/    /' "$D/diff.txt" | head -10
         note_fail wiring_diff
      fi
   else
      note_fail wiring_lib
   fi
fi

finish
