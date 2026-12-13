#!/usr/bin/env python3
"""Stage 1: derive the tick table from the per-tick logs of the probe runs (MODE 1).
usage: s1_analyze.py <dir with s1_t11.ticks s1_t12.ticks s1_t13.ticks> [prefix]"""
import sys, os, collections

D = sys.argv[1]
PFX = sys.argv[2] if len(sys.argv) > 2 else "s1"


def load(name):
    rows = {}
    order = []
    for ln in open(os.path.join(D, name)):
        f = ln.split()
        if len(f) < 24:
            continue
        c, t = int(f[0]), int(f[1])
        r = dict(cyc=c, t=t, phi=f[2][0], dot=f[2][1], ba=f[2][2], ctrl_oe=f[3][0], addr_oe=f[3][1], data_oe=f[3][2],
                 A=f[4], rw=f[5][0], roml=f[5][1], romh=f[5][2], io1=f[5][3], io2=f[5][4], d_o=f[6], d_i=f[7], in_d_q=f[8],
                 hasbus=f[9][0], aec=f[9][1], enacpu=f[9][2], dmaact=f[9][3], ramwe=f[10], ramaddr=f[11], ramdout=f[12],
                 umax=f[13], vicaddr=f[14], enavic=f[15][0], phi0=f[15][1], cpudi=f[16], vicdi=f[17], y=int(f[18]),
                 dma_i=f[19][0], rw_i=f[19][1], a_i=f[20], grace=f[21][0], coreba=f[21][1], latv=f[21][2], lat=f[22],
                 plc=int(f[23]))
        rows[(c, t)] = r
        order.append((c, t))
    return rows, order


def nxt(c, t, k=1):
    n = c * 32 + t + k
    return n // 32, n % 32


def tk(v):  # tick-coded data value -> sample edge
    try:
        x = int(v, 16)
    except ValueError:
        return None
    return x - 0x80 if 0x80 <= x <= 0x9F else None


out = []


def P(s=""):
    out.append(s)


def window(rows, c):
    """ticks 12..31 of cycle c and 0..4 of c+1"""
    w = []
    for k in range(12, 32 + 5):
        cc, tt = nxt(c, 0, k)
        if (cc, tt) in rows:
            w.append(rows[(cc, tt)])
    return w


def label(r, c):
    return f"{r['t']}" if r['cyc'] == c else f"{r['t']}'"


def first_change(w, c, pred, start_k=0):
    """first row (from start) where pred becomes true, then where it becomes false again"""
    on = off = None
    for i, r in enumerate(w):
        if i < start_k:
            continue
        if on is None and pred(r):
            on = label(r, c)
        elif on is not None and not pred(r):
            off = label(r, c)
            break
    return on, off


def cpu_op(rows, c, addr, sel, write, wdata=None):
    w = window(rows, c)
    P(f"  cycle {c}: CPU {'write' if write else 'read'} ${addr}" + (f" = ${wdata}" if write else ""))
    P("    tick : " + " ".join(f"{label(r, c):>4}" for r in w))
    P("    A    : " + " ".join(f"{r['A']:>4}" for r in w))
    P("    R/W  : " + " ".join(f"{r['rw']:>4}" for r in w))
    if sel:
        P(f"    {sel:5}: " + " ".join(f"{r[sel]:>4}" for r in w))
    P("    D_oe : " + " ".join(f"{r['data_oe']:>4}" for r in w))
    P("    D_o  : " + " ".join(f"{r['d_o']:>4}" for r in w))
    P("    hasbus " + " ".join(f"{r['hasbus']:>4}" for r in w))
    P("    enaCpu " + " ".join(f"{r['enacpu']:>4}" for r in w))
    a_on, a_off = first_change(w, c, lambda r: r['A'] == addr)
    P(f"    -> address ${addr} on cart_a_o from the edge into tick {a_on} until the edge into tick {a_off}")
    if sel:
        s_on, s_off = first_change(w, c, lambda r: r[sel] == '0')
        P(f"    -> {sel} low from the edge into tick {s_on} until the edge into tick {s_off}")
    if write:
        r_on, r_off = first_change(w, c, lambda r: r['rw'] == '0')
        P(f"    -> R/W low from the edge into tick {r_on} until the edge into tick {r_off}")
        dd = [label(r, c) for r in w if r['d_o'] == wdata and r['data_oe'] == '1']
        P(f"    -> cart_d_o = ${wdata} with cart_data_oe_o = '1' during ticks {', '.join(dd)}")
    oe0 = [label(r, c) for r in w if r['data_oe'] == '0']
    P(f"    -> cart_data_oe_o = '0' (FPGA not driving) during ticks {', '.join(oe0) if oe0 else 'none'}")
    if not write:
        for r in w:
            if r['latv'] == '1' and r['cyc'] == c + 1:
                s = tk(r['lat'])
                P(f"    -> the CPU stub latched ${r['lat']} (on the edge into tick 0 of the next cycle, enableCpu in tick 31): "
                  f"the pin sample of the edge into tick {s}")
    P()


rows11, ord11 = load(f"{PFX}_t11.ticks")
rows12, ord12 = load(f"{PFX}_t12.ticks")
rows13, ord13 = load(f"{PFX}_t13.ticks")

# ---------------- (a) PHI2, DOTCLK
P("== (a) PHI2 and DOTCLK (test 11, cycle 150)")
c = 150
phi = "".join(rows11[(c, t)]['phi'] for t in range(32))
dot = "".join(rows11[(c, t)]['dot'] for t in range(32))
P("  tick  : " + "".join(f"{t % 10}" for t in range(32)))
P("  PHI2  : " + phi)
P("  DOTCLK: " + dot)
rise = [t for t in range(32) if phi[t] == '1' and phi[t - 1] == '0']
fall = [t for t in range(32) if phi[t] == '0' and phi[t - 1] == '1']
drise = [t for t in range(32) if dot[t] == '1' and dot[t - 1] == '0']
dfall = [t for t in range(32) if dot[t] == '0' and dot[t - 1] == '1']
P(f"  PHI2 rises at the edge into tick {rise}, falls at the edge into tick {fall}")
P(f"  DOTCLK rises at the edges into ticks {drise}, falls at the edges into ticks {dfall}")
P()

# ---------------- (b),(c) CPU accesses
P("== (b)/(c) CPU accesses, 8K mode (test 11)")
done = set()
for (c, t) in ord11:
    if t != 20 or c < 100:
        continue
    r = rows11[(c, t)]
    key = (r['A'], r['rw'])
    if key in done:
        continue
    if r['A'] == '8000' and r['rw'] == '1':
        cpu_op(rows11, c, '8000', 'roml', False)
    elif r['A'] == 'DE00' and r['rw'] == '1':
        cpu_op(rows11, c, 'DE00', 'io1', False)
    elif r['A'] == 'DF00' and r['rw'] == '1':
        cpu_op(rows11, c, 'DF00', 'io2', False)
    elif r['A'] == 'DE00' and r['rw'] == '0':
        cpu_op(rows11, c, 'DE00', 'io1', True, '5A')
    elif r['A'] == 'DF00' and r['rw'] == '0':
        cpu_op(rows11, c, 'DF00', 'io2', True, 'A5')
    elif r['A'] == '0400' and r['rw'] == '0':
        cpu_op(rows11, c, '0400', None, True, '3C')
    elif r['A'] == 'FF00' and r['rw'] == '0':
        cpu_op(rows11, c, 'FF00', None, True, 'C3')
    elif r['A'] == '8000' and r['rw'] == '0':
        cpu_op(rows11, c, '8000', 'roml', True, '99')
    else:
        continue
    done.add(key)

P("== (b)/(c) CPU accesses, Ultimax mode (test 12)")
done = set()
for (c, t) in ord12:
    if t != 20 or c < 60 or c > 190:
        continue
    r = rows12[(c, t)]
    key = (r['A'], r['rw'])
    if key in done:
        continue
    if r['A'] == 'E000' and r['rw'] == '1':
        cpu_op(rows12, c, 'E000', 'romh', False)
    elif r['A'] == '8000' and r['rw'] == '0':
        cpu_op(rows12, c, '8000', 'roml', True, '66')
    elif r['A'] == 'E000' and r['rw'] == '0':
        cpu_op(rows12, c, 'E000', 'romh', True, '77')
    else:
        continue
    done.add(key)

# ---------------- (d) VIC fetches from the cartridge (Ultimax)
P("== (d) VIC-II fetches from the cartridge, Ultimax mode (test 12)")
lo_samp = collections.Counter()
hi_samp = collections.Counter()
lo_ex = hi_ex = None
for (c, t) in ord12:
    r = rows12[(c, t)]
    if r['enavic'] == '1' and r['aec'] == '1' and r['umax'] == '1':
        s = tk(r['vicdi'])
        if r['phi0'] == '0':
            lo_samp[(t, s)] += 1
            if lo_ex is None and c > 100:
                lo_ex = c
        else:
            hi_samp[(t, s)] += 1
            if hi_ex is None and c > 100:
                hi_ex = c
P(f"  PHI2-low fetches from the cartridge (VIC latch with enaData = '1', phi = '0'): (tick of enableVic, sample edge) -> count: {dict(lo_samp)}")
P(f"  PHI2-high fetches from the cartridge (badline c-access / sprite s-access): {dict(hi_samp)}")


def vic_window(rows, c, k0, k1):
    w = [rows[nxt(c, 0, k)] for k in range(k0, k1) if nxt(c, 0, k) in rows]
    P("    tick : " + " ".join(f"{label(r, c):>4}" for r in w))
    P("    A    : " + " ".join(f"{r['A']:>4}" for r in w))
    P("    vicA : " + " ".join(f"{r['vicaddr']:>4}" for r in w))
    P("    romh : " + " ".join(f"{r['romh']:>4}" for r in w))
    P("    umax : " + " ".join(f"{r['umax']:>4}" for r in w))
    P("    D_oe : " + " ".join(f"{r['data_oe']:>4}" for r in w))
    P("    R/W  : " + " ".join(f"{r['rw']:>4}" for r in w))
    P("    aec  : " + " ".join(f"{r['aec']:>4}" for r in w))
    P("    enVic: " + " ".join(f"{r['enavic']:>4}" for r in w))
    P("    vicDi: " + " ".join(f"{r['vicdi']:>4}" for r in w))
    P("    BA   : " + " ".join(f"{r['ba']:>4}" for r in w))


if lo_ex:
    P(f"  example, cycle {lo_ex} (previous cycle's tick 28 .. tick 20)")
    vic_window(rows12, lo_ex - 1, 28, 32 + 21)
# a badline cycle with c-accesses from the cartridge
bl = None
for (c, t) in ord12:
    r = rows12[(c, t)]
    if r['y'] == 51 and t == 30 and r['enavic'] == '0' and rows12.get((c, 31), {}).get('umax') == '1' and rows12[(c, 31)]['aec'] == '1':
        bl = c
        break
if bl:
    P(f"  example badline cycle {bl} with a c-access from the cartridge in the PHI2-high half")
    vic_window(rows12, bl, 12, 32 + 3)
P()

# ---------------- (a) BA
P("== (a) BA (test 13, badline at raster line 51)")
for (c, t) in ord13:
    r = rows13[(c, t)]
    p = rows13.get(nxt(c, t, -1))
    if p and p['coreba'] != r['coreba'] and r['y'] in (50, 51, 52):
        P(f"  core_ba {p['coreba']}->{r['coreba']} at the edge into tick {t} of cycle {c} (line {r['y']}); "
          f"cart_ba_o {p['ba']}->{r['ba']}, ctrl_oe {r['ctrl_oe']}, /DMA (sampled) {r['dma_i']}")
P()

# ---------------- (e) DMA
P("== (e) DMA (test 13)")
P("  phase A: /DMA low first sampled at the edge into tick e of cycle 200+20e, high again first sampled at the edge into tick e of cycle 206+20e")
res = {}
for e in range(32):
    c0 = 200 + 20 * e
    on = off = None
    for k in range(-2 * 32, 10 * 32):
        cc, tt = nxt(c0, 0, k)
        r = rows13.get((cc, tt))
        p = rows13.get(nxt(cc, tt, -1))
        if not r or not p:
            continue
        if p['dmaact'] == '0' and r['dmaact'] == '1' and on is None:
            on = (cc - c0, tt)
        if p['dmaact'] == '1' and r['dmaact'] == '0' and on is not None and off is None:
            off = (cc - c0, tt)
    res[e] = (on, off)
    P(f"    e={e:2}: dma_active rises at the edge into tick {on[1] if on else None} of cycle +{on[0] if on else None}; "
      f"falls at the edge into tick {off[1] if off else None} of cycle +{off[0] if off else None}")
P()


def dma_cycle_dump(c, title):
    w = [rows13[nxt(c, 0, k)] for k in range(0, 32 + 4) if nxt(c, 0, k) in rows13]
    P(f"  {title}: cycle {c}")
    P("    tick : " + " ".join(f"{label(r, c):>4}" for r in w))
    for key, nm in (('dma_i', '/DMA'), ('dmaact', 'dmaAc'), ('hasbus', 'hasBu'), ('ctrl_oe', 'ctlOE'), ('addr_oe', 'adrOE'),
                    ('data_oe', 'datOE'), ('rw_i', 'rw_i'), ('a_i', 'A_i'), ('d_o', 'D_o'), ('ramwe', 'RAMwe'),
                    ('ramaddr', 'RAMa'), ('ramdout', 'RAMd'), ('ba', 'BA_o'), ('grace', 'grace'), ('rw', 'rw_o')):
        P(f"    {nm:5}: " + " ".join(f"{r[key]:>4}" for r in w))


# phase B1: RAM writes with tick-coded address and data
P("  phase B1 (R/W low all the time; address $C000 + 64*(cycle-900) + s, data $80 + s for the sample at the edge into tick s):")
wr = collections.Counter()
for (c, t) in ord13:
    r = rows13[(c, t)]
    if 900 <= c <= 963 and r['ramwe'] == '1':
        a = int(r['ramaddr'], 16)
        ta = (a - 0xC000) % 64
        ca = (a - 0xC000) // 64 + 900
        wr[(t, ta, tk(r['ramdout']), c - ca)] += 1
P(f"    (tick of the RAM write strobe, address sample edge, data sample edge, cycle offset of the address) -> count: {dict(wr)}")
dma_cycle_dump(930, "write cycle example")
# phase B2: R/W pulse
P("  phase B2 (in cycle 1000+j only the R/W sample at the edge into tick j is low):")
hits = []
for (c, t) in ord13:
    r = rows13[(c, t)]
    if 995 <= c <= 1070 and r['ramwe'] == '1':
        hits.append((c - 1000, t, r['ramaddr'], r['ramdout']))
P(f"    RAM writes (j, tick of the strobe, address, data): {hits}")
# phase C: reads
dma_cycle_dump(1105, "read cycle example (phase C)")
P()
# phase D: BA stalls during DMA
P("  phase D1: DMA reads across the badline at line 51; phase D2: DMA writes across the badline at line 59")
for y0 in (51, 59):
    first = None
    for (c, t) in ord13:
        r = rows13[(c, t)]
        if r['y'] == y0 and r['coreba'] == '0' and t == 5:
            first = c
            break
    if first:
        for c in (first - 1, first, first + 1, first + 2, first + 3):
            dma_cycle_dump(c, f"line {y0}, BA-low cycle index {c - first + 1}")
        # end of the stall
        last = None
        for (c, t) in ord13:
            r = rows13[(c, t)]
            if c > first and r['coreba'] == '1' and t == 5 and rows13.get((c - 1, 5), {}).get('coreba') == '0':
                last = c
                break
        if last:
            for c in (last - 1, last, last + 1):
                dma_cycle_dump(c, f"line {y0}, end of the stall (first BA-high cycle {last})")
print("\n".join(out))
