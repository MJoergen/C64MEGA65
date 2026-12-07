#!/usr/bin/env python3
"""Write the run folders of the directed VIC-II experiments.

Usage: dgen.py <runs_dir> [experiment prefix ...]

Every run folder gets lockstep.cfg, cpu.txt, lp.txt (empty) and meta.json.
Positions are given as (line, cycle) of frame -1, the frame that runs from
reset to the first wrap to line 0, unless an experiment says otherwise. The bench
synchronizes in line 2 of frame -1; setup writes go to lines 2 to 40, which
are in the vertical border and never bad lines.
"""
import json
import os
import sys

PAL = dict(ntsc=0, cpl=63, lpf=312)
NTSC = dict(ntsc=1, cpl=65, lpf=263)


class Run:
    def __init__(self, name, std=PAL, variant=2, crb=1):
        self.name = name
        self.std = std
        self.variant = variant
        self.crb = crb
        self.ops = []          # (cycle index, text)
        self.meta = {'name': name, 'ntsc': std['ntsc'], 'variant': variant,
                     'cpl': std['cpl'], 'lpf': std['lpf'], 'checks': []}
        self.trace = (0, -1)
        self.end = None
        self.setup_at = self.ac(2, 1)

    def ac(self, line, cyc, frame=-1):
        s = self.std
        return (frame * s['lpf'] + line) * s['cpl'] + cyc - 1

    def mem(self, op, a, b, at=None):
        self.ops.append((self.setup_at if at is None else at, '%s %d %d' % (op, a, b)))

    def setup(self, regs):
        """Writes executed one per cycle from line 2, cycle 1 on."""
        for reg, val in regs:
            self.ops.append((self.setup_at, 'W %d %d' % (reg, val)))

    def write(self, line, cyc, reg, val, frame=-1, tag=None):
        k = self.ac(line, cyc, frame)
        self.ops.append((k, 'W %d %d' % (reg, val)))
        self.meta['checks'].append(dict(kind='W', line=line, cyc=cyc, frame=frame,
                                        reg=reg, val=val, tag=tag))

    def read(self, line, cyc, reg, frame=-1, tag=None):
        k = self.ac(line, cyc, frame)
        self.ops.append((k, 'R %d' % reg))
        self.meta['checks'].append(dict(kind='R', line=line, cyc=cyc, frame=frame,
                                        reg=reg, tag=tag))

    def trace_lines(self, l0, l1, frame=-1):
        self.trace = (self.ac(l0, 1, frame), self.ac(l1 + 1, 1, frame) - 1)
        self.meta['trace'] = [l0, l1, frame]

    def end_at(self, line, frame=-1):
        self.end = self.ac(line, 2, frame)

    def save(self, root):
        d = os.path.join(root, self.name)
        os.makedirs(d, exist_ok=True)
        ops = sorted(self.ops, key=lambda o: o[0])   # stable: keeps setup order
        ops.append((self.end, 'E 0 0'))
        with open(os.path.join(d, 'cpu.txt'), 'w') as f:
            for k, t in ops:
                f.write('%d %s\n' % (k, t))
        open(os.path.join(d, 'lp.txt'), 'w').close()
        with open(os.path.join(d, 'lockstep.cfg'), 'w') as f:
            f.write('%d %d %d %d %d %d 1\n' % (self.std['ntsc'], self.variant, self.crb, 3,
                                              self.trace[0], self.trace[1]))
        json.dump(self.meta, open(os.path.join(d, 'meta.json'), 'w'), indent=1)


COLORS = [(0x20, 14), (0x21, 6), (0x22, 2), (0x23, 3), (0x24, 4)]


def d1(n, ctrl=False, std=PAL, frame=-1, suffix=''):
    """D1: $D011 = $10 (or $13) written in cycle n of line 48."""
    val = 0x13 if ctrl else 0x10
    r = Run('D1%s_%s_n%02d%s' % ('c' if ctrl else '', 'ntsc' if std['ntsc'] else 'pal', n, suffix), std)
    r.mem('F', 0x41, 1)
    r.setup([(0x11, 0x00), (0x16, 0x08), (0x18, 0x18), (0x15, 0x00)] + COLORS)
    r.write(48, n, 0x11, val, frame=frame, tag='exp')
    r.meta.update(exp='D1', n=n, ctrl=ctrl, frame=frame)
    r.trace_lines(47, 49, frame)
    r.end_at(53 if ctrl else 50, frame)
    return r


D2_CASES = [
    # name, initial $D011, write line, write cycle, value
    ('up_l47_cm1', 0x0B, 47, -1, 0x1B),
    ('up_l47_c0', 0x0B, 47, 0, 0x1B),
    ('up_l48_c1', 0x0B, 48, 1, 0x1B),
    ('dn_l47_c0', 0x1B, 47, 0, 0x0B),
    ('dn_l48_c1', 0x1B, 48, 1, 0x0B),
    ('up_l48_c0', 0x0B, 48, 0, 0x1B),
    ('up_l49_c1', 0x0B, 49, 1, 0x1B),
]


def d2(case, std=PAL):
    """D2: DEN edge writes around lines 47 to 49 (cycle 0 = last cycle, -1 = the one before)."""
    name, init, line, cyc, val = case
    c = cyc if cyc > 0 else std['cpl'] + cyc
    r = Run('D2_%s' % name, std)
    r.mem('F', 0x41, 1)
    r.setup([(0x11, init), (0x16, 0x08), (0x18, 0x18), (0x15, 0x00)] + COLORS)
    r.write(line, c, 0x11, val, tag='exp')
    r.meta.update(exp='D2', case=name, wline=line, wcyc=c)
    r.trace_lines(47, 49)
    r.end_at(60)
    return r


def screen_a(r, d011=0x1B, d016=0x08):
    """Text screen, all pixels background: RAM 0, screen codes $40 at $0400."""
    r.mem('F', 0x00, 1)
    r.mem('V', 0x0400, 0x40)
    r.setup([(0x11, d011), (0x16, d016), (0x18, 0x18), (0x15, 0x00)] + COLORS)


def screen_b(r, d011=0x1B, d016=0x08, fill=0xFF, color=9):
    """Text screen, every byte = fill, color RAM = color."""
    r.mem('F', fill, color)
    r.setup([(0x11, d011), (0x16, d016), (0x18, 0x18), (0x15, 0x00)] + COLORS)


D6_CASES = [
    # name, screen, initial $D011, initial $D016, writes [(cycle offset, reg, value)]
    ('ref_d021', 'A', 0x1B, 0x08, [(0, 0x21, 7)]),
    ('ecm_set', 'A', 0x1B, 0x08, [(0, 0x11, 0x5B)]),
    ('ecm_clr', 'A', 0x5B, 0x08, [(0, 0x11, 0x1B)]),
    ('bmm_set', 'A', 0x1B, 0x08, [(0, 0x11, 0x3B)]),
    ('bmm_clr', 'A', 0x3B, 0x08, [(0, 0x11, 0x1B)]),
    ('mcm_set', 'B', 0x1B, 0x08, [(0, 0x16, 0x18)]),
    ('mcm_clr', 'B', 0x1B, 0x18, [(0, 0x16, 0x08)]),
    ('ecm_win', 'A', 0x1B, 0x08, [(0, 0x11, 0x5B), (6, 0x11, 0x1B)]),
]
D6_LINE, D6_W = 102, 30


def d6(case, variant):
    name, scr, d011, d016, writes = case
    r = Run('D6_%s_v%d' % (name, variant), variant=variant)
    if scr == 'A':
        screen_a(r, d011, d016)
    else:
        screen_b(r, d011, d016)
    for off, reg, val in writes:
        r.write(D6_LINE, D6_W + off, reg, val, tag='exp')
    r.meta.update(exp='D6', case=name, line=D6_LINE, W=D6_W)
    r.trace_lines(D6_LINE - 1, D6_LINE)
    r.end_at(D6_LINE + 1)
    return r


def d5_rom(variant):
    """D5: BMM 1 to 0 in cycle 30 of line 102 with the character base at $1000."""
    r = Run('D5_bmm_clr_rom_v%d' % variant, variant=variant)
    screen_a(r, 0x3B, 0x08)
    r.setup([(0x18, 0x14)])
    r.write(D6_LINE, D6_W, 0x11, 0x1B, tag='exp')
    r.meta.update(exp='D6', case='bmm_clr', line=D6_LINE, W=D6_W)
    r.trace_lines(D6_LINE - 1, D6_LINE)
    r.end_at(D6_LINE + 1)
    return r


def d8(xs):
    """D8: MCM 0 to 1, pattern %00110011, color RAM bit 3 set, XSCROLL xs."""
    r = Run('D8_mcm_pair_x%d' % xs)
    screen_b(r, 0x1B, 0x08 | xs, fill=0x33, color=9)
    r.write(D6_LINE, D6_W, 0x16, 0x18 | xs, tag='exp')
    r.meta.update(exp='D8', xs=xs, line=D6_LINE, W=D6_W)
    r.trace_lines(D6_LINE - 1, D6_LINE)
    r.end_at(D6_LINE + 1)
    return r


def d3(val):
    """D3: $D011 = $1B before, val written in the last cycle of line 50."""
    r = Run('D3_d011_%02X' % val)
    screen_a(r)
    r.write(50, 63, 0x11, val, tag='exp')
    r.meta.update(exp='D3', val=val)
    r.trace_lines(50, 52)
    r.end_at(53)
    return r


def d7(mode):
    """D7: ECM+MCM (mode 101) text, color RAM 6, pattern %01000000, hires sprite."""
    d011, d016 = {'101': (0x5B, 0x18), '000': (0x1B, 0x08)}[mode]
    r = Run('D7_mode%s' % mode)
    r.mem('F', 0x40, 6)
    r.mem('V', 0x1000, 0xFF)          # sprite 0 data ($07F8 = $40 -> $1000)
    r.setup([(0x11, d011), (0x16, d016), (0x18, 0x18)] + COLORS +
            [(0x00, 100), (0x01, 100), (0x10, 0), (0x1B, 0), (0x1C, 0), (0x1D, 0),
             (0x17, 0), (0x27, 1), (0x15, 1)])
    r.read(40, 10, 0x1F, tag='clear')
    r.read(140, 10, 0x1F, tag='exp')
    r.meta.update(exp='D7', mode=mode)
    r.end_at(141)
    return r


def d9(left_csel):
    """D9: side border kept open from line 249 on, idle byte $3FFF = $AA."""
    r = Run('D9_csel%d' % left_csel)
    screen_a(r)
    r.mem('P', 0x3FFF, 0xAA)
    for line in range(249, 257):
        if left_csel:
            r.write(line, 56, 0x16, 0x00)
            r.write(line, 60, 0x16, 0x08)
        else:
            r.write(line, 50, 0x16, 0x08)
            r.write(line, 56, 0x16, 0x00)
    r.meta.update(exp='D9', left_csel=left_csel)
    r.trace_lines(250, 256)
    r.end_at(257)
    return r


def d11(yscroll):
    """D11: bitmap mode, XSCROLL 3; screen code low nibble = column % 15 + 1."""
    r = Run('D11_y%d' % yscroll)
    r.mem('F', 0x00, 0)
    for i in range(1000):
        row, col = divmod(i, 40)
        r.mem('P', 0x0400 + i, ((row % 16) << 4) | (col % 15 + 1))
    r.setup([(0x11, 0x38 | yscroll), (0x16, 0x0B), (0x18, 0x18), (0x15, 0x00)] + COLORS)
    r.meta.update(exp='D11', yscroll=yscroll)
    r.trace_lines(50, 53, frame=0)
    r.end_at(54, frame=0)
    return r


def d10():
    """D10: one $D016 write in cycle k + 1 (k = 0 .. 62) of the k-th line from 60 on that is
    not a bad line (a CPU stalled by a bad line would delay the write); XSCROLL changes every line."""
    r = Run('D10_xscroll_sweep')
    r.mem('M', 5, 7)
    r.setup([(0x11, 0x1B), (0x16, 0x08), (0x18, 0x18), (0x15, 0x00)] + COLORS)
    lines = [ln for ln in range(60, 200) if ln % 8 != 3][:63]
    for k, line in enumerate(lines):
        r.write(line, k + 1, 0x16, 0x08 | ((line * 3) % 8), tag='exp')
    r.meta.update(exp='D10')
    r.end_at(lines[-1] + 2)
    return r


def d4_static():
    """D4 static: DEN = 1 from line 2 on, random memory, sprites; frame -1 and frame 0."""
    r = Run('D4_static')
    r.mem('M', 11, 13)
    regs = [(0x11, 0x1B), (0x16, 0x08), (0x18, 0x18)] + COLORS
    for i in range(8):
        regs += [(2 * i, 40 + 37 * i), (2 * i + 1, 45 + 29 * i), (0x27 + i, i + 1)]
    regs += [(0x10, 0x80), (0x1C, 0x0F), (0x1D, 0x11), (0x17, 0x22), (0x1B, 0x44), (0x15, 0xFF)]
    r.setup(regs)
    r.meta.update(exp='D4S')
    r.end_at(1, frame=1)
    return r


def all_runs():
    runs = []
    ns = [5, 10, 11, 12, 13, 14, 20, 30, 54, 55]
    runs += [d1(n) for n in ns]
    runs += [d1(n, ctrl=True) for n in ns]
    runs += [d1(n, std=NTSC) for n in (13, 30)]
    runs += [d1(13, frame=0, suffix='_f0')]
    runs += [d2(c) for c in D2_CASES]
    runs += [d6(c, v) for v in (2, 0) for c in D6_CASES]
    runs += [d5_rom(v) for v in (2, 0)]
    runs += [d3(0x0B), d3(0x03)]
    runs += [d7('101'), d7('000')]
    runs += [d9(1), d9(0)]
    runs += [d11(3), d11(0)]
    runs += [d8(0), d8(1)]
    runs += [d10()]
    runs += [d4_static()]
    return runs


def main():
    root = sys.argv[1]
    pref = sys.argv[2:]
    n = 0
    for r in all_runs():
        if pref and not any(r.name.startswith(p) for p in pref):
            continue
        r.save(root)
        n += 1
    print('%d run folders in %s' % (n, root))


if __name__ == '__main__':
    main()
