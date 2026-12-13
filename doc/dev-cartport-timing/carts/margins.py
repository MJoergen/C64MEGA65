# Margin arithmetic for KFF1/KFF2 against the C64MEGA65 port (reu1764) and a real C64.
# All times in ns after the PHI2 FALL as the cartridge sees it (KFF timers reset there).

STD = {
    # tick (ns), port: PHI2 rise/addr change after fall = 18 ticks,
    # CPU-data sample = fall_next - (15..27) ns, VIC-data sample per brief
    "PAL":  dict(tick=31.718, period=32 * 31.718, vic_sample=(480, 494)),
    "NTSC": dict(tick=30.556, period=32 * 30.556, vic_sample=(463, 477)),  # 16 ticks - 15..27 ns
}
FF = {"PAL": 49.999 / 50.124, "NTSC": 59.940 / 59.826}   # HDMI flicker-free clock ratio (freq)

def kff(name, f_mhz, consts, lat_cycles):
    cyc = 1000.0 / f_mhz
    out = {}
    for std, c in consts.items():
        out[std] = {k: v * cyc for k, v in c.items()}
    return cyc, out

# Nominal constants (counts after the fall) from the sources
KFF2 = {"PAL": dict(high=164, low=249, cpu_start=168, cpu_end=246, vic_start=313, vic_delay=338, vic_end=384),
        "NTSC": dict(high=154, low=236, cpu_start=159, cpu_end=236, vic_start=301, vic_delay=326, vic_end=369)}
KFF1 = {"PAL": dict(high=102, low=153, cpu_start=103, cpu_end=150, vic_start=187, vic_delay=202, vic_end=230),
        "NTSC": dict(high=98, low=147, cpu_start=98, cpu_end=144, vic_start=180, vic_delay=195, vic_end=221)}

# Effective extra delay (timer resync + CYCCNT lag + wait-loop exit + GPIO access), in MCU cycles.
# Estimated, NOT from the sources: 7..19 cycles for a read sample, 11..23 for a pin release.
LAT_RD = (7, 19)
LAT_WR = (11, 23)

for name, f, C in (("KFF2", 280.0, KFF2), ("KFF1", 168.0, KFF1)):
    cyc = 1000.0 / f
    print(f"== {name}: {f} MHz, 1 count = {cyc:.3f} ns")
    for std, c in C.items():
        s = STD[std]
        per = s["period"]
        rise = 18 * s["tick"]
        cpu_samp = (per - 27, per - 15)
        a_nom = c["high"] * cyc
        a_eff = (a_nom + LAT_RD[0] * cyc, a_nom + LAT_RD[1] * cyc)
        r_nom = c["low"] * cyc
        r_eff = (r_nom + LAT_WR[0] * cyc, r_nom + LAT_WR[1] * cyc)
        v_rel_nom = c["vic_end"] * cyc - per
        v_rel = (v_rel_nom + LAT_WR[0] * cyc, v_rel_nom + LAT_WR[1] * cyc)
        print(f" {std}: period {per:.1f}  port addr/PHI2 rise at {rise:.1f}  CPU data sample {cpu_samp[0]:.0f}..{cpu_samp[1]:.0f}")
        print(f"   addr read nominal {a_nom:.0f} -> margin vs port addr {a_nom - rise:+.0f} ns (+latency: {a_eff[0]-rise:+.0f}..{a_eff[1]-rise:+.0f})")
        print(f"   CPU read release nominal {r_nom:.0f}, eff {r_eff[0]:.0f}..{r_eff[1]:.0f} -> before our sample by "
              f"{cpu_samp[0]-r_eff[1]:.0f}..{cpu_samp[1]-r_eff[0]:.0f} ns (negative = still driven)")
        print(f"   VIC-half release (VIC_END) after fall: nominal {v_rel_nom:.0f}, eff {v_rel[0]:.0f}..{v_rel[1]:.0f}; "
              f"port samples at {s['vic_sample'][0]}..{s['vic_sample'][1]} -> gap {s['vic_sample'][0]-v_rel[1]:.0f}..{s['vic_sample'][1]-v_rel[0]:.0f} ns")
        # period check
        for mode, ratio in (("orig", 1.0), ("ff", FF[std])):
            p = per / ratio
            counts = p / cyc
            print(f"   period {mode}: {p:.2f} ns = {counts:.2f} counts")

# Real C64 reference (PAL 1014.97 ns, NTSC 977.78 ns), 50 % duty, address valid ~75 + 30..50 ns after rise
print("== real C64: PAL rise 507 ns after fall, addr valid ~612..632; NTSC rise 489, addr valid ~594..614 (TeensyROM nS_RWnReady 75 + 30..50 ns)")
for std, per in (("PAL", 1014.97), ("NTSC", 977.78)):
    print(f" {std}: 280 MHz counts {per/ (1000/280):.2f}, 168 MHz counts {per/(1000/168):.2f}")
