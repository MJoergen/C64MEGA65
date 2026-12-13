#!/usr/bin/env python3
"""summary.py: compact comparison of the reset-time pin activity around the PHI2 edges, all versions.
For every version and situation (a: /GAME low, b: /GAME high), counts the port lines (A0..A15,
/ROML, /ROMH, /IO1, /IO2, R/W, BA, data direction) that change at the edges one tick before, at,
and one tick after each PHI2 edge (max over all reset cycles), and the dot clock edges there."""
import sys, collections, os
sys.argv = [sys.argv[0], "x"]
HERE = os.environ.get("WORK", os.path.join(os.environ.get("TMPDIR", "/tmp"), "kff2_history"))
exec(open(os.path.join(HERE, "analyze.py")).read().split("res = [f\"## {label}\"]")[0].replace("log = sys.argv[1]", "log = None").replace("for l in open(log):", "for l in []:"))

VERS = [("v52", "5.2 (a69fc42)"), ("v53a1", "V5.3A1 (9a05018)"), ("v53a2", "V5.3A2 (8275ee5)"), ("v53a4", "V5.3A4 (635cae8)"), ("a1", "A1 (b8d2971)"), ("a2", "A2 (71023b4)"),
        ("a11", "A11 (557e414)"), ("a12", "A12 (1d8ec1c)"), ("a16", "A16 (b2e2e45)"), ("a16x1", "A16X1 (fb08354)"),
        ("a17", "A17 (c556cdc)"), ("today", "today (af35472)"), ("optA", "what-if: today with PHI2 set at CYCLE_VIC3")]


def load(path):
    rr = []
    for l in open(path):
        if l.startswith('#') or not l.strip() or 'error' in l:
            continue
        f = l.split()
        if len(f) < 20:
            continue
        rr.append(dict(n=int(f[0]), cyc=int(f[1]), rst=f[2], phi2=f[3], dot=f[4], ba=f[5], ctrl_oe=f[6], roml=f[7], romh=f[8],
                       io1=f[9], io2=f[10], rw=f[11], addr_oe=f[12], a=f[13], data_oe=f[14], d=f[15], hasbus=f[16], aec=f[17],
                       pc=int(f[18]), vic=f[19]))
    return rr


def fmt(cnt):
    """cnt: Counter of line names -> 'A x16 + /ROMH + dir' (max over cycles)"""
    if not cnt:
        return "0"
    a = sorted(k for k in cnt if k.startswith('A'))
    dd = sorted(k for k in cnt if k.startswith('D'))
    other = sorted(k for k in cnt if not k.startswith('A') and not k.startswith('D'))
    ren = {'romh': '/ROMH', 'roml': '/ROML', 'io1': '/IO1', 'io2': '/IO2', 'rw': 'R/W', 'ba': 'BA', 'data_oe': 'dir'}
    parts = ([f"A x{len(a)}"] if a else []) + ([f"D x{len(dd)} ({max(cnt[k] for k in dd)} cyc)"] if dd else []) + [ren.get(o, o) for o in other]
    return " + ".join(parts)


out = ["| version | sit. | PHI2 up / down (edge into tick) | address changes in the PHI2-high half: tick (cycles) | address changes in the PHI2-low half: tick (cycles) | lines at up-1 | at up | at up+1 | at down-1 | at down | at down+1 | dot edges at up-1/up/up+1 | dot edges at down-1/down/down+1 |",
       "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for tag, name in VERS:
    for g, sit in (("0", "a"), ("1", "b")):
        p = os.path.join(HERE, "out", f"{tag}_g{g}.log")
        if not os.path.exists(p):
            continue
        rows = load(p)
        idx = [i for i in range(1, len(rows)) if rows[i]['rst'] == '1' and rows[i - 1]['rst'] == '1' and rows[i]['n'] >= 3200]
        pr, pf = collections.Counter(), collections.Counter()
        per_pos = collections.defaultdict(collections.Counter)
        dot = collections.defaultdict(set)
        anyA = collections.Counter()
        for i in idx:
            pp, q = rows[i - 1], rows[i]
            if pp['phi2'] == '0' and q['phi2'] == '1':
                pr[q['cyc']] += 1
            if pp['phi2'] == '1' and q['phi2'] == '0':
                pf[q['cyc']] += 1
            if pp['dot'] != q['dot']:
                dot[q['cyc']].add('^' if q['dot'] == '1' else 'v')
            globals()['rows'] = rows
            chs = changes(pp, q)
            for c in chs:
                per_pos[q['cyc']][c.rstrip('v^') if c.startswith('A') else c] += 1
            if any(c.startswith('A') for c in chs):
                anyA[q['cyc']] += 1
        up = pr.most_common(1)[0][0]
        dn = pf.most_common(1)[0][0]
        cells = [fmt(per_pos[(up + d) % 32]) for d in (-1, 0, 1)] + [fmt(per_pos[(dn + d) % 32]) for d in (-1, 0, 1)]
        dots = ["/".join("".join(sorted(dot[(t + d) % 32])) or "-" for d in (-1, 0, 1)) for t in (up, dn)]
        ncyc = len(idx) // 32
        amax = {t: max([per_pos[t][k] for k in per_pos[t] if k.startswith('A')] or [0]) for t in range(32)}
        cpu_sw = ", ".join(f"{t} ({anyA[t]})" for t in range(32) if anyA[t] and (t - up) % 32 < 16)
        vic_sw = ", ".join(f"{t} ({anyA[t]})" for t in range(32) if anyA[t] and (t - up) % 32 >= 16)
        out.append(f"| {name} ({ncyc} cyc) | {sit} | {up} / {dn} | {cpu_sw} | {vic_sw} | " + " | ".join(cells) + f" | {dots[0]} | {dots[1]} |")
print("\n".join(out))
