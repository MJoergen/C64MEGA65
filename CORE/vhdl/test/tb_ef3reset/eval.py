#!/usr/bin/env python3
"""Evaluates the IT lines of tb_ef3reset (GitHub issue #233).

usage: eval.py <all_it.txt> <expect_quiet 0|1> [<summary.json>]
       eval.py --compare <base summary.json> <new summary.json>

Per run (board, mode, EF3 clock phase): the verdict of every iteration, the coverage of the raster
positions of the first live cycle after the EF3's reset (all 63 cycles of a PAL line), and the margins:
  REL   cycle of the EF3's /GAME release relative to L, the first cycle in which the core is out of reset
        (negative: the release falls into the core's reset)
  V     cycle of the CPU's $FFFC fetch relative to L
  M     V - REL: whole cycles from the cycle of the release to the cycle of the fetch (the margin)
Prints the tables and "RESULT: PASS" / "RESULT: FAIL ..."; with a third argument it also writes a summary
that --compare puts side by side with another one (base against new).

done by sy2002 in 2026 and licensed under GPL v3"""
import json, os, re, sys
from collections import defaultdict


def parse(path):
    runs = defaultdict(list)
    ends = {}
    for ln in open(path):
        if ln.startswith("END "):
            t = ln.split()
            ends[t[1]] = (int(t[3]), int(t[5]))
            continue
        if not ln.startswith("IT "):
            continue
        t = ln.split()
        tag, it = t[1], int(t[2])
        kv = {}
        for tok in t[3:]:
            m = re.match(r'([\w-]+)=(.*)$', tok)
            if m:
                kv[m.group(1)] = m.group(2)
        ok = " OK" in ln and " FAIL" not in ln
        romh = re.search(r'ROMHVIC=(.*?) QVIOL=', ln).group(1).split()
        why = ln.split(" FAIL", 1)[1].strip() if " FAIL" in ln else ""
        runs[tag].append(dict(it=it, kv=kv, ok=ok, why=why, romh=[int(x) for x in romh], line=ln.rstrip()))
    return runs, ends


def cyc(s):
    """'c.t' -> (c, t)"""
    c, _, t = s.partition('.')
    return int(c), int(t)


def summarize(runs):
    out = {}
    for tag, its in sorted(runs.items()):
        m = re.match(r'(R\d)_m(\w\w)_p(\d+)', tag)
        board, mode = m.group(1), m.group(2)
        rows = []
        for r in its:
            if r['it'] == 0:
                continue
            kv = r['kv']
            relc, relt = cyc(kv['REL'])
            v = int(kv['V'])
            lw = int(kv['L-W'])
            rows.append(dict(it=r['it'], cxL=int(kv['cxL']), cxW=int(kv['cxW']), rel=relc, relt=relt, v=v, m=v - relc,
                             lastg=cyc(kv['LASTG'])[0], LW=lw, R0W=int(kv['R0-W']), ok=r['ok'], why=r['why'],
                             romh=[x - lw for x in r['romh']], qviol=int(kv['QVIOL']), fd=int(kv['FD']), fdr=int(kv['FDR']), fdx=int(kv['FDX']),
                             frst=int(kv['FRST'])))
        p0 = [r for r in its if r['it'] == 0]
        out[tag] = dict(board=board, mode=mode, rows=rows, power_on=(p0[0]['ok'], p0[0]['line']) if p0 else None)
    return out


def main():
    if sys.argv[1] == "--compare":
        a, b = json.load(open(sys.argv[2])), json.load(open(sys.argv[3]))
        print("== base against new: per board and mode, per raster position of L (cycle in the line)")
        keys = sorted(set((v['board'], v['mode']) for v in a.values()) & set((v['board'], v['mode']) for v in b.values()))
        for bm in keys:
            ra = [r for v in a.values() if (v['board'], v['mode']) == bm for r in v['rows']]
            rb = [r for v in b.values() if (v['board'], v['mode']) == bm for r in v['rows']]
            print(f"-- {bm[0]} mode ${bm[1]}: REL (release, cycles after L), V ($FFFC fetch), M = V - REL; ranges over the iterations at that position")
            print("   cxL | base: REL     V      M     | new: REL     V      M")
            for p in range(63):
                xa = [r for r in ra if r['cxL'] == p]
                xb = [r for r in rb if r['cxL'] == p]

                def rng(xs, k):
                    if not xs:
                        return "  -  "
                    lo, hi = min(x[k] for x in xs), max(x[k] for x in xs)
                    return f"{lo:>2}" if lo == hi else f"{lo}..{hi}"
                print(f"   {p:>3} |   {rng(xa, 'rel'):>6} {rng(xa, 'v'):>6} {rng(xa, 'm'):>6} |   {rng(xb, 'rel'):>6} {rng(xb, 'v'):>6} {rng(xb, 'm'):>6}")
            ma = min((r['m'] for r in ra), default=None)
            mb = min((r['m'] for r in rb), default=None)
            print(f"   minimum margin M: base {ma}, new {mb}")
        return 0

    runs, ends = parse(sys.argv[1])
    expect_quiet = sys.argv[2] == "1"
    need_cover = os.environ.get("NEED_COVER", "1") == "1"
    summ = summarize(runs)
    fails = []
    if not summ:
        fails.append("no iterations at all")
    for tag, s in summ.items():
        rows = s['rows']
        bad = [r for r in rows if not r['ok']]
        po_ok = s['power_on'][0] if s['power_on'] else False
        cov = sorted(set(r['cxL'] for r in rows))
        miss = [p for p in range(63) if p not in cov]
        print(f"== {tag}: {len(rows)} iterations after power-on, {len(bad)} failed; power-on start {'OK' if po_ok else 'FAILED'}; "
              f"raster positions of L covered: {len(cov)} of 63" + (f" (missing {miss})" if miss else ""))
        if not po_ok and s['power_on']:
            print("   power-on: " + s['power_on'][1])
            fails.append(f"{tag} power-on")
        for r in bad[:5]:
            print(f"   iteration {r['it']}: {r['why']}")
        if bad:
            fails.append(f"{tag} {len(bad)} iterations")
        if rows:
            ms = [r['m'] for r in rows]
            rels = [r['rel'] for r in rows]
            vs = [r['v'] for r in rows]
            print(f"   REL {min(rels)}..{max(rels)}  V {min(vs)}..{max(vs)}  M = V - REL {min(ms)}..{max(ms)}  "
                  f"core reset R0-W {min(r['R0W'] for r in rows)}..{max(r['R0W'] for r in rows)}, L-W {min(r['LW'] for r in rows)}..{max(r['LW'] for r in rows)}; "
                  f"quiet violations {sum(r['qviol'] for r in rows)}, data-bus overlaps: write tails {sum(r['fd'] for r in rows)} ticks "
                  f"(in a reset cycle {sum(r['fdr'] for r in rows)}), other {sum(r['fdx'] for r in rows)}, "
                  f"/RESET fight ticks (R3/R4) {min(r['frst'] for r in rows)}..{max(r['frst'] for r in rows)}")
            hist = defaultdict(list)
            for r in rows:
                hist[(r['rel'], r['v'])].append(r['cxL'])
            for (rel, v), ps in sorted(hist.items()):
                print(f"   REL={rel:>3} V={v} M={v - rel}: {len(ps)} iterations, cxL {sorted(set(ps))}")
        if not rows:
            fails.append(f"{tag}: no iteration after power-on")
        if tag not in ends:
            fails.append(f"{tag} did not finish")
    # coverage over the two phases of one board/mode
    bm = defaultdict(set)
    for tag, s in summ.items():
        bm[(s['board'], s['mode'])] |= set(r['cxL'] for r in s['rows'])
    for k, v in sorted(bm.items()):
        if len(v) < 63 and need_cover:
            fails.append(f"{k[0]} mode ${k[1]}: raster positions covered {len(v)} of 63")
    if len(sys.argv) > 3:
        json.dump(summ, open(sys.argv[3], "w"))
    if fails:
        print("RESULT: FAIL " + "; ".join(fails))
        return 1
    print("RESULT: PASS (every mode started with the right reset vector from the right source, /GAME high at the core "
          "for at least the whole cycle before the $FFFC fetch where the EF3 releases it, no drivers against each other"
          + (", the port quiet in every reset cycle" if expect_quiet else "") + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
