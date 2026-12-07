#!/usr/bin/env python3
"""Per-write attribution for runs with many writes (DENSE, SPLIT, RANDOM).

Usage: perwrite.py <run_dir> [<run_dir> ...] [--regs 11,16] [--first-line A --last-line B]

Every difference record (first differing tick of a raster line) is assigned
to the latest executed register write before it, if that write lies at most
--window cycles back (default: 3 lines). Each write is classified by the
register bits it changed (relative to the previous value of the register),
the direction (UP: bit set, DOWN: bit cleared, XS: XSCROLL changed), whether
its line is a bad line, and its executed cycle. The output lists, per class,
the executed cycles with and without a difference and the outputs involved.
"""
import json
import os
import sys
from collections import defaultdict

BITS = ['ba', 'ba_dma', 'vicAddr', 'addrValid', 'do', 'irq_n', 'colorIndex', 'hSync', 'vSync',
        'turbo_state', 'vicRefresh', 'debugX', 'debugY']
NAMES = {0x11: {7: 'RC8', 6: 'ECM', 5: 'BMM', 4: 'DEN', 3: 'RSEL'},
         0x16: {4: 'MCM', 3: 'CSEL'}}


def names(mask):
    return '+'.join(b for i, b in enumerate(BITS) if mask >> i & 1)


def classify(reg, old, new):
    out = []
    if reg in NAMES:
        for b, n in NAMES[reg].items():
            if (old ^ new) >> b & 1:
                out.append((n, 'UP' if new >> b & 1 else 'DOWN'))
    if reg == 0x11 and (old ^ new) & 7:
        out.append(('YS', 'CHG'))
    if reg == 0x16 and (old ^ new) & 7:
        out.append(('XS', 'CHG'))
    if reg not in NAMES and old != new:
        out.append(('REG%02X' % reg, 'CHG'))
    return out


def main():
    args = sys.argv[1:]
    regs = None
    window = None
    l0, l1 = 0, 999
    if '--regs' in args:
        i = args.index('--regs'); regs = [int(x, 16) for x in args[i + 1].split(',')]; del args[i:i + 2]
    if '--window' in args:
        i = args.index('--window'); window = int(args[i + 1]); del args[i:i + 2]
    if '--first-line' in args:
        i = args.index('--first-line'); l0 = int(args[i + 1]); del args[i:i + 2]
    if '--last-line' in args:
        i = args.index('--last-line'); l1 = int(args[i + 1]); del args[i:i + 2]
    stats = defaultdict(lambda: dict(n=0, cyc_diff=defaultdict(int), cyc_all=defaultdict(int), mask=0,
                                     px=[], ticks=[], ex=None))
    for run in args:
        meta = json.load(open(os.path.join(run, 'trials.json')))
        cpl, lpf = meta['cpl'], meta['lpf']
        win = window if window is not None else 3 * cpl
        xs = []
        fdone = 0
        for ln in open(os.path.join(run, 'log.txt')):
            p = ln.split()
            if p and p[0] == 'X' and p[5] == 'W':
                xs.append((int(p[1]), int(p[3]), int(p[4]), int(p[6]), int(p[7])))
            elif p and p[0] == 'F':
                fdone = int(p[1])
        limit = (fdone * lpf) * cpl
        ds = []
        for ln in open(os.path.join(run, 'diff.txt')):
            p = ln.split()
            if p and p[0] == 'D' and int(p[2]) >= 0:
                k = (int(p[1]) * lpf + int(p[2])) * cpl + int(p[3]) - 1
                ds.append((k, int(p[6], 16), int(p[7]), int(p[8]), int(p[2]), int(p[3]), int(p[4])))
        # register values before each write
        val = {}
        writes = []
        for k, line, cyc, reg, v in xs:
            old = val.get(reg)
            val[reg] = v
            if old is None or k >= limit:
                continue
            ys = val.get(0x11, 0) & 7
            bad = 48 <= line <= 247 and (line & 7) == ys
            writes.append(dict(k=k, line=line, cyc=cyc, reg=reg, old=old, new=v, bad=bad, d=[]))
        wi = 0
        for d in ds:
            if d[0] >= limit:
                continue
            while wi + 1 < len(writes) and writes[wi + 1]['k'] < d[0]:
                wi += 1
            if writes and writes[wi]['k'] < d[0] and d[0] - writes[wi]['k'] <= win:
                writes[wi]['d'].append(d)
        for w in writes:
            if regs and w['reg'] not in regs:
                continue
            if not (l0 <= w['line'] <= l1):
                continue
            for kind, direc in classify(w['reg'], w['old'], w['new']):
                key = (kind, direc, 'BAD' if w['bad'] else 'OTHER')
                s = stats[key]
                s['n'] += 1
                s['cyc_all'][w['cyc']] += 1
                if w['d']:
                    s['cyc_diff'][w['cyc']] += 1
                    m = 0
                    for d in w['d']:
                        m |= d[1]
                    s['mask'] |= m
                    s['px'].append(sum(d[3] for d in w['d']))
                    s['ticks'].append(sum(d[2] for d in w['d']))
                    if s['ex'] is None:
                        s['ex'] = (run, w['line'], w['cyc'], hex(w['old']), hex(w['new']),
                                   w['d'][0][4], w['d'][0][5], w['d'][0][6])
    print('kind dir linetype | writes | with diff | outputs | px min..max | exec cycles with diff | '
          'exec cycles without diff')
    for key in sorted(stats):
        s = stats[key]
        nd = sum(s['cyc_diff'].values())
        wd = sorted(s['cyc_diff'])
        wo = sorted(c for c in s['cyc_all'] if c not in s['cyc_diff'])
        print('%s %s %s | %d | %d | %s | %s | %s | %s | example %s' % (
            key[0], key[1], key[2], s['n'], nd, names(s['mask']) or '-',
            '%d..%d' % (min(s['px']), max(s['px'])) if s['px'] else '-',
            compress(wd), compress(wo), s['ex']))


def compress(cs):
    out = []
    for c in cs:
        if out and c == out[-1][1] + 1:
            out[-1][1] = c
        else:
            out.append([c, c])
    return ','.join('%d' % a if a == b else '%d-%d' % (a, b) for a, b in out) or '-'


if __name__ == '__main__':
    main()
