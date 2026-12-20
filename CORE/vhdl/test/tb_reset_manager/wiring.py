#!/usr/bin/env python3
"""Text check of the path of prevent_reset from main.vhd to the reset manager (GitHub issue #277).

    wiring.py <repo> [<name>=<file> ...]

<name> replaces one of the files: main, mega65, framework, r3, r4, r5, r6 (used by the mutants of
run.sh). The checks:

  main.vhd       prevent_reset_o is an output and gets prevent_reset, the signal that hard_reset_proc
                 uses to drop a soft reset
  mega65.vhd     main_prevent_reset_o is an output and comes from prevent_reset_o of i_main, nothing else
  framework.vhd  main_prevent_reset_i is an input; i_main2sys (xpm_cdc_single) takes it from main_clk_i
                 to clk_i with SRC_INPUT_REG => 1, and its output reaches hold_core_reset_i of
                 i_reset_manager, which runs on clk_i
  board tops     main_prevent_reset_o of CORE and main_prevent_reset_i of i_framework share one signal

Prints one line per file and "WIRING: OK" or "WIRING: FAIL" at the end (exit status 0 or 1).

done by sy2002 in 2026 and licensed under GPL v3
"""
import re
import sys

repo = sys.argv[1]
files = {
    "main": f"{repo}/CORE/vhdl/main.vhd",
    "mega65": f"{repo}/CORE/vhdl/mega65.vhd",
    "framework": f"{repo}/M2M/vhdl/framework.vhd",
}
for r in (3, 4, 5, 6):
    files[f"r{r}"] = f"{repo}/M2M/vhdl/top_mega65-r{r}.vhd"
for a in sys.argv[2:]:
    k, v = a.split("=", 1)
    files[k] = v

errors = []


def src(name):
    """the file without comments"""
    return re.sub(r"--[^\n]*", "", open(files[name]).read())


def block(text, start_rx, end_rx, what):
    """the text from the line that matches start_rx to the next line that matches end_rx"""
    m = re.search(start_rx, text, re.M | re.I)
    if not m:
        errors.append(f"{what}: start not found")
        return ""
    e = re.compile(end_rx, re.M | re.I).search(text, m.end())
    if not e:
        errors.append(f"{what}: end not found")
        return ""
    return text[m.start():e.end()]


def instance(text, label, what):
    """the instance with this label, from the label to the parenthesis that closes its port map"""
    m = re.search(rf"^\s*{label}\s*:", text, re.M | re.I)
    pm = re.compile(r"port\s+map\s*\(", re.I).search(text, m.end()) if m else None
    if not pm:
        errors.append(f"{what}: instance {label} not found")
        return ""
    depth, i = 1, pm.end()
    while i < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        i += 1
    return text[m.start():i]


def assoc(text, formal):
    """all actuals associated with formal in text"""
    return re.findall(rf"(?<![A-Za-z0-9_]){formal}\s*=>\s*([^,\n)]+?)\s*(?:,|\n|\))", text, re.I)


def check(cond, msg):
    if not cond:
        errors.append(msg)
    return cond


def count_word(text, word):
    return len(re.findall(rf"(?<![A-Za-z0-9_]){word}(?![A-Za-z0-9_])", text, re.I))


# main.vhd
main = src("main")
ent = block(main, r"^entity\s+main\s+is", r"^end\s+entity\s+main\s*;", "main.vhd entity")
check(len(re.findall(r"(?<![A-Za-z0-9_])prevent_reset_o\s*:\s*out\s+std_logic\s*;", ent, re.I)) == 1,
      "main.vhd: no output prevent_reset_o : out std_logic")
a = re.findall(r"(?<![A-Za-z0-9_])prevent_reset_o\s*<=\s*([^;]+);", main, re.I)
check(a == ["prevent_reset"], f"main.vhd: prevent_reset_o gets {a} (expected ['prevent_reset'])")
check(len(re.findall(r"(?<![A-Za-z0-9_])prevent_reset\s*<=\s*'0'\s+when\s+unsigned\(cache_dirty\)\s*=\s*0\s+else\s+'1'\s*;",
                     main, re.I)) == 1, "main.vhd: prevent_reset is not '1' exactly while cache_dirty is not 0")
check(len(re.findall(r"reset_core_int_n\s*<=\s*prevent_reset\s+and\s+\(not\s+reset_hard_i\)\s*;", main, re.I)) == 1,
      "main.vhd: hard_reset_proc does not drop soft resets with prevent_reset")
print("  main.vhd: prevent_reset_o <= prevent_reset" if not errors else "  main.vhd: FAIL")

# mega65.vhd
n0 = len(errors)
m65 = src("mega65")
ent = block(m65, r"^entity\s+MEGA65_Core\s+is", r"^end\s+entity\s+MEGA65_Core\s*;", "mega65.vhd entity")
check(len(re.findall(r"(?<![A-Za-z0-9_])main_prevent_reset_o\s*:\s*out\s+std_logic\s*;", ent, re.I)) == 1,
      "mega65.vhd: no output main_prevent_reset_o : out std_logic")
im = instance(m65, "i_main", "mega65.vhd")
a = assoc(im, "prevent_reset_o")
check(a == ["main_prevent_reset_o"], f"mega65.vhd: i_main prevent_reset_o => {a} (expected ['main_prevent_reset_o'])")
check(count_word(m65, "main_prevent_reset_o") == 2,
      f"mega65.vhd: main_prevent_reset_o appears {count_word(m65, 'main_prevent_reset_o')} times (expected 2)")
print("  mega65.vhd: i_main prevent_reset_o => main_prevent_reset_o" if len(errors) == n0 else "  mega65.vhd: FAIL")

# framework.vhd
n0 = len(errors)
fw = src("framework")
ent = block(fw, r"^entity\s+framework\s+is", r"^end\s+entity\s+framework\s*;", "framework.vhd entity")
check(len(re.findall(r"(?<![A-Za-z0-9_])main_prevent_reset_i\s*:\s*in\s+std_logic\s*;", ent, re.I)) == 1,
      "framework.vhd: no input main_prevent_reset_i : in std_logic")
cdc = instance(fw, "i_main2sys", "framework.vhd")
check(re.match(r"\s*i_main2sys\s*:\s*xpm_cdc_single\b", cdc, re.I) is not None, "framework.vhd: i_main2sys is no xpm_cdc_single")
for formal, want in (("SRC_INPUT_REG", "1"), ("src_clk", "main_clk_i"), ("src_in", "main_prevent_reset_i"),
                     ("dest_clk", "clk_i")):
    a = assoc(cdc, formal)
    check(a == [want], f"framework.vhd: i_main2sys {formal} => {a} (expected ['{want}'])")
d = assoc(cdc, "DEST_SYNC_FF")
check(len(d) == 1 and d[0].isdigit() and int(d[0]) >= 2, f"framework.vhd: i_main2sys DEST_SYNC_FF => {d} (expected 2 or more)")
y = assoc(cdc, "dest_out")
rm = instance(fw, "i_reset_manager", "framework.vhd")
check(re.match(r"\s*i_reset_manager\s*:\s*entity\s+work\.reset_manager\b", rm, re.I) is not None,
      "framework.vhd: i_reset_manager is no reset_manager")
check(assoc(rm, "CLK") == ["clk_i"], f"framework.vhd: i_reset_manager CLK => {assoc(rm, 'CLK')}")
h = assoc(rm, "hold_core_reset_i")
if check(len(y) == 1 and h == y, f"framework.vhd: i_main2sys dest_out => {y}, i_reset_manager hold_core_reset_i => {h}"):
    check(not re.search(rf"(?<![A-Za-z0-9_]){y[0]}\s*<=", fw, re.I), f"framework.vhd: {y[0]} is assigned elsewhere")
    check(count_word(fw, y[0]) == 3, f"framework.vhd: {y[0]} appears {count_word(fw, y[0])} times (expected 3)")
check(count_word(fw, "main_prevent_reset_i") == 2,
      f"framework.vhd: main_prevent_reset_i appears {count_word(fw, 'main_prevent_reset_i')} times (expected 2)")
print(f"  framework.vhd: main_prevent_reset_i -> i_main2sys -> {y} -> i_reset_manager" if len(errors) == n0
      else "  framework.vhd: FAIL")

# board tops
for r in (3, 4, 5, 6):
    n0 = len(errors)
    t = src(f"r{r}")
    fwi = instance(t, "i_framework", f"top_mega65-r{r}.vhd")
    core = instance(t, "CORE", f"top_mega65-r{r}.vhd")
    a = assoc(fwi, "main_prevent_reset_i")
    b = assoc(core, "main_prevent_reset_o")
    if check(len(a) == 1 and a == b and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", a[0] or ""),
             f"top_mega65-r{r}.vhd: i_framework main_prevent_reset_i => {a}, CORE main_prevent_reset_o => {b}"):
        x = a[0]
        check(re.search(rf"^\s*signal\s+{x}\s*:\s*std_logic\s*;", t, re.M | re.I) is not None,
              f"top_mega65-r{r}.vhd: {x} is not a signal of type std_logic")
        check(not re.search(rf"(?<![A-Za-z0-9_]){x}\s*<=", t, re.I), f"top_mega65-r{r}.vhd: {x} is assigned")
        check(count_word(t, x) == 3, f"top_mega65-r{r}.vhd: {x} appears {count_word(t, x)} times (expected 3)")
    print(f"  top_mega65-r{r}.vhd: CORE -> {a} -> i_framework" if len(errors) == n0 else f"  top_mega65-r{r}.vhd: FAIL")

for e in errors:
    print("    " + e)
print("WIRING: " + ("OK" if not errors else "FAIL"))
sys.exit(0 if not errors else 1)
