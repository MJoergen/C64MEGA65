#!/usr/bin/env bash
# VIC-II cycle timing regression (GitHub issue #260), see README.md
#
#   CORE/vhdl/test/tb_vic_timing/run.sh                  run the regression
#   CORE/vhdl/test/tb_vic_timing/run.sh --update-golden  run it, then rewrite golden.sha256
#   CORE/vhdl/test/tb_vic_timing/run.sh diff OTHER.vhd   run the scenarios for the repo VIC-II
#                                                        and for OTHER.vhd, print the differences
#
# The regression simulates CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd alone
# (tb_vic.vhd) in 30 scenarios, the same 15 in PAL and in NTSC: seven sprite masks,
# extended color mode, sprite DMA across the frame wrap, a late sprite 0 enable swept
# over the cycles of the sprite DMA checks, and a late sprite 0 enable on a badline.
# compare.py checks every trace against VICE's cycle tables (vicii-chip-model.c);
# then the SHA-256 of every trace and pixel dump must match golden.sha256.
#
# Environment: NVC (default: nvc in PATH, else /usr/local/bin/nvc), PYTHON (python3),
#              JOBS (default 4), VIC (VIC-II file to test instead of the repo file; used
#              by mutants.py), KEEP (directory that receives the traces and logs instead
#              of a temporary directory), ONLY (space-separated scenario names).
# Prints a final "RESULT: PASS" or "RESULT: FAIL ..." line; exit status 0 only
# on PASS. In diff mode the last line is "RESULT: IDENTICAL" (exit 0) or
# "RESULT: DIFFERENT ..." (exit 1). Build products go to a temporary directory.
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
REPO_VIC="$REPO/CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd"
VIC="${VIC:-$REPO_VIC}"
if [ -z "${NVC:-}" ]; then NVC="$(command -v nvc || echo /usr/local/bin/nvc)"; fi
PYTHON="${PYTHON:-python3}"
JOBS="${JOBS:-4}"
GOLDEN="$HERE/golden.sha256"

abspath() { echo "$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")"; }

MODE=run
OTHER=""
case "${1:-}" in
   "") ;;
   --update-golden) MODE=update ;;
   diff)
      MODE=diff
      if [ -z "${2:-}" ] || [ ! -f "$2" ]; then
         echo "usage: $0 diff OTHER.vhd"; echo "RESULT: FAIL no file '${2:-}'"; exit 2
      fi
      OTHER="$(abspath "$2")" ;;
   -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
   *) echo "RESULT: FAIL unknown argument '$1' (use --update-golden or diff OTHER.vhd)"; exit 2 ;;
esac
[ -f "$VIC" ] || { echo "RESULT: FAIL no VIC-II file '$VIC'"; exit 2; }
VIC="$(abspath "$VIC")"
if [ $MODE = update ] && [ "$VIC" != "$(abspath "$REPO_VIC")" ]; then
   echo "RESULT: FAIL --update-golden needs the repo VIC-II (unset VIC)"; exit 2
fi
if ! command -v "$NVC" > /dev/null 2>&1; then
   echo "RESULT: FAIL nvc not found ('$NVC'); install nvc 1.21 or later or set NVC"; exit 2
fi

if [ -n "${KEEP:-}" ]; then
   mkdir -p "$KEEP" || exit 2
   BUILD="$(cd "$KEEP" && pwd -P)"
else
   BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_vic_timing.XXXXXX")"
   trap 'rm -rf "$BUILD"' EXIT
fi
cd "$BUILD" || exit 2
T0=$(date +%s)

# ---------------------------------------------------------------------------
# Scenarios: name|tb_vic generics|compare.py options
# All wrap scenarios acknowledge the raster IRQ in line 130 and set the raster
# compare to 0 in line 131, so that the IRQ of line 0 shows up in frame 1.
# ---------------------------------------------------------------------------
JOBFILE="$BUILD/jobs.txt"
GW="-gG_W1_LINE=130 -gG_W1_CYC=3 -gG_W1_REG=25 -gG_W1_VAL=1 -gG_W2_LINE=131 -gG_W2_CYC=3 -gG_W2_REG=18 -gG_W2_VAL=0"
CW="--w1 130,3,25,1 --w2 131,3,18,0"
{
for STD in pal ntsc; do
   if [ $STD = pal ]; then N=false; LAST=311; CHK=55; else N=true; LAST=262; CHK=56; fi
   # lines 98..122: badlines 99, 107, 115; sprite DMA from line 100 (Y = 100)
   # to line 121; then the last two lines of the frame and lines 0..2
   WRAP="-gG_LAST=122 -gG_WRAP=true -gG_WFIRST=$((LAST - 1)) -gG_WLAST=2"
   for M in 0 1 6 8 128 129 255; do
      echo "${STD}_m$(printf %02x $M)|-gG_NTSC=$N -gG_SMASK=$M $WRAP $GW|--std $STD --mask $M $CW"
   done
   # extended color mode: idle g-accesses read $39FF, Idle cycles $3FFF
   echo "${STD}_ecm|-gG_NTSC=$N -gG_SMASK=255 -gG_D011=91 $WRAP $GW|--std $STD --mask 255 --d011 91 $CW"
   # sprites at Y = 250: DMA in the lower border (NTSC: across the frame wrap),
   # then frame 1 up to the first badline (line 51)
   if [ $STD = pal ]; then
      echo "pal_wrapdma|-gG_NTSC=false -gG_SMASK=255 -gG_SPRY=250 -gG_FIRST=248 -gG_LAST=272 -gG_WRAP=true -gG_WFIRST=310 -gG_WLAST=52 $GW|--std pal --mask 255 --spry 250 $CW"
   else
      echo "ntsc_wrapdma|-gG_NTSC=true -gG_SMASK=255 -gG_SPRY=250 -gG_FIRST=1 -gG_LAST=0 -gG_WRAP=true -gG_WFIRST=248 -gG_WLAST=52 $GW|--std ntsc --mask 255 --spry 250 $CW"
   fi
   # $D015 = $01 written in cycle C of line 100: DMA starts at the first check
   # (C before it), at the second check (C = first check) or not at all
   for D in -2 -1 0 1 2; do
      C=$((CHK + D))
      if [ $D -lt 0 ]; then E=first; elif [ $D -eq 0 ]; then E=second; else E=none; fi
      echo "${STD}_late$C|-gG_NTSC=$N -gG_SMASK=0 -gG_LATE=$C -gG_FIRST=100 -gG_LAST=122|--std $STD --mask 0 --late $C --expect-start $E"
   done
   # sprite 0 (Y = 107) enabled in the first check cycle of badline 107: its DMA
   # starts at the second check, so BA is high in the first check cycle and the
   # CPU half is not stopped in the cycles right after it
   echo "${STD}_latebad|-gG_NTSC=$N -gG_SMASK=0 -gG_SPRY=107 -gG_W1_LINE=107 -gG_W1_CYC=$CHK -gG_W1_REG=21 -gG_W1_VAL=1 -gG_FIRST=105 -gG_LAST=110|--std $STD --mask 0 --spry 107 --w1 107,$CHK,21,1"
done
} > "$JOBFILE.all"
if [ -n "${ONLY:-}" ]; then
   [ $MODE = update ] && { echo "RESULT: FAIL --update-golden needs all scenarios (unset ONLY)"; exit 2; }
   : > "$JOBFILE"
   for s in $ONLY; do grep "^$s|" "$JOBFILE.all" >> "$JOBFILE"; done
   [ -s "$JOBFILE" ] || { echo "RESULT: FAIL no scenario matches ONLY='$ONLY'"; exit 2; }
else
   cp "$JOBFILE.all" "$JOBFILE"
fi
NJOBS=$(wc -l < "$JOBFILE" | tr -d ' ')

# ---------------------------------------------------------------------------
# Build and run
# ---------------------------------------------------------------------------
analyze() {   # $1 = variant directory, $2 = VIC-II file
   mkdir -p "$BUILD/$1"
   if ! "$NVC" --std=2008 --work=work:"$BUILD/$1/work" -a "$2" "$HERE/tb_vic.vhd" > "$BUILD/$1/analyze.log" 2>&1; then
      cat "$BUILD/$1/analyze.log"
      echo "RESULT: FAIL nvc analysis of $2"
      exit 1
   fi
}

run_one() {   # $1 = variant directory, $2 = job number
   local line name gens cargs d
   line="$(sed -n "${2}p" "$BUILD/jobs.txt")"
   IFS='|' read -r name gens cargs <<< "$line"
   d="$BUILD/$1"
   # shellcheck disable=SC2086
   "$NVC" --std=2008 --ieee-warnings=off --work=work:"$d/work" -e --jit --no-save tb_vic $gens \
      -gG_OUT="$d/$name.txt" -gG_PIX="$d/$name.pix" \
      -r --stop-time=40ms > "$d/$name.sim.log" 2>&1
   if ! grep -q "FINISH called" "$d/$name.sim.log"; then
      { tail -5 "$d/$name.sim.log"; echo "RESULT: FAIL $name: simulation did not finish"; } > "$d/$name.log"
      return
   fi
   # shellcheck disable=SC2086
   "$PYTHON" "$HERE/compare.py" "$HERE/vicii-chip-model.c" "$d/$name.txt" $cargs --oneline \
      > "$d/$name.log" 2>&1 || true
}
export -f run_one
export BUILD NVC PYTHON HERE

analyze repo "$VIC"
[ $MODE = diff ] && analyze other "$OTHER"
{
   for i in $(seq 1 "$NJOBS"); do
      echo "repo $i"
      [ $MODE = diff ] && echo "other $i"
   done
} | xargs -P "$JOBS" -n 2 bash -c 'run_one "$1" "$2"' _

# ---------------------------------------------------------------------------
# diff mode: per scenario the differences between the two VIC-II files
# ---------------------------------------------------------------------------
if [ $MODE = diff ]; then
   echo "VIC-II A (repo):  $VIC"
   echo "VIC-II B (other): $OTHER"
   ndiff=0
   while IFS='|' read -r name gens cargs; do
      std=${name%%_*}
      va="PASS"; grep -q "^[^ ]* *PASS " "$BUILD/repo/$name.log" || va="FAIL"
      vb="PASS"; grep -q "^[^ ]* *PASS " "$BUILD/other/$name.log" || vb="FAIL"
      echo "=== $name   VICE check: A $va, B $vb"
      if ! "$PYTHON" "$HERE/tracediff.py" "$BUILD/repo/$name.txt" "$BUILD/other/$name.txt" \
            "$BUILD/repo/$name.pix" "$BUILD/other/$name.pix" "$std"; then
         ndiff=$((ndiff + 1))
      fi
      if [ $vb = FAIL ]; then sed -n '/^   [A-Z]/p' "$BUILD/other/$name.log" | sed 's/^/   B: /' | head -12; fi
   done < "$JOBFILE"
   echo "total runtime: $(( $(date +%s) - T0 )) s"
   if [ $ndiff -eq 0 ]; then
      echo "RESULT: IDENTICAL (all $NJOBS scenarios)"; exit 0
   fi
   echo "RESULT: DIFFERENT ($ndiff of $NJOBS scenarios)"; exit 1
fi

# ---------------------------------------------------------------------------
# regression: VICE checks, then the golden SHA-256 list
# ---------------------------------------------------------------------------
status=0
failed=""
while IFS='|' read -r name gens cargs; do
   cat "$BUILD/repo/$name.log"
   if ! grep -q "^[^ ]* *PASS " "$BUILD/repo/$name.log"; then
      status=1; failed="$failed $name"
   fi
done < "$JOBFILE"

"$PYTHON" - "$BUILD/repo" "$JOBFILE" "$GOLDEN" "$MODE" "$status" <<'EOF'
import hashlib, os, sys
d, jobfile, golden, mode, status = sys.argv[1:6]
names = [l.split("|")[0] for l in open(jobfile) if l.strip()]
cur = []
for n in names:
    for ext in ("txt", "pix"):
        p = os.path.join(d, n + "." + ext)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else "missing"
        cur.append((n + "." + ext, h))
if mode == "update":
    if status != "0":
        print("golden: not updated, the VICE checks failed")
        sys.exit(1)
    with open(golden, "w") as f:
        for n, h in cur:
            f.write("%s  %s\n" % (h, n))
    print("golden: wrote %d checksums to %s" % (len(cur), golden))
    sys.exit(0)
ref = {}
if os.path.exists(golden):
    for l in open(golden):
        if l.strip():
            h, n = l.split()
            ref[n] = h
changed = [n for n, h in cur if ref.get(n) != h]
if not changed:
    print("golden: all %d traces and pixel dumps match golden.sha256" % len(cur))
    sys.exit(0)
byscen = {}
for n in changed:
    s, ext = n.rsplit(".", 1)
    byscen.setdefault(s, []).append("trace" if ext == "txt" else "pixels")
print("golden: %d of %d files differ from golden.sha256:" % (len(changed), len(cur)))
for s in names:
    if s in byscen:
        print("   %-16s %s changed" % (s, " and ".join(byscen[s])))
print("golden: if the change is intended, judge it with 'run.sh diff OLD.vhd' and run 'run.sh --update-golden'")
sys.exit(1)
EOF
gstatus=$?
echo "total runtime: $(( $(date +%s) - T0 )) s"
if [ $status -ne 0 ]; then
   echo "RESULT: FAIL VICE checks failed:$failed"
   exit 1
fi
if [ $gstatus -ne 0 ]; then
   if [ $MODE = update ]; then echo "RESULT: FAIL golden list not written"; else echo "RESULT: FAIL golden checksums differ"; fi
   exit 1
fi
echo "RESULT: PASS"
exit 0
