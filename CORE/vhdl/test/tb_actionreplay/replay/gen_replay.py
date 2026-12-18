#!/usr/bin/env python3
"""Generates the replay bench from the real RTL text.

usage: gen_replay.py <main.vhd> <sw_cartridge_wrapper.vhd> <template> <out.vhd>

Spliced verbatim from main.vhd: the constants of the Expansion Port mode, the declarations of the crt_* signals,
cpu_data_in_proc, handle_cores_expansion_port_signals_proc, and everything from "crt_is_freezer <=" to the last
statement before the video section (the instance cartridge_inst and the write enables of the cartridge memories).
Spliced verbatim from sw_cartridge_wrapper.vhd: the instances ioe_ram, iof_ram and cartridge_ram.
An anchor that is missing or not unique ends the script with an error.

done by sy2002 in 2026 and licensed under GPL v3"""
import re
import sys

main_p, wrap_p, tmpl_p, out_p = sys.argv[1:5]
main = open(main_p).read()
wrap = open(wrap_p).read()
tmpl = open(tmpl_p).read()


def die(msg):
    sys.exit("gen_replay.py: " + msg)


def once(src, a, who):
    i = src.find(a)
    if i < 0:
        die("anchor not found in %s: %r" % (who, a))
    if src.find(a, i + 1) >= 0:
        die("anchor found more than once in %s: %r" % (who, a))
    return i


def between(src, a, b, who):
    i = once(src, a, who)
    j = src.find(b, i)
    if j < 0:
        die("anchor not found in %s: %r" % (who, b))
    return src[i:j + len(b)]


arch = once(main, "architecture synthesis of main is", "main.vhd")
consts = re.findall(r'^[ \t]*(?:constant[ \t]+C_SIM_\w+|subtype[ \t]+R_SIM_\w+)\b[^\n]*;[^\n]*$', main[arch:], re.M)
if len(consts) < 6:
    die("the constants C_SIM_* / R_SIM_* were not found in main.vhd")
sigs = re.findall(r'^[ \t]*signal[ \t]+crt_\w+[ \t]*:[^\n]*;[^\n]*$', main[arch:], re.M)
if len(sigs) < 10:
    die("the declarations of the crt_* signals were not found in main.vhd")
p1 = between(main, "  cpu_data_in_proc : process (all)", "end process cpu_data_in_proc;", "main.vhd")
p2 = between(main, "  handle_cores_expansion_port_signals_proc : process (all)",
             "end process handle_cores_expansion_port_signals_proc;", "main.vhd")
i = once(main, "  crt_is_freezer <=", "main.vhd")
j = main.find("  -- Generate video output for the M2M framework", i)
if j < 0:
    die("the video section after the cartridge logic was not found in main.vhd")
j = main.rfind("\n", 0, main.rfind("\n", 0, j))       # drop the line of dashes above the banner text
p3 = main[i:j]
if "cartridge_inst : entity work.cartridge" not in p3 or "crt_we_o" not in p3:
    die("the cartridge region of main.vhd does not hold cartridge_inst and crt_we_o")
rams = between(wrap, "   ioe_ram : entity work.tdp_ram", "); -- cartridge_ram", "sw_cartridge_wrapper.vhd")
for name in ("iof_ram : entity work.tdp_ram", "cartridge_ram : entity work.tdp_ram"):
    if name not in rams:
        die("instance not found in the wrapper: " + name)

out = tmpl
for key, text in (("--@CONSTANTS@", "\n".join(consts)), ("--@CRT_SIGNALS@", "\n".join(sigs)),
                  ("--@CPU_DATA_IN_PROC@", p1), ("--@EXP_PORT_PROC@", p2), ("--@CARTRIDGE_REGION@", p3),
                  ("--@WRAPPER_RAMS@", rams)):
    if out.count(key) != 1:
        die("placeholder %s is not exactly once in the template" % key)
    out = out.replace(key, text)
open(out_p, "w").write(out)
print("gen_replay.py: %d constants, %d crt_* signals, %d + %d + %d lines of main.vhd, %d lines of the wrapper spliced"
      % (len(consts), len(sigs), p1.count("\n") + 1, p2.count("\n") + 1, p3.count("\n") + 1, rams.count("\n") + 1))
