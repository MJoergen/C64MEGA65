import sys
W = sys.argv[1]
TP, TN = 31.718, 30.556
def ns(t): return f"{t*TP:+.0f} / {t*TN:+.0f}"
def row(ev, k, note, fall_rel=None, rise_rel=None):
    # k: edge into tick k of the current cycle (k may be >31 for the next cycle: 32+j)
    if k is None:
        return f"| {ev} | any | - | - | {note} |"
    df = k + 1   # ticks after F (the fall at the edge into tick 31 of the previous cycle)
    dr = k - 17
    lab = f"{k}" if k < 32 else f"{k-32}'"
    return f"| {ev} | {lab} | {df} t = {ns(df)} | {dr:+d} t = {ns(dr)} | {note} |"
L = []
A = L.append
A("# Stage 1: where the core changes and samples each Expansion Port signal")
A("")
A("All results are from simulation of the real RTL (branch reu1764 at 48350ef, core submodule 98492d1): the whole")
A("`fpga64_sid_iec.vhd` with stubs for CPU, SIDs and CIAs, the real VIC-II, bus logic, color RAM and C64 RAM, and the")
A("Expansion Port processes of `main.vhd` spliced verbatim (bench generator `bench/gen_tr.py`, method of")
A("`CORE/vhdl/test/tb_vicdma`). Hardware cartridge mode (`c64_exp_port_mode_i(C_SIM_CRT) = '0'`).")
A("")
A("Method: probe mode (`MODE = 1`) with ideal pins. The bench changes `cart_d_i` at every falling clock edge so that the")
A("value sampled at the rising edge into tick s is `0x80 + s` (tick-coded data); in the DMA probe the address is")
A("tick-coded as well. A per-tick log records every pin output, enable and the core-internal strobes; the latched")
A("values identify the sampling edge. The CPU stub latches like the T65 (`DL <= din` on the edge where")
A("`enable = enableCpu and not dma_active` is '1' and RDY or a write lets it advance). Runs: test 11 (8K cartridge")
A("program), test 12 (Ultimax program, display on, screen at VIC `0x3C00` and charset at `0x3000`, i.e. in ROMH, sprites),")
A("test 13 (scripted DMA cartridge). Analysis script: `tools/s1_analyze.py`; its full output: `runs/s1_base.txt`.")
A("")
A("Conventions: tick k = the clock period with sysCycle position k; \"edge k\" = the rising edge into tick k; k' = tick k of the")
A("next C64 cycle. F = the PHI2 fall that starts the cycle's PHI2-low half (edge 31 of the previous cycle), R = the PHI2")
A("rise of the cycle (edge 17). Times at the FPGA (no I/O delays), PAL / NTSC ns (tick 31.718 / 30.556 ns).")
A("")
A("| Signal / event | edge | after F (PAL / NTSC ns) | relative to R (PAL / NTSC ns) | notes |")
A("| --- | --- | --- | --- | --- |")
A(row("`cart_phi2_o` rises", 17, "registered in `fpga64_sid_iec` (`when CYCLE_CPU0 => phi2 <= '1'`)"))
A(row("`cart_phi2_o` falls (F')", 31, "high in ticks 17..30 (14 ticks = 444 / 428 ns)"))
A(row("`cart_dotclock_o` rises", 2, "and at edges 6, 10, 14, 18, 22, 26, 30 (2 ticks high, 2 low)"))
A(row("`cart_dotclock_o` falls", 0, "and at edges 4, 8, 12, 16, 20, 24, 28; edge 16 is one tick before R, edge 30 one tick before F'"))
A(row("`cart_ba_o` falls / rises (no DMA)", 1, "both directions at edge 1 (= `core_ba`, combinational to the pin)"))
A(row("CPU access: `cart_a_o`, `cart_rw_o`, `/ROML` `/ROMH` `/IO1` `/IO2` take the cycle's values", 17, "same edge as the PHI2 rise; all CPU accesses measured (reads and writes of `$8000`, `$DE00`, `$DF00`, `$E000`, `$0400`, `$FF00`)".replace("$","\\$")))
A(row("... and leave them", 33, "one tick after F'; tick 1' shows the stale VIC address of tick 0' (registered pins)"))
A(row("CPU read from the cartridge: FPGA releases the data pins (`cart_data_oe_o` = 0)", 16, "one tick before the selects (live decode); measured for ROML, IO1, IO2 (8K) and ROMH (Ultimax)"))
A(row("... and drives them again", 33, "not driving during ticks 16..31 and 0'; in Ultimax mode the pins stay released when the neighbouring VIC halves fetch from the cartridge"))
A(row("CPU read: THE sample the CPU latches", 31, "**pin sample of edge 31** (= F', the PHI2 fall edge itself): `cart_in_d_q` in tick 31, T65 latches it at edge 0' (enableCpu = 1 in tick 31). All four read types latched `0x9F`"))
A(row("CPU write: `cart_d_o` = write byte with `cart_data_oe_o` = 1, from", 16, "8K mode and plain RAM writes: ticks 16..31, 0'. Ultimax ROML/ROMH write next to VIC cartridge fetches: ticks 17..31 only (from edge 17 until edge 0')"))
A(row("CPU write: R/W low", 17, "until edge 1' (ticks 17..31, 0'); the same for `$0400` and `$FF00` (plain RAM) and for the 8K-mode `$8000` write, which asserts no select".replace("$","\\$")))
A(row("VIC PHI2-low fetch from the cartridge (Ultimax): VIC address on `cart_a_o`", 2, "until edge 17; tick 1 shows the previous (PHI2-high) VIC address, tick 0 still the CPU address"))
A(row("... `/ROMH` low", 1, "from edge 1 if the stale tick-0 address also decodes to ROMH (always so in this set-up), else edge 2; until edge 17 (stays low if the CPU access is ROMH)"))
A(row("... data pins released (FPGA input)", 0, "live decode of `core_umax_romh` from tick 0"))
A(row("VIC PHI2-low fetch: THE sample the VIC latches", 15, "**pin sample of edge 15** (`cart_in_d_q` in tick 15, VIC latches at edge 16 with enaData = 1, phi = 0); 318 of 318 fetches"))
A(row("VIC PHI2-high fetch from the cartridge (badline c-access, Ultimax): address on `cart_a_o`", 18, "one tick after R (VIC address registered in the VIC)"))
A(row("VIC PHI2-high fetch: THE sample the VIC latches", 31, "pin sample of edge 31, like a CPU read; 50 of 50 fetches"))
A(row("`/DMA` sample that can start or stop the DMA (1)", 1, "`dma_active` changes at edge 2 (`sysCycle = CYCLE_EXT1`)"))
A(row("`/DMA` sample that can start or stop the DMA (2)", 9, "`dma_active` changes at edge 10 (`CYCLE_EXT5`). First low sample at edge 0..1 -> active from edge 2; at edge 2..9 -> from edge 10; at edge 10..31 -> from edge 2 of the next cycle. Stop: the same samples"))
A(row("DMA: FPGA releases address, control (BA/R/W/IO1/IO2) and data pins", None, "at the edge that first samples `/DMA` low (any tick: `cart_in_dma_n_q` gates the enables combinationally); data pins stay driven while R/W is sampled high (DMA read). Re-driven at the edge that first samples `/DMA` high"))
A(row("DMA write into C64 RAM: THE sample of address, data and R/W", 28, "**pin samples of edge 28** (all three); RAM write strobe in tick 28 (`cpu_cyc` at `CYCLE_CPUC`), BRAM written at edge 29. Only the R/W sample of edge 28 matters (a one-sample R/W-low pulse wrote only at j = 28)"))
A(row("DMA read: RAM byte on `cart_d_o` with `cart_data_oe_o` = 1", 17, "for the address sampled at edge 16 (follows the address sample one tick later); until edge 1'. `cart_data_oe_o = cart_in_rw_q`: the FPGA also drives the data pins in the PHI2-low half (VIC fetch data) whenever R/W is sampled high"))
A(row("DMA + VIC stall: FPGA drives BA low (`cart_ctrl_oe_o` = 1)", 1, "with `core_ba`; the data pins are undriven in tick 1, then read-grace cycles (data driven, R/W driven high) from edge 2 of the first BA-low cycle until edge 1 of the fourth (3 grace cycles after a read)"))
A(row("DMA + end of stall: BA driven high", 2, "core_ba rises at edge 1, the FPGA still drives BA low in tick 1, high in ticks 2..5, transceiver released at edge 6"))
A("")
A("Notes")
A("")
A("- The registered pins (address, selects, R/W) change at the same clock edge as `cart_phi2_o`; with equal output delays")
A("  they reach the connector together with the PHI2 rise, i.e. before a cartridge's earliest sensible read.")
A("- Every read the core takes from a cartridge on the CPU side samples the pins at edge 31, the very edge at which")
A("  `cart_phi2_o` falls: the cartridge must hold its data until PHI2 has fallen at the FPGA plus the input delay")
A("  (T_IN), which at the connector is *before* the PHI2 fall arrives there (T_OUT).")
A("- The VIC's PHI2-low cartridge fetch samples at edge 15, 16 ticks (507 / 489 ns) after F, i.e. 2 ticks (63 / 61 ns)")
A("  before R. A cartridge that times its VIC-half data from the PHI2 fall therefore has to hold it for about 500 ns.")
A("- The DMA write samples at edge 28, 3 ticks before F' (95 / 92 ns before the PHI2 fall).")
A("- STATUS.md section 5 agrees with these measurements (PHI2, DOTCLK of A23, BA at edge 1, /DMA at ticks 1 and 9,")
A("  RAM write in tick 28, BA recharge in ticks 2..5). One wording point: it says the DMA write uses \"the registered pins of")
A("  tick 27, about 130 ns before PHI2 falls\". The register captures at edge 28 the value the pin had in tick 27; the")
A("  sampling instant (edge 28) is 3 ticks = 95 / 92 ns before the PHI2 fall at the FPGA, not 130 ns (130 ns is the start")
A("  of tick 27). Its stall description (\"the bus floats at that value\") predates the 3 read-grace cycles of A24X2: now the")
A("  data pins are undriven only during tick 1 of the first BA-low cycle.")
A("")
A("Evidence (excerpts of `runs/s1_base.txt`)")
A("")
A("```")
txt = open(f"{W}/runs/s1_base.txt").read().splitlines()
def grab(start, n):
    for i, l in enumerate(txt):
        if l.startswith(start):
            return txt[i:i+n]
    return []
for blk in (grab("== (a) PHI2", 6), grab("  cycle 102: CPU read $8000", 13), grab("  cycle 108: CPU write $DE00", 15),
            grab("  cycle 85: CPU write $8000", 15), grab("== (d)", 15), grab("== (a) BA", 3)):
    A("\n".join(blk))
    A("")
for l in txt:
    if l.startswith("    e= 1:") or l.startswith("    e= 2:") or l.startswith("    e= 9:") or l.startswith("    e=10:"):
        A(l)
for blk in (grab("  phase B1", 2), grab("  phase B2", 2)):
    A("\n".join(blk))
A("```")
A("")
A("Release of the pins at DMA entry (episode e = 5: `/DMA` first sampled low at edge 5 of cycle 300); columns:")
A("cycle, tick, PHI2/DOT/BA, ctrl/addr/data OE, `cart_a_o`, `/DMA` and R/W inputs during the tick (they change mid-tick),")
A("cpuHasBus/aec/enableCpu/dma_active:")
A("")
A("```")
import subprocess
out = subprocess.run(["awk", "($1==300 && $2>=3 && $2<=6) || ($1==300 && ($2==9 || $2==10))", f"{W}/build/base/s1_t13.ticks"], capture_output=True, text=True).stdout
for l in out.splitlines():
    f = l.split()
    A(f"{f[0]} {f[1]:>2}  {f[2]}  oe={f[3]}  A={f[4]}  dma/rw_in={f[19]}  {f[9]}")
A("```")
open(f"{W}/stage1_tick_table.md", "w").write(("\n".join(L) + "\n").replace("`\\$", "`$"))
