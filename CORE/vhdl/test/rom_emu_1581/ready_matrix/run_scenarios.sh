#!/bin/bash
# run_scenarios.sh: exp10_scenarios.py for every scenario with three combinations of READY rule and
# pace: old rule and one step per acknowledge (old, rtl), old rule at the rate of the command
# (old, rate), and the RTL (new, rate); hold 18 ms, first index pulse 620 ms after motor-on. Run it
# in a folder without c1581.rom for the stock ROM or in one with the JiffyDOS ROM as c1581.rom;
# the output goes to stdout.
#
# done by sy2002 in 2026 and licensed under GPL v3
T="$(cd "$(dirname "$0")" && pwd)"
for s in power uj bump seekw pull; do
  for c in "old rtl" "old rate" "new rate"; do
    python3 -I -B "$T/exp10_scenarios.py" $s $c 18 620
  done
done
echo "EXIT $?"
