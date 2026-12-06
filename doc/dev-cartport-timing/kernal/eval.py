#!/usr/bin/env python3
"""Summarize the Kernal Replace bench logs in runs/ (analysis only)."""
import glob, os, re, sys

W = os.environ["CARTPORT_KERNAL_WORK"]  # work folder: holds runs/ with the logs
R = os.path.join(W, 'runs')
PRE = re.compile(r'^[^:]*:[0-9]+:[0-9]+:@([0-9a-z.]+):\(report (?:note|error)\): ')


def load(tag):
    p = os.path.join(R, tag + '.log')
    if not os.path.exists(p):
        return None
    st, lines = {}, []
    for ln in open(p, errors='replace'):
        m = PRE.match(ln)
        body = PRE.sub('', ln).rstrip('\n')
        if body.startswith('STAT '):
            f = body.split()
            if len(f) >= 4:
                st[f[2]] = f[3]
        elif m:
            lines.append((m.group(1), body))
        elif 'error' in ln.lower() and 'report' not in ln:
            lines.append(('', 'ERROR ' + ln.strip()))
    return st, lines


def tags(prefix):
    return sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(R, prefix + '*.log')))


def sweeps():
    print('== K2 generic sweeps (MODE 2): class of the byte the CPU latched, per swept time (ns after PHI2 rise at the pin) ==')
    for t in tags('sw'):
        d = load(t)
        if not d:
            continue
        st, lines = d
        pts = []
        for _, b in lines:
            if b.startswith('SW '):
                f = dict(x.split('=', 1) for x in b.split()[2:])
                pts.append((float(f['TA']), float(f['TDR']), float(f['TGR']), f['class'], f['latched']))
        if not pts:
            print(f'  {t}: no points'); continue
        var = 0 if t.startswith('sw1') else (2 if t.startswith('sw2') else 1)
        name = ('TA (/GAME low)', 'TDR (data released, line floats to $FF at once)', 'TGR (/GAME released, data 5 ns before)')[var]
        seq = []
        for p in pts:
            if not seq or seq[-1][1] != p[3]:
                seq.append([p[var], p[3], p[var]])
            else:
                seq[-1][2] = p[var]
        runs = ', '.join(f'{a:.0f}..{c:.0f} {cl.strip()}' for a, cl, c in seq)
        print(f'  {t:16s} {name}: {runs}')


def actual_margins():
    print('== K2 TeensyROM timing: /GAME release vs. earliest working release (14 ticks - T_OUT - T_IN after P), assert vs. latest (13 ticks - T_OUT - T_IN) ==')
    rows = []
    for t in tags('act'):
        d = load(t)
        if not d:
            continue
        st, lines = d
        ntsc = '_ntsc_' in t
        tick = 30.556 if ntsc else 31.718
        to, ti = (8, 5) if '_fast_' in t else ((16, 12) if '_slow_' in t else (12, 8))
        lat_rel = 14 * tick - to - ti
        lat_ass = 13 * tick - to - ti
        sv = [b for _, b in lines if b.startswith('SERVE ')]
        if not sv:
            continue
        b = sv[-1]
        num = lambda key: float(re.search(key + r' P\+([0-9.]+)', b).group(1))
        g_lo, g_hi, fdrop = num('/GAME low'), num('/GAME high'), num('FPGA data driver off at pin')
        r_lo = num('/ROMH low')
        fight = float(re.search(r'data fight ([0-9.]+)', b).group(1))
        ok = st.get('kread_hiram1_TR', '?') + '/' + st.get('tr_serves', '?')
        rows.append((t, g_lo, lat_ass, g_hi, lat_rel, fight, r_lo - g_lo, ok))
        print(f'  {t:28s} /GAME low P+{g_lo:5.1f} (latest {lat_ass:5.1f}, margin {lat_ass - g_lo:5.1f}) | /GAME high P+{g_hi:5.1f} '
              f'(earliest {lat_rel:5.1f}, margin {g_hi - lat_rel:+6.1f}) | fight {fight:4.1f} | /GAME->/ROMH {r_lo - g_lo:4.1f} | TR byte latched {ok}')
    if rows:
        print(f'  fight min/max {min(r[5] for r in rows):.1f}/{max(r[5] for r in rows):.1f} ns; /GAME->/ROMH at the pins min/max '
              f'{min(r[6] for r in rows):.1f}/{max(r[6] for r in rows):.1f} ns')


def actual():
    print('== K2 TeensyROM timing (MODE 1, part B): served KERNAL reads ==')
    print('  tag                         served  TR  ROM RAM FF  X  OTH | data fight ns min/max | first SERVE line')
    for t in tags('act'):
        d = load(t)
        if not d:
            continue
        st, lines = d
        g = lambda k: st.get(k, '?')
        first = next((b for _, b in lines if b.startswith('SERVE ')), '')
        first = first.split('; ', 1)[-1] if first else ''
        print(f'  {t:28s} {g("tr_serves"):>5s} {g("kread_hiram1_TR"):>4s} {g("kread_hiram1_ROM"):>3s} {g("kread_hiram1_RAM"):>3s} '
              f'{g("kread_hiram1_FF"):>2s} {g("kread_hiram1_X"):>2s} {g("kread_hiram1_OTH"):>3s} | {g("serve_cont_min_ns"):>5s}/{g("serve_cont_max_ns"):>5s} | {first}')


def senses(prefix, title):
    print(f'== {title} ==')
    keys = ['tr_senses', 'tr_waitbus', 'sense_hiram1_n', 'sense_hiram1_ok', 'sense_hiram0_n', 'sense_hiram0_ok',
            'sense_hiram1_after_bawait', 'sense_hiram0_after_bawait',
            'sense_hiram1_validbefore_min_ns', 'sense_hiram1_validafter_min_ns', 'sense_hiram0_validbefore_min_ns', 'sense_hiram0_validafter_min_ns',
            'sense_sample_after_phi2rise_min_ns', 'sense_sample_after_phi2rise_max_ns',
            'kread_hiram1_TR', 'kread_hiram1_ROM', 'kread_hiram1_RAM', 'kread_hiram1_FF', 'kread_hiram1_X', 'kread_hiram1_OTH',
            'kread_hiram0_TR', 'kread_hiram0_ROM', 'kread_hiram0_RAM', 'kread_hiram0_FF', 'kread_hiram0_X', 'kread_hiram0_OTH',
            'ramread_n', 'ramread_bad', 'ramwrite_01', 'ramwrite_other', 'ramwrite_during_dma', 'io_select_during_dma_ticks', 'ram_diffs',
            'stolen_cycles', 'dma_episodes', 'dma_episode_max_cycles', 'grace_activations', 'grace_cycles_served',
            'cont_addr_fight_ns', 'cont_addr_fight_n', 'cont_addr_fight_max_ns', 'cont_addr_both_ns',
            'cont_data_fight_ns', 'cont_data_fight_n', 'cont_data_fight_max_ns', 'serve_cont_min_ns', 'serve_cont_max_ns',
            'dma_low_max_ns', 'cpu_pc_end']
    for t in tags(prefix):
        d = load(t)
        if not d:
            continue
        st, lines = d
        hist = {k: v for k, v in st.items() if k.startswith('dma_episodes_with_bahigh_cycles_')}
        out = [f'{k}={st[k]}' for k in keys if k in st and st[k] not in ('0',) or k in ('ramread_bad', 'ramwrite_other', 'io_select_during_dma_ticks', 'ram_diffs') and k in st]
        print(f'  {t}: ' + ' '.join(out) + ' ' + ' '.join(f'bahigh_stolen_per_episode_{k.rsplit("_", 1)[1]}={v}' for k, v in sorted(hist.items())))
        bad = [b for _, b in lines if b.startswith(('SENSE ', 'RAMWRITE', 'IODMA', 'BADLATCH', 'RAMDIFF', 'ERROR')) and ('ok=false' in b or not b.startswith('SENSE '))]
        for b in bad[:6]:
            print('      ' + b)


if __name__ == '__main__':
    what = sys.argv[1:] or ['sw', 'act', 'k3', 'k1']
    if 'sw' in what:
        sweeps()
    if 'act' in what:
        actual()
        actual_margins()
    if 'k3' in what:
        senses('k3', 'K3 Skoe sense (MODE 3)')
    if 'k1' in what:
        senses('k1', 'K1 DMA sense (MODE 1, part A with VIC stalls)')
