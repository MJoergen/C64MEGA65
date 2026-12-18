#!/usr/bin/env python3
"""Loop an edge file K times, as if the capture had K times as many revolutions.

Every edge of the file is 100 + round(1.25 * n) (50 MHz cycles), n being the
number of 25 ns Greaseweazle ticks since the start of the stream (round half
to even). That map is strictly increasing, so n comes back from the cycle
without ambiguity, and loop k has the edges of loop 0 shifted by k times the
tick count of the last edge. run_flux_benches.sh loops f77h0.txt four times
for tb_flux_ctl.

Usage: loopflux.py <edges.txt> <loops> <out.txt>

done by sy2002 in 2026 and licensed under GPL v3"""
import sys

def ticks(c):
    m = c - 100
    n0 = int(round(m / 1.25))
    sol = [n for n in (n0 - 1, n0, n0 + 1) if int(round(1.25 * n)) == m]
    if len(sol) != 1:
        raise SystemExit('cycle %d is not on the tick grid of the edge file' % c)
    return sol[0]

def main():
    src, loops, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    edges = []
    for ln in open(src):
        ln = ln.strip()
        if not ln:
            continue
        if ln[0] == 'R':
            raise SystemExit('reset lines are not supported')
        edges.append(int(ln))
    n = [ticks(c) for c in edges]
    total = n[-1]
    with open(out, 'w') as fo:
        for k in range(loops):
            for x in n:
                fo.write('%d\n' % (100 + int(round(1.25 * (x + k * total)))))
    print('edges', len(edges) * loops)

main()
