#!/bin/bash
# run_tb_write.sh: the write path of the internal 1581 in the closed loop (GitHub issue #244)
#
# usage: run_tb_write.sh <absolute scratch dir> [group:latency ...]
#   default groups: 1:15 2:0 2:15 2:30 3:15 4:15 5:15 6:15 7:15
#   JOBS (environment, default 4): how many groups run at the same time
#
# Builds tb_physical_1581_write in <dir>/lib and runs every group in <dir> (never in the repository:
# GHDL and the bench write their files into the working directory). Then wr_twin.py checks the
# written flux: its self-test, every write edge by edge with its own decode, and a red control
# (W10 with flipped precompensation flags has to fail). One group takes 10 to 30 minutes.
# Prints one line "group G latency L us: rc=..." per group and "run_tb_write: twin rc=N"; the exit
# status is that of the twin checks only.
#
# done by sy2002 in 2026 and licensed under GPL v3
set -u
B=${1:?scratch dir}; shift
SCEN=${*:-"1:15 2:0 2:15 2:30 3:15 4:15 5:15 6:15 7:15"}
JOBS=${JOBS:-4}
case "$JOBS" in ''|*[!0-9]*|0) echo "JOBS must be a positive number"; exit 2 ;; esac
R=$(cd "$(dirname "$0")/../../../.." && pwd)
P=$R/CORE/vhdl/physical_1581; T=$R/CORE/vhdl/test
TWIN=$T/tb_physical_1581_controller/wr_twin.py
mkdir -p $B/lib && cd $B || exit 1
ghdl -a --std=08 --workdir=$B/lib \
  $P/physical_1581_pkg.vhd $P/physical_1581_crc.vhd \
  $P/physical_1581_mfm_gaps.vhd $P/physical_1581_mfm_quantise.vhd \
  $P/physical_1581_mfm_gaps_to_bits.vhd $P/physical_1581_mfm_bits_to_bytes.vhd \
  $P/physical_1581_mfm_decoder.vhd $P/physical_1581_inputs.vhd \
  $P/physical_1581_rdfifo.vhd $P/physical_1581_wfifo.vhd \
  $P/physical_1581_mfm_encoder.vhd $P/physical_1581_writer.vhd \
  $P/physical_1581_rdahead.vhd \
  $P/physical_1581_controller.vhd \
  $T/tb_physical_1581_codec/mfm_flux_gen_pkg.vhd \
  $T/tb_physical_1581_controller/golden_1581_pkg.vhd \
  $T/tb_physical_1581_controller/mech_model_1581.vhd \
  $T/tb_physical_1581_controller/tb_physical_1581_write.vhd || { echo "ANALYZE FAILED"; exit 1; }
ghdl -e --std=08 --workdir=$B/lib tb_physical_1581_write || { echo "ELABORATE FAILED"; exit 1; }
n=0
for gl in $SCEN; do
  g=${gl%%:*}; l=${gl##*:}
  ( ./tb_physical_1581_write -gG_GROUP=$g -gG_LAT_US=$l --assert-level=error > $B/write_g${g}_l${l}.log 2>&1
    echo "group $g latency $l us: rc=$? | $(grep -h 'ALL TESTS PASSED\|FAIL' $B/write_g${g}_l${l}.log | head -1 | sed 's/.*(report [a-z]*): //') | $(grep -h 'simulation finished' $B/write_g${g}_l${l}.log)" ) &
  n=$((n + 1))
  if [ $((n % JOBS)) -eq 0 ]; then wait; fi       # the next batch starts when this one has finished
done
wait
rc=0
python3 $TWIN --selftest || rc=1
for f in $B/wr_g*_stream_*.txt; do
  [ -f "$f" ] || continue
  d=${f/_stream_/_flux_}
  python3 $TWIN --stream $f --dump $d --quiet || rc=1
done
for f in $B/wr_g1_l*_stream_2.txt; do
  [ -f "$f" ] || continue
  if python3 $TWIN --stream $f --dump ${f/_stream_/_flux_} --flip-precomp --quiet > /dev/null; then
    echo "twin red control: W10 with flipped precomp PASSED -- the check is blind"; rc=1
  else
    echo "twin red control: W10 with flipped precomp fails, as it must"
  fi
done
echo "run_tb_write: twin rc=$rc"
exit $rc
