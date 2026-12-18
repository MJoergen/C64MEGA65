#!/usr/bin/env python3
"""Emulator test of the JiffyDOS status report (PREP_START) and of the Kernal
summary in the menu (_SS_TRY_KERNAL) of CORE/m2m-rom/m2m-rom.asm.

jiffy_test.asm is a hand-made copy of both callbacks, without the calls of
M2M$GET_SETTING/M2M$SET_SETTING and with the literal "JiffyDOS" instead of the
label from the menu. It runs every row of the decision table in which JiffyDOS
is selected, and this script compares the report and the summary character by
character. If you change the strings or the decisions in m2m-rom.asm, change
jiffy_test.asm as well, otherwise this test checks an old copy.

Usage:  python3 jiffy_test.py        (exit code 0: pass, 1: fail)

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ASM = os.path.join(REPO, "M2M/QNICE/assembler/asm")
QNICE = os.path.join(REPO, "M2M/QNICE/emulator/qnice")
MONITOR = os.path.join(REPO, "M2M/QNICE/monitor/monitor.out")
SRC = "jiffy_test.asm"
OUT = "jiffy_test.out"

# Expected report and summary per row (jd-c64, jd-c1541, jd-c1581). With both
# drive ROMs the summary is the short "Jiffy 1541+1581", so that the line
# " Kernal: Jiffy 1541+1581" fits into 24 columns.
ACTIVE = "  -> JiffyDOS active\n"
DIS_C64 = "  -> JiffyDOS disabled (no JiffyDOS C64 Kernal), using standard Kernal\n"
DIS_DRV = "  -> JiffyDOS disabled (no drive ROM), using standard Kernal\n"
K_JD = "  C64 Kernal: JiffyDOS\n"
K_NO = "  C64 Kernal: standard (jd-c64.bin not found)\n"
HDR = "JiffyDOS status:\n"


def report(l0, l1, l2):
    s = "== row ==\n" + HDR
    if not l0:
        return s + K_NO + DIS_C64 + " Kernal: (radio label)\n"
    s += K_JD
    s += "  1541 DOS  : " + ("JiffyDOS\n" if l1
                             else "standard (jd-c1541.bin not found)\n")
    s += "  1581 DOS  : " + ("JiffyDOS\n" if l2
                             else "standard (jd-c1581.bin not found)\n")
    if l1 and l2:
        return s + ACTIVE + " Kernal: Jiffy 1541+1581\n"
    if l1 or l2:
        tag = "JiffyDOS 1541" if l1 else "JiffyDOS 1581"
        return s + ACTIVE + " Kernal: " + tag + "\n"
    return s + DIS_DRV + " Kernal: (radio label)\n"


# Same rows, in the same order, as the ROWS table in jiffy_test.asm.
ROWS = [(0, 0, 0), (1, 1, 1), (1, 1, 0), (1, 0, 1), (1, 0, 0), (0, 1, 1)]


def main():
    a = subprocess.run([ASM, SRC], cwd=HERE, capture_output=True, text=True)
    if a.returncode != 0 or not os.path.exists(os.path.join(HERE, OUT)):
        sys.stderr.write("assembly failed:\n" + a.stdout + a.stderr)
        return 1
    try:
        r = subprocess.run([QNICE, "-b", "0x8000", MONITOR,
                            os.path.join(HERE, OUT)],
                           stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=30)
    except subprocess.TimeoutExpired:
        sys.stderr.write("emulator timed out (runaway program?)\n")
        return 1
    got = r.stdout
    # the emulator prints a trailing "\nQMON>" prompt after HALT; drop it
    got = got.split("QMON>")[0]
    expected = "".join(report(*row) for row in ROWS)
    if got.strip("\n") != expected.strip("\n"):
        sys.stderr.write("MISMATCH\n--- expected ---\n%s\n--- got ---\n%s\n"
                         % (expected, got))
        return 1
    print("JIFFY TEST OK: %d decision-table rows match (report + summary)"
          % len(ROWS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
