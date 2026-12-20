#!/usr/bin/env python3
"""
Checks the stacks of a run against the memory layout of its firmware
(doc/developers/firmware.md, section "The general stack").

    stackcheck.py RUN_DIR [RUN_DIR ...]

RUN_DIR is a run folder of sim.py with the CPU spy (nvc) of this bench: a run
of an older qsys_tb.vhd (no bsp_min, or sp_min 0000 from the reset in the
first checkpoint) is rejected, run it again. Three checks per run:

    general stack  the lowest stack pointer (sp_min of spy.log, which covers
                   the whole run) is not below the end of the heap of the file
                   browser, HEAP + MENU_HEAP_SIZE + HEAP_SIZE, nor below the RAM
    browser stack  the lowest stack pointer of the file browser (bsp_min) is
                   not below the end of its own stack, VAR$STACK_START - 2 -
                   B_STACK_SIZE, where the general stack begins
    no restart     the Shell starts as often as the script resets the system:
                   a stack that ran over and lost a return address ends at
                   address 0, and the firmware starts again

The constants come from the listing next to the firmware ROM of the run
(run_info.txt). The scenarios lfn_* take the deepest chains that we know;
with every other scenario the check passes with a wide margin. The last line
is "RESULT: PASS" or "RESULT: FAIL (n)".

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import re
import sys


def listing_values(lis):
    """Labels and .EQU constants of a qasm listing: {name: value}."""
    text = open(lis, errors="replace").read()
    tail = text[text.index("EQU-list:"):]
    return {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"(?<!\S)([A-Za-z_$][A-Za-z0-9_$.]*)\s*:\s*0x([0-9A-Fa-f]{4})", tail)}


def check_run(run):
    """Returns the number of failed checks of one run."""
    info = open(os.path.join(run, "run_info.txt")).read()
    rom = re.search(r"^firmware ROM (.*)$", info, re.M).group(1).strip()
    v = listing_values(os.path.join(os.path.dirname(rom), "m2m-rom.lis"))
    heap_end = v["HEAP"] + v["MENU_HEAP_SIZE"] + v["HEAP_SIZE"]
    bstack_end = v["VAR$STACK_START"] - 2 - v["B_STACK_SIZE"]
    name = os.path.relpath(run, os.path.dirname(os.path.dirname(run)))
    sp = bsp = 0xFFFF
    lines = [dict(x.split("=") for x in line.split()[2:]) for line in open(os.path.join(run, "spy.log"))]
    if not lines or any("bsp_min" not in kv for kv in lines) or lines[0]["sp_min"] == "0000":
        print("FAIL %s: spy.log is missing or comes from an older qsys_tb.vhd: run the scenario again" % name)
        return 1
    for kv in lines:
        sp = min(sp, int(kv["sp_min"], 16))
        bsp = min(bsp, int(kv["bsp_min"], 16))
    fails = 0
    text = "".join(chr(int(p[1], 16)) for p in (l.split() for l in open(os.path.join(run, "uart.log")))
                   if len(p) > 1)
    starts = text.count("MiSTer2MEGA65 Firmware and Shell")
    resets = sum(1 for l in open(os.path.join(run, "stim.txt")) if l.split()[:1] == ["reset"])
    ok = starts == resets
    fails += not ok
    print("%s %s: the Shell started %d times, the script reset it %d times" % ("PASS" if ok else "FAIL", name,
                                                                                starts, resets))
    ok = heap_end <= sp < 0xFFFF
    fails += not ok
    print("%s %s: general stack down to 0x%04X, the file browser heap ends at 0x%04X: %d words between them"
          % ("PASS" if ok else "FAIL", name, sp, heap_end, sp - heap_end))
    if bsp == 0xFFFF:
        print("PASS %s: the file browser did not run" % name)
    else:
        ok = bsp >= bstack_end
        fails += not ok
        print("%s %s: browser stack down to 0x%04X, it ends at 0x%04X: %d words between them"
              % ("PASS" if ok else "FAIL", name, bsp, bstack_end, bsp - bstack_end))
    return fails


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    fails = sum(check_run(run) for run in sys.argv[1:])
    print("RESULT: PASS" if not fails else "RESULT: FAIL (%d)" % fails)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
