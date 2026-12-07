#!/usr/bin/env python3
# what-if (NOT a proposal): PHI2 rises one tick earlier (set at CYCLE_VIC3 instead of CYCLE_CPU0)
import sys
p = sys.argv[1] + "/fpga64_sid_iec.vhd"
s = open(p).read()
old = "      when CYCLE_CPU0 =>\n        phi2 <= '1';"
assert s.count(old) == 1, "anchor"
s = s.replace(old, "      when CYCLE_VIC3 =>\n        phi2 <= '1';")
open(p, "w").write(s)
print("patched PHI2 rise to CYCLE_VIC3")
