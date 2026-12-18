#!/usr/bin/env python3
"""Evaluates the turbo runs of tb_recirq (run.sh turbo): the CMD test with a genuine REU (the behavioral REC of the
bench) while the turbo mode (issue #87) is on.

usage: eval_turbo.py <builddir> <tag> [<tag> ...]

Run tags are tu_<scenario>_<speed>, speed off (turbo off), 0 (Smart 2x), 1 (3x) or 2 (4x). eval.py does not apply
here: its model of the CPU and its checks of /IO2 see one CPU access per C64 cycle. Checked per run:

  R   every iteration that ends stores $FA = 0 and $FC = $F0
  W   the REC sees the register writes of the program, in its order and with its values, once each
  S   status D0 after part 1 and F0 after part 2, read once each (register 0)
  P4  the FPGA releases the BA, R/W, /IO1, /IO2 transceiver only with all four lines high; no bus fight on the
      address lines, R/W or the data bus (masks of the .trc)
  T   the monitors of the bench (tb_turbo_mon): no access waits in a cycle served to the DMA master, no /IO1 or
      /IO2 after a turbo slot, no R/W low for an access that waits; and coverage: the runs with the turbo mode on
      have turbo cycles and waiting accesses, the run with it off has none
  E   display off: the REC's events of every iteration (register writes, /DMA, its accesses with their data,
      status, status reads; no cycle numbers) are the same as with the turbo mode off

Ends with RESULT: PASS or RESULT: FAIL.

done by sy2002 in 2026 and licensed under GPL v3"""
import sys, os, re, collections
B, TAGS = sys.argv[1], sys.argv[2:]
PROG_WR = ["WR 10 00", "WR 2 00", "WR 4 00", "WR 5 00", "WR 6 00", "WR 8 00", "WR 3 50", "WR 7 01", "WR 9 C0",
           "WR 1 B0", "WR 9 A0", "WR 1 B3", "WR 9 00"]
NOTE = re.compile(r'\(report note\): (\w+) (\S+) ?(.*)$')
fails, seqs, info = [], {}, {}


def bad(tag, msg):
    fails.append(f"[{tag}] {msg}")


for tag in TAGS:
    stat, it, ends, cur, probs = {}, collections.OrderedDict(), {}, None, 0
    n0 = len(fails)
    for ln in open(os.path.join(B, tag + ".log"), errors="replace"):
        m = NOTE.search(ln)
        if not m:
            if "error" in ln.lower() or "failure" in ln.lower():
                bad(tag, "simulation: " + ln.strip()[:160])
            continue
        k, rest = m.group(1), m.group(3).split()
        if k == "REL":
            cur = int(rest[0]); it[cur] = []
        elif k == "EV" and cur is not None:
            it[cur].append(" ".join(rest[2:]))
        elif k == "END":
            ends[int(rest[0])] = (rest[4], rest[6])
        elif k == "STAT":
            stat[rest[0]] = int(rest[1])
        elif k == "OE" and len(rest) > 3 and rest[2] == "C" and rest[3] != "1111":
            bad(tag, "P4 transceiver released with a line low: " + m.group(3))
        elif k in ("TRAP", "TURBOVIOL"):
            bad(tag, f"{k} {m.group(3)}")
    if "iterations" not in stat:
        bad(tag, "the run did not end with its statistics")
    done = [k for k in it if k in ends]
    if len(done) < 16:
        bad(tag, f"only {len(done)} iterations ended")
    for k in done:
        if ends[k] != ("00", "F0"):
            bad(tag, f"R iteration {k}: $FA = ${ends[k][0]}, $FC = ${ends[k][1]}")
        wr = [" ".join(e.split()[:3]) for e in it[k] if e.startswith("WR")]
        if wr != PROG_WR:
            bad(tag, f"W iteration {k}: the REC saw {wr}")
        st = [e for e in it[k] if e.startswith(("STATUS", "RD0"))]
        if st != ["STATUS D0", "RD0 D0", "STATUS F0", "RD0 F0"]:
            bad(tag, f"S iteration {k}: {st}")
    fights = 0
    for ln in open(os.path.join(B, tag + ".trc")):
        f = ln.split()
        if len(f) > 18 and (f[15] != "0" or f[16] != "0" or f[17] != "0"):
            fights += 1
    if fights:
        bad(tag, f"P4 {fights} cycles with a bus fight")
    for v in ("viol_deferred_in_dma", "viol_select_after_turbo", "viol_rw_deferred"):
        if stat.get(v, -1) != 0:
            bad(tag, f"T {v} = {stat.get(v)}")
    speed = tag.rsplit("_", 1)[1]
    if speed == "off" and (stat.get("turbo_cycles", -1) != 0 or stat.get("deferred_ticks", -1) != 0):
        bad(tag, f"T turbo off, but turbo cycles {stat.get('turbo_cycles')} and waiting ticks {stat.get('deferred_ticks')}")
    if speed != "off" and (stat.get("turbo_cycles", 0) == 0 or stat.get("deferred_ticks", 0) == 0):
        bad(tag, "T coverage: the turbo mode is on, but there is no turbo cycle or no waiting access")
    seqs[tag] = [tuple(it[k]) for k in done]
    info[tag] = (len(done), stat)
    print(f"  {'ok  ' if len(fails) == n0 else 'FAIL'} {tag}: {len(done)} iterations; turbo cycles {stat.get('turbo_cycles')}, "
          f"waiting accesses in {stat.get('deferred_cycles')} cycles ({stat.get('deferred_ticks')} ticks), DMAs {stat.get('dma_starts')} "
          f"(after a turbo cycle {stat.get('dma_starts_after_turbo')}, with an access waiting {stat.get('dma_starts_with_deferred')}), "
          f"first CPU cycle after a DMA with turbo slots {stat.get('first_cycle_after_dma_turbo')}")
print("  E: the REC's events with the turbo mode on against off (display off)")
for tag in TAGS:
    sc, speed = tag[3:].rsplit("_", 1)
    ref = f"tu_{sc}_off"
    if speed == "off" or sc.endswith("don") or sc in ("don", "spr") or ref not in seqs:
        continue
    a, b = seqs[ref], seqs[tag]
    n = min(len(a), len(b))
    d = [i for i in range(n) if a[i] != b[i]]
    print(f"  {'ok  ' if n and not d else 'FAIL'} {tag}: {n} iterations against {ref}, {len(d)} differ")
    if not n or d:
        bad(tag, f"E {len(d)} of {n} iterations differ from {ref}" + (f"; first: {' | '.join(b[d[0]])}" if d else ""))
for f in fails[:40]:
    print("   " + f)
print("RESULT: PASS" if not fails else f"RESULT: FAIL {len(fails)} findings")
