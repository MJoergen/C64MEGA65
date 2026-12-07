#!/usr/bin/env python3
"""analyze.py <log> [label]: tick tables and edge coincidences of the Expansion Port pins.

Tick n = the clk_main_i period in which sysCycle = n (CYCLE_EXT0 = 0 .. CYCLE_CPUF = 31);
"edge into n" = the rising clk_main_i edge at the start of tick n; a line "changes at n" when its
value in tick n differs from tick n-1 (values sampled 1 ns after the edge, zero-delay simulation:
combinational outputs show their settled value, glitches are not visible)."""
import sys, collections

log = sys.argv[1]
label = sys.argv[2] if len(sys.argv) > 2 else log
rows = []
for l in open(log):
    if l.startswith('#') or not l.strip() or 'error' in l:
        continue
    f = l.split()
    if len(f) < 20:
        continue
    r = dict(n=int(f[0]), cyc=int(f[1]), rst=f[2], phi2=f[3], dot=f[4], ba=f[5], ctrl_oe=f[6], roml=f[7], romh=f[8],
             io1=f[9], io2=f[10], rw=f[11], addr_oe=f[12], a=f[13], data_oe=f[14], d=f[15], hasbus=f[16], aec=f[17],
             pc=int(f[18]), vic=f[19])
    rows.append(r)

SCAL = ['ba', 'roml', 'romh', 'io1', 'io2', 'rw', 'data_oe', 'ctrl_oe', 'addr_oe']


def bits(h):
    try:
        return int(h, 16)
    except ValueError:
        return None


def changes(p, q):
    """lines (other than PHI2 and dot clock) that differ between tick p and tick q"""
    ch = []
    for s in SCAL:
        if p[s] != q[s]:
            ch.append(s)
    a, b = bits(p['a']), bits(q['a'])
    if a is not None and b is not None and a != b:
        x = a ^ b
        for i in range(16):
            if x >> i & 1:
                ch.append(f"A{i}{'v' if (b >> i & 1) == 0 else '^'}")
    if p['data_oe'] == '1' and q['data_oe'] == '1' and p['d'] != q['d']:
        da, db = bits(p['d']), bits(q['d'])
        if da is not None and db is not None:
            for i in range(8):
                if (da ^ db) >> i & 1:
                    ch.append(f"D{i}")
    return ch


def summarize(sel, title):
    """sel: indices i (rows[i] compared with rows[i-1])"""
    out = []
    pr, pf, dr, df = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    per_pos = collections.defaultdict(collections.Counter)
    nlines_at = collections.defaultdict(list)
    for i in sel:
        p, q = rows[i - 1], rows[i]
        if p['phi2'] == '0' and q['phi2'] == '1':
            pr[q['cyc']] += 1
        if p['phi2'] == '1' and q['phi2'] == '0':
            pf[q['cyc']] += 1
        if p['dot'] == '0' and q['dot'] == '1':
            dr[q['cyc']] += 1
        if p['dot'] == '1' and q['dot'] == '0':
            df[q['cyc']] += 1
        ch = changes(p, q)
        for c in ch:
            per_pos[q['cyc']][c.rstrip('v^') if c.startswith('A') else c] += 1
        nlines_at[q['cyc']].append(len(ch))
    ncyc = max(1, len(sel) // 32)
    out.append(f"### {title} ({len(sel)} ticks, about {ncyc} cycles)")
    out.append(f"PHI2 rises at edge into tick {dict(pr)}; falls at {dict(pf)}; dot clock rises at {sorted(dr)}; falls at {sorted(df)}")
    rise = pr.most_common(1)[0][0] if pr else None
    fall = pf.most_common(1)[0][0] if pf else None

    def around(t, tag):
        if t is None:
            return
        for d in (-1, 0, 1):
            pos = (t + d) % 32
            v = nlines_at.get(pos, [0])
            names = sorted(per_pos[pos].items(), key=lambda x: -x[1])
            # A-bits: count how many distinct A lines change at least once
            abits = sorted({k for k in per_pos[pos] if k.startswith('A')}, key=lambda k: int(k[1:]))
            dbits = sorted(k for k in per_pos[pos] if k.startswith('D'))
            other = [f"{k}({c})" for k, c in names if not k.startswith('A') and not k.startswith('D')] + ([f"data x{len(dbits)}({max(per_pos[pos][k] for k in dbits)})"] if dbits else [])
            out.append(f"  {tag}{'%+d' % d if d else ' 0'} (edge into tick {pos}): lines changing per cycle max {max(v)} / "
                       f"typical {collections.Counter(v).most_common(1)[0][0]}; address lines that change: {len(abits)} "
                       f"{('[' + ' '.join(abits) + ']') if abits else ''} in {max([per_pos[pos][k] for k in abits] or [0])} of {ncyc} cycles; "
                       f"others: {' '.join(other) if other else '-'}")
    around(rise, "PHI2 rise")
    around(fall, "PHI2 fall")
    # dot clock edges next to PHI2 edges
    for t, tag in ((rise, "rise"), (fall, "fall")):
        if t is None:
            continue
        near = [(e, 'dot^') for e in dr if (e - t) % 32 in (31, 0, 1)] + [(e, 'dotv') for e in df if (e - t) % 32 in (31, 0, 1)]
        out.append(f"  dot clock edges within one tick of the PHI2 {tag} (tick {t}): {near if near else 'none'}; "
                   f"nearest dot edge distance: {min([min((e - t) % 32, (t - e) % 32) for e in list(dr) + list(df)] or [-1])} ticks")
    # all positions with changes
    allpos = []
    for pos in range(32):
        if per_pos[pos]:
            abits = {k for k in per_pos[pos] if k.startswith('A')}
            other = [k for k in per_pos[pos] if not k.startswith('A') and not k.startswith('D')] + (["data"] if any(k.startswith('D') for k in per_pos[pos]) else [])
            allpos.append(f"{pos}:" + (f"A x{len(abits)}" if abits else "") + ("," if abits and other else "") + ",".join(other))
    out.append("  all changes by tick (lines that change at least once): " + "  ".join(allpos))
    return out


def cycle_table(start, n, title):
    out = [f"### {title}", "tick | PHI2 dot BA | /ROML /ROMH /IO1 /IO2 R/W | addr | data dir | cpuHasBus aec"]
    for r in rows[start:start + n]:
        dd = 'FPGA' if r['data_oe'] == '1' else 'rel'
        out.append(f"{r['cyc']:>4} |  {r['phi2']}    {r['dot']}   {r['ba']} |   {r['roml']}     {r['romh']}    {r['io1']}    {r['io2']}    {r['rw']}  | {r['a']} | {dd:>4} {r['d'] if dd == 'FPGA' else '  '} | {r['hasbus']} {r['aec']}")
    return out


res = [f"## {label}"]
# reset window: rst = 1, skip the first 100 cycles
rst_idx = [i for i in range(1, len(rows)) if rows[i]['rst'] == '1' and rows[i - 1]['rst'] == '1' and rows[i]['n'] >= 3200]
res += summarize(rst_idx, "in reset")
# one representative reset cycle (the first cycle starting at tick 0 after n = 6400) and one refresh cycle
start = next(i for i in range(len(rows)) if rows[i]['n'] >= 6400 and rows[i]['cyc'] == 0 and rows[i]['rst'] == '1')
res += cycle_table(start, 34, "one cycle in reset (ticks 0..31, then 0..1 of the next)")
ref = [i for i in rst_idx if rows[i]['cyc'] == 3 and rows[i]['a'] not in ('FFFF',) and rows[i]['a'].startswith('FF')]
if ref:
    s = ref[0] - 3
    res += cycle_table(s, 34, f"a refresh cycle in reset (address {rows[ref[0]]['a']})")
# live part
live = [i for i in range(1, len(rows)) if rows[i]['rst'] == '0' and rows[i - 1]['rst'] == '0']
res += summarize(live, "live (after the release, CPU program incl. the reset sequence)")
def addr_at(i, k):
    return rows[i + k]['a'] if i + k < len(rows) else ''
for pcs, what in ((range(6, 36), "live cycle: CPU reads $FFFC after a VIC idle fetch"), ((38, 40, 42, 44, 46, 48), "live cycle: CPU writes $55 to $DE00")):
    c = [i for i in live if rows[i]['pc'] in pcs and rows[i]['cyc'] == 0]
    good = [i for i in c if addr_at(i, 5) in ('FFFF', '3FFF') and addr_at(i, -27) in ('FFFF', '3FFF')]
    c = good or c
    if c:
        res += cycle_table(c[0], 35, what + " (ticks 0..31 of that cycle, then 0..2 of the next)")
print("\n".join(res))
