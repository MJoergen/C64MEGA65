#!/usr/bin/env python3
"""Verdict of the Action Replay bench (issue #69), see README.md.

usage: eval.py <mode> <build dir> <VICE $DE00 sequence file or ""> "<variant> <scenario>" ...

Reads <variant>/<scenario>.log and <variant>/trace_<scenario>.txt in the build directory, prints the CHECK
lines, the screen in front of every failed check, the comparison E and "RESULT: PASS" or "RESULT: FAIL ...".
Variants: dut (the files under test), negmain and negcart (mode negative: the main.vhd or the cartridge.vhd of
before the fix of issue #69).

Comparison E (scenario load): the sequence of CPU writes to $DE00-$DEFF (value and PC of the instruction)
from the start of the cartridge to the end of check C, against the sequence that VICE 3.10 recorded for
the same steps (file named by VICE_DE00 in run.sh). The bench types the keys one by one through the
keyboard matrix, VICE put them into the keyboard buffer, and some groups of writes repeat as often as
their trigger occurs (interrupts, keys); the comparison is therefore made on the sequence in which runs of
a repeated group are collapsed to one group (exact sequence: reported, not judged). PASS when the collapsed
sequences are equal."""
import re, sys, os

mode, build, vice_p = sys.argv[1], sys.argv[2], sys.argv[3]
jobs = [tuple(j.split()) for j in sys.argv[4:]]
fails = []


def read(p):
    try:
        return open(p, errors="replace").read().splitlines()
    except OSError:
        return None


# ------------------------------------------------------------------------------------------------
# checks of every scenario
# ------------------------------------------------------------------------------------------------
results = {}
for v, s in jobs:
    log = read(os.path.join(build, v, s + ".log"))
    if log is None:
        fails.append(f"{v}/{s}: no log")
        continue
    last_screen = []
    cur = None
    for ln in log:
        if ln.startswith("SCREEN "):
            cur = [ln]
            last_screen = cur
        elif cur is not None and ln.startswith("  |"):
            cur.append(ln)
        else:
            cur = None
        m = re.match(r'CHECK (\S+) (PASS|FAIL) (.*)', ln)
        if m:
            results[(v, m.group(1))] = (m.group(2), m.group(3), s)
            print(f"  {v}/{s:8s} {ln}")
            if m.group(2) == "FAIL":
                fails.append(f"{m.group(1)}")
                for x in last_screen:
                    print("           " + x)
    if not any(ln.startswith("END ") for ln in log):
        fails.append(f"{v}/{s}: simulation did not finish")
        print(f"  {v}/{s:8s} did not finish: " + " | ".join(log[-3:]))
    for ln in log:
        if ln.startswith("LIMIT"):
            fails.append(f"{v}/{s}: time limit")

# ------------------------------------------------------------------------------------------------
# comparison E
# ------------------------------------------------------------------------------------------------


def collapse(seq):
    """collapse runs of a repeated group (length 1 to 6) to one occurrence, until nothing changes"""
    seq = list(seq)
    changed = True
    while changed:
        changed = False
        for n in range(1, 7):
            out, i = [], 0
            while i < len(seq):
                g = seq[i:i + n]
                j = i + n
                while len(g) == n and seq[j:j + n] == g:
                    j += n
                    changed = True
                out.extend(g if len(g) == n else seq[i:])
                i = j if len(g) == n else len(seq)
            seq = out
    return seq


def vice_seq(p):
    seq = []
    for ln in read(p) or []:
        m = re.match(r'clk\s+\d+\s+\[(.*)\]\s*x(\d+)', ln)
        if m:
            seq += m.group(1).split() * int(m.group(2))
            continue
        m = re.match(r'clk\s+\d+\s+(\S+@\S+)', ln)
        if m:
            seq.append(m.group(1))
    return [x.upper() for x in seq]


def first_diff(a, b):
    for k in range(min(len(a), len(b))):
        if a[k] != b[k]:
            return k
    return None if len(a) == len(b) else min(len(a), len(b))


e_verdict = None
if ("dut", "load") in jobs:
    tr = read(os.path.join(build, "dut", "trace_load.txt")) or []
    seq, marks = [], {}
    for ln in tr:
        f = ln.split()
        if f and f[0] == "MARK":
            marks[f[2]] = len(seq)
        elif f and f[0] == "W1":
            seq.append(f"{f[4]}@{f[2]}")
    start, ret, end = marks.get("CRT_STARTED", 0), marks.get("C_RETURN"), marks.get("C_END", len(seq))
    mine = seq[start:end]
    print(f"\n  E: {len(mine)} writes to $DE00-$DEFF from the start of the cartridge to the end of C "
          f"({end - (ret or end)} of them after RETURN)")
    print("     bench, collapsed: " + " ".join(collapse(mine)))
    if vice_p and os.path.exists(vice_p):
        ref = vice_seq(vice_p)
        print(f"     VICE:  {len(ref)} writes; collapsed: " + " ".join(collapse(ref)))
        k = first_diff(mine, ref)
        print("     exact sequence: " + ("equal" if k is None else f"differs from write {k} on (bench "
              f"{' '.join(mine[max(0, k - 3):k + 4])} | VICE {' '.join(ref[max(0, k - 3):k + 4])})"))
        cm, cr = collapse(mine), collapse(ref)
        k = first_diff(cm, cr)
        if k is None:
            print("     collapsed sequence: equal")
            e_verdict = True
        else:
            print(f"     collapsed sequence: differs from group {k} on (bench {' '.join(cm[max(0, k - 3):k + 4])} | "
                  f"VICE {' '.join(cr[max(0, k - 3):k + 4])})")
            e_verdict = False
        print(f"  load     CHECK E {'PASS' if e_verdict else 'FAIL'} the writes to $DE00 (collapsed) equal those of VICE")
        if not e_verdict:
            fails.append("E")
    else:
        print("     no VICE reference given (VICE_DE00): E not judged")

# ------------------------------------------------------------------------------------------------
# verdict
# ------------------------------------------------------------------------------------------------
if mode == "negative":
    c = results.get(("negmain", "C"))
    n1 = bool(c and c[0] == "FAIL" and "freezer menu on the screen" in c[1])
    f = [k for k in ("F1", "F2") if results.get(("negcart", k), ("",))[0] == "FAIL"]
    n2 = bool(f)
    print(f"  N1 (main.vhd before the fix): check C {'fails with the freezer menu on the screen' if n1 else 'does NOT fail as expected'}")
    print(f"  N2 (cartridge.vhd before the fix): {'check ' + ' and '.join(f) + ' fail' if n2 else 'F1 and F2 do NOT fail'}")
    if n1 and n2:
        print("RESULT: PASS (negative controls: the bench catches both defects of issue #69)")
        sys.exit(0)
    print("RESULT: FAIL negative controls:" + ("" if n1 else " N1") + ("" if n2 else " N2"))
    sys.exit(1)
if fails:
    print("RESULT: FAIL " + ", ".join(dict.fromkeys(fails)))
    sys.exit(1)
print("RESULT: PASS")
sys.exit(0)
