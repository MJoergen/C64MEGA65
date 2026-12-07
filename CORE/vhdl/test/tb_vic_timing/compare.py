#!/usr/bin/env python3
"""Check a tb_vic trace cycle by cycle against VICE's VIC-II.

usage: compare.py <vicii-chip-model.c> <trace> --std pal|ntsc [--mask N]
                  [--late C] [--d011 N] [--spry N] [--rcmp N]
                  [--w1 L,C,R,V] [--w2 L,C,R,V]
                  [--expect-start first|second|none] [--quiet] [--oneline]

--oneline prints a single line for a passing trace (details on failure).
The options repeat the generics of tb_vic.vhd, so that the script knows the
register writes of the scenario. Numbers may be decimal or 0x-prefixed hex.

The script runs an abstract model of VICE's VIC-II (vicii-cycle.c and
vicii-fetch.c of VICE, driven by the cycle tables cycle_tab_pal and
cycle_tab_ntsc of vicii-chip-model.c) from line 1 of frame 0 on, applies the
register writes of the scenario, and compares every logged cycle:

  * BA, the access in the VIC half (Phi1) and in the CPU half (Phi2);
  * RC and the idle state in every cycle, VC while the VIC is in display state
    (in idle state VC is not used);
  * the raster IRQ line;
  * the line length (63 PAL, 65 NTSC) of every logged line, and that every
    logged cycle exists in VICE's frame and is logged only once.

VICE semantics that the model follows:

  * line 0 starts one cycle later: its RASTER value appears in cycle 2, so
    the bench cycle C of line 0 is VICE cycle C+1, and the bench cycle 64
    (PAL) / 66 (NTSC) of the last line is VICE cycle 1 of line 0;
  * sprite DMA is switched on at a ChkSprDma cycle if the sprite is enabled
    and its Y equals RASTER AND $FF, and switched off at UpdateMcBase
    (cycle 16) once MCBASE reached 63, so sprites 3 to 7 fetch their last
    row in cycles 1 to 10 of the line after the last DMA line;
  * in idle state a g-access reads $3FFF, or $39FF with ECM ("E"); an Idle
    cycle reads $3FFF in every mode;
  * a CPU-half access (c-access, sprite data) takes place only after BA has
    been low for three cycles (VICE: prefetch_cycles); before that the VIC
    does not own the CPU half;
  * a register write lands in the CPU half of its cycle, after that cycle's
    sprite DMA check.

Exit status 0 and "RESULT: PASS" only if there is no difference except the
one accepted PAL difference class (see accepted_pal_quirk below).
"""
import re
import sys


def parse_tables(path):
    src = open(path).read()
    tabs = {}
    for name in ("cycle_tab_pal", "cycle_tab_ntsc"):
        m = re.search(r"static const struct ViciiCycle %s\[\] = \{(.*?)\n\};" % name, src, re.S)
        rows = {}
        for r in re.finditer(r"\{\s*(Phi[12])\((\d+)\),\s*0x[0-9a-f]+,\s*([^,]+?),\s*(\w+(?:\([\d, ]+\))?),"
                             r"\s*(\w+(?:\([\d, ]+\))?),\s*([^}]+?)\s*\}", m.group(1)):
            phase, cyc, vis, fetch, ba, flags = r.groups()
            rows[(int(cyc), phase)] = (fetch.strip(), ba.strip(),
                                       set(f.strip() for f in flags.split("|")))
        tabs[name] = rows
    return tabs


def spr_list(s):
    m = re.match(r"\w+\(([\d, ]+)\)", s)
    return [int(x) for x in m.group(1).split(",")] if m else []


def num(s):
    return int(s, 0)


def parse_args(argv):
    opt = {"std": None, "mask": 0, "late": 0, "d011": 0x1B, "spry": 100, "rcmp": 100,
           "w": [], "expect": None, "quiet": False, "oneline": False}
    pos = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--quiet":
            opt["quiet"] = True
        elif a == "--oneline":
            opt["oneline"] = True
        elif a in ("--std", "--mask", "--late", "--d011", "--spry", "--rcmp",
                   "--w1", "--w2", "--expect-start"):
            v = argv[i + 1]
            i += 1
            if a == "--std":
                opt["std"] = v
            elif a in ("--w1", "--w2"):
                l, c, r, val = (num(x) for x in v.split(","))
                if l >= 0:
                    opt["w"].append((l, c, r, val))
            elif a == "--expect-start":
                opt["expect"] = v
            else:
                opt[a[2:]] = num(v)
        else:
            pos.append(a)
        i += 1
    if len(pos) != 2 or opt["std"] not in ("pal", "ntsc"):
        sys.exit(__doc__)
    return pos[0], pos[1], opt


# The one accepted PAL difference class. It is older than the NTSC fix of
# issue #260 (the VIC before the fix behaves the same): on a badline on which
# sprite 0's DMA is active, the VIC keeps the CPU half of cycles 55 to 57 and
# reads $3FFF there ("I"), while VICE does no access in these half-cycles.
# The CPU cannot see it: BA has been low since cycle 12 and stays low. The
# rule applies only where BA has been low for at least four cycles in the
# model (the CPU is stopped; VICE would allow a CPU-half access there), and BA
# and the VIC-half access must still match VICE exactly.
def accepted_pal_quirk(std, cyc, badline, spr0_dma, low, got, exp):
    return (std == "pal" and badline and spr0_dma and 55 <= cyc <= 57 and low >= 4 and
            got[0] == exp[0] and got[1] == exp[1] and got[2] == "I" and exp[2] == "-")


class Vice:
    """Abstract VICE VIC-II: only what BA, the accesses, RC, VC, idle and IRQ need."""

    def __init__(self, tab, std, opt):
        self.tab = tab
        self.std = std
        self.ncyc = 63 if std == "pal" else 65
        self.nlines = 312 if std == "pal" else 263
        self.d011 = 0
        self.rcmp = 0
        self.d015 = 0
        self.d01a = 0
        self.spry = [0] * 8
        self.dma = [False] * 8
        self.mc = [0] * 8
        self.mcbase = [0] * 8
        self.vc = self.vcbase = 0
        self.rc = 7
        self.idle = True
        self.allow_bad = False
        self.latch = False
        self.irq_trig = False
        self.raster = 0
        self.lowcount = 0
        self.dma_start = None      # (line, cycle) of sprite 0's DMA start
        # register writes: (frame 0, bench line, bench cycle) -> list of (reg, val)
        self.writes = {}
        init = [(5, 0x18, 0x14), (6, 0x11, opt["d011"])]
        init += [(7 + k, 2 * k + 1, opt["spry"]) for k in range(8)]
        init += [(15, 0x12, opt["rcmp"] & 0xFF), (16, 0x1A, 0x01), (17, 0x15, opt["mask"])]
        for (l, r, v) in init:
            self.writes.setdefault((l, 3), []).append((r, v))
        for (l, c, r, v) in opt["w"]:
            self.writes.setdefault((l, c), []).append((r, v))
        if opt["late"]:
            self.writes.setdefault((100, opt["late"]), []).append((0x15, 0x01))

    def bench_pos(self, line, cyc):
        """VICE (line, cycle) -> bench (line, cycle)."""
        if line == 0:
            return (self.nlines - 1, self.ncyc + 1) if cyc == 1 else (0, cyc - 1)
        return (line, cyc)

    def write(self, reg, val):
        if reg == 0x11:
            self.d011 = val
            self.rcmp = (self.rcmp & 0xFF) | ((val & 0x80) << 1)
        elif reg == 0x12:
            self.rcmp = (self.rcmp & 0x100) | val
        elif reg == 0x15:
            self.d015 = val
        elif reg == 0x19:
            if val & 1:
                self.latch = False
        elif reg == 0x1A:
            self.d01a = val
        elif reg <= 0x0F and reg & 1:
            self.spry[reg >> 1] = val

    def badline(self):
        return (self.allow_bad and 0x30 <= self.raster <= 0xF7 and
                (self.raster & 7) == (self.d011 & 7))

    def step(self, frame, line, cyc):
        """One VICE cycle; returns the expected trace values at its end."""
        if line != 0 and cyc == 1:
            self.raster = line
        if line == 0 and cyc == 2:
            self.raster = 0
            self.vcbase = 0
        if self.raster == 0x30 and self.d011 & 0x10:
            self.allow_bad = True
        if self.raster == 0xF7:
            self.allow_bad = False
        if self.raster == self.rcmp:
            if not self.irq_trig:
                self.latch = True
            self.irq_trig = True
        else:
            self.irq_trig = False
        bad = self.badline()
        if bad:
            self.idle = False
        f1, ba1, fl1 = self.tab[(cyc, "Phi1")]
        f2, ba2, fl2 = self.tab[(cyc, "Phi2")]
        # Phi1: sprite DMA check, sprite display check, BA, VIC-half access
        if "ChkSprDma" in fl1:
            for i in range(8):
                if (self.d015 >> i) & 1 and self.spry[i] == (self.raster & 0xFF) and not self.dma[i]:
                    self.dma[i] = True
                    self.mcbase[i] = 0
                    if i == 0:
                        self.dma_start = (line, cyc)
        if "ChkSprDisp" in fl1:
            for i in range(8):
                self.mc[i] = self.mcbase[i]
        ba = "1"
        if ba1 == "BaFetch" and bad:
            ba = "0"
        if ba1.startswith("BaSpr") and any(self.dma[n] for n in spr_list(ba1)):
            ba = "0"
        self.lowcount = self.lowcount + 1 if ba == "0" else 0
        spr0 = self.dma[0]
        if f1 == "FetchG":
            if not self.idle:
                p1 = "G"
                self.vc = (self.vc + 1) & 0x3FF
            else:
                p1 = "E" if self.d011 & 0x40 else "I"
        elif f1.startswith("SprPtr"):
            p1 = "P%d" % spr_list(f1)[0]
        elif f1.startswith("SprDma1"):
            n = spr_list(f1)[0]
            if self.dma[n]:
                p1 = "S"
                self.mc[n] = (self.mc[n] + 1) & 0x3F
            else:
                p1 = "I"
        elif f1 == "Refresh":
            p1 = "R"
        else:
            p1 = "I"
        # Phi2: CPU-half access, VC / RC / MCBASE updates, CPU register write
        p2 = "-"
        if f2 == "FetchC":
            if bad and self.lowcount >= 4:
                p2 = "C"
        elif f2.startswith("SprDma"):
            n = spr_list(f2)[0]
            if self.dma[n]:
                if self.lowcount >= 4:
                    p2 = "S"
                self.mc[n] = (self.mc[n] + 1) & 0x3F
        if "UpdateVc" in fl2:
            self.vc = self.vcbase
            if bad:
                self.rc = 0
        if "UpdateRc" in fl2:
            if self.rc == 7:
                self.idle = True
                self.vcbase = self.vc
            if not self.idle or bad:
                self.rc = (self.rc + 1) & 7
                self.idle = False
        if "UpdateMcBase" in fl2:
            for i in range(8):
                if self.dma[i]:
                    self.mcbase[i] = self.mc[i]
                    if self.mcbase[i] == 63:
                        self.dma[i] = False
        if frame == 0:
            for (r, v) in self.writes.get(self.bench_pos(line, cyc), []):
                self.write(r, v)
        irq = "0" if (self.latch and self.d01a & 1) else "1"
        return {"BA": ba, "P1": p1, "P2": p2, "RC": str(self.rc), "IDLE": "1" if self.idle else "0",
                "IRQ": irq, "VC": str(self.vc), "bad": bad, "spr0": spr0, "low": self.lowcount}


def main():
    vice_c, trace, opt = parse_args(sys.argv[1:])
    std = opt["std"]
    tab = parse_tables(vice_c)["cycle_tab_" + std]
    model = Vice(tab, std, opt)
    ncyc, nlines = model.ncyc, model.nlines
    chk = 55 if std == "pal" else 56          # first ChkSprDma cycle in VICE

    # trace records -> VICE positions (frame, line, cycle)
    recs = {}
    order = []
    dups = []
    frame = 0
    prev_l = None
    for ln in open(trace):
        d = dict(kv.split("=") for kv in ln.split())
        bl, bc = int(d["L"]), int(d["C"])
        if bl == 0 and prev_l is not None and prev_l != 0:
            frame += 1
        prev_l = bl
        if bl == 0:
            pos = (frame, 0, bc + 1)
        elif bl == nlines - 1 and bc == ncyc + 1:
            pos = (frame + 1, 0, 1)
        else:
            pos = (frame, bl, bc)
        if pos in recs:
            dups.append(pos)
        recs[pos] = d
        order.append(pos)
    if not order:
        print("== %s: empty trace" % trace.split("/")[-1])
        print("RESULT: FAIL empty trace")
        return 1
    last = order[-1]

    vice_mism, accepted, state_mism, irq_mism, len_mism = [], [], [], [], []
    rc_cycles, vc_cycles = set(), set()
    lens = {}
    visited = set()
    prev = None
    f, l, c = 0, 1, 1
    while (f, l, c) <= last:
        e = model.step(f, l, c)
        d = recs.get((f, l, c))
        if d is not None:
            visited.add((f, l, c))
            lens[(f, l)] = lens.get((f, l), 0) + 1
            got = (d["BA"], d["P1"], d["P2"])
            exp = (e["BA"], e["P1"], e["P2"])
            if got != exp:
                if accepted_pal_quirk(std, c, e["bad"], e["spr0"], e["low"], got, exp):
                    accepted.append((l, c))
                else:
                    vice_mism.append((l, c, "got BA=%s P1=%-2s P2=%s   VICE BA=%s P1=%-2s P2=%s" % (got + exp)))
            for k in ("RC", "IDLE"):
                if d[k] != e[k]:
                    state_mism.append((l, c, "%s got %s VICE %s" % (k, d[k], e[k])))
            if e["IDLE"] == "0" and d["VC"] != e["VC"]:
                state_mism.append((l, c, "VC got %s VICE %s" % (d["VC"], e["VC"])))
            if d["IRQ"] != e["IRQ"]:
                irq_mism.append((l, c, "IRQ got %s VICE %s" % (d["IRQ"], e["IRQ"])))
            if prev is not None and prev[0] == (f, l):
                pd = prev[1]
                if pd["RC"] != d["RC"]:
                    rc_cycles.add(c)
                if e["IDLE"] == "0" and int(d["VC"]) not in (int(pd["VC"]), (int(pd["VC"]) + 1) & 0x3FF):
                    vc_cycles.add(c)
            prev = ((f, l), d)
        c += 1
        if c > ncyc:
            c = 1
            l += 1
            if l >= nlines:
                l = 0
                f += 1
    for k, n in sorted(lens.items()):
        if n != ncyc:
            len_mism.append((k[1], 0, "line has %d cycles, VICE %d" % (n, ncyc)))

    # late sprite 0 enable: how did the DMA start?
    start_msg = ""
    start_fail = False
    if opt["expect"]:
        exp_cyc = {"first": chk, "second": chk + 1, "none": None}[opt["expect"]]
        mstart = model.dma_start[1] if model.dma_start and model.dma_start[0] == 100 else None
        ba_low = [cc for (ff, ll, cc), d in recs.items() if ll == 100 and d["BA"] == "0"]
        tstart = min(ba_low) if ba_low else None
        s_seen = any(d["P1"] == "S" or d["P2"] == "S" for d in recs.values())
        start_msg = "   sprite 0 DMA start: expected %s check (cycle %s), VICE model %s, trace BA low from %s, sprite data %s" % (
            opt["expect"], exp_cyc, mstart, tstart, "fetched" if s_seen else "not fetched")
        if mstart != exp_cyc or tstart != exp_cyc or s_seen != (exp_cyc is not None):
            start_fail = True

    name = trace.split("/")[-1]
    irq_falls = []
    prevd = None
    for pos in order:
        d = recs[pos]
        if prevd is not None and prevd["IRQ"] == "1" and d["IRQ"] == "0":
            irq_falls.append("L%d C%d" % (pos[1], pos[2]))
        prevd = d
    bad_rc = rc_cycles - {14, 58}
    bad_vc = vc_cycles - {14}
    fails = []
    if vice_mism:
        fails.append("%d VICE differences" % len(vice_mism))
    if state_mism:
        fails.append("%d RC/IDLE/VC differences" % len(state_mism))
    if irq_mism:
        fails.append("%d IRQ differences" % len(irq_mism))
    if len_mism:
        fails.append("%d line-length errors" % len(len_mism))
    if bad_rc:
        fails.append("RC changes in cycles %s" % sorted(bad_rc))
    if bad_vc:
        fails.append("VC reloads in cycles %s" % sorted(bad_vc))
    if start_fail:
        fails.append("sprite 0 DMA start differs")
    if dups:
        fails.append("%d cycles logged twice (first L%d C%d)" % (len(dups), dups[0][1], dups[0][2]))
    outside = [p for p in order if p not in visited]
    if outside:
        fails.append("%d cycles outside VICE's frame (first L%d C%d)" % (len(outside), outside[0][1], outside[0][2]))
    summary = ("VICE diffs %d (+%d accepted)  lines %s  RC in %s  VC reload in %s  IRQ at %s" %
               (len(vice_mism), len(accepted), sorted(set(lens.values())), sorted(rc_cycles),
                sorted(vc_cycles), ", ".join(irq_falls) or "-"))
    if opt["oneline"] and not fails:
        print("%-16s PASS  %s%s" % (name.rsplit(".", 1)[0], summary,
                                    ("  DMA start %s" % opt["expect"]) if opt["expect"] else ""))
        return 0
    print("== %s  std=%s  mask=$%02X  cycles=%d" % (name, std, opt["mask"], len(order)))
    print("   VICE BA/Phi1/Phi2 differences: %d (plus %d accepted, PAL badline + sprite 0 class)" %
          (len(vice_mism), len(accepted)))
    print("   RC/IDLE/VC differences: %d   IRQ differences: %d   line-length errors: %d" %
          (len(state_mism), len(irq_mism), len(len_mism)))
    print("   line lengths: %s   RC changes in VICE cycles %s   VC reloads in VICE cycles %s" %
          (sorted(set(lens.values())), sorted(rc_cycles), sorted(vc_cycles)))
    print("   raster IRQ falls in VICE line/cycle: %s" % (", ".join(irq_falls) or "none logged"))
    if start_msg:
        print(start_msg)
    if not opt["quiet"]:
        for m in (vice_mism + state_mism + irq_mism + len_mism)[:40]:
            print("   L=%d C=%2d %s" % m)
        if accepted:
            print("   accepted (PAL class): %s" % " ".join("L%dC%d" % a for a in accepted[:24]))
    if fails:
        print("RESULT: FAIL %s: %s" % (name, ", ".join(fails)))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
