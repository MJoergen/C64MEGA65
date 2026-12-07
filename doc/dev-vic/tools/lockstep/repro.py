#!/usr/bin/env python3
"""Replay one trial of a lockstep run as a short directed run with a trace.

Usage: repro.py <run_dir> <trial index> <out_dir> [--frames N] [--trace L0,L1]
                [--drop-other]

The CPU operations of the trial (restore block with its memory seed, then
the stimulus; for a packed trial the restore block of its frame and the
operations of its own window) are moved to frame 0 and the run ends after
--frames frames.
--trace gives the first and last traced line, counted from line 0 of frame 0
(lines of later frames continue the count: frame 1 line 5 = lpf + 5).
--drop-other keeps only the restore block and writes to the trial register.
"""
import argparse
import json
import os


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('idx', type=int)
    ap.add_argument('out')
    ap.add_argument('--frames', type=int, default=2)
    ap.add_argument('--trace', default='')
    ap.add_argument('--drop-other', action='store_true')
    args = ap.parse_args()
    meta = json.load(open(os.path.join(args.run, 'trials.json')))
    cpl, lpf = meta['cpl'], meta['lpf']
    t = meta['trials'][args.idx]
    kf = (t['frame'] * lpf + 2) * cpl
    ks = t.get('ks', kf)
    k1 = t['k1']
    sh = t['frame'] * lpf * cpl
    ops = []
    for ln in open(os.path.join(args.run, 'cpu.txt')):
        p = ln.split()
        k = int(p[0])
        in_restore = 'ks' in t and kf <= k < kf + 2 * cpl
        if (ks <= k < k1 or in_restore) and p[1] != 'E':
            if args.drop_other and k >= t['k0'] and p[1] in 'WR' and int(p[2]) != t.get('reg', -1):
                continue
            ops.append('%d %s' % (k - sh, ' '.join(p[1:])))
    ops.append('%d E 0 0' % ((args.frames * lpf + 2) * cpl - 1))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'cpu.txt'), 'w') as f:
        f.write('\n'.join(ops) + '\n')
    lp = []
    if os.path.exists(os.path.join(args.run, 'lp.txt')):
        for ln in open(os.path.join(args.run, 'lp.txt')):
            p = ln.split()
            if p and ks <= int(p[0]) < k1:
                lp.append('%d %s %s' % (int(p[0]) - sh, p[1], p[2]))
    with open(os.path.join(args.out, 'lp.txt'), 'w') as f:
        f.write('\n'.join(lp) + ('\n' if lp else ''))
    tr0, tr1 = -1, -1
    if args.trace:
        a, b = [int(x) for x in args.trace.split(',')]
        tr0, tr1 = a * cpl, (b + 1) * cpl - 1
    with open(os.path.join(args.out, 'lockstep.cfg'), 'w') as f:
        f.write('%d %d %d %d %d %d\n' % (meta['ntsc'], meta['variant'], meta['crb'], args.frames + 1, tr0, tr1))
    t2 = dict(t)
    t2['frame'] = 0
    for key in ('k0', 'kw', 'k1', 'ks'):
        if key in t2:
            t2[key] -= sh
    m2 = dict(meta)
    m2['trials'] = [t2]
    m2['frames'] = args.frames
    m2['source'] = '%s#%d' % (os.path.basename(args.run.rstrip('/')), args.idx)
    json.dump(m2, open(os.path.join(args.out, 'trials.json'), 'w'))
    print('%s: %d ops from %s trial %d' % (args.out, len(ops), args.run, args.idx))


if __name__ == '__main__':
    main()
