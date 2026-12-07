#!/usr/bin/env python3
"""tables.py: compact per-version tick tables of one C64 cycle at the Expansion Port pins.
Rows are runs of ticks with identical pin values (dot clock listed separately). Tick n = sysCycle n
(CYCLE_EXT0 = 0). Situations: (a) reset, /GAME low; (b) reset, /GAME high; (c) live, CPU reads
$FFFC (Ultimax, /ROMH) after a VIC idle fetch; (d) live, CPU writes $55 to $DE00 (/GAME high).
For each situation one cycle is printed from its tick 0 to tick 1 of the next cycle (34 ticks),
plus, for (a) and (b), the variants seen in other reset cycles."""
import os, collections
HERE = os.environ.get("WORK", os.path.join(os.environ.get("TMPDIR", "/tmp"), "kff2_history"))
VERS = [("v52", "5.2 (a69fc42)"), ("v53a1", "V5.3A1 (9a05018)"), ("v53a2", "V5.3A2 (8275ee5)"), ("v53a4", "V5.3A4 (635cae8)"), ("a1", "A1 (b8d2971)"), ("a2", "A2 (71023b4)"),
        ("a11", "A11 (557e414)"), ("a12", "A12 (1d8ec1c)"), ("a16", "A16 (b2e2e45)"), ("a16x1", "A16X1 (fb08354)"),
        ("a17", "A17 (c556cdc)"), ("today", "today (af35472)"), ("optA", "what-if: today with PHI2 set at CYCLE_VIC3")]


def load(p):
    rr = []
    for l in open(p):
        if l.startswith('#') or not l.strip() or 'error' in l:
            continue
        f = l.split()
        if len(f) < 20:
            continue
        rr.append(dict(n=int(f[0]), cyc=int(f[1]), rst=f[2], phi2=f[3], dot=f[4], ba=f[5], roml=f[7], romh=f[8],
                       io1=f[9], io2=f[10], rw=f[11], a=f[13], dir=('out ' + f[15]) if f[14] == '1' else 'in', pc=int(f[18])))
    return rr


def key(r):
    return (r['phi2'], r['ba'], r['roml'] + r['romh'] + r['io1'] + r['io2'], r['rw'], r['a'], r['dir'])


def compact(seg):
    out = []
    i = 0
    while i < len(seg):
        j = i
        while j + 1 < len(seg) and key(seg[j + 1]) == key(seg[i]):
            j += 1
        r = seg[i]
        t0, t1 = seg[i]['cyc'], seg[j]['cyc']
        rng = f"{t0}" if i == j else f"{t0}-{t1}"
        if i >= 32 or (j >= 32 and i < 32):
            rng += "'" if i >= 32 else ""
        out.append(f"{rng:>7} PHI2={r['phi2']} BA={r['ba']} /ROML,/ROMH,/IO1,/IO2={','.join(r['roml'] + r['romh'] + r['io1'] + r['io2'])} R/W={r['rw']} A={r['a']} data={r['dir']}")
        i = j + 1
    dot_hi = [s['cyc'] for s in seg[:32] if s['dot'] == '1']
    out.append(f"        dot clock high in ticks {dot_hi}")
    return out


def pick_cycle(rows, cond):
    for i, r in enumerate(rows):
        if r['cyc'] == 0 and i + 34 <= len(rows) and cond(i):
            return rows[i:i + 34]
    return None


res = []
for tag, name in VERS:
    pa, pb = os.path.join(HERE, "out", f"{tag}_g0.log"), os.path.join(HERE, "out", f"{tag}_g1.log")
    if not (os.path.exists(pa) and os.path.exists(pb)):
        continue
    ra, rb = load(pa), load(pb)
    res.append(f"## {name}")
    for rows, sit in ((ra, "(a) reset, /GAME low (Ultimax), /EXROM high"), (rb, "(b) reset, /GAME and /EXROM high")):
        res.append(f"### {sit}")
        # variants of reset cycles: classify by the compact pattern
        classes = collections.OrderedDict()
        for i, r in enumerate(rows):
            if r['cyc'] == 0 and r['rst'] == '1' and r['n'] >= 3200 and i + 34 <= len(rows) and all(x['rst'] == '1' for x in rows[i:i + 34]):
                seg = rows[i:i + 34]
                a5 = seg[5]['a']
                cls = ("VIC idle fetch ($3FFF)" if a5 in ('FFFF', '3FFF') else
                       "VIC refresh fetch ($3Fxx)" if a5[:2] in ('FF', '3F') else
                       "VIC sprite-pointer fetch ($03F8-$03FF)" if a5[:3] == '03F' else "other VIC fetch")
                # the previous cycle's class matters for tick 0/1 (vicAddrReg lag): split by the address at tick 1
                sub = "" if seg[1]['a'] == seg[5]['a'] else f", tick 1 shows {seg[1]['a']} (previous fetch)"
                k = cls + sub
                if k not in classes:
                    classes[k] = [seg, 0]
                classes[k][1] += 1
        tot = sum(v[1] for v in classes.values())
        shown = set()
        for k, (seg, cnt) in sorted(classes.items(), key=lambda kv: -kv[1][1]):
            base = k.split(",")[0]
            if base in shown and cnt < 0.3 * tot:
                res.append(f"(also {cnt} of {tot} cycles: {k})")
                continue
            shown.add(base)
            res.append(f"{k}: {cnt} of {tot} reset cycles")
            res += compact(seg)
    seg = pick_cycle(ra, lambda i: ra[i]['rst'] == '0' and 6 <= ra[i]['pc'] <= 35 and ra[i + 5]['a'] in ('FFFF',) and ra[i - 27]['a'] == 'FFFF')
    res.append("### (c) live, Ultimax: VIC idle fetch, then the CPU reads $FFFC")
    res += compact(seg) if seg else ["(not found)"]
    seg = pick_cycle(rb, lambda i: rb[i]['rst'] == '0' and rb[i]['pc'] in (38, 40, 42, 44, 46, 48))
    res.append("### (d) live, /GAME high: the CPU writes $55 to $DE00")
    res += compact(seg) if seg else ["(not found)"]
    res.append("")
print("\n".join(res))
