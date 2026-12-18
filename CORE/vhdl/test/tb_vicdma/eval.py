#!/usr/bin/env python3
"""Evaluates the tb_vicdma runs (GitHub issue #259).

usage: eval.py <builddir>

Reads <tag>.log (STAT lines of the monitors), <tag>.pix and <tag>.fetch (VIC-II traces) of the runs
started by run.sh, applies the expectations of each variant and prints C1 to C10 and RESULT.

done by sy2002 in 2026 and licensed under GPL v3"""
import re, sys

B = sys.argv[1]
RUNS = ['ref', 'fix', 'fixff', 'laterw', 'a24', 'a24ff', 'x1', 'x2', 'neg', 'late']
DMA_RUNS = ['fix', 'fixff', 'laterw', 'a24', 'a24ff', 'x1', 'x2']
FULL = ['fix', 'fixff', 'laterw']                 # main.vhd as written
ONE = ['a24', 'a24ff', 'x1']                      # a swap's read served in the first BA-low cycle only
CLS = ['bad', 'spr']
S, LOG = {}, {}
for r in RUNS:
    txt = open(f'{B}/{r}.log').read()
    LOG[r] = txt
    S[r] = {m.group(1): int(m.group(2)) for m in re.finditer(rf'STAT {r} (\S+) (-?\d+)', txt)}
    if 'end_ns' not in S[r]:
        sys.exit(f"RESULT: FAIL run {r} did not finish (see {r}.log)")

fails = []


def check(name, cond, msg):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}: {msg}")
    if not cond:
        fails.append(name)


def v(r, k):
    return S[r].get(k, 0)


def tot(r, c, kind):
    return v(r, f'stalls_{c}_{kind}')


def diff(a, b):
    la, lb = open(a).read().splitlines(), open(b).read().splitlines()
    n = sum(1 for x, y in zip(la, lb) if x != y) + abs(len(la) - len(lb))
    first = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), None)
    if first is None and len(la) != len(lb):
        first = min(len(la), len(lb))
    return n, first, len(la)


def stalls(r, c):
    return sum(tot(r, c, k) for k in ('non', 'ver', 'fet', 'swa'))


def swc(r, c, case, n=None):
    """swap stalls of class c in which the REC model did 'case' (1 held the read of the first BA-low cycle,
    2 waited with its write, 3 wrote its last byte in the second BA-low cycle, 4 as 2 right after a repeated
    read, 0 nothing), with n grace cycles served (None: any number)"""
    return sum(v(r, f'swcase_{c}_{case}_{k}') for k in range(6) if n is None or k == n)


def swap_sums(r):
    sw = re.findall(rf'SWAP {r} (\d+) case1=(\d+) case2=(\d+) reu_bad=(\d+) reu_ff=(\d+) last2=(\d+) case2r=(\d+) case2f=(\d+) len=(\d+)', LOG[r])
    return len(sw), {k: sum(int(x[i]) for x in sw) for i, k in enumerate(('c1', 'c2', 'bad', 'ff', 'l2', 'c2r', 'c2f'), start=1)}


print("C1  VIC-II output and fetch equivalence (tick by tick, four frames, reference = no DMA)")
for r in DMA_RUNS + ['late', 'neg']:
    np_, fp_, lp = diff(f'{B}/ref.pix', f'{B}/{r}.pix')
    nf, ff_, lf = diff(f'{B}/ref.fetch', f'{B}/{r}.fetch')
    desc = (f"{lp} pixel samples, {np_} differ" + (f" (first at sample {fp_})" if fp_ is not None else "") +
            f"; {lf} VIC data samples with AEC, {nf} differ" + (f" (first at sample {ff_})" if ff_ is not None else ""))
    if r == 'neg':
        check("C1 negative control (grace 4, one cycle too many) changes the display", np_ > 0 and nf > 0, desc)
    elif r == 'late':
        print(f"  info C1 {r} (REC resumes one cycle late): {desc}")
    else:
        check(f"C1 {r}", np_ == 0 and nf == 0 and lp > 400000, desc)

print("C2  AEC never high in a DMA-served CPU half; the VIC's phi2 fetches start in BA-low cycle 4")
for r in DMA_RUNS:
    nst = {c: stalls(r, c) for c in CLS}
    check(f"C2 {r}", v(r, 'c2a_viol') == 0 and v(r, 'rep_viol') == 0 and
          all(v(r, f'firstaec_{c}_4') == nst[c] for c in CLS) and v(r, 'earlyc_bad') == 0 and v(r, 'earlys_spr') == 0 and
          v(r, 'cacc_bad') == 40 * nst['bad'],
          f"DMA-served CPU halves {v(r, 'dma_cycles')} (with BA low {v(r, 'dma_cycles_ba_low')}), with AEC {v(r, 'c2a_viol')}; "
          f"first phi2 with AEC in BA-low cycle 4 in {v(r, 'firstaec_bad_4')}/{nst['bad']} badline and "
          f"{v(r, 'firstaec_spr_4')}/{nst['spr']} sprite stalls; screen-matrix phi2 samples with AEC {v(r, 'cacc_bad')} "
          f"(= 40 x {nst['bad']} badlines), without AEC {v(r, 'earlyc_bad')}; sprite-data phi2 samples with AEC "
          f"{v(r, 'sacc_spr') + v(r, 'sacc_bad')}, without {v(r, 'earlys_spr') + v(r, 'earlys_bad')}; baCnt replica vs addrValid "
          f"mismatches {v(r, 'rep_viol')}")
check("C2 negative control (grace 4) is caught", v('neg', 'c2a_viol') > 0,
      f"DMA-served CPU halves with AEC: {v('neg', 'c2a_viol')} (badline {v('neg', 'c2a_bad')}, sprite {v('neg', 'c2a_spr')})")


def c3(r, g_expect):
    ok = v(r, 'norm_viol') == 0
    parts = [f"normal served reads {v(r, 'norm_n')}: data valid from tick <= {v(r, 'norm_max')}"]
    for c in CLS:
        rd = v(r, f'rdstalls_{c}')
        for g in (1, 2, 3, 4):
            n = v(r, f'fv_n_{c}_{g}')
            exp_n = rd if g <= g_expect else 0
            ok &= n == exp_n and (n == 0 or v(r, f'fv_max_{c}_{g}') <= 20)
        ok &= v(r, f'gviol_{c}') == 0 and v(r, f'pgviol_{c}') == 0
        ok &= v(r, f'postgrace_{c}_{g_expect + 1}') >= tot(r, c, 'ver')
        fv = "/".join(f"{v(r, f'fv_min_{c}_{g}')}..{v(r, f'fv_max_{c}_{g}')}" if v(r, f'fv_n_{c}_{g}') else "-" for g in (1, 2, 3))
        parts.append(f"{c}: {rd} verify stalls, grace cycles 1/2/3 served with read data in {v(r, f'fv_n_{c}_1')}/"
                     f"{v(r, f'fv_n_{c}_2')}/{v(r, f'fv_n_{c}_3')}, valid from tick {fv}, late {v(r, f'gviol_{c}')}; "
                     f"first unserved BA-low cycle {g_expect + 1} in {v(r, f'postgrace_{c}_{g_expect + 1}')} stalls, data released "
                     f"from tick {v(r, f'postgrace_off_max_{c}')}, driven in its CPU half {v(r, f'pgviol_{c}')}")
    return ok, "; ".join(parts)


print("C3  data path in every served grace cycle (ticks counted from CYCLE_EXT0, PHI2 high in 17..30)")
for r, g in (('fix', 3), ('fixff', 3), ('laterw', 3), ('a24', 1), ('a24ff', 1), ('x1', 3), ('x2', 3)):
    ok, msg = c3(r, g)
    check(f"C3 {r}", ok, msg)

print("C4  REC verify comparator and transfer completion")
for r in DMA_RUNS:
    a24 = r.startswith('a24')
    ff = r.endswith('ff')
    xf = re.findall(r'XFER (\d+) (verify|fetch|swap) +c64=\$(\w+) len=(\d+) counted=(\d+) cycles=(\d+) stalls=(\d+) held_reads=(\d+) mismatches=(\d+)', LOG[r])
    # with the grace over after one cycle, a swap's last write in the second BA-low cycle meets an unserved cycle
    # (in a badline stall the VIC model's ba_dma serves that cycle as a read, so only the sprite stalls count)
    exp_unserved = swc(r, 'spr', 3) if r in ONE else 0
    ok = v(r, 'xfers_done') == v(r, 'xfers') and all(x[3] == x[4] for x in xf) and v(r, 'unserved') == exp_unserved and v(r, 'mis_out') == 0
    totmis = sum(v(r, f'mis_{c}_{i}') for c in CLS for i in range(4))
    for c in CLS:
        ok &= v(r, f'grace_{c}_ver_{1 if a24 else 3}') == tot(r, c, 'ver') and v(r, f'grace_{c}_fet_1') == tot(r, c, 'fet')
        if a24 and not ff:
            exp = v(r, f'rdstalls_{c}') - v(r, f'rdstalls_ff_{c}')
            ok &= (v(r, f'mis_{c}_0') == 0 and v(r, f'mis_{c}_1') == 0 and v(r, f'misnonff_{c}') == 0 and
                   v(r, f'rdstalls_mis23_{c}') == exp and v(r, f'mis_{c}_2') == exp and v(r, f'mis_{c}_3') == exp)
    if not a24 or ff:
        ok &= totmis == 0
    det = "; ".join(f"{c}: verify stalls {tot(r, c, 'ver')} (held byte $FF in {v(r, f'rdstalls_ff_{c}')}), fetch stalls "
                    f"{tot(r, c, 'fet')}, mismatches counted/held1/held2/held3 " +
                    "/".join(str(v(r, f'mis_{c}_{i}')) for i in range(4)) + f" (not $FF: {v(r, f'misnonff_{c}')})"
                    for c in CLS)
    xs = ", ".join(f"#{x[0]} {x[1]} ${x[2]}+{x[3]}: {x[5]} cycles, {x[6]} stalls, {x[8]} faults" for x in xf[:7])
    xs += f", and {len(xf) - 7} short swaps of {sum(int(x[3]) for x in xf[7:])} bytes, {sum(int(x[6]) for x in xf[7:])} stalls"
    check(f"C4 {r}", ok, f"{len(xf)} transfers complete ({xs}); counted accesses in a cycle the FPGA did not serve "
                         f"{v(r, 'unserved')} (expected {exp_unserved}); {det}")

print("C5  C64 RAM: no byte lost, nothing written elsewhere (whole 64 KB compared)")
for r in DMA_RUNS:
    # without the cycle in which R/W is sensed, the last write of a swap is lost when its read fell into the first
    # BA-low cycle (C8); each one leaves exactly one wrong byte
    exp_lost = 0 if r in FULL else sum(swc(r, c, 3) for c in CLS)
    # every DMA write reaches the RAM in tick 28 (CYCLE_CPUC), once per cycle, as a CPU write with the turbo mode off: the
    # sensing of R/W in the second BA-low cycle after a swap's write (ticks 23 to 25) relies on it
    we_ticks = [k.split('_')[-1] for k in S[r] if k.startswith('ram_we_tick_')]
    check(f"C5 {r}", v(r, 'ram_diffs') == exp_lost and v(r, 'lost_writes') == exp_lost and tot(r, 'bad', 'fet') > 0 and tot(r, 'spr', 'fet') > 0
          and we_ticks == ['28'],
          f"RAM differences {v(r, 'ram_diffs')}, counted REC writes not written by the FPGA {v(r, 'lost_writes')} (expected {exp_lost}); "
          f"fetch stalls covered: badline {tot(r, 'bad', 'fet')}, sprite {tot(r, 'spr', 'fet')}; "
          f"DMA RAM write ticks {v(r, 'ram_we_ticks_dma')}, all in tick " +
          ",".join(k.split('_')[-1] for k in S[r] if k.startswith('ram_we_tick_')))

print("C6  sprite stalls (BA low 3 cycles before the sprite's fetches)")
for r in DMA_RUNS:
    a24 = r.startswith('a24')
    check(f"C6 {r}", v(r, 'rdstalls_spr') > 0 and v(r, 'c2a_spr') == 0 and v(r, 'firstaec_spr_4') == stalls(r, 'spr') and
          v(r, 'gviol_spr') == 0 and v(r, 'pgviol_spr') == 0,
          f"verify-covered sprite stalls {v(r, 'rdstalls_spr')}, DMA-served CPU halves with AEC {v(r, 'c2a_spr')}, "
          f"grace cycles served {1 if a24 else 3} in {v(r, 'grace_spr_ver_' + ('1' if a24 else '3'))}, "
          f"first AEC cycle 4 in {v(r, 'firstaec_spr_4')}/{stalls(r, 'spr')}, sprite-data phi2 samples with AEC {v(r, 'sacc_spr')}")

print("C7  swap: the REU side stores what the REC latched last (the C64 side: C5, C8)")
for r in DMA_RUNS:
    nswaps, q = swap_sums(r)
    held = q['c1'] - q['l2']                          # reads of the first BA-low cycle that the REC holds
    nsw = sum(tot(r, c, 'swa') for c in CLS)
    one = r in ONE
    g_held = 1 if one else 3                          # grace cycles served for a held read
    g_idle = 1 if r.startswith('a24') else 3          # ... and after a plain read (first read of a transfer, repeated read)
    ok = nswaps > 0 and held > 0 and q['c2'] > 0 and all(tot(r, c, 'swa') > 0 for c in CLS)
    ok &= all(swc(r, c, 1) > 0 and swc(r, c, 2) > 0 for c in CLS)
    ok &= sum(swc(r, c, k) for c in CLS for k in range(5)) == nsw
    ok &= sum(swc(r, c, 1) for c in CLS) == held and all(swc(r, c, 1) == swc(r, c, 1, g_held) for c in CLS)
    ok &= sum(swc(r, c, 3) for c in CLS) == q['l2']
    # a write that waits: no grace, unless the stall follows the first read of a transfer or a repeated read
    ok &= sum(swc(r, c, 2) for c in CLS) == q['c2'] and sum(swc(r, c, 2, 0) for c in CLS) == q['c2'] - q['c2f']
    ok &= sum(swc(r, c, 2, g_idle) for c in CLS) == q['c2f'] and sum(swc(r, c, 4) for c in CLS) == q['c2r']
    ok &= all(swc(r, c, 4) == swc(r, c, 4, g_idle) for c in CLS)
    if one:
        ok &= q['bad'] == held and q['ff'] == held    # one byte per stall after the swap's write, always $FF
    else:
        ok &= q['bad'] == 0
        ok &= all(v(r, f'sfv_n_{c}_{i}') == 0 or v(r, f'sfv_max_{c}_{i}') <= 20 for c in CLS for i in (1, 2, 3))
        ok &= all(v(r, f'sfv_n_{c}_3') == swc(r, c, 1, 3) + swc(r, c, 2, 3) + swc(r, c, 4, 3) for c in CLS)
    if r in FULL:
        # the second BA-low cycle of a held read: R/W sensed, then the read data for the rest of the cycle
        ok &= v(r, 'sense_rd') == held and v(r, 'sense_rd_late') == 0 and v(r, 'sense_rd_min') == 26 and v(r, 'sense_rd_max') == 26
    else:
        ok &= v(r, 'sense_rd') == 0
    check(f"C7 {r}", ok,
          f"{nswaps} swaps, stalls {nsw} (badline {tot(r, 'bad', 'swa')}, sprite {tot(r, 'spr', 'swa')}): the REC held the read of the "
          f"first BA-low cycle in {held} (grace cycles served: {g_held} in {sum(swc(r, c, 1, g_held) for c in CLS)}), waited with "
          f"its write in {q['c2']} (no grace in {sum(swc(r, c, 2, 0) for c in CLS)}, read grace after the first read of a transfer "
          f"in {q['c2f']}), after a repeated read in {q['c2r']}; REU bytes stored wrong {q['bad']}, of them $FF {q['ff']}" +
          (f"; held reads whose second BA-low cycle got its data from tick 26: {v(r, 'sense_rd')}, later {v(r, 'sense_rd_late')}" if r in FULL else ""))

print("C8  swap: the last byte, read in the first BA-low cycle after a write, is written in the second")
for r in DMA_RUNS:
    nswaps, q = swap_sums(r)
    l2 = {c: swc(r, c, 3) for c in CLS}
    n = sum(l2.values())
    ok = n == q['l2'] and all(l2[c] > 0 for c in CLS)                  # coverage: badline and sprite stalls
    win = sorted(int(k.split('_')[-1]) for k in S[r] if k.startswith('ba_float_tick_'))
    if r in FULL:
        ok &= v(r, 'sense_wr') == n and v(r, 'sense_wr_drv') == 0 and v(r, 'lost_writes') == 0 and v(r, 'ram_diffs') == 0
        ok &= all(swc(r, c, 3, 2) == l2[c] for c in CLS)              # the read, then the write, and the grace is over
        # R/W can only be sensed with the BA/R/W transceiver released: two ticks in the middle of PHI2 high,
        # once per second BA-low cycle after a swap's write, never in a tick in which the REC model samples BA
        ok &= v(r, 'ba_float_n') == v(r, 'sense_rd') + v(r, 'sense_wr') and v(r, 'ba_float_max') == 2 and v(r, 'ba_float_samp') == 0
        ok &= win == [23, 24]
        # once R/W is known the FPGA drives it like the cartridge: no opposite drive from tick 25 on
        # (before the release the FPGA holds R/W high against the REC's low: fightrw_2_2_<tick>, information)
        late_fight = sum(v(r, f'fightrw_2_2_{t}') for t in range(23, 32))
        ok &= late_fight == 0
        check(f"C8 {r}", ok,
              f"last bytes written in the second BA-low cycle: {n} (badline {l2['bad']}, sprite {l2['spr']}), served as writes "
              f"{v(r, 'sense_wr')}, lost {v(r, 'lost_writes')}, RAM differences {v(r, 'ram_diffs')}, FPGA on the data bus in "
              f"{v(r, 'sense_wr_drv')} of them; BA low and undriven in {v(r, 'ba_float_n')} windows of at most "
              f"{v(r, 'ba_float_max')} ticks (ticks {win}), {v(r, 'ba_float_samp')} in a tick in which the REC samples BA; "
              f"R/W driven against the REC after tick 24 of such a cycle: {late_fight} ticks")
    else:
        ok &= v(r, 'sense_wr') == 0 and v(r, 'lost_writes') == n and v(r, 'ram_diffs') == n and v(r, 'ba_float_n') == 0
        check(f"C8 {r} (negative control: the write is lost and the bench shows it)", ok,
              f"last bytes written in the second BA-low cycle: {n} (badline {l2['bad']}, sprite {l2['spr']}), lost "
              f"{v(r, 'lost_writes')}, RAM differences {v(r, 'ram_diffs')}")

print("C9  the BA/R/W//IO1//IO2 transceiver: let go with every line at its inactive level, kept for the first ticks of a DMA")
for r in DMA_RUNS:
    # BA is low at a release only where R/W is sensed during a stall (C8)
    exp_ba = v(r, 'ba_float_n')
    exp_start = 0 if r == 'x2' else 4
    ok = v(r, 'release_n') > 0 and v(r, 'release_low_ctl') == 0 and v(r, 'release_low_ba') == exp_ba
    ok &= v(r, 'start_n') > 0 and v(r, 'start_min') == exp_start and v(r, 'start_max') == exp_start
    ok &= v(r, 'ba_hi_vic_lo') == 0
    check(f"C9 {r}" + (" (negative control: no hand-over)" if r == 'x2' else ""), ok,
          f"{v(r, 'release_n')} releases, with R/W, /IO1 or /IO2 driven low in the tick before: {v(r, 'release_low_ctl')}, with BA low: "
          f"{v(r, 'release_low_ba')} (the cycles in which R/W is sensed: {exp_ba}); {v(r, 'start_n')} DMAs begun with BA high, "
          f"transceiver driven with BA, R/W, /IO1 and /IO2 high for {v(r, 'start_min')}..{v(r, 'start_max')} ticks (expected {exp_start}); "
          f"BA driven high while the VIC has it low: {v(r, 'ba_hi_vic_lo')} ticks")

print("C10 the turbo mode (issue #87) with a DMA cartridge: no access waits in a DMA cycle, /IO1 and /IO2 only in clean cycles "
      "and never while a cartridge holds /DMA, R/W never low for an access that waits nor in ticks 1 to 16, every /IO1 pulse one write (CPU_LOOP)")
for r in RUNS:
    viol = {k: v(r, k) for k in ('viol_deferred_in_dma', 'viol_select_after_turbo', 'viol_rw_deferred', 'viol_select_in_dma',
                                  'viol_io1_shape', 'viol_rw_vic_half')}
    check(f"C10 {r}", all(n == 0 for n in viol.values()) and 'viol_rw_vic_half' in S[r] and v(r, 'io1_pulses') == v(r, 'io1_writes'),
          f"turbo cycles {v(r, 'turbo_cycles')}, accesses waiting in {v(r, 'deferred_cycles')} cycles; DMAs {v(r, 'dma_starts')}, begun "
          f"after a turbo cycle {v(r, 'dma_starts_after_turbo')}, with an access waiting {v(r, 'dma_starts_with_deferred')} (a write to $DE00 "
          f"done after the DMA: {v(r, 'deferred_write_across_dma')}); first CPU cycle after a DMA with turbo slots "
          f"{v(r, 'first_cycle_after_dma_turbo')}; /IO1 pulses {v(r, 'io1_pulses')}, writes to $DE00 {v(r, 'io1_writes')}; "
          f"violations {sum(viol.values())} {viol if sum(viol.values()) else ''}")

print("Coverage (all DMA runs need badline and sprite stalls under verify and fetch)")
for r in DMA_RUNS:
    check(f"coverage {r}", all(v(r, f'rdstalls_{c}') > 0 and tot(r, c, 'fet') > 0 for c in CLS),
          f"verify: badline {v(r, 'rdstalls_bad')}, sprite {v(r, 'rdstalls_spr')}; fetch: badline {tot(r, 'bad', 'fet')}, "
          f"sprite {tot(r, 'spr', 'fet')}")

print("Information (not part of the verdict)")
for r in DMA_RUNS + ['late', 'neg']:
    fr = {k: n for k, n in S[r].items() if k.startswith('fightrw_')}
    names = {'0': 'stall', '1': 'recharge', '2': 'grace'}
    desc = ", ".join(f"{names[k.split('_')[1]]} branch, BA-low cycle {k.split('_')[2]}, tick {k.split('_')[3]}: {n}" for k, n in sorted(fr.items(), key=lambda x: -x[1]))
    print(f"  {r}: R/W driven both ways (FPGA high, REC low) in {v(r, 'fight_rw')} ticks [{desc}]; "
          f"address fights {v(r, 'fight_a')}, data fights {v(r, 'fight_d')}; same-level parallel drive R/W {v(r, 'par_rw')} ticks")
L = S['late']
print(f"  late: RAM differences {L.get('ram_diffs')}, mismatches " +
      "/".join(str(sum(L.get(f'mis_{c}_{i}', 0) for c in CLS)) for i in range(4)) +
      f", unserved counted accesses {L.get('unserved')}, lost writes {L.get('lost_writes')}, data fights {L.get('fight_d')}")
N = S['neg']
print(f"  neg: RAM differences {N.get('ram_diffs')}, grace cycles served per verify stall 4 in "
      f"{N.get('grace_bad_ver_4', 0) + N.get('grace_spr_ver_4', 0)} stalls")

if fails:
    print("RESULT: FAIL " + ", ".join(fails))
    sys.exit(1)
print("RESULT: PASS")
