#!/usr/bin/env bash
# Generate and compile the Kernal Replace bench into $W/build (GHDL executable tb_kr).
set -u
W=${CARTPORT_KERNAL_WORK:?set CARTPORT_KERNAL_WORK to the work folder}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO=$W/repo
GHDL=/usr/local/bin/ghdl
FLAGS=(--std=08 -frelaxed -fsynopsys)
RTL="$REPO/CORE/C64_MiSTerMEGA65/rtl"
B=$W/build
mkdir -p "$B" "$W/runs"
python3 -I "$HERE/gen2/gen_kr.py" "$REPO/CORE/vhdl/main.vhd" "$RTL/fpga64_sid_iec.vhd" "$B" || exit 1
cd "$B" || exit 2
for f in "$RTL/spram.vhd" "$RTL/dprom.vhd" "$REPO/M2M/vhdl/tdp_ram.vhd" "$REPO/M2M/vhdl/2port2clk_ram.vhd" \
         "$RTL/fpga64_buslogic.vhd" "$RTL/video_vicII_656x.vhd" tb_vicdma_pkg.vhd fpga64_sid_iec_tb.vhd tb_kr.vhd; do
  "$GHDL" -a "${FLAGS[@]}" "$f" > analysis.log 2>&1 || { cat analysis.log; echo "FAIL analysis $(basename "$f")"; exit 1; }
done
"$GHDL" -e "${FLAGS[@]}" tb_kr > elab.log 2>&1 || { cat elab.log; echo "FAIL elaboration"; exit 1; }
echo "build OK"
