#!/usr/bin/env python3
"""DEN sweep around line 48: one short run per write cycle.

Usage: topsweep.py gen <base_dir> [--ntsc 0|1] [--variant N] [--trace]
       topsweep.py sum <base_dir>

Each run starts from reset; the VIC starts at line 0, the configuration is
written in lines 2 and 3 (sprites off), one $D011 write changes DEN in the
given line and cycle, and the run stops at line 60. ba.txt of each run holds
the BA pattern of both sides per line. Cases:
  UP0   DEN 0 -> 1 in line 48, YSCROLL 0       UP3  the same with YSCROLL 3
  DN47  DEN 1 -> 0 in line 47, YSCROLL 0       DN48 DEN 1 -> 0 in line 48, YSCROLL 0
  EDGE  DEN 0 -> 1 in the last cycle of line 47 and the first cycle of line 49,
        YSCROLL 0 and 3
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import Gen, rand_config  # noqa: E402


def cases(cpl):
    for c in range(1, cpl + 1):
        yield 'UP0', 48, c, 0, 1
        yield 'UP3', 48, c, 3, 1
        yield 'DN47', 47, c, 0, 0
        yield 'DN48', 48, c, 0, 0
    for ys in (0, 3):
        yield 'EDGE', 47, cpl, ys, 1
        yield 'EDGE', 49, 1, ys, 1


def gen(base, ntsc, variant, trace):
    g0 = Gen(ntsc, 7)
    cpl, lpf = g0.cpl, g0.lpf
    cfg = rand_config(random.Random(7))
    cfg[0x15] = 0
    cfg[0x1A] = 0
    jobs = []
    for name, line, cyc, ys, den in cases(cpl):
        g = Gen(ntsc, 7)
        c = dict(cfg)
        c[0x11] = 0x08 | ys | ((1 - den) << 4)          # RSEL 1, text mode, DEN = value before
        g.restore(-1, c, (12345, 6789))
        kw = g.k(-1, line, cyc)
        g.w(kw, 0x11, 0x08 | ys | (den << 4))
        g.ops.append((g.k(-1, 60, 1), 'E', 0, 0))
        d = os.path.join(base, '%s_L%d_C%02d_Y%d' % (name, line, cyc, ys))
        os.makedirs(d, exist_ok=True)
        tr = '%d %d' % (g.k(-1, 47, 1), g.k(-1, 50, 1)) if trace else '-1 -1'
        with open(os.path.join(d, 'lockstep.cfg'), 'w') as f:
            f.write('%d %d 1 1 %s 1\n' % (ntsc, variant, tr))
        with open(os.path.join(d, 'cpu.txt'), 'w') as f:
            for k, op, a, b in sorted(g.ops, key=lambda o: o[0]):
                f.write('%d %s %d %d\n' % (k, op, a, b) if op != 'R' else '%d R %d\n' % (k, a))
        open(os.path.join(d, 'lp.txt'), 'w').close()
        json.dump(dict(case=name, line=line, cyc=cyc, ys=ys, den=den, cpl=cpl, lpf=lpf, kw=kw),
                  open(os.path.join(d, 'case.json'), 'w'))
        jobs.append(d)
    print(' '.join(jobs))


def summarize(base):
    rows = []
    for d in sorted(os.listdir(base)):
        p = os.path.join(base, d)
        if not os.path.exists(os.path.join(p, 'case.json')):
            continue
        cs = json.load(open(os.path.join(p, 'case.json')))
        done = os.path.exists(os.path.join(p, 'run.log')) and 'EXIT 0' in open(os.path.join(p, 'run.log')).read()
        ba = {}
        if os.path.exists(os.path.join(p, 'ba.txt')):
            for ln in open(os.path.join(p, 'ba.txt')):
                q = ln.split()
                if q[0] == 'B' and int(q[1]) == -1:
                    ba[int(q[2])] = tuple(int(x) for x in q[3:7])
        nd = 0
        dm = 0
        first = None
        if os.path.exists(os.path.join(p, 'diff.txt')):
            for ln in open(os.path.join(p, 'diff.txt')):
                q = ln.split()
                if q[0] == 'D' and int(q[2]) >= 4:
                    nd += int(q[7])
                    dm |= int(q[6], 16)
                    if first is None:
                        first = (int(q[2]), int(q[3]), int(q[4]))
        bad = lambda s: [ln for ln in sorted(ba) if 47 <= ln <= 59 and ba[ln][1 + 2 * s] >= 20]
        fba = lambda s, ln: ba.get(ln, (0, 0, 0, 0))[2 * s] if ba.get(ln, (0, 0, 0, 0))[1 + 2 * s] else 0
        rows.append((cs['case'], cs['line'], cs['cyc'], cs['ys'], done, bad(0), bad(1),
                     fba(0, 48), fba(1, 48), fba(0, 51), fba(1, 51), nd, dm, first))
    print('case line cyc ys done | badlines A | badlines B | firstBA48 A B | firstBA51 A B | diff ticks mask first')
    for r in rows:
        print('%s %d %d %d %s | %s | %s | %d %d | %d %d | %d %04X %s' % (
            r[0], r[1], r[2], r[3], 'Y' if r[4] else 'N', ','.join(map(str, r[5])), ','.join(map(str, r[6])),
            r[7], r[8], r[9], r[10], r[11], r[12], r[13]))


if __name__ == '__main__':
    if sys.argv[1] == 'gen':
        a = sys.argv[2:]
        ntsc = int(a[a.index('--ntsc') + 1]) if '--ntsc' in a else 0
        variant = int(a[a.index('--variant') + 1]) if '--variant' in a else 2
        gen(a[0], ntsc, variant, '--trace' in a)
    else:
        summarize(sys.argv[2])
