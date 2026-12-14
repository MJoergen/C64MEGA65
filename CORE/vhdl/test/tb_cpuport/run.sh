#!/usr/bin/env bash
# Runner of tb_cpuport: the RAM under the CPU port (GitHub issue #272), see README.md.
#
#   CORE/vhdl/test/tb_cpuport/run.sh [quick|all] [--keep]
#
#   quick   the six scenarios on the working tree ("new") and on the same sources with the
#           assignment of ramDout as it was before the fix ("base"): new has to pass the two VICE
#           test programs and the checks of the bench, base has to fail the test programs, and
#           both have to give the same outputs in every clock in the scenarios that do not show
#           the two RAM cells
#   all     quick, plus the nine mutants of the assignment, each of which has to be noticed
#           (default)
#   --keep  keep the build directory (sources, logs) and print its path
#
# Environment: NVC (default /usr/local/bin/nvc, 1.21), JOBS (parallel simulations, default 2),
# CL65 (default cl65; only used to compare portloop.prg with a fresh build, skipped if missing).
# Prints the result of every check and a last line "RESULT: PASS" or "RESULT: FAIL ..."; exit
# status 0 only on PASS. One simulation takes about 5 minutes (2 with the turbo) on an idle machine;
# quick: 12 simulations, all: 21.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
SUB="$REPO/CORE/C64_MiSTerMEGA65"
PRGS="$REPO/tests/cpu-port"
NVC="${NVC:-/usr/local/bin/nvc}"
CL65="${CL65:-cl65}"
JOBS="${JOBS:-2}"
WHAT=all
KEEP=0
for a in "$@"; do
   case "$a" in
      --keep) KEEP=1 ;;
      quick|all) WHAT="$a" ;;
      *) echo "RESULT: FAIL unknown argument '$a' (use quick, all, --keep)"; exit 2 ;;
   esac
done

BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_cpuport.XXXXXX")"
if [ $KEEP -eq 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
T0=$(date +%s)
failed=""
note_fail() { failed="$failed $1"; echo "FAIL: $1"; }

CORE_FILES="t65/T65_Pack.vhd t65/T65_ALU.vhd t65/T65_MCode.vhd t65/T65.vhd cpu_6510.vhd dprom.vhd spram.vhd
            fpga64_rgbcolor.vhd video_vicII_656x.vhd fpga64_buslogic.vhd fpga64_sid_iec.vhd"
ROMS="chargen chargenj std_C64GS std_C64 jap_C64"
MUTANTS="m_dma m_dmareq m_cpuwe m_addr2 m_only0 m_only1 m_vicdi m_cpuc m_wrclk"

# --------------------------------------------------------------------------------------------------
# build_set <set>: the core sources of the working tree with the variant of the assignment of this
# set and the three simulator patches (two of them the same as in tb_turbo), analyzed into <set>/work
build_set() {
   local SET="$1" D="$BUILD/$1" f files=""
   mkdir -p "$D/src/t65" "$D/src/roms"
   for f in $CORE_FILES; do cp "$SUB/rtl/$f" "$D/src/$f" || return 1; done
   for f in $ROMS; do cp "$SUB/rtl/roms/$f.mif.hex" "$D/src/roms/" || return 1; done
   cp "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" "$D/src/" || return 1
   python3 - "$D/src/fpga64_sid_iec.vhd" "$SET" <<'EOF' || return 1
import sys
p, variant = sys.argv[1], sys.argv[2]
s = open(p).read()
def rep(a, b, what):
    global s
    if s.count(a) != 1:
        print(f"  '{what}' does not apply to {p} (found {s.count(a)} times)")
        sys.exit(1)
    s = s.replace(a, b)
# the assignment of the fix and its variants
FIX = "ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' else cpuDo;"
VARIANTS = {
    "new":     FIX,
    "base":    "ramDout <= cpuDo;",
    "m_dma":   "ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 else cpuDo;",
    "m_dmareq": "ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_req = '0' else cpuDo;",
    "m_cpuwe":  "ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and cpuWe_pre = '1' else cpuDo;",
    "m_addr2": "ramDout <= lastVicDi when cpuAddr(15 downto 2) = 0 and dma_active = '0' else cpuDo;",
    "m_only0": "ramDout <= lastVicDi when cpuAddr = 0 and dma_active = '0' else cpuDo;",
    "m_only1": "ramDout <= lastVicDi when cpuAddr = 1 and dma_active = '0' else cpuDo;",
    "m_vicdi": "ramDout <= vicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' else cpuDo;",
    "m_cpuc":   "ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' and sysCycle = CYCLE_CPUC else cpuDo;",
    "m_wrclk":  "ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' and cpu_cyc = '1' else cpuDo;",
}
rep(FIX, VARIANTS[variant], "the assignment of ramDout")
# nvc evaluates sysCycleDef'succ(CYCLE_CPUF) before the following if overrides it (range error)
rep("\t\tpreCycle <= sysCycleDef'succ(preCycle);\n",
    "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- tb_cpuport: simulator patch\n",
    "preCycle succ")
# the FPGA powers up with rfsh_cycle = 0; without it the state machine never starts in simulation
rep("signal rfsh_cycle   : unsigned(1 downto 0);",
    'signal rfsh_cycle   : unsigned(1 downto 0) := "00"; -- tb_cpuport: simulator patch (FPGA power-up value)',
    "rfsh_cycle init")
open(p, "w").write(s)
# the FPGA powers up with the refresh counter of the VIC-II at 0; in simulation it is undefined until
# the last line of the first frame, and with it the addresses of the refresh accesses
p = p.replace("fpga64_sid_iec.vhd", "video_vicII_656x.vhd")
s = open(p).read()
rep("\tsignal refreshCounter : unsigned(7 downto 0);",
    "\tsignal refreshCounter : unsigned(7 downto 0) := (others => '0'); -- tb_cpuport: simulator patch (FPGA power-up value)",
    "refreshCounter init")
open(p, "w").write(s)
EOF
   for f in $CORE_FILES; do
      case "$f" in
         fpga64_sid_iec.vhd) files="$files $HERE/../tb_turbo/tb_turbo_stubs.vhd $D/src/$f" ;;
         dprom.vhd)          files="$files $D/src/$f $D/src/tdp_ram.vhd $D/src/2port2clk_ram.vhd" ;;
         *)                  files="$files $D/src/$f" ;;
      esac
   done
   ( cd "$D" && "$NVC" --std=2008 --work=work:"$D/work" -a --relaxed $files "$HERE/tb_cpuport.vhd" ) > "$D/analyze.log" 2>&1
   if grep -q "Error\|Fatal" "$D/analyze.log" || [ ! -d "$D/work" ]; then
      grep -A4 "Error\|Fatal" "$D/analyze.log" | head -30
      return 1
   fi
}

# --------------------------------------------------------------------------------------------------
echo "=== tb_cpuport: the RAM under the CPU port (issue #272)"
[ -x "$NVC" ] || { echo "RESULT: FAIL nvc not found at $NVC (set NVC)"; exit 2; }

# the programs as text files with one hex byte per line
for p in ram0001-test1 ef2-inst4a; do
   [ -f "$PRGS/$p.prg" ] || { echo "RESULT: FAIL $PRGS/$p.prg is missing"; exit 2; }
   xxd -p -c1 "$PRGS/$p.prg" > "$BUILD/$p.hex"
done
xxd -p -c1 "$HERE/portloop.prg" > "$BUILD/portloop.hex"
if command -v "$CL65" > /dev/null 2>&1; then
   cp "$HERE/portloop.s" "$BUILD/" && ( cd "$BUILD" && "$CL65" -t none -o portloop_fresh.prg portloop.s ) > "$BUILD/cl65.log" 2>&1
   if cmp -s "$BUILD/portloop_fresh.prg" "$HERE/portloop.prg"; then
      echo "  portloop.prg equals a fresh build of portloop.s"
   else
      note_fail portloop_prg_differs_from_portloop_s
   fi
else
   echo "  cl65 not found: portloop.prg not compared with a fresh build of portloop.s"
fi

SETS="new base"
[ "$WHAT" = all ] && SETS="$SETS $MUTANTS"
for s in $SETS; do
   build_set "$s" || note_fail "build_$s"
done

if [ -z "$failed" ]; then
   python3 "$HERE/evaluate.py" jobs $SETS > "$BUILD/jobs.txt"
   echo "  $(wc -l < "$BUILD/jobs.txt" | tr -d ' ') simulations, $JOBS at a time"
   cat > "$BUILD/job.sh" <<EOF
#!/usr/bin/env bash
set=\$1; name=\$2; shift 2
R="$BUILD/\$set/\$name"; mkdir -p "\$R"; cd "\$R" || exit 1
ln -sfn ../src/roms roms; cp "$REPO/CORE/ram_init.hex" "$BUILD"/*.hex .
cp -R "$BUILD/\$set/work" work      # every simulation elaborates with its own generics
t0=\$(date +%s)
"$NVC" --ieee-warnings=off --std=2008 --work=work:"\$R/work" -e --jit "\$@" tb_cpuport -r > log.txt 2>&1
echo "  ran \$set/\$name in \$(( \$(date +%s) - t0 )) s"
EOF
   chmod +x "$BUILD/job.sh"
   xargs -P "$JOBS" -L 1 "$BUILD/job.sh" < "$BUILD/jobs.txt"
   python3 "$HERE/evaluate.py" verdict "$BUILD" $SETS || note_fail checks
fi

echo "elapsed: $(( $(date +%s) - T0 )) s"
if [ -z "$failed" ]; then
   echo "RESULT: PASS"
   exit 0
fi
echo "RESULT: FAIL$failed"
exit 1
