# Generates VIC variants for the H4 study from SP/vic/vic_fix1.vhd and vic_fix2.vhd.
#   f1.vhd    = Fix 1 unchanged
#   h4.vhd    = Fix 1 + only hunk H4 (raster IRQ edge detector of Fix 2)
#   f2.vhd    = Fix 1 + Fix 2 unchanged
#   *_z.vhd   = same, but the IRQ-relevant registers without an initial value
#               (rasterIrqDone, rasterMatchPrev, rasterCmp) start at '0' as on the FPGA
import sys, re
vic = sys.argv[1]; out = sys.argv[2]
f1 = open(vic + '/vic_fix1.vhd', newline='').read()
f2 = open(vic + '/vic_fix2.vhd', newline='').read()
old_decl = "\tsignal rasterIrqDone : std_logic; -- Only one interrupt each rasterLine\n"
new_decl = "\tsignal rasterMatch, rasterMatchPrev : std_logic;\n"
assert f1.count(old_decl) == 1 and f2.count(new_decl) == 1
i0 = f1.index("-- Raster IRQ", f1.index("rasterCounters:")); i1 = f1.index("-- Light pen", i0)
j0 = f2.index("-- Raster IRQ", f2.index("rasterCounters:")); j1 = f2.index("-- Light pen", j0)
h4 = f1[:i0] + f2[j0:j1] + f1[i1:]
h4 = h4.replace(old_decl, new_decl)
def z(s):
    s = s.replace(old_decl, "\tsignal rasterIrqDone : std_logic := '0';\n")
    s = s.replace(new_decl, "\tsignal rasterMatch : std_logic; signal rasterMatchPrev : std_logic := '0';\n")
    n = s.count("\tsignal rasterCmp : unsigned(8 downto 0);\n"); assert n == 1
    s = s.replace("\tsignal rasterCmp : unsigned(8 downto 0);\n", "\tsignal rasterCmp : unsigned(8 downto 0) := (others => '0');\n")
    return s
for name, s in (('f1', f1), ('h4', h4), ('f2', f2)):
    open(out + '/' + name + '.vhd', 'w', newline='').write(s)
    open(out + '/' + name + '_z.vhd', 'w', newline='').write(z(s))
print("ok")
