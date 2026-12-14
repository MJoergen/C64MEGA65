#!/usr/bin/env python3
"""compare_dumps.py <run dir A> <run dir B>: compares the video RAM dumps (vram_*.txt) of two
runs, without their header line (time, selected device), and prints the dumps that differ."""
import os, sys
a, b = sys.argv[1], sys.argv[2]
fa = sorted(f for f in os.listdir(a) if f.startswith("vram_"))
fb = sorted(f for f in os.listdir(b) if f.startswith("vram_"))
bad = 0
sets_differ = fa != fb
if sets_differ:
    print("different sets of dumps: %d and %d" % (len(fa), len(fb)))
for f in sorted(set(fa) & set(fb)):
    la = open(os.path.join(a, f)).read().split("\n")[1:]
    lb = open(os.path.join(b, f)).read().split("\n")[1:]
    if la != lb:
        bad += 1
        rows = [i for i in range(min(len(la), len(lb))) if la[i] != lb[i]]
        print("DIFF %s: rows %s" % (f, rows[:12]))
print("%d dumps compared, %d differ" % (len(set(fa) & set(fb)), bad))
sys.exit(1 if bad or sets_differ else 0)
