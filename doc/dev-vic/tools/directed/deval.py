#!/usr/bin/env python3
"""Evaluate the directed VIC-II runs and print one result line per run.

Usage: deval.py <runs_dir> [--sides NAME_A,NAME_B] [prefix ...]

Side A and side B are the two VIC versions of the build that ran the folder.
"""
import json
import os
import sys

GT = 15    # trace sample (tick) that shows the address of the g-access


def load_trace(d):
    rows = []
    p = os.path.join(d, 'trace.txt')
    if not os.path.exists(p):
        return rows
    for ln in open(p):
        parts = ln.rstrip('\n').split(' | ')
        if len(parts) != 3:
            continue
        com = parts[0].split()
        r = {'k': int(com[0])}
        for kv in com[1:]:
            k, v = kv.split('=')
            r[k] = v
        r['L'] = int(r['L']); r['C'] = int(r['C']); r['t'] = int(r['t'])
        for side, txt in zip('AB', parts[1:]):
            s = {}
            for kv in txt.split():
                k, v = kv.split('=')
                s[k] = v
            r[side] = s
        rows.append(r)
    return rows


def load_ba(d):
    ba = {}
    p = os.path.join(d, 'ba.txt')
    if os.path.exists(p):
        for ln in open(p):
            f = ln.split()
            ba[(int(f[1]), int(f[2]))] = (int(f[3]), int(f[4]), int(f[5]), int(f[6]))
    return ba


def load_log(d):
    xs = []
    p = os.path.join(d, 'log.txt')
    if os.path.exists(p):
        for ln in open(p):
            f = ln.split()
            if f and f[0] == 'X':
                xs.append(f)
    return xs


def load_diff(d):
    out = []
    p = os.path.join(d, 'diff.txt')
    if os.path.exists(p):
        for ln in open(p):
            f = ln.split()
            if f and f[0] == 'D':
                out.append(dict(frame=int(f[1]), line=int(f[2]), fc=int(f[3]), ft=int(f[4]),
                                fm=int(f[5], 16), m=int(f[6], 16), nt=int(f[7]), np=int(f[8])))
    return out


def check_writes(meta, xs):
    """Every requested access must have run in the requested line and cycle."""
    bad = []
    for c in meta['checks']:
        hit = [x for x in xs if int(x[2]) == c['frame'] and int(x[3]) == c['line'] and
               int(x[4]) == c['cyc'] and x[5] == c['kind'] and int(x[6]) == c['reg']]
        if not hit:
            bad.append('%s%d@%d.%d' % (c['kind'], c['reg'], c['line'], c['cyc']))
    return 'ok' if not bad else 'MISSING ' + ','.join(bad)


def line_rows(rows, line):
    return [r for r in rows if r['L'] == line]


def at(rows, line, cyc, t):
    for r in rows:
        if r['L'] == line and r['C'] == cyc and r['t'] == t:
            return r
    return None


def first_dispg(rows, line, side):
    """First cycle 16..56 whose g-access (sample tick GT) is not the idle address."""
    for c in range(16, 57):
        r = at(rows, line, c, GT)
        if r and r[side]['a'] not in ('3FFF', '39FF'):
            return c
    return None


def first_idle_fall(rows, line, side):
    for r in line_rows(rows, line):
        if r[side]['idle'] == '0':
            return '%d.%d' % (r['C'], r['t'])
    return '-'


def ev_d1(d, meta, rows, ba, sides):
    out = []
    for i, side in enumerate('AB'):
        b = ba.get((meta['frame'], 48))
        ba1, nba = '-', 0
        if b:
            f1, nba = (b[0], b[1]) if i == 0 else (b[2], b[3])
            ba1 = f1 if nba else '-'
        r15 = at(rows, 48, 15, 3)
        cpl = meta['cpl']
        rl = at(rows, 48, cpl, 31)
        g = first_dispg(rows, 48, side)
        out.append('%s: BA1=%s nBA=%d g1=%s rc@c15=%s VCend=%s idle0=%s' % (
            sides[i], ba1, nba, g if g else '-', r15[side]['rc'] if r15 else '?',
            rl[side]['vc'] if rl else '?', first_idle_fall(rows, 48, side)))
    if meta['ctrl']:
        diffs = []
        for (fr, ln), b in sorted(ba.items()):
            if fr == meta['frame'] and 47 <= ln <= 52 and (b[0], b[1]) != (b[2], b[3]):
                diffs.append(ln)
        bal = ['%d:%d/%d' % (ln, b[1], b[3]) for (fr, ln), b in sorted(ba.items())
               if fr == meta['frame'] and 47 <= ln <= 52]
        return 'BA lines A/B %s; BA differs in lines %s' % (' '.join(bal) or 'none', diffs or 'none')
    return ' | '.join(out)


def ev_d2(d, meta, rows, ba, sides):
    out = []
    for i, side in enumerate('AB'):
        bl = [ln for (fr, ln), b in sorted(ba.items())
              if fr == -1 and 50 <= ln <= 59 and (b[1] if i == 0 else b[3]) >= 40]
        r = at(rows, 49, meta['cpl'], 31)
        out.append('%s: badlines=%s ren@49end=%s' % (sides[i], bl or 'none', r[side]['ren'] if r else '?'))
    return ' | '.join(out)


def pscale(r, W):
    return (r['C'] - W) * 8 + (r['t'] - 23) // 4


def ev_d6(d, meta, rows, ba, sides):
    line, W = meta['line'], meta['W']
    ref = {(r['C'], r['t']): r for r in line_rows(rows, line - 1)}
    out = []
    for i, side in enumerate('AB'):
        first = None
        seq = []
        for r in line_rows(rows, line):
            if r['C'] < W - 1:
                continue
            q = ref.get((r['C'], r['t']))
            if q and q[side]['col'] != r[side]['col'] and first is None:
                first = pscale(r, W)
            p = pscale(r, W)
            if -2 <= p <= 12:
                seq.append(r[side]['col'])
        s = '%s: first p%s seq(p-2..12)=%s' % (sides[i], first, ''.join(seq))
        if meta['case'] == 'ecm_win':
            ps = [pscale(r, W) for r in line_rows(rows, line) if r[side]['col'] == '2']
            s += ' n$D022=%d p%s..p%s' % (len(ps), min(ps) if ps else '-', max(ps) if ps else '-')
        if meta['case'] in ('ecm_set', 'ecm_clr', 'bmm_set', 'bmm_clr'):
            ga = []
            for c in (W, W + 1, W + 2, W + 3):
                q = at(rows, line - 1, c, GT)
                r = at(rows, line, c, GT)
                ga.append('c%d=%s(%s)' % (c, r[side]['a'] if r else '?', q[side]['a'] if q else '?'))
            s += ' g ' + ' '.join(ga)
        out.append(s)
    return ' | '.join(out)


def ev_d8(d, meta, rows, ba, sides):
    line, W = meta['line'], meta['W']
    ref = {(r['C'], r['t']): r for r in line_rows(rows, line - 1)}
    out = []
    for i, side in enumerate('AB'):
        cps, cols, rcols = [], [], []
        for r in line_rows(rows, line):
            p = pscale(r, W)
            if -2 <= p <= 16:
                q = ref.get((r['C'], r['t']))
                cps.append(r[side]['cp'])
                cols.append(r[side]['col'])
                rcols.append(q[side]['col'] if q else '?')
        out.append('%s: col p-2..16=%s (line before %s) cp=%s' % (
            sides[i], ''.join(cols), ''.join(rcols), ''.join(cps)))
    return ' | '.join(out)


def ev_d3(d, meta, rows, ba, sides):
    out = []
    for i, side in enumerate('AB'):
        tb51 = [r for r in line_rows(rows, 51) if r[side]['tb'] == '0']
        mb52 = [r for r in line_rows(rows, 52) if r[side]['mb'] == '0']
        out.append('%s: L51 tb=0 samples=%d%s L52 mb=0 samples=%d%s' % (
            sides[i], len(tb51), (' from c%d.%d' % (tb51[0]['C'], tb51[0]['t'])) if tb51 else '',
            len(mb52), (' c%d.%d..c%d.%d' % (mb52[0]['C'], mb52[0]['t'], mb52[-1]['C'], mb52[-1]['t'])) if mb52 else ''))
    return ' | '.join(out)


def ev_d7(d, meta, xs, sides):
    vals = [x for x in xs if x[5] == 'R' and int(x[6]) == 31]
    s = []
    for x in vals:
        s.append('L%s: %s=$%02X %s=$%02X' % (x[3], sides[0], int(x[7]), sides[1], int(x[8])))
    return '; '.join(s)


def ev_d9(d, meta, rows, ba, sides):
    ref = {(r['C'], r['t']): r for r in line_rows(rows, 250)}
    out = []
    for i, side in enumerate('AB'):
        per = []
        for line in range(251, 256):
            dif = [r for r in line_rows(rows, line)
                   if ref.get((r['C'], r['t'])) and ref[(r['C'], r['t'])][side]['col'] != r[side]['col']]
            if dif:
                per.append('%d:%d(c%d.%d..c%d.%d)' % (line, len(dif), dif[0]['C'], dif[0]['t'],
                                                      dif[-1]['C'], dif[-1]['t']))
            else:
                per.append('%d:0' % line)
        out.append('%s: px differing from line 250 %s' % (sides[i], ' '.join(per)))
    return ' | '.join(out)


def ev_d11(d, meta, rows, ba, sides):
    out = []
    for i, side in enumerate('AB'):
        per = []
        for line in (51, 52):
            lr = line_rows(rows, line)
            seq, start, prev = [], None, None
            for r in lr:
                if (start is None and prev == 'E' and r[side]['col'] != 'E' and
                        12 <= r['C'] <= 24):
                    start = r
                prev = r[side]['col']
                if start is not None:
                    seq.append(r[side]['col'])
                    if len(seq) >= 14:
                        break
            if start is None:
                per.append('L%d: border closed' % line)
            else:
                per.append('L%d from c%d.%d: %s' % (line, start['C'], start['t'], ''.join(seq)))
        out.append('%s: %s' % (sides[i], '; '.join(per)))
    return ' | '.join(out)


def ev_diff(d, meta, diffs, sides):
    if not diffs:
        return 'no difference between %s and %s' % sides
    col = [x for x in diffs if x['m'] & 0x40]
    return '%d lines differ (%d with colorIndex differences), first: frame %d line %d cycle %d mask %X' % (
        len(diffs), len(col), diffs[0]['frame'], diffs[0]['line'], diffs[0]['fc'], diffs[0]['m'])


def main():
    args = sys.argv[1:]
    root = args.pop(0)
    sides = ('A', 'B')
    if args and args[0] == '--sides':
        args.pop(0)
        sides = tuple(args.pop(0).split(','))
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if not os.path.isdir(d) or (args and not any(name.startswith(p) for p in args)):
            continue
        meta = json.load(open(os.path.join(d, 'meta.json')))
        if not os.path.exists(os.path.join(d, 'log.txt')):
            print('%-22s NOT RUN' % name)
            continue
        rows, ba, xs = load_trace(d), load_ba(d), load_log(d)
        w = check_writes(meta, xs)
        e = meta['exp']
        if e == 'D1':
            res = ev_d1(d, meta, rows, ba, sides)
        elif e == 'D2':
            res = ev_d2(d, meta, rows, ba, sides)
        elif e == 'D6':
            res = ev_d6(d, meta, rows, ba, sides)
        elif e == 'D8':
            res = ev_d8(d, meta, rows, ba, sides)
        elif e == 'D3':
            res = ev_d3(d, meta, rows, ba, sides)
        elif e == 'D7':
            res = ev_d7(d, meta, xs, sides)
        elif e == 'D9':
            res = ev_d9(d, meta, rows, ba, sides)
        elif e == 'D11':
            res = ev_d11(d, meta, rows, ba, sides)
        else:
            res = ev_diff(d, meta, load_diff(d), sides)
        print('%-22s [writes %s] %s' % (name, w, res))


if __name__ == '__main__':
    main()
