#!/usr/bin/env python3
"""Print the rows of a lockstep trace in which the two sides differ.

Usage: showtrace.py <trace.txt> [--context N] [--fields f1,f2,...]
Each row is one enaPixel edge: position, CPU bus, then side A and side B.
Fields that differ are marked with '*'.
"""
import re
import sys


def parse_side(s):
    return dict(re.findall(r'(\w+)=(\S+)', s))


def main():
    path = sys.argv[1]
    ctx = int(sys.argv[sys.argv.index('--context') + 1]) if '--context' in sys.argv else 1
    fields = sys.argv[sys.argv.index('--fields') + 1].split(',') if '--fields' in sys.argv else None
    rows = []
    for ln in open(path):
        parts = ln.rstrip('\n').split(' | ')
        if len(parts) != 3:
            continue
        rows.append((parts[0], parse_side(parts[1]), parse_side(parts[2])))
    diff = [i for i, (_, a, b) in enumerate(rows) if any(a[k] != b.get(k) for k in a)]
    show = set()
    for i in diff:
        show.update(range(max(0, i - ctx), min(len(rows), i + ctx + 1)))
    last = -2
    for i in sorted(show):
        if i != last + 1:
            print('...')
        pos, a, b = rows[i]
        keys = fields or list(a.keys())
        out = []
        for k in keys:
            if a.get(k) == b.get(k):
                out.append('%s=%s' % (k, a.get(k)))
            else:
                out.append('%s=%s/%s*' % (k, a.get(k), b.get(k)))
        print(pos, '|', ' '.join(out))
        last = i
    print('rows %d, differing %d' % (len(rows), len(diff)))


if __name__ == '__main__':
    main()
