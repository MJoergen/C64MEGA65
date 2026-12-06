#!/usr/bin/env bash
# build.sh <variant>: generate and compile the tb_tr bench for a variant into $W/build/<variant>
set -u
W=${CARTPORT_SIM_WORK:?set CARTPORT_SIM_WORK to the work folder}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
V="${1:-base}"
REPO="$W/repo"
GHDL=/usr/local/bin/ghdl
FLAGS=(--std=08 -frelaxed -fsynopsys)
OUT="$W/build/$V"
rm -rf "$OUT"; mkdir -p "$OUT"
RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
python3 -I "$HERE/gen_tr.py" "$REPO/CORE/vhdl/main.vhd" "$RTL/fpga64_sid_iec.vhd" "$OUT" "$V" || { echo "BUILD FAIL generation"; exit 1; }
cd "$OUT" || exit 2
for f in "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" \
         "$RTL/fpga64_buslogic.vhd" video_vicII_656x_tb.vhd tb_tr_pkg.vhd fpga64_sid_iec_tb.vhd tb_net.vhd tb_tr.vhd; do
  "$GHDL" -a "${FLAGS[@]}" "$f" > analysis.log 2>&1 || { cat analysis.log | head -40; echo "BUILD FAIL analysis $(basename "$f")"; exit 1; }
done
"$GHDL" -e "${FLAGS[@]}" tb_tr > elab.log 2>&1 || { head -40 elab.log; echo "BUILD FAIL elaboration"; exit 1; }
echo "BUILD OK $V"
