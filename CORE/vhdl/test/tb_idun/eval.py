#!/usr/bin/env python3
"""Evaluate the logs of tb_idun (see run.sh).

usage: eval.py <check> <log> [<log> ...]
  check = green     the code under test: no wrong byte and no start of a wrong handler at any gap of the logs,
                    every CPU read right, self-check 0, cartridge started, both directions covered, and every
                    select of a CPU access (/ROML and /IO1 must occur) falls at least one full clk_main_i tick
                    (the period of the run, tick_fs of the SELW lines) after the last change of an address pin
                    or of R/W
          red       negative control (the base): no false start for a gap <= 0; for 0 < gap <= 9 ns the false
                    starts of the ROM handlers at gap / 10 ns (+-0.05) per read at risk; every wrong byte is
                    right byte OR junk byte (gaps up to 30 ns: beyond 40 ns the wrong handler, which samples the
                    address 40 ns after its start, sees the old address itself)
          margin    report: the smallest gap with a false start per class; PASS if no false start of a ROM
                    handler below 25 ns
          report    tables only, PASS
A log without observer lines (OBS) or without select statistics (SELW) is a failure for every check.
Prints the tables and "CHECK <check>: PASS" or "CHECK <check>: FAIL ..."; exit status 0 only on PASS.
"""
import collections
import sys

CLS = {0: "$80xx, VIC A8=0", 1: "$80xx, VIC A8=1 (risk)", 2: "$81xx, VIC A8=1", 3: "$81xx, VIC A8=0 (risk)",
       4: "$DE00/1, VIC A6..A1/=63", 5: "$DE00/1, VIC A6..A1=63 (risk)", 6: "$DE02, VIC A7..A1/=0",
       7: "$DE02, VIC A7..A1=0 (risk)"}

check, logs = sys.argv[1], sys.argv[2:]
obs = collections.defaultdict(lambda: [0, 0, 0, 0])      # (tag, gap, cls) -> reads, wrong, orjunk, wtrig
lost = collections.defaultdict(int)                       # (tag, gap) -> IO handler starts with A0=0 outside $DE00
ends, selfs, mis = {}, collections.Counter(), collections.Counter()
selw = collections.defaultdict(list)          # tag -> select pulse statistics (sel 0..3 = /ROML /ROMH /IO1 /IO2)
selstat = {}                                   # (tag, sel) -> fields of its SELW line
SELNAME = ("/ROML", "/ROMH", "/IO1", "/IO2")
for fn in logs:
    for line in open(fn, errors="replace"):
        w = line.split()
        if not w:
            continue
        if w[0] == "OBS":
            d = dict(x.split("=", 1) for x in w[2:])
            k = (w[1], int(d["gap"]), int(d["cls"]))
            for i, n in enumerate(("reads", "wrong", "orjunk", "wtrig")):
                obs[k][i] += int(d[n])
            lost[(w[1], int(d["gap"]))] = max(lost[(w[1], int(d["gap"]))], 0)
            lost[(w[1], int(d["gap"]), d["ph"])] = int(d["lost"])
        elif w[0] == "END":
            ends[w[1]] = dict(x.split("=", 1) for x in w[2:])
        elif w[0] == "SELF":
            selfs[w[1]] += 1
        elif w[0] == "MIS":
            mis[w[1]] += 1
        elif w[0] == "SELW":
            selw[w[1]].append(" ".join(w[2:]))
            sd = dict(x.split("=", 1) for x in w[2:])
            selstat[(w[1], int(sd["sel"]))] = sd

tags = sorted(set(k[0] for k in obs) | set(ends))
errors = []


def lost_sum(tag, gap):
    return sum(v for k, v in lost.items() if len(k) == 3 and k[0] == tag and k[1] == gap)


for tag in tags:
    e = ends.get(tag)
    if e is None:
        errors.append(f"{tag}: no END line (simulation did not finish)")
        continue
    print(f"== {tag}: outcome={e['outcome']} (1 = cartridge started) CPU reads of the cartridge {e['cpu_reads']}, "
          f"wrong {e['cpu_wrong']}, self-check mismatches {e['selfcheck']}, primary model false starts {e['pri_wrong_trig']}")
    for x in selw[tag]:
        print(f"   select pulses at the pins (sel 0..3 = /ROML /ROMH /IO1 /IO2): {x}")
    gaps = sorted(set(k[1] for k in obs if k[0] == tag))
    if not gaps:
        errors.append(f"{tag}: no observer lines (OBS) in the log")
        continue
    if not selw[tag]:
        errors.append(f"{tag}: no select statistics (SELW) in the log")
    print(f"   gap ps | per class: reads / false starts of the wrong handler / wrong bytes (= right OR junk)    | IO starts lost")
    print("   " + " " * 7 + "".join(f"{('c' + str(c)):>21}" for c in range(8)))
    for g in gaps:
        row = ""
        for c in range(8):
            v = obs.get((tag, g, c))
            row += f"{(f'{v[0]}/{v[3]}/{v[1]}({v[2]})' if v else '-'):>21}"
        print(f"   {g:7d}{row}   {lost_sum(tag, g)}")
    print("   classes: " + "; ".join(f"c{c} {t}" for c, t in CLS.items()))
    # first gap with a false start / a wrong byte per class
    firsts = []
    for c in range(8):
        fs = [g for g in gaps if obs.get((tag, g, c), [0, 0, 0, 0])[3] > 0]
        fw = [g for g in gaps if obs.get((tag, g, c), [0, 0, 0, 0])[1] > 0]
        if fs or fw:
            firsts.append(f"c{c}: first false start at {min(fs) if fs else '-'} ps, first wrong byte at {min(fw) if fw else '-'} ps")
    print("   " + ("; ".join(firsts) if firsts else "no false start and no wrong byte at any gap"))

    if check == "green":
        for k in range(4):
            sd = selstat.get((tag, k))
            if sd is None or int(sd["cpu_pulses"]) == 0:
                if k in (0, 2):
                    errors.append(f"{tag}: no {SELNAME[k]} of a CPU access at the pins: address-to-select time not checked")
                continue
            d, tick = int(sd["cpu_addr_to_fall_min_fs"]), int(sd["tick_fs"])
            print(f"   {SELNAME[k]} of CPU accesses: {sd['cpu_pulses']} pulses, falls at least {d / 1e6:.3f} ns after the last change "
                  f"of an address pin or of R/W (one tick = {tick / 1e6:.3f} ns)")
            if d < tick:
                errors.append(f"{tag}: {SELNAME[k]} of a CPU access falls {d / 1e6:.3f} ns after the address or R/W, less than one tick ({tick / 1e6:.3f} ns)")
        if e["outcome"] != "1":
            errors.append(f"{tag}: the cartridge was not started (outcome {e['outcome']})")
        for n in ("cpu_wrong", "selfcheck", "pri_wrong_trig"):
            if e[n] != "0":
                errors.append(f"{tag}: {n} = {e[n]}")
        for c in (1, 3, 5, 7):
            if sum(obs.get((tag, g, c), [0])[0] for g in gaps) == 0:
                errors.append(f"{tag}: no read of class c{c} ({CLS[c]}): direction not covered")
        bad = [(g, c, obs[(tag, g, c)]) for g in gaps for c in range(8) if obs.get((tag, g, c), [0, 0, 0, 0])[1] or obs.get((tag, g, c), [0, 0, 0, 0])[3]]
        for g, c, v in bad[:10]:
            errors.append(f"{tag}: gap {g} ps class c{c}: {v[3]} false starts, {v[1]} wrong bytes of {v[0]} reads")
        lg = [g for g in gaps if lost_sum(tag, g)]
        if lg:
            errors.append(f"{tag}: IO handler started for another address (FIFO byte lost) at gaps {lg[:5]} ps")
    elif check == "red":
        if e["selfcheck"] != "0":
            errors.append(f"{tag}: self-check mismatches {e['selfcheck']}")
        print("   rate of false starts per read at risk (ROM): gap ps | c1 measured  expected | c3 measured  expected")
        for g in gaps:
            r1, r3 = obs.get((tag, g, 1), [0, 0, 0, 0]), obs.get((tag, g, 3), [0, 0, 0, 0])
            exp = min(max(g / 10000.0, 0.0), 1.0)
            m1 = r1[3] / r1[0] if r1[0] else float("nan")
            m3 = r3[3] / r3[0] if r3[0] else float("nan")
            print(f"   {g:7d} | {m1:9.3f} {exp:9.3f} | {m3:9.3f} {exp:9.3f}")
            for c, r, m in ((1, r1, m1), (3, r3, m3)):
                if r[0] < 50:
                    continue
                if g <= 0 and r[3]:
                    errors.append(f"{tag}: class c{c} false starts at gap {g} ps (address first)")
                if 0 < g <= 9000 and abs(m - exp) > 0.05:
                    errors.append(f"{tag}: class c{c} gap {g} ps: false start rate {m:.3f}, expected {exp:.3f}")
                if g <= 30000 and r[1] != r[2]:   # above about 40 ns the wrong handler samples the old address itself
                    errors.append(f"{tag}: class c{c} gap {g} ps: {r[1] - r[2]} wrong bytes are not right OR junk")
        if not any(obs.get((tag, g, 1), [0, 0, 0, 0])[1] for g in gaps if 0 < g <= 9000):
            errors.append(f"{tag}: no wrong byte at all for 0 < gap <= 9 ns: the bench does not see the race")
    elif check == "margin":
        fs = [g for g in gaps for c in (0, 1, 2, 3) if obs.get((tag, g, c), [0, 0, 0, 0])[3] > 0]
        if fs and min(fs) < 25000:
            errors.append(f"{tag}: a ROM handler starts falsely at a gap of {min(fs)} ps (< 25 ns)")

for tag in tags:
    if mis[tag]:
        print(f"   {tag}: {mis[tag]} MIS lines (first wrong bytes per observer process) in the log")
if check not in ("green", "red", "margin", "report"):
    errors.append(f"unknown check {check}")
if errors:
    print(f"CHECK {check}: FAIL " + " | ".join(errors[:12]) + (f" | ... ({len(errors)} errors)" if len(errors) > 12 else ""))
    sys.exit(1)
print(f"CHECK {check}: PASS")
