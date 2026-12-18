#!/usr/bin/env bash
# Action Replay bench (GitHub issue #69), see README.md: the Action Replay V6.0 (.crt type 1) with its
# ROM on the real RTL (CPU, PLA and ROMs, VIC-II, the reset logic, the read multiplexer and the cartridge
# logic of main.vhd, cartridge.vhd, sw_cartridge_wrapper.vhd), with models of the CIAs, the keyboard
# matrix, the C64 RAM and the HyperRAM around it.
#
#   CORE/vhdl/test/tb_actionreplay/run.sh [quick|all|negative|<scenario> ...]
#
#   quick     scenario load: checks A, B, C, E (1 simulation)
#   all       scenarios boot, load, freeze, monitor, reset, restore: every check (6 simulations)
#   negative  negative controls (2 simulations): scenario load with a main.vhd without the cartridge RAM
#             at $DF00 (C has to fail with the freezer menu on the screen), and scenario restore with a
#             cartridge.vhd in which Restore locks the cartridge (F1 or F2 has to fail). PASS when both
#             fail like that.
#   boot|load|freeze|monitor|reset|restore   single scenarios
#
# Environment:
#   AR_CRT        the .crt file of the Action Replay V6.0 (required, see README.md)
#   MAIN_VHD, CART_VHD, WRAPPER_VHD   the files under test (default: those of this tree)
#   NEG_MAIN_VHD, NEG_CART_VHD        the files of mode negative (default: git show NEG_BASE:<file>,
#                 NEG_BASE = 308b945a, the tree before issue #69 was fixed)
#   VICE_DE00     the $DE00 writes that VICE 3.10 recorded, for check E (default: vice_de00_nodrive.txt)
#   SIM           nvc (default if found) or ghdl; NVC, GHDL: the binaries
#   JOBS          parallel simulations (default 2); KEEP=1 keeps the build directory; BUILD builds there
# Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ...".
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
MODE="${1:-quick}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$HERE/../../../.." && pwd -P)"
GHDL="${GHDL:-/usr/local/bin/ghdl}"
if [ -z "${NVC:-}" ]; then NVC="$(command -v nvc || echo /usr/local/bin/nvc)"; fi
if [ -z "${SIM:-}" ]; then if [ -x "$NVC" ]; then SIM=nvc; else SIM=ghdl; fi; fi
JOBS="${JOBS:-2}"
MAIN_VHD="${MAIN_VHD:-$REPO/CORE/vhdl/main.vhd}"
CART_VHD="${CART_VHD:-$REPO/CORE/vhdl/cartridge.vhd}"
WRAPPER_VHD="${WRAPPER_VHD:-$REPO/CORE/vhdl/sw_cartridge_wrapper.vhd}"
NEG_BASE="${NEG_BASE:-308b945a}"
AR_CRT="${AR_CRT:-}"
AR_SHA256=dffd3d3eea4f91e054671953fcc5bbb42cf9480b8b67fbf28221368db33e6618
if [ -n "${BUILD:-}" ]; then mkdir -p "$BUILD"; KEEP=1; else BUILD="$(mktemp -d "${TMPDIR:-/tmp}/tb_actionreplay.XXXXXX")"; fi
BUILD="$(cd "$BUILD" && pwd -P)"
if [ "${KEEP:-0}" = 1 ]; then echo "build directory: $BUILD"; else trap 'rm -rf "$BUILD"' EXIT; fi
fail() { echo "RESULT: FAIL $*"; exit 1; }

[ -n "$AR_CRT" ] && [ -f "$AR_CRT" ] || fail "AR_CRT must name the .crt file of the Action Replay V6.0 (see README.md)"
SUM="$(shasum -a 256 "$AR_CRT" 2>/dev/null | cut -d' ' -f1)"
[ "$SUM" = "$AR_SHA256" ] || echo "WARNING: $AR_CRT has sha256 $SUM, the bench was made with $AR_SHA256"

# jobs: "<variant> <scenario>"; a variant is a build of the bench with one main.vhd and one cartridge.vhd
JOBLIST=()
case "$MODE" in
  quick)    JOBLIST=("dut load") ;;
  all)      for s in boot load freeze monitor reset restore; do JOBLIST+=("dut $s"); done ;;
  negative) JOBLIST=("negmain load" "negcart restore") ;;
  *)        for s in "$@"; do
              case "$s" in boot|load|freeze|monitor|reset|restore) JOBLIST+=("dut $s") ;; *) fail "unknown mode or scenario $s" ;; esac
            done ;;
esac

if [ "$MODE" = negative ]; then
  NEG_MAIN_VHD="${NEG_MAIN_VHD:-$BUILD/neg_main.vhd}"
  NEG_CART_VHD="${NEG_CART_VHD:-$BUILD/neg_cartridge.vhd}"
  if [ "$NEG_MAIN_VHD" = "$BUILD/neg_main.vhd" ]; then
    git -C "$REPO" show "$NEG_BASE:CORE/vhdl/main.vhd" > "$NEG_MAIN_VHD" 2>/dev/null || fail "git show $NEG_BASE:CORE/vhdl/main.vhd (set NEG_MAIN_VHD)"
  fi
  if [ "$NEG_CART_VHD" = "$BUILD/neg_cartridge.vhd" ]; then
    git -C "$REPO" show "$NEG_BASE:CORE/vhdl/cartridge.vhd" > "$NEG_CART_VHD" 2>/dev/null || fail "git show $NEG_BASE:CORE/vhdl/cartridge.vhd (set NEG_CART_VHD)"
  fi
fi

RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
FLAGS=(--std=08 -frelaxed -fsynopsys)
build() { # <variant> <main.vhd> <cartridge.vhd>
  local d="$BUILD/$1" f
  mkdir -p "$d"
  python3 -I "$HERE/gen_tb.py" "$2" "$3" "$RTL/fpga64_sid_iec.vhd" "$AR_CRT" "$REPO/M2M/vhdl/memory/avm_arbit.vhd" "$d" \
    > "$d/gen.log" 2>&1 || { cat "$d/gen.log"; fail "bench generation ($1)"; }
  ( cd "$d" || exit 2
    rm -rf roms && ln -s "$RTL/roms" roms
    cp "$REPO/CORE/ram_init.hex" ram_init.hex
    local SRCS=(tb_ar_pkg.vhd "$HERE/tb_ar_models.vhd"
      "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd"
      "$RTL/t65/T65_Pack.vhd" "$RTL/t65/T65_ALU.vhd" "$RTL/t65/T65_MCode.vhd" "$RTL/t65/T65.vhd" cpu_6510_tb.vhd
      "$RTL/fpga64_buslogic.vhd" video_vicII_656x_tb.vhd fpga64_sid_iec_tb.vhd
      "$REPO/CORE/vhdl/test/tb_crt_eject/avm_fifo_stand_in.vhd" "$REPO/M2M/vhdl/cdc_stable.vhd" "$REPO/M2M/vhdl/cdc_slow.vhd"
      avm_arbit_tb.vhd "$REPO/M2M/vhdl/qnice_csr.vhd" "$REPO/M2M/vhdl/qnice2hyperram.vhd"
      "$REPO/CORE/vhdl/crt_parser.vhd" "$REPO/CORE/vhdl/crt_cacher.vhd" "$REPO/CORE/vhdl/crt_loader.vhd"
      "$REPO/CORE/vhdl/sw_cartridge_csr.vhd" "$WRAPPER_VHD" cartridge_tb.vhd tb_actionreplay.vhd)
    for f in "${SRCS[@]}"; do
      if [ "$SIM" = nvc ]; then
        "$NVC" --std=2008 --ieee-warnings=off -L . -a --relaxed "$f" > analysis.log 2>&1
      else
        "$GHDL" -a "${FLAGS[@]}" "$f" > analysis.log 2>&1
      fi || { cat analysis.log; exit 1; }
    done
    if [ "$SIM" = ghdl ]; then
      "$GHDL" -e "${FLAGS[@]}" tb_actionreplay > elab.log 2>&1 || { cat elab.log; exit 1; }
    fi
  ) || fail "analysis or elaboration ($1, $SIM)"
}

T0=$(date +%s)
VARIANTS="$(printf '%s\n' "${JOBLIST[@]}" | cut -d' ' -f1 | sort -u)"
for v in $VARIANTS; do
  case "$v" in
    dut)     build dut "$MAIN_VHD" "$CART_VHD" ;;
    negmain) build negmain "$NEG_MAIN_VHD" "$CART_VHD" ;;
    negcart) build negcart "$MAIN_VHD" "$NEG_CART_VHD" ;;
  esac
done
echo "build: $(( $(date +%s) - T0 )) s ($SIM)"

run() { # <variant> <scenario>
  local d="$BUILD/$1" s="$2" t1 rc
  t1=$(date +%s)
  ( cd "$d" || exit 2
    if [ "$SIM" = nvc ]; then
      "$NVC" --std=2008 --ieee-warnings=off -L . -e --jit --no-save -gTAG="$s" -gSCEN="$s" -gCRT_LEN="$(cat crt_len.txt)" \
        -gTRACE_FILE="trace_$s.txt" tb_actionreplay -r > "$s.log" 2>&1
    else
      ./tb_actionreplay --max-stack-alloc=0 --ieee-asserts=disable -gTAG="$s" -gSCEN="$s" -gCRT_LEN="$(cat crt_len.txt)" \
        -gTRACE_FILE="trace_$s.txt" > "$s.log" 2>&1
    fi )
  rc=$?
  echo "  simulated $1/$s: $(( $(date +%s) - t1 )) s wall, exit $rc, $(grep -c '^CHECK .* PASS' "$d/$s.log") checks passed, $(grep -c '^CHECK .* FAIL' "$d/$s.log") failed"
}
n=0
for j in "${JOBLIST[@]}"; do
  # shellcheck disable=SC2086
  run $j &
  n=$((n + 1)); if [ $((n % JOBS)) -eq 0 ]; then wait; fi
done
wait
echo "simulations: $(( $(date +%s) - T0 )) s wall in total"

python3 -I "$HERE/eval.py" "$MODE" "$BUILD" "${VICE_DE00:-$HERE/vice_de00_nodrive.txt}" "${JOBLIST[@]}"
