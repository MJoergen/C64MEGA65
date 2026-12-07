#!/usr/bin/env python3
"""Attribute the differences of a lockstep run to its trials.

Usage: analyze.py <run_dir> [<run_dir> ...] [--tsv <file>]

Reads trials.json, log.txt (executed CPU accesses) and diff.txt (one record
per raster line with differences) of each run folder. Prints one line per
trial with differences and a summary per run. A trial window runs from line 2
of its frame (restore block) to line 2 of the next trial frame; differences
before the trial's own first stimulus are reported as SETUP.
"""
import json
import os
import sys
from collections import Counter, defaultdict

BITS = ['ba', 'ba_dma', 'vicAddr', 'addrValid', 'do', 'irq_n', 'colorIndex', 'hSync', 'vSync',
        'turbo_state', 'vicRefresh', 'debugX', 'debugY']


def names(mask):
    return '+'.join(b for i, b in enumerate(BITS) if mask >> i & 1)


def load(run):
    meta = json.load(open(os.path.join(run, 'trials.json')))
    cpl, lpf = meta['cpl'], meta['lpf']
    xs = []
    end = None
    frames_done = 0
    for ln in open(os.path.join(run, 'log.txt')):
        p = ln.split()
        if not p:
            continue
        if p[0] == 'X':
            xs.append(dict(k=int(p[1]), frame=int(p[2]), line=int(p[3]), cyc=int(p[4]), op=p[5],
                           reg=int(p[6]), val=int(p[7])))
        elif p[0] == 'END':
            end = int(p[1])
        elif p[0] == 'F':
            frames_done = int(p[1])
    ds = []
    for ln in open(os.path.join(run, 'diff.txt')):
        p = ln.split()
        if not p or p[0] != 'D':
            continue
        fr, line, fc, ft = int(p[1]), int(p[2]), int(p[3]), int(p[4])
        if line < 0:
            k = None
        else:
            k = (fr * lpf + line) * cpl + fc - 1
        ds.append(dict(k=k, frame=fr, line=line, fc=fc, ft=ft, fmask=int(p[5], 16),
                       mask=int(p[6], 16), nt=int(p[7]), np=int(p[8]), lc=int(p[9]), lt=int(p[10])))
    return meta, xs, ds, end, frames_done


def analyze(run, out_rows):
    meta, xs, ds, end, frames_done = load(run)
    cpl, lpf = meta['cpl'], meta['lpf']
    trials = meta['trials']
    kfr = lambda f, l, c: (f * lpf + l) * cpl + c - 1
    res = []
    presync = [d for d in ds if d['k'] is None]
    for i, t in enumerate(trials):
        ks = t.get('ks', kfr(t['frame'], 2, 1))
        k1 = t['k1']
        limit = end if end is not None else kfr(frames_done, 0, 1)
        if k1 > limit + 1:
            break
        stim = None
        if t['cls'] in ('SINGLE', 'DOUBLE', 'DENSE', 'IRQD'):
            cand = [x for x in xs if x['op'] == 'W' and x['reg'] == t['reg'] and x['k'] >= t['kw'] and x['k'] < k1]
            if cand:
                stim = cand[0]['k']
        elif t['cls'] == 'RESET':
            stim = 0
        else:
            stim = t['k0']
        in_win = [d for d in ds if d['k'] is not None and ks <= d['k'] < k1]
        setup = [d for d in in_win if stim is None or d['k'] < stim]
        after = [d for d in in_win if stim is not None and d['k'] >= stim]
        r = dict(run=os.path.basename(run), idx=i, cls=t['cls'], sub=t.get('sub'), dir=t.get('dir'),
                 lt=t.get('lt'), order=t.get('order'), frame=t['frame'],
                 reg=t.get('reg'), kind=t.get('kind'), old=t.get('old'), new=t.get('new'),
                 line=t.get('line'), cyc=t.get('cyc'), delta=t.get('delta'), ack=t.get('ack'),
                 exec_k=stim, setup_n=len(setup))
        if t['cls'] in ('SINGLE', 'DOUBLE', 'DENSE', 'IRQD') and stim is not None:
            r['exec_line'] = (stim // cpl) % lpf
            r['exec_cyc'] = stim % cpl + 1
            r['delay'] = stim - t['kw']
        if after:
            m = 0
            for d in after:
                m |= d['mask']
            f = after[0]
            last = after[-1]
            r.update(first_frame=f['frame'] - t['frame'], first_line=f['line'], first_cyc=f['fc'],
                     first_tick=f['ft'], first_mask=names(f['fmask']), mask=names(m),
                     ticks=sum(d['nt'] for d in after), pixels=sum(d['np'] for d in after),
                     lines=len(after), last_line=last['line'],
                     last_frame=last['frame'] - t['frame'],
                     lines_before_end=(k1 - last['k']) // cpl)
            # persists: differences in the last tenth of the window (at most 10 lines)
            win_lines = max(1, (k1 - ks) // cpl)
            r['persists'] = r['lines_before_end'] < max(1, min(10, win_lines // 10 + 1))
        res.append(r)
    nd = [r for r in res if 'mask' in r]
    ns = [r for r in res if r['setup_n'] > 0]
    summary = dict(run=os.path.basename(run), cls=meta['cls'], ntsc=meta['ntsc'], variant=meta['variant'],
                   crb=meta['crb'], trials=len(res), frames=frames_done, with_diff=len(nd),
                   setup_dirty=len(ns), presync_lines=len(presync),
                   presync_mask=names(eval('|'.join(['0'] + [str(d['mask']) for d in presync]))))
    out_rows.extend(res)
    return summary, res


def main():
    args = sys.argv[1:]
    tsv = None
    if '--tsv' in args:
        i = args.index('--tsv')
        tsv = args[i + 1]
        del args[i:i + 2]
    rows = []
    for run in args:
        s, res = analyze(run, rows)
        print('== %(run)s cls=%(cls)s ntsc=%(ntsc)s variant=%(variant)s crb=%(crb)s trials=%(trials)d '
              'frames=%(frames)d with_diff=%(with_diff)d setup_dirty=%(setup_dirty)d '
              'presync_lines=%(presync_lines)d presync_mask=%(presync_mask)s' % s)
        for r in res:
            if 'mask' in r or r['setup_n']:
                print('  #%d reg=%s kind=%s old=%s new=%s at L%s C%s exec L%s C%s | first +%sf L%s C%s t%s [%s] '
                      'all [%s] ticks=%s px=%s lines=%s last +%sf L%s persists=%s setup=%d' % (
                          r['idx'], hex(r['reg']) if r['reg'] is not None else '-', r['kind'],
                          r['old'], r['new'], r['line'], r['cyc'], r.get('exec_line'), r.get('exec_cyc'),
                          r.get('first_frame'), r.get('first_line'), r.get('first_cyc'), r.get('first_tick'),
                          r.get('first_mask'), r.get('mask'), r.get('ticks'), r.get('pixels'), r.get('lines'),
                          r.get('last_frame'), r.get('last_line'), r.get('persists'), r['setup_n']))
    if tsv:
        keys = ['run', 'idx', 'cls', 'sub', 'dir', 'lt', 'order', 'frame', 'reg', 'kind', 'old', 'new',
                'line', 'cyc', 'delta', 'ack',
                'exec_line', 'exec_cyc', 'delay', 'setup_n', 'first_frame', 'first_line', 'first_cyc',
                'first_tick', 'first_mask', 'mask', 'ticks', 'pixels', 'lines', 'last_frame', 'last_line',
                'lines_before_end', 'persists']
        with open(tsv, 'w') as f:
            f.write('\t'.join(keys) + '\n')
            for r in rows:
                f.write('\t'.join('' if r.get(k) is None else (hex(r[k]) if k in ('reg',) else str(r[k]))
                                  for k in keys) + '\n')


if __name__ == '__main__':
    main()
