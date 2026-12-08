#!/usr/bin/env bash
# Runner for the bench of the Idun cartridge's ROM and IO handlers (issue #259, doc/dev-idun/README.md).
#
# The Idun cartridge answers the C64 with a Propeller microcontroller that looks at its pins every 10 ns. Two
# program loops answer ROM reads: one waits for PHI2=1, R/W=1, /ROML=0, A8=0 ($8000-$80FF), the other for the
# same with A8=1 ($8100-$81EF). If /ROML and PHI2 reach the cartridge before A8 has changed from the VIC-II's
# address of the bus phase before, both loops start and the C64 reads the right byte ORed with a junk byte
# (the wrong loop's own code). From WIP-V6-A9X2 (the port of A12) to A24X3 the address, /ROML and PHI2 left the
# FPGA at the same clock edge (the edge into tick 17), so the order was decided by a few ns of routing. With the rule "a select is
# asserted one tick after its address" the selects fall at the edge into tick 18.
#
#   CORE/vhdl/test/tb_idun/run.sh [default|red|margin|io|boot|idun|mutants|all]
#
#   default  (about 1.5 minutes at JOBS=1) the code under test (MAIN) in PAL and in NTSC clocking with the
#            observer sweep: the select earlier than the address by -10 to +25 ns (1 ns steps, 0.25 ns from
#            -1.75 to +3 ns), 20 phases of the Propeller's clock against clk_main_i (0.5 ns steps, plus the
#            drift from read to read), both directions (reads of $80xx after a VIC-II address with A8 = 1 and
#            reads of $81xx after one with A8 = 0), the IO handler ($DE00/$DE01, $DE02); PASS = no wrong byte
#            and no start of a wrong handler anywhere, every CPU read right, cartridge started, and every
#            select of a CPU access (/ROML and /IO1 must occur; /ROMH and /IO2 if they occur) falls at least
#            one full clk_main_i tick (the period of the run) after the last change of an address pin or of
#            R/W at the pins (the monitor resolves time, not ticks: a select half a tick after the address
#            fails). Then the
#            negative control: the same sweep (gaps -2 to +9 ns) on the reference text REF in PAL must show the
#            race: false starts at gap / 10 ns per read at risk, every wrong byte = right byte OR junk byte.
#   red      the reference text in PAL and NTSC with the whole sweep: the tables of the race
#   margin   the code under test, PAL and NTSC, gaps 20 to 45 ns in 0.25 ns steps: where the protection
#            ends (PASS if no ROM handler starts falsely below 25 ns). With the rule it ends at one tick: no
#            false start up to 31.5 ns (PAL) / 30.5 ns (NTSC), then (gap - 1 tick) / 10 ns per read at risk
#   io       code under test and reference, PAL, gaps 0 to 80 ns in 2 ns steps: where the IO handlers fail
#            (report)
#   boot     the primary model (the one that drives the data bus) with the address 1.5 ns after the select,
#            10 Propeller phases, PAL and NTSC: with the code under test every boot reads the CBM80 signature
#            and takes the start vector; the reference is run alongside (report of its failures)
#   idun     the real tables of the Idun cartridge (IDUN_DATA, see below): boot and a short sweep on the code
#            under test and on the reference (report; PASS needs every boot of the code under test right)
#   mutants  (about 3 to 6 minutes at JOBS=1) five hand-made mutants of the rule in MAIN, each run with the default
#            sweep in PAL; PASS when the bench rejects every one: (a) /ROML not delayed, (b) /IO1 not delayed,
#            (c) the address delayed by one tick as well, (d) OR replaced by AND, (e) the four pin registers
#            clocked on the falling edge of clk_main_i (the selects fall half a tick after the address)
#   all      default, red, margin, io, boot, mutants
#
# Environment: GHDL (default /usr/local/bin/ghdl); JOBS (parallel simulations, default 2); MAIN (the main.vhd
# under test, default the working tree's); REF (commit of the reference text, default a513108 = WIP-V6-A24X3)
# or REF_FILE (a file); IDUN_DATA (a folder with idun_rom.txt, cog4.txt or cog4_file.txt and cog5.txt: 512
# integers each, the boot ROM image $8000-$81FF and the two ROM cogs' registers $000-$1FF as their loops put
# them on the bus, -1 = "the index itself"; derived from idun64.binary of the public package idun-1.3.3-r1,
# which has its own license: never commit them); KEEP=1 keeps the build directory, BUILD names it.
# Prints the tables of eval.py and "RESULT: PASS" or "RESULT: FAIL ..."; exit status 0 only on PASS.
set -u
MODE="${1:-default}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
JOBS="${JOBS:-2}"
MAIN="${MAIN:-$REPO/CORE/vhdl/main.vhd}"
REF="${REF:-a513108}"
RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
FLAGS=(--std=08 -frelaxed -fsynopsys)
RUNOPTS=(--max-stack-alloc=0 --ieee-asserts=disable)
if [ -n "${BUILD:-}" ]; then mkdir -p "$BUILD"; KEEP=1; else BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_idun.XXXXXX")"; fi
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }
[ -f "$MAIN" ] || fail "MAIN $MAIN not found"
if [ -n "${REF_FILE:-}" ]; then
  cp "$REF_FILE" "$BUILD/main_ref.vhd" || fail "REF_FILE $REF_FILE"
else
  git -C "$REPO" show "$REF:CORE/vhdl/main.vhd" > "$BUILD/main_ref.vhd" 2> /dev/null || fail "reference $REF not in the repository (set REF or REF_FILE)"
fi

# build <name> <main.vhd> [<data dir>]: generate and compile the bench into $BUILD/<name>
build() {
  local name="$1" m="$2" data="${3:-}" d="$BUILD/$1" f
  mkdir -p "$d"
  python3 -I "$HERE/gen_tb.py" "$m" "$RTL" "$REPO" "$HERE/tb_idun.vhd.in" "$d" "$data" > "$d/gen.log" 2>&1 || { cat "$d/gen.log"; fail "bench generation ($name)"; }
  for f in "$HERE/idun_pkg.vhd" "$d/tb_idun_pkg.vhd" "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" \
           "$REPO/M2M/vhdl/2port2clk_ram.vhd" "$RTL/t65/T65_Pack.vhd" "$RTL/t65/T65_ALU.vhd" "$RTL/t65/T65_MCode.vhd" \
           "$RTL/t65/T65.vhd" "$RTL/cpu_6510.vhd" "$RTL/fpga64_buslogic.vhd" "$d/video_vicII_656x_tb.vhd" \
           "$d/fpga64_sid_iec_tb.vhd" "$REPO/CORE/vhdl/cartridge_heuristics.vhd" "$d/tb_idun.vhd"; do
    (cd "$d" && "$GHDL" -a "${FLAGS[@]}" "$f") > "$d/analysis.log" 2>&1 || { cat "$d/analysis.log"; fail "ghdl analysis $(basename "$f") ($name)"; }
  done
  (cd "$d" && "$GHDL" -e "${FLAGS[@]}" tb_idun) > "$d/elab.log" 2>&1 || { cat "$d/elab.log"; fail "elaboration ($name)"; }
  echo "built $name: $(grep -h 'pieces spliced\|cartridge data' "$d/gen.log" | tr '\n' ' ')"
}

# gap lists (ps): written into every build directory
gaps() { # name values...
  local n="$1"; shift
  python3 -I -c "import sys; v=[int(round(float(x))) for x in sys.argv[2:]]; open(sys.argv[1],'w').write(''.join(f'{x}\n' for x in v))" "$BUILD/gaps_$n.txt" "$@"
}
seqps() { python3 -I -c "import sys; a,b,s=map(float,sys.argv[1:]); n=int(round((b-a)/s)); print(' '.join(str(int(round((a+i*s)*1000))) for i in range(n+1)))" "$@"; }
gaps sweep $(seqps -10 -2 1) $(seqps -1.75 3 0.25) $(seqps 4 25 1)
gaps negctl $(seqps -2 0 1) $(seqps 0.5 3 0.5) $(seqps 4 9 1)
gaps margin $(seqps 20 45 0.25)
gaps io $(seqps 0 80 2)
gaps none 0

# sim <build> <tag> <gapset> generics...: one simulation, log $BUILD/<tag>.log
sim() {
  local b="$1" tag="$2" gs="$3"; shift 3
  local n; n=$(wc -l < "$BUILD/gaps_$gs.txt" | tr -d ' ')
  cp "$BUILD/gaps_$gs.txt" "$BUILD/$b/gaps_$gs.txt"
  (cd "$BUILD/$b" && ./tb_idun "${RUNOPTS[@]}" "-gTAG=$tag" "-gGAP_FILE=gaps_$gs.txt" "-gN_GAPS=$n" "$@") > "$BUILD/$tag.log" 2>&1
  echo "  simulated $tag: $(grep '^END ' "$BUILD/$tag.log" || echo 'no END line')"
}
batch() {
  local n=0 r
  for r in "$@"; do
    # shellcheck disable=SC2086
    sim $r &
    n=$((n + 1)); if [ $((n % JOBS)) -eq 0 ]; then wait; fi
  done
  wait
}
logs() { local t; for t in "$@"; do echo "$BUILD/$t.log"; done; }

RES=0
check() { # check tags...
  local c="$1"; shift
  # shellcheck disable=SC2046
  python3 -I "$HERE/eval.py" "$c" $(logs "$@") || RES=1
}

mode_default() {
  build main "$MAIN"; build ref "$BUILD/main_ref.vhd"
  batch "main main_pal sweep -gNTSC=false" "main main_ntsc sweep -gNTSC=true" "ref ref_pal_negctl negctl -gNTSC=false"
  check green main_pal main_ntsc
  check red ref_pal_negctl
}
mode_red() {
  [ -d "$BUILD/ref" ] || build ref "$BUILD/main_ref.vhd"
  batch "ref ref_pal_sweep sweep -gNTSC=false" "ref ref_ntsc_sweep sweep -gNTSC=true"
  check red ref_pal_sweep ref_ntsc_sweep
}
mode_margin() {
  [ -d "$BUILD/main" ] || build main "$MAIN"
  batch "main main_pal_margin margin -gNTSC=false" "main main_ntsc_margin margin -gNTSC=true"
  check margin main_pal_margin main_ntsc_margin
}
mode_io() {
  [ -d "$BUILD/main" ] || build main "$MAIN"; [ -d "$BUILD/ref" ] || build ref "$BUILD/main_ref.vhd"
  batch "main main_pal_io io -gNTSC=false" "ref ref_pal_io io -gNTSC=false"
  check report main_pal_io ref_pal_io
}
boot_runs() { # build prefix extra generics
  local b="$1" p="$2"; shift 2
  local r=() ph std
  for std in pal ntsc; do for ph in 0 1000 2000 3000 4000 5000 6000 7000 8000 9000; do
    r+=("$b ${p}_${std}_ph$ph none -gNTSC=$([ $std = ntsc ] && echo true || echo false) -gN_PH=0 -gPRI_GAP_PS=1500 -gPRI_PH_PS=$ph -gRUN_CYC=400 -gSTOP_AFTER=20 $*")
  done; done
  batch "${r[@]}"
}
boot_eval() { # prefix strict
  local p="$1" strict="$2" ok=0 bad=0 f o w
  for f in "$BUILD/${p}"_*_ph*.log; do
    o=$(sed -n 's/^END .* outcome=\([0-9]\).*/\1/p' "$f"); w=$(sed -n 's/^END .* cpu_wrong=\([0-9]*\).*/\1/p' "$f")
    if [ "$o" = 1 ] && [ "$w" = 0 ]; then ok=$((ok + 1)); else bad=$((bad + 1)); echo "    $(basename "$f" .log): outcome=${o:-none} cpu_wrong=${w:-?}$(grep -m3 '^RD ' "$f" | sed 's/^RD [^ ]* / | /' | tr -d '\n')"; fi
  done
  echo "  $p: $ok boots with every cartridge read right and the start vector taken, $bad others (gap 1.5 ns, 10 phases, PAL and NTSC)"
  if [ "$strict" = 1 ] && [ "$bad" != 0 ]; then echo "  FAIL: $p"; RES=1; fi
}
mode_boot() {
  [ -d "$BUILD/main" ] || build main "$MAIN"; [ -d "$BUILD/ref" ] || build ref "$BUILD/main_ref.vhd"
  boot_runs main boot_main; boot_runs ref boot_ref
  boot_eval boot_main 1; boot_eval boot_ref 0
}
mode_idun() {
  [ -n "${IDUN_DATA:-}" ] && [ -d "$IDUN_DATA" ] || fail "mode idun needs IDUN_DATA (a folder with idun_rom.txt, cog4.txt or cog4_file.txt, cog5.txt)"
  build main_idun "$MAIN" "$IDUN_DATA"; build ref_idun "$BUILD/main_ref.vhd" "$IDUN_DATA"
  boot_runs main_idun idun_main -gSTART_ADDR=$((16#801A)); boot_runs ref_idun idun_ref -gSTART_ADDR=$((16#801A))
  boot_eval idun_main 1; boot_eval idun_ref 0
  batch "main_idun idun_main_sweep negctl -gNTSC=false -gSTART_ADDR=$((16#801A)) -gRUN_CYC=300" \
        "ref_idun idun_ref_sweep negctl -gNTSC=false -gSTART_ADDR=$((16#801A)) -gRUN_CYC=300"
  check report idun_main_sweep idun_ref_sweep
}
# mutant <name> <python replacement program on s>: a variant of MAIN
mutant() {
  python3 -I - "$MAIN" "$BUILD/main_mut_$1.vhd" "$1" <<'EOF2' || fail "mutant $1: anchor not found in MAIN"
import sys
s = open(sys.argv[1]).read(); m = sys.argv[3]
def rep(a, b):
    global s
    if s.count(a) != 1:
        sys.exit(f"anchor {a!r} found {s.count(a)} times")
    s = s.replace(a, b)
if m == "a":
    rep("cart_pin_roml_n_q <= cart_out_roml_n or cart_out_roml_n_q;", "cart_pin_roml_n_q <= cart_out_roml_n;")
elif m == "b":
    rep("cart_pin_io1_n_q  <= cart_out_io1_n  or cart_out_io1_n_q;", "cart_pin_io1_n_q  <= cart_out_io1_n;")
elif m == "c":
    rep("  signal   cart_pin_roml_n_q : std_logic := '1';", "  signal   cart_pin_a_q      : unsigned(15 downto 0) := (others => '0');\n  signal   cart_pin_roml_n_q : std_logic := '1';")
    rep("      cart_out_d_q      <= c64_ram_data_o;", "      cart_out_d_q      <= c64_ram_data_o;\n      cart_pin_a_q      <= cart_out_a_q;")
    rep("      cart_a_o        <= cart_out_a_q;", "      cart_a_o        <= cart_pin_a_q;")
elif m == "d":
    for x in ("roml_n", "romh_n", "io1_n ", "io2_n "):
        y = x.strip()
        a = f"cart_pin_{y}_q".ljust(17) + f" <= cart_out_{x} or cart_out_{y}_q;"
        rep(a, a.replace(" or ", " and "))
elif m == "e":
    # the four pin registers (same inputs, same quiet gate) clocked on the falling edge of clk_main_i
    import re
    i = s.index("  cart_output_pipeline_proc : process (clk_main_i)")
    j = s.index("  end process cart_output_pipeline_proc;", i)
    body = s[i:j]
    quiet = re.findall(r"^ *cart_pin_(?:roml|romh|io1|io2)_n_q *<= '1';[^\n]*\n", body, re.M)
    live = re.findall(r"^ *cart_pin_(?:roml|romh|io1|io2)_n_q *<= cart_out_\w+ +or cart_out_\w+;[^\n]*\n", body, re.M)
    if len(quiet) != 4 or len(live) != 4:
        sys.exit(f"mutant e: found {len(quiet)} quiet and {len(live)} live pin assignments")
    for x in quiet + live:
        body = body.replace(x, "", 1)
    body += ("    if falling_edge(clk_main_i) then\n      if cart_quiet = '1' then\n" + "".join("  " + x for x in quiet) +
             "      else\n" + "".join("  " + x for x in live) + "      end if;\n    end if;\n")
    s = s[:i] + body + s[j:]
open(sys.argv[2], "w").write(s)
EOF2
}
mode_mutants() {
  local m r=() tags=()
  for m in a b c d e; do mutant $m; build "mut_$m" "$BUILD/main_mut_$m.vhd"; r+=("mut_$m mut_${m}_pal sweep -gNTSC=false"); done
  batch "${r[@]}"
  for m in a b c d e; do
    if python3 -I "$HERE/eval.py" green "$BUILD/mut_${m}_pal.log" > "$BUILD/mut_${m}_eval.txt"; then
      echo "  mutant $m: NOT rejected"; RES=1
    else
      echo "  mutant $m: rejected: $(grep '^CHECK' "$BUILD/mut_${m}_eval.txt" | cut -c1-300)"
    fi
  done
}

case "$MODE" in
  default) mode_default ;;
  red)     mode_red ;;
  margin)  mode_margin ;;
  io)      mode_io ;;
  boot)    mode_boot ;;
  idun)    mode_idun ;;
  mutants) mode_mutants ;;
  all)     mode_default; mode_red; mode_margin; mode_io; mode_boot; mode_mutants ;;
  *)       fail "unknown mode $MODE" ;;
esac
grep -L '^END ' "$BUILD"/*.log 2> /dev/null | grep -v -e analysis.log -e elab.log -e gen.log > "$BUILD/unfinished.txt"
[ -s "$BUILD/unfinished.txt" ] && { echo "unfinished: $(cat "$BUILD/unfinished.txt")"; RES=1; }
[ "$RES" = 0 ] || fail "see the CHECK lines above"
echo "RESULT: PASS"
exit 0
