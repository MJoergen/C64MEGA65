#!/usr/bin/env python3
"""Margins of the Kung Fu Flash 1 and 2 against the select timing of the Expansion Port (issue #259,
doc/dev-idun/README.md, "Cartridge by cartridge"): WIP-V6-A24X3 (base: the select of a CPU access 18
ticks after the PHI2 fall) against WIP-V6-A24X4 (change: 19 ticks).

usage: kff_margins.py

All times in ns after the PHI2 FALL as the cartridge sees it (the timers of both cartridges are
restarted by that edge). Sources of the constants: Kung Fu Flash 2, firmware/stm32h7b0xx/c64_interface.h
lines 140-146 and 286-322 (Codeberg, commit 9c84d99); Kung Fu Flash 1, firmware/stm32f4xx/c64_interface.h
lines 121-206 (Codeberg, commit c531db3); the real machines: the select delays measured by the TeensyROM
project (Timing-Margins document, "TR #n" is the machine there) and the PHI0-low time of the MOS 6567
specification (PAL scaled). The cartridge's own latency between its timer and its pin read is not in the
firmware: the script bounds it by the cartridge's documented behavior on a C64C (it works at its default or
with a small positive PHI2 offset there) and prints the margins for that bound and for the typical value.
"""

TICK = {"PAL": 1000.0 / 31.527778, "NTSC": 1000.0 / 32.727273}   # clk_main_i period (ns)
SEL_BASE, SEL_NEW = 18, 19                                       # ticks after the PHI2 fall (edge 31 -> edge 17 / 18)

KFF = {
    "KFF2": dict(f=280.0, consts={"PAL": {"BUS_HANDLER (PHI2_HIGH)": 164, "VIC_BUS_HANDLER (CPU_START)": 168},
                                  "NTSC": {"BUS_HANDLER (PHI2_HIGH)": 154, "VIC_BUS_HANDLER (CPU_START)": 159}}),
    "KFF1": dict(f=168.0, consts={"PAL": {"BUS_HANDLER (PHI2_HIGH)": 102, "VIC_BUS_HANDLER (CPU_START)": 103},
                                  "NTSC": {"BUS_HANDLER (PHI2_HIGH)": 98, "VIC_BUS_HANDLER (CPU_START)": 98}}),
}

# Skew at the connector: select edge minus PHI2 edge, beyond the tick difference (ns): (min, typ, max)
SKEW = {
    "R5/R6 /ROML,/ROMH (74AHCT1G125 vs LVCH16T245)": (-0.6 - 3.0, 3.0, 7.9 + 3.0),
    "R5/R6 /IO1,/IO2; R3/R4 all selects (LVCH16T245 both)": (-3.8 - 3.0, 0.0, 3.8 + 3.0),
}

# Real machine: PHI2 low time (ns) and select-valid delay after the PHI2 rise (TeensyROM frame, ns)
REAL = {
    "PAL": dict(low=(493.5, 507.5, 528.5), sel={"C64C (TR #24, latest)": 166, "theory (addr 75 + PLA 25)": 100}),
    "NTSC": dict(low=(475.0, 488.9, 510.0), sel={"C128 (TR #M1)": 164, "Kawari C64 (TR #2b)": 134, "theory (addr 75 + PLA 25)": 100}),
}
SMALL_OFFSET_COUNTS = 5     # "small positive offset" some C64Cs need (assumption: at most 5 counts)

print("Port: select after the PHI2 fall (FPGA register): base %.1f/%.1f, change %.1f/%.1f ns (PAL/NTSC)" % (
    SEL_BASE * TICK["PAL"], SEL_BASE * TICK["NTSC"], SEL_NEW * TICK["PAL"], SEL_NEW * TICK["NTSC"]))
for std in ("PAL", "NTSC"):
    lo = REAL[std]["low"]
    for name, d in REAL[std]["sel"].items():
        print(f"  real {std} {name}: select {lo[0]+d:.0f} / {lo[1]+d:.0f} / {lo[2]+d:.0f} ns after the fall (PHI2 low min/nom/max)")

for kname, k in KFF.items():
    cnt = 1000.0 / k["f"]
    print(f"\n== {kname}: {k['f']} MHz, 1 count = {cnt:.3f} ns")
    for std, cs in k["consts"].items():
        sb, sn = SEL_BASE * TICK[std], SEL_NEW * TICK[std]
        # latency lower bound from "works on a C64C at default or a small positive offset" (PAL C64C, earliest PHI2-low)
        c64c_sel_min = REAL["PAL"]["low"][0] + REAL["PAL"]["sel"]["C64C (TR #24, latest)"]
        c64c_sel_nom = REAL["PAL"]["low"][1] + REAL["PAL"]["sel"]["C64C (TR #24, latest)"]
        pal_nom = k["consts"]["PAL"]["BUS_HANDLER (PHI2_HIGH)"] * cnt
        lat_lb = c64c_sel_min - pal_nom - SMALL_OFFSET_COUNTS * cnt
        lat_typ = c64c_sel_nom - pal_nom
        for h, c in cs.items():
            t = c * cnt
            print(f" {std} {h}: {c} counts = {t:.1f} ns; nominal margin base {t-sb:+.1f}, change {t-sn:+.1f} ns")
            for sk, (smin, styp, smax) in SKEW.items():
                need = sn + smax - t
                m_lb = t + lat_lb - sn - smax
                m_typ = t + lat_typ - sn - styp
                mb_typ = t + lat_typ - sb - styp
                print(f"    {sk}: latency needed (worst skew) > {need:.1f} ns; "
                      f"margin with change: worst {m_lb:+.0f} (lat>={lat_lb:.0f}), typ {m_typ:+.0f} (lat~{lat_typ:.0f}); base typ {mb_typ:+.0f}")
