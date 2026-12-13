#!/usr/bin/env bash
# usage: run_ver.sh <tag> <main rev> [game=0|1] [rst_cycles] [run_cycles]
# Extracts the files of one version (main repo rev; the submodule rev it points to) and simulates
# the Expansion Port pins tick by tick. Output: $WORK/out/<tag>_g<game>.log (WORK default $TMPDIR/kff2_history)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="${REPO:-$(cd "$HERE/../../../.." && pwd -P)}"   # a clone of C64MEGA65 with its history and the submodule's
SIM="${WORK:-${TMPDIR:-/tmp}/kff2_history}"           # ver/, build/, out/ go here
mkdir -p "$SIM"
GHDL=/usr/local/bin/ghdl
TAG="$1"; REV="$2"; GAME="${3:-0}"; RST="${4:-300}"; RUN="${5:-40}"
SUB=$(git -C "$REPO" ls-tree "$REV" CORE/C64_MiSTerMEGA65 | awk '{print $3}')
VD="$SIM/ver/$TAG"; B="$SIM/build/$TAG"; mkdir -p "$VD" "$B/roms" "$SIM/out"
git -C "$REPO" show "$REV:CORE/vhdl/main.vhd" > "$VD/main.vhd" || exit 2
git -C "$REPO" show "$REV:M2M/vhdl/tdp_ram.vhd" > "$VD/tdp_ram.vhd" 2>/dev/null || rm -f "$VD/tdp_ram.vhd"
git -C "$REPO" show "$REV:M2M/vhdl/2port2clk_ram.vhd" > "$VD/2port2clk_ram.vhd" || exit 2
for f in fpga64_sid_iec.vhd fpga64_buslogic.vhd video_vicII_656x.vhd dprom.vhd spram.vhd; do
  git -C "$REPO/CORE/C64_MiSTerMEGA65" show "$SUB:rtl/$f" > "$VD/$f" || exit 2
done
[ -n "${PATCH:-}" ] && { python3 -I "$PATCH" "$VD" || exit 6; }
cd "$B" || exit 2
if git -C "$REPO" cat-file -e "$REV:CORE/ram_init.hex" 2>/dev/null; then git -C "$REPO" show "$REV:CORE/ram_init.hex" > ram.hex; RAMSRC="ram_init.hex of $REV"; else python3 -I -c "print('00\n'*65536,end='')" > ram.hex; RAMSRC="cleared"; fi
echo "C64 RAM power-on image: $RAMSRC"
if [ ! -f tb_hist ] || [ "${REGEN:-0}" = 1 ]; then
  python3 -I "$HERE/gen_hist.py" "$VD" "$B" > gen.log 2>&1 || { cat gen.log; exit 3; }
  for n in chargen chargenj; do python3 -I -c "print(''.join('%02X\n'%((i*11+5)&255) for i in range(4096)),end='')" > roms/$n.mif.hex; done
  for n in std_C64GS std_C64 jap_C64; do python3 -I -c "print(''.join('%02X\n'%((i*11+5)&255) for i in range(16384)),end='')" > roms/$n.mif.hex; done
  FLAGS=(--std=08 -frelaxed -fsynopsys)
  rm -f work-obj08.cf
  FILES=("$VD/spram.vhd" "$VD/dprom.vhd")
  [ -f "$VD/tdp_ram.vhd" ] && FILES+=("$VD/tdp_ram.vhd")
  FILES+=("$VD/2port2clk_ram.vhd" "$VD/fpga64_buslogic.vhd" video_vicII_656x.vhd tb_hist_pkg.vhd fpga64_sid_iec_tb.vhd tb_hist.vhd)
  for f in "${FILES[@]}"; do
    $GHDL -a "${FLAGS[@]}" "$f" > ana.log 2>&1 || { tail -30 ana.log; echo "ANALYSIS FAILED $f"; exit 4; }
  done
  $GHDL -e "${FLAGS[@]}" tb_hist > elab.log 2>&1 || { tail -30 elab.log; echo "ELAB FAILED"; exit 5; }
fi
./tb_hist --max-stack-alloc=0 --ieee-asserts=disable -gG_GAME="$GAME" -gG_RST_CYC="$RST" -gG_RUN_CYC="$RUN" > "$SIM/out/${TAG}_g${GAME}.log" 2>&1
echo "EXIT $? $(wc -l < "$SIM/out/${TAG}_g${GAME}.log") lines -> $SIM/out/${TAG}_g${GAME}.log"
