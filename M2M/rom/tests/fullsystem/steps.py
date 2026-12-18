#!/usr/bin/env python3
"""steps.py <run dir> [gap us]: the reactions of the firmware to held keys, and the speed of
its key loops.

Reads events.log (the lines "keys <hex>") and vram.log (time-stamped accesses to the video RAM).
A burst is a group of video RAM accesses with less than <gap> microseconds (default 150)
between them: one cursor step or one scroll. For every phase in which keys are held, prints
the bursts: time after the key went down, distance to the burst before in microseconds and in
ticks of IO$CYC_MID (1310.72 us), duration, and the accesses (reads, character writes,
attribute writes).

Then, from spy.log, for every pair of consecutive dumps: the time between them and how often
the program counter reached the two watch addresses of the run (QSYS_WATCH of sim.py): with
the label of a key loop as the first watch address that is the number of passes of the loop,
and the time divided by it is the time of one pass (while no key is held).

done by sy2002 in 2026 and licensed under GPL v3
"""
import os, re, sys
run = sys.argv[1]
gap = float(sys.argv[2]) if len(sys.argv) > 2 else 150.0
TICK = 1310.72
bursts = []
cur = None
with open(os.path.join(run, "vram.log")) as f:
    for line in f:
        p = line.split()
        if len(p) < 4:
            continue
        t = float(p[0])
        if cur is None or t - cur[1] > gap:
            cur = [t, t, 0, 0, 0]
            bursts.append(cur)
        cur[1] = t
        if p[1] == "R":
            cur[2] += 1
        elif p[2] == "0000":
            cur[3] += 1
        else:
            cur[4] += 1
phases = []
for line in open(os.path.join(run, "events.log")):
    m = re.match(r"\s*([0-9.]+) keys ([0-9A-Fa-f]{4})", line)
    if m:
        phases.append((float(m.group(1)), m.group(2)))
    m = re.match(r"\s*([0-9.]+) end of script", line)
    if m:
        phases.append((float(m.group(1)), "end"))
for i, (t0, k) in enumerate(phases[:-1]):
    t1 = phases[i + 1][0]
    if k == "0000":
        late = [b for b in bursts if t0 <= b[0] < t1]
        print("   after the release at %.3f: %d burst(s)%s" % (t0, len(late), "".join("  +%.0f us" % (b[0] - t0) for b in late[:5])))
        continue
    print("keys %s held from %.3f for %.3f ms" % (k, t0, (t1 - t0) / 1000))
    prev = None
    n = 0
    for b in bursts:
        if not (t0 <= b[0] < t1):
            continue
        n += 1
        d = "" if prev is None else "  d=%9.1f us = %6.2f ticks (%.1f/s)" % (b[0] - prev, (b[0] - prev) / TICK, 1e6 / (b[0] - prev))
        print("  %3d  +%10.1f us%s   dur=%7.1f us  rd=%d chr=%d attr=%d" % (n, b[0] - t0, d, b[1] - b[0], b[2], b[3], b[4]))
        prev = b[0]

spy = os.path.join(run, "spy.log")
if os.path.exists(spy):
    print("between two dumps (spy.log):")
    prev = None
    for line in open(spy):
        p = line.split()
        d = dict(x.split("=", 1) for x in p[2:] if "=" in x)
        if "w1" not in d:
            continue
        cur = (float(p[0]), p[1], int(d["w1"]), int(d["w2"]))
        if prev:
            dt, n1, n2 = cur[0] - prev[0], cur[2] - prev[2], cur[3] - prev[3]
            print("  %-16s .. %-16s %12.1f us  watch 1: %7d (%8.3f us each)  watch 2: %7d" %
                  (prev[1], cur[1], dt, n1, dt / n1 if n1 else 0.0, n2))
        prev = cur
