#!/usr/bin/env python3
"""Summarize analyze.py TSV files: difference groups and cycle coverage.

Usage: summarize.py <cpl> <file.tsv> [<file.tsv> ...]
"""
import csv
import sys
from collections import defaultdict


def main():
    cpl = int(sys.argv[1])
    rows = []
    for fn in sys.argv[2:]:
        rows += list(csv.DictReader(open(fn), delimiter='\t'))
    groups = defaultdict(list)
    for r in rows:
        key = (r['cls'], r['sub'], r['kind'], r['dir'], r['lt'], r['order'], r['ack'])
        groups[key].append(r)
    print('class sub kind dir linetype order ack | trials | with diff | setup dirty | persisting')
    for key in sorted(groups):
        g = groups[key]
        nd = [r for r in g if r['mask']]
        print(' '.join(k or '-' for k in key), '|', len(g), '|', len(nd), '|',
              sum(1 for r in g if r['setup_n'] not in ('', '0')), '|',
              sum(1 for r in nd if r['persists'] == 'True'))
    print()
    print('Differences by stimulus and outputs (exec cycles of the trials):')
    dg = defaultdict(list)
    for r in rows:
        if r['mask'] and r['setup_n'] in ('', '0'):
            dg[(r['cls'], r['sub'], r['kind'], r['dir'], r['lt'], r['mask'])].append(r)
    for key in sorted(dg):
        g = dg[key]
        cyc = sorted(int(r['exec_cyc']) for r in g if r['exec_cyc'])
        lines = sorted(set(int(r['exec_line']) for r in g if r['exec_line']))
        px = [int(r['pixels']) for r in g]
        tk = [int(r['ticks']) for r in g]
        print(' ', ' '.join(k or '-' for k in key), '| n=%d' % len(g), '| exec cycles', cyc,
              '| lines', lines[:12], '| ticks %d..%d px %d..%d' % (min(tk), max(tk), min(px), max(px)),
              '| persisting %d' % sum(1 for r in g if r['persists'] == 'True'))
    print()
    print('Coverage of executed write cycles (DENSE MODE): hits per cycle, min / cycles hit of', cpl)
    cov = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r['cls'] == 'DENSE' and r['sub'] == 'MODE' and r['exec_cyc']:
            cov[(r['kind'], r['dir'], r['lt'])][int(r['exec_cyc'])] += 1
    for key in sorted(cov):
        c = cov[key]
        hits = [c.get(i, 0) for i in range(1, cpl + 1)]
        miss = [i for i in range(1, cpl + 1) if c.get(i, 0) == 0]
        print(' ', ' '.join(key), '| min %d max %d | cycles hit %d | never: %s' % (
            min(hits), max(hits), cpl - len(miss), miss))


if __name__ == '__main__':
    main()
