#!/usr/bin/env python3
"""Stimulus generator for the VIC-II lockstep bench (tb_lockstep.vhd).

Writes lockstep.cfg, cpu.txt, lp.txt and trials.json into a run folder.

Classes (one trial per frame unless noted):
  RESET   reset, then $D01A := $01 in the first frame after reset, without an
          acknowledge of $D019 first (--seed 2: with an acknowledge first).
  STATIC  a random register configuration is written in lines 2 and 3;
          no write afterwards. Mode bits ECM/BMM/MCM cycle through all 8
          combinations. Each configuration is held for --hold frames.
  SINGLE  a random configuration, then one register write at a random
          line and cycle between line 4 and line 1 of the next frame.
  DOUBLE  as SINGLE, but two writes to the same register 1 to 10 cycles
          apart: a bit toggled and toggled back; for $D012 and $D011 bit 7
          the compare line is moved away from the current line and back,
          with and without a $D019 acknowledge before or in between.
  SPLIT   a random configuration, then writes in every second line, only in
          the cycles given by --split-cycles (cycles in which the
          horizontal border or blanking is shown).
  RANDOM  random writes and reads at random cycles, light pen pulses.

Every trial frame starts with the restore block in lines 2 and 3: $D01A := 0,
all registers, reads of $D01E and $D01F, $D019 := $FF, $D01A := value.
"""
import argparse
import json
import os
import random

PAL = dict(cpl=63, lpf=312)
NTSC = dict(cpl=65, lpf=263)

# registers written by the restore block, in this order
REGS = list(range(0x00, 0x11)) + [0x11, 0x12, 0x15, 0x16, 0x17, 0x18, 0x1B, 0x1C, 0x1D] + \
       list(range(0x20, 0x2F))


def rand_config(rng, mode=None, sprites=True):
    c = {}
    for i in range(8):
        x = rng.choice([rng.randrange(0, 512), rng.randrange(0x180, 0x200),
                        rng.randrange(0, 0x30), rng.randrange(0x140, 0x180)])
        y = rng.choice([rng.randrange(0, 256), rng.randrange(0, 0x40), rng.randrange(0xE0, 0x100),
                        rng.randrange(0x30, 0xFA)])
        c[2 * i] = x & 0xFF
        c[2 * i + 1] = y
        c.setdefault(0x10, 0)
        if x & 0x100:
            c[0x10] |= 1 << i
    if mode is None:
        mode = rng.randrange(8)
    ecm, bmm, mcm = (mode >> 2) & 1, (mode >> 1) & 1, mode & 1
    den = 1 if rng.random() < 0.9 else 0
    rsel = rng.randrange(2)
    ys = rng.randrange(8)
    cmp = rng.randrange(0, 312)
    c[0x11] = ((cmp >> 8) << 7) | (ecm << 6) | (bmm << 5) | (den << 4) | (rsel << 3) | ys
    c[0x12] = cmp & 0xFF
    c[0x15] = rng.randrange(256) if sprites else 0
    c[0x16] = (rng.randrange(4) << 6) | (rng.randrange(2) << 5) | (mcm << 4) | \
              (rng.randrange(2) << 3) | rng.randrange(8)
    c[0x17] = rng.randrange(256)
    c[0x18] = rng.randrange(256)
    c[0x1A] = rng.choice([0x00, 0x01, 0x0F, rng.randrange(16)])
    c[0x1B] = rng.randrange(256)
    c[0x1C] = rng.randrange(256)
    c[0x1D] = rng.randrange(256)
    for r in range(0x20, 0x2F):
        c[r] = rng.randrange(256)
    return c


class Gen:
    def __init__(self, ntsc, seed):
        self.t = NTSC if ntsc else PAL
        self.cpl, self.lpf = self.t['cpl'], self.t['lpf']
        self.ops = []      # (abs, op, a, b)
        self.lp = []       # (abs, tick, len)
        self.trials = []
        self.rng = random.Random(seed)

    def k(self, frame, line, cyc):
        return (frame * self.lpf + line) * self.cpl + cyc - 1

    def w(self, k, reg, val):
        self.ops.append((k, 'W', reg, val & 0xFF))

    def r(self, k, reg):
        self.ops.append((k, 'R', reg, 0))

    def restore(self, frame, cfg, seed2=None):
        """Restore block in lines 2 and 3 of the frame. Returns the first free cycle."""
        k = self.k(frame, 2, 1)
        if seed2 is not None:
            self.ops.append((k, 'M', seed2[0], seed2[1]))
        self.w(k, 0x1A, 0); k += 1
        for reg in REGS:
            self.w(k, reg, cfg[reg]); k += 1
        self.r(k, 0x1E); k += 1
        self.r(k, 0x1F); k += 1
        self.w(k, 0x19, 0xFF); k += 1
        self.w(k, 0x1A, cfg[0x1A]); k += 1
        return k

    def end(self, frame):
        self.ops.append((self.k(frame, 2, 1) - 1, 'E', 0, 0))

    def mseed(self):
        return (self.rng.randrange(1, 2 ** 30), self.rng.randrange(1, 2 ** 30))

    def rand_pos(self):
        """Random (line offset, cycle) between line 4 of this frame and line 1 of the next."""
        lpf, cpl = self.lpf, self.cpl
        u = self.rng.random()
        if u < 0.4:
            line = self.rng.randrange(4, lpf + 2)
        else:
            focus = list(range(47, 57)) + list(range(246, 253)) + [4, 5, 6] + \
                    [lpf - 3, lpf - 2, lpf - 1, lpf, lpf + 1]
            line = self.rng.choice(focus)
        cyc = self.rng.randrange(1, cpl + 1)
        return line, cyc

    def target_value(self, reg, old, line):
        rng = self.rng
        if reg == 0x11:
            kind = rng.choice(['ECM', 'BMM', 'DEN', 'RSEL', 'B7', 'YS', 'RND'])
            bit = dict(ECM=6, BMM=5, DEN=4, RSEL=3, B7=7).get(kind)
            if bit is not None:
                return kind, old ^ (1 << bit)
            if kind == 'YS':
                return kind, (old & 0xF8) | rng.choice([v for v in range(8) if v != old & 7])
            return kind, rng.randrange(256)
        if reg == 0x16:
            kind = rng.choice(['MCM', 'CSEL', 'XS', 'RND'])
            if kind == 'MCM':
                return kind, old ^ 0x10
            if kind == 'CSEL':
                return kind, old ^ 0x08
            if kind == 'XS':
                return kind, (old & 0xF8) | rng.choice([v for v in range(8) if v != old & 7])
            return kind, rng.randrange(256)
        if reg == 0x12:
            kind = rng.choice(['LINE', 'LINE+1', 'LINE-1', 'RND'])
            ln = line % self.lpf
            v = dict(LINE=ln, **{'LINE+1': ln + 1, 'LINE-1': ln - 1}).get(kind, rng.randrange(256))
            return kind, v & 0xFF
        if reg == 0x19:
            return 'ACK', rng.choice([0xFF, 0x01, rng.randrange(256)])
        return 'RND', rng.randrange(256)

    def pick_reg(self):
        rng = self.rng
        u = rng.random()
        if u < 0.30:
            return 0x11
        if u < 0.50:
            return 0x16
        if u < 0.58:
            return 0x12
        if u < 0.64:
            return 0x18
        if u < 0.68:
            return 0x19
        if u < 0.72:
            return 0x1A
        if u < 0.86:
            return rng.choice(list(range(0x00, 0x11)) + [0x15, 0x17, 0x1B, 0x1C, 0x1D])
        return rng.randrange(0x20, 0x2F)


MODE_ITEMS = [('ECM', 0x11, 6), ('BMM', 0x11, 5), ('MCM', 0x16, 4), ('CSEL', 0x16, 3), ('XS', 0x16, None)]
EDGE_ITEMS = [('DEN', 4), ('RSEL', 3), ('YS', None)]


def dense_frames(g, args):
    """DENSE: per frame one top trial (lines 47..56), one mode-bit trial every 4 lines
    from line 60 to line 240 (stratified over item, direction, cycle and bad line /
    other line), one bottom trial (lines 246..252)."""
    rng, cpl = g.rng, g.cpl
    cnt = {}
    top_cnt = {}
    bot_cnt = {}
    den48 = []
    if args.den48:
        a, b = [int(x) for x in args.den48.split(',')]
        den48 = list(range(a, b + 1))
    for frame in range(args.trials):
        cfg = rand_config(rng)
        cfg[0x11] |= 0x10                                  # DEN on
        top = None
        if den48 and frame % 2 == 0:
            c = den48[(frame // 2) % len(den48)]
            cfg[0x11] &= 0xE8                              # DEN off, YSCROLL 0
            top = ('DEN48', 48, c)
        k0 = g.restore(frame, cfg, g.mseed())
        ys = cfg[0x11] & 7
        if top:
            v = cfg[0x11] | 0x10
            g.w(g.k(frame, 48, top[2]), 0x11, v)
            g.trials.append(dict(cls='DENSE', sub='DEN48', frame=frame, reg=0x11, kind='DEN48',
                                 old=cfg[0x11], new=v, line=48, cyc=top[2], kw=g.k(frame, 48, top[2]),
                                 k0=k0, k1=g.k(frame, 59, 1)))
            cfg[0x11] = v
        else:
            # top trial: DEN, RSEL or YSCROLL in lines 47..56, restore two lines later
            best = None
            for _ in range(40):
                it = rng.choice(EDGE_ITEMS)
                line = rng.randrange(47, 57)
                cyc = rng.randrange(1, cpl + 1)
                key = (it[0], line, cyc)
                if best is None or top_cnt.get(key, 0) < top_cnt.get(best[3], 0):
                    best = (it, line, cyc, key)
            it, line, cyc, key = best
            top_cnt[key] = top_cnt.get(key, 0) + 1
            old = cfg[0x11]
            new = old ^ (1 << it[1]) if it[1] is not None else \
                (old & 0xF8) | rng.choice([v for v in range(8) if v != old & 7])
            kw = g.k(frame, line, cyc)
            g.w(kw, 0x11, new)
            g.w(g.k(frame, line + 2, rng.randrange(1, cpl + 1)), 0x11, old)
            g.trials.append(dict(cls='DENSE', sub='TOP', frame=frame, reg=0x11, kind=it[0], old=old,
                                 new=new, line=line, cyc=cyc, kw=kw, k0=k0, k1=g.k(frame, 59, 1)))
        # mode-bit trials every 4 lines, k = ys (mod 4): bad lines and other lines alternate
        kstart = 60 + ((ys - 60) % 4)
        for kline in range(kstart, 241, 4):
            lt = 'BAD' if (kline & 7) == ys else 'OTHER'
            best = None
            for _ in range(60):
                it = rng.choice(MODE_ITEMS)
                reg = it[1]
                old = cfg[reg]
                if it[2] is not None:
                    d = 'UP' if not (old >> it[2]) & 1 else 'DOWN'
                    new = old ^ (1 << it[2])
                else:
                    xs = rng.choice([v for v in range(8) if v != old & 7])
                    d = 'UP' if xs > old & 7 else 'DOWN'
                    new = (old & 0xF8) | xs
                cyc = rng.randrange(1, cpl + 1)
                key = (it[0], d, lt, cyc)
                if best is None or cnt.get(key, 0) < cnt.get(best[0], 0):
                    best = (key, reg, old, new, cyc, it[0])
            key, reg, old, new, cyc, name = best
            cnt[key] = cnt.get(key, 0) + 1
            kw = g.k(frame, kline, cyc)
            rl = kline + rng.choice([1, 2])
            g.w(kw, reg, new)
            g.w(g.k(frame, rl, rng.randrange(1, cpl + 1)), reg, old)
            g.trials.append(dict(cls='DENSE', sub='MODE', frame=frame, reg=reg, kind=name, dir=key[1],
                                 lt=lt, old=old, new=new, line=kline, cyc=cyc, kw=kw,
                                 k0=g.k(frame, kline, 1), ks=g.k(frame, kline, 1),
                                 k1=g.k(frame, kline + 4, 1)))
        # bottom trial: DEN, RSEL or YSCROLL in lines 246..252
        best = None
        for _ in range(40):
            it = rng.choice(EDGE_ITEMS)
            line = rng.randrange(246, 253)
            cyc = rng.randrange(1, cpl + 1)
            key = (it[0], line, cyc)
            if best is None or bot_cnt.get(key, 0) < bot_cnt.get(best[3], 0):
                best = (it, line, cyc, key)
        it, line, cyc, key = best
        bot_cnt[key] = bot_cnt.get(key, 0) + 1
        old = cfg[0x11]
        new = old ^ (1 << it[1]) if it[1] is not None else \
            (old & 0xF8) | rng.choice([v for v in range(8) if v != old & 7])
        kw = g.k(frame, line, cyc)
        g.w(kw, 0x11, new)
        g.w(g.k(frame, line + 2, rng.randrange(1, cpl + 1)), 0x11, old)
        g.trials.append(dict(cls='DENSE', sub='BOTTOM', frame=frame, reg=0x11, kind=it[0], old=old,
                             new=new, line=line, cyc=cyc, kw=kw, k0=g.k(frame, 244, 1),
                             ks=g.k(frame, 244, 1), k1=g.k(frame + 1, 2, 1)))


def irq_frames(g, args):
    """IRQD: one raster IRQ trial every 4 lines from line 4. Line k-1: compare := init,
    $D019 := $FF. Line k: two writes d cycles apart that move the compare value away
    from line k and back (init = k) or onto line k and away (init = other line), with
    no acknowledge, an acknowledge just before the first write or one in between.
    Line k+2, cycle 2: $D019 := $FF."""
    rng, cpl, lpf = g.rng, g.cpl, g.lpf
    combos = [(reg, order, ack, d) for reg in ('D012', 'D011B7') for order in ('AWAY_BACK', 'ONTO_AWAY')
              for ack in ('none', 'before', 'between') for d in range(1, 11)]
    ci = 0
    rng.shuffle(combos)
    for frame in range(args.trials):
        cfg = rand_config(rng)
        cfg[0x1A] = 0x01
        cfg[0x12] = 0xFF if g.lpf == 312 else 0x07     # compare at line 0x1FF / 0x107: never reached
        cfg[0x11] |= 0x80
        k0 = g.restore(frame, cfg, g.mseed())
        for kline in range(6, lpf - 4, 4):
            reg, order, ack, d = combos[ci % len(combos)]
            ci += 1
            cyc = rng.randrange(2, cpl - d + 1) if ack != 'none' else rng.randrange(1, cpl - d + 1)
            base11 = cfg[0x11] & 0x7F
            def cmpw(k, line):
                g.w(k, 0x12, line & 0xFF)
                g.w(k + 1, 0x11, base11 | ((line >> 8) << 7))
            if reg == 'D012':
                cands = [kline + o for o in (9, 40, -9, -40, 3, -3)
                         if 0 <= kline + o < lpf and (kline + o) >> 8 == kline >> 8]
                other = rng.choice(cands)
                if order == 'AWAY_BACK':
                    init, v1, v2 = kline, other, kline
                else:
                    init, v1, v2 = other, kline, other
                cmpw(g.k(frame, kline - 1, 2), init)
                g.w(g.k(frame, kline - 1, 5), 0x19, 0xFF)
                w1 = (0x12, v1 & 0xFF)
                w2 = (0x12, v2 & 0xFF)
            else:
                # bit 8 of the compare value: line k and line k ^ 256 (if it exists, else k + 256)
                hi = kline ^ 0x100
                if order == 'AWAY_BACK':
                    init, v1, v2 = kline, hi, kline
                else:
                    init, v1, v2 = hi, kline, hi
                cmpw(g.k(frame, kline - 1, 2), init)
                g.w(g.k(frame, kline - 1, 5), 0x19, 0xFF)
                w1 = (0x11, base11 | ((v1 >> 8) << 7))
                w2 = (0x11, base11 | ((v2 >> 8) << 7))
            kw = g.k(frame, kline, cyc)
            if ack == 'before':
                g.w(kw - 1, 0x19, 0xFF)
            g.w(kw, *w1)
            if ack == 'between':
                if d >= 2:
                    g.w(kw + 1, 0x19, 0xFF)
                else:
                    ack = 'none'
            g.w(kw + d, *w2)
            g.w(g.k(frame, kline + 2, 2), 0x19, 0xFF)
            g.trials.append(dict(cls='IRQD', frame=frame, reg=0x12 if reg == 'D012' else 0x11, kind=reg,
                                 order=order, ack=ack, delta=d, init=init, new=v1, back=v2, line=kline,
                                 cyc=cyc, kw=kw, k0=g.k(frame, kline - 1, 1), ks=g.k(frame, kline - 1, 1),
                                 k1=g.k(frame, kline + 3, 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cls', choices=['RESET', 'STATIC', 'SINGLE', 'DOUBLE', 'SPLIT', 'RANDOM', 'DENSE',
                                    'IRQD'])
    ap.add_argument('out')
    ap.add_argument('--ntsc', type=int, default=0)
    ap.add_argument('--variant', type=int, default=2)
    ap.add_argument('--crb', type=int, default=1)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--trials', type=int, default=10)
    ap.add_argument('--hold', type=int, default=2, help='STATIC: frames per configuration')
    ap.add_argument('--split-cycles', default='', help='SPLIT: comma separated cycle list')
    ap.add_argument('--trace', default='-1,-1', help='cycle window of the trace: <from>,<to>')
    ap.add_argument('--csel', type=int, default=-1, help='STATIC: force CSEL to 0 or 1')
    ap.add_argument('--set', default='', help='STATIC: register overrides <reg hex>=<value hex>,...')
    ap.add_argument('--mode', type=int, default=-1, help='STATIC: fixed ECM/BMM/MCM mode 0..7')
    ap.add_argument('--den48', default='', help='DENSE: first,last cycle of the DEN 0->1 writes in line 48')
    args = ap.parse_args()

    g = Gen(args.ntsc, args.seed)
    os.makedirs(args.out, exist_ok=True)
    rng = g.rng
    frame = 0
    if args.cls == 'RESET':
        # no restore: $D01A := 1 in line 3 of the first frame after reset (frame -1, the
        # bench synchronizes in its line 2), optionally after an acknowledge; ack in frame 1
        if args.seed == 2:
            g.w(g.k(-1, 3, 5), 0x19, 0xFF)
        g.w(g.k(-1, 3, 10), 0x1A, 0x01)
        g.w(g.k(1, 2, 10), 0x19, 0xFF)
        g.trials.append(dict(cls='RESET', frame=-1, ks=g.k(-1, 3, 1), k0=g.k(-1, 3, 10),
                             k1=g.k(2, 2, 1), ack_first=args.seed == 2))
        frame = 2
    elif args.cls == 'STATIC':
        for t in range(args.trials):
            cfg = rand_config(rng, mode=t % 8 if args.mode < 0 else args.mode)
            for kv in [x for x in args.set.split(',') if x]:
                kk, vv = kv.split('=')
                cfg[int(kk, 16)] = int(vv, 16)
            if args.csel >= 0:
                cfg[0x16] = (cfg[0x16] & 0xF7) | (args.csel << 3)
            k0 = g.restore(frame, cfg, g.mseed())
            g.trials.append(dict(cls='STATIC', frame=frame, cfg=cfg, k0=k0,
                                 k1=g.k(frame + args.hold, 2, 1)))
            frame += args.hold
    elif args.cls in ('SINGLE', 'DOUBLE'):
        for t in range(args.trials):
            cfg = rand_config(rng)
            reg = g.pick_reg() if args.cls == 'SINGLE' else \
                rng.choice([0x11, 0x11, 0x16, 0x16, 0x12, 0x12, 0x18, 0x15, 0x17, 0x1D, 0x1C, 0x1B])
            line, cyc = g.rand_pos()
            if args.cls == 'DOUBLE' and reg in (0x12, 0x11) and rng.random() < 0.7:
                # compare line = the write line; move it away and back
                ln = line % g.lpf
                cmp_old = ln
                cfg[0x12] = cmp_old & 0xFF
                cfg[0x11] = (cfg[0x11] & 0x7F) | ((cmp_old >> 8) << 7)
            k0 = g.restore(frame, cfg, g.mseed())
            kw = g.k(frame, line, cyc)
            old = cfg.get(reg, 0)
            tr = dict(cls=args.cls, frame=frame, cfg=cfg, reg=reg, old=old, line=line % g.lpf,
                      cyc=cyc, k0=k0, kw=kw, k1=g.k(frame + 1, 2, 1))
            if args.cls == 'SINGLE':
                kind, val = g.target_value(reg, old, line)
                g.w(kw, reg, val)
                tr.update(kind=kind, new=val)
            else:
                d = rng.randrange(1, 11)
                ack = rng.choice(['none', 'before', 'between'])
                if reg == 0x12:
                    v1 = (old + rng.choice([1, -1, 2, 7, 100])) & 0xFF
                    v2 = old
                    kind = 'CMP_AWAY_BACK'
                elif reg == 0x11:
                    if rng.random() < 0.5:
                        v1, kind = old ^ 0x80, 'B7_AWAY_BACK'
                    else:
                        bit = rng.choice([6, 5, 4, 3])
                        v1, kind = old ^ (1 << bit), 'BIT%d_TOGGLE' % bit
                    v2 = old
                elif reg == 0x16:
                    bit = rng.choice([4, 3, 0, 1, 2])
                    v1, v2, kind = old ^ (1 << bit), old, 'BIT%d_TOGGLE' % bit
                else:
                    bit = rng.randrange(8)
                    v1, v2, kind = old ^ (1 << bit), old, 'BIT%d_TOGGLE' % bit
                if ack == 'before':
                    g.w(kw - 1, 0x19, 0xFF)
                g.w(kw, reg, v1)
                if ack == 'between' and d >= 2:
                    g.w(kw + 1, 0x19, 0xFF)
                elif ack == 'between':
                    ack = 'none'
                g.w(kw + d, reg, v2)
                tr.update(kind=kind, new=v1, back=v2, delta=d, ack=ack)
            g.trials.append(tr)
            frame += 1
    elif args.cls == 'DENSE':
        dense_frames(g, args)
        frame = args.trials
    elif args.cls == 'IRQD':
        irq_frames(g, args)
        frame = args.trials
    elif args.cls == 'SPLIT':
        cyc_list = [int(x) for x in args.split_cycles.split(',') if x]
        regs = [0x11, 0x16, 0x18, 0x12, 0x19, 0x1A] + list(range(0x20, 0x2F)) + \
               list(range(0x00, 0x11)) + [0x15, 0x17, 0x1B, 0x1C, 0x1D]
        for t in range(args.trials):
            cfg = rand_config(rng)
            k0 = g.restore(frame, cfg, g.mseed())
            writes = []
            for line in range(5, g.lpf + 2, 2):
                cyc = rng.choice(cyc_list)
                reg = rng.choice(regs[:6] * 3 + regs[6:])
                val = rng.randrange(256)
                if reg == 0x11 and rng.random() < 0.8:
                    val = (val & 0x7F) | (cfg[0x11] & 0x80)     # keep the compare line high bit mostly
                kw = g.k(frame, line, cyc)
                g.w(kw, reg, val)
                writes.append((line % g.lpf, cyc, reg, val))
            g.trials.append(dict(cls='SPLIT', frame=frame, cfg=cfg, k0=k0, writes=writes,
                                 k1=g.k(frame + 1, 2, 1)))
            frame += 1
    elif args.cls == 'RANDOM':
        for t in range(args.trials):
            cfg = rand_config(rng)
            k0 = g.restore(frame, cfg, g.mseed())
            k = k0 + 5
            kend = g.k(frame + 1, 2, 1) - 2
            n = 0
            while True:
                k += rng.randrange(4, 40)
                if k >= kend:
                    break
                if rng.random() < 0.25:
                    g.r(k, rng.choice([0x11, 0x12, 0x19, 0x1E, 0x1F, 0x13, 0x14, 0x16, 0x18, 0x1A,
                                       rng.randrange(0x40)]))
                else:
                    reg = g.pick_reg()
                    g.w(k, reg, rng.randrange(256))
                n += 1
            for _ in range(rng.randrange(1, 5)):
                kl = rng.randrange(k0 + 5, kend)
                g.lp.append((kl, rng.randrange(32), rng.randrange(1, 4000)))
            g.trials.append(dict(cls='RANDOM', frame=frame, cfg=cfg, k0=k0, k1=g.k(frame + 1, 2, 1),
                                 nops=n))
            frame += 1
    g.end(frame)
    g.ops.sort(key=lambda o: o[0])
    g.lp.sort()
    tr0, tr1 = args.trace.split(',')
    with open(os.path.join(args.out, 'lockstep.cfg'), 'w') as f:
        f.write('%d %d %d %d %s %s\n' % (args.ntsc, args.variant, args.crb, frame + 1, tr0, tr1))
    with open(os.path.join(args.out, 'cpu.txt'), 'w') as f:
        for k, op, a, b in g.ops:
            f.write('%d %s %d %d\n' % (k, op, a, b) if op != 'R' else '%d R %d\n' % (k, a))
    with open(os.path.join(args.out, 'lp.txt'), 'w') as f:
        for k, t, n in g.lp:
            f.write('%d %d %d\n' % (k, t, n))
    with open(os.path.join(args.out, 'trials.json'), 'w') as f:
        json.dump(dict(cls=args.cls, ntsc=args.ntsc, variant=args.variant, crb=args.crb,
                       seed=args.seed, cpl=g.cpl, lpf=g.lpf, frames=frame,
                       trials=g.trials), f)
    print('%s: %d trials, %d frames, %d ops' % (args.out, len(g.trials), frame, len(g.ops)))


if __name__ == '__main__':
    main()
