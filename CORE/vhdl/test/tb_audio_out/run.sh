#!/usr/bin/env bash
# --------------------------------------------------------------------------------------------------
# tb_audio_out: MiSTer's output stage ("Audio improvements") as av_pipeline.vhd uses it, see README.md
#
#   CORE/vhdl/test/tb_audio_out/run.sh [--keep]
#
#   --keep  keep the build directory (the samples, the logs, the parameters read from the sources)
#
# Runs the real audio_out.v and iir_filter.v with the generic, the sample_rate and the coefficients
# that stage.py reads from av_pipeline.vhd, framework.vhd and globals.vhd, and checks that the stage
# delivers one clean sample for every sample that HDMI and the DAC take. mutants.py in this folder
# shows that the bench can fail.
#
# Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL ..." (exit status 1).
# Requirements: Icarus Verilog (iverilog and vvp in the PATH, or $IVERILOG and $VVP), python3.
# REPO selects another source tree (mutants.py uses it). Runtime about 40 s.
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(cd "$HERE/../../../.." && pwd)}

KEEP=${KEEP:-0}
for a in "$@"; do
   case "$a" in
      --keep) KEEP=1 ;;
      *) echo "usage: $0 [--keep]"; exit 2 ;;
   esac
done

BUILD=$(mktemp -d "${TMPDIR:-/tmp}/tb_audio_out.XXXXXX") && [ -n "$BUILD" ] && [ -d "$BUILD" ] ||
   { echo "cannot create a build directory"; exit 1; }

echo "=== the output stage of av_pipeline.vhd (tb_audio_out)"
python3 "$HERE/stage.py" --repo "$REPO" --build "$BUILD"
RC=$?

if [ "$KEEP" = 1 ]; then
   echo "build directory kept: $BUILD"
else
   rm -rf "$BUILD"
fi
exit $RC
