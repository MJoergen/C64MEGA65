# Stage 1: where the core changes and samples each Expansion Port signal

All results are from simulation of the real RTL (branch reu1764 at 48350ef, core submodule 98492d1): the whole
`fpga64_sid_iec.vhd` with stubs for CPU, SIDs and CIAs, the real VIC-II, bus logic, color RAM and C64 RAM, and the
Expansion Port processes of `main.vhd` spliced verbatim (bench generator `bench/gen_tr.py`, method of
`CORE/vhdl/test/tb_vicdma`). Hardware cartridge mode (`c64_exp_port_mode_i(C_SIM_CRT) = '0'`).

Method: probe mode (`MODE = 1`) with ideal pins. The bench changes `cart_d_i` at every falling clock edge so that the
value sampled at the rising edge into tick s is `0x80 + s` (tick-coded data); in the DMA probe the address is
tick-coded as well. A per-tick log records every pin output, enable and the core-internal strobes; the latched
values identify the sampling edge. The CPU stub latches like the T65 (`DL <= din` on the edge where
`enable = enableCpu and not dma_active` is '1' and RDY or a write lets it advance). Runs: test 11 (8K cartridge
program), test 12 (Ultimax program, display on, screen at VIC `0x3C00` and charset at `0x3000`, i.e. in ROMH, sprites),
test 13 (scripted DMA cartridge). Analysis script: `tools/s1_analyze.py`; its full output: `runs/s1_base.txt`.

Conventions: tick k = the clock period with sysCycle position k; "edge k" = the rising edge into tick k; k' = tick k of the
next C64 cycle. F = the PHI2 fall that starts the cycle's PHI2-low half (edge 31 of the previous cycle), R = the PHI2
rise of the cycle (edge 17). Times at the FPGA (no I/O delays), PAL / NTSC ns (tick 31.718 / 30.556 ns).

| Signal / event | edge | after F (PAL / NTSC ns) | relative to R (PAL / NTSC ns) | notes |
| --- | --- | --- | --- | --- |
| `cart_phi2_o` rises | 17 | 18 t = +571 / +550 | +0 t = +0 / +0 | registered in `fpga64_sid_iec` (`when CYCLE_CPU0 => phi2 <= '1'`) |
| `cart_phi2_o` falls (F') | 31 | 32 t = +1015 / +978 | +14 t = +444 / +428 | high in ticks 17..30 (14 ticks = 444 / 428 ns) |
| `cart_dotclock_o` rises | 2 | 3 t = +95 / +92 | -15 t = -476 / -458 | and at edges 6, 10, 14, 18, 22, 26, 30 (2 ticks high, 2 low) |
| `cart_dotclock_o` falls | 0 | 1 t = +32 / +31 | -17 t = -539 / -519 | and at edges 4, 8, 12, 16, 20, 24, 28; edge 16 is one tick before R, edge 30 one tick before F' |
| `cart_ba_o` falls / rises (no DMA) | 1 | 2 t = +63 / +61 | -16 t = -507 / -489 | both directions at edge 1 (= `core_ba`, combinational to the pin) |
| CPU access: `cart_a_o`, `cart_rw_o`, `/ROML` `/ROMH` `/IO1` `/IO2` take the cycle's values | 17 | 18 t = +571 / +550 | +0 t = +0 / +0 | same edge as the PHI2 rise; all CPU accesses measured (reads and writes of `$8000`, `$DE00`, `$DF00`, `$E000`, `$0400`, `$FF00`) |
| ... and leave them | 1' | 34 t = +1078 / +1039 | +16 t = +507 / +489 | one tick after F'; tick 1' shows the stale VIC address of tick 0' (registered pins) |
| CPU read from the cartridge: FPGA releases the data pins (`cart_data_oe_o` = 0) | 16 | 17 t = +539 / +519 | -1 t = -32 / -31 | one tick before the selects (live decode); measured for ROML, IO1, IO2 (8K) and ROMH (Ultimax) |
| ... and drives them again | 1' | 34 t = +1078 / +1039 | +16 t = +507 / +489 | not driving during ticks 16..31 and 0'; in Ultimax mode the pins stay released when the neighbouring VIC halves fetch from the cartridge |
| CPU read: THE sample the CPU latches | 31 | 32 t = +1015 / +978 | +14 t = +444 / +428 | **pin sample of edge 31** (= F', the PHI2 fall edge itself): `cart_in_d_q` in tick 31, T65 latches it at edge 0' (enableCpu = 1 in tick 31). All four read types latched `0x9F` |
| CPU write: `cart_d_o` = write byte with `cart_data_oe_o` = 1, from | 16 | 17 t = +539 / +519 | -1 t = -32 / -31 | 8K mode and plain RAM writes: ticks 16..31, 0'. Ultimax ROML/ROMH write next to VIC cartridge fetches: ticks 17..31 only (from edge 17 until edge 0') |
| CPU write: R/W low | 17 | 18 t = +571 / +550 | +0 t = +0 / +0 | until edge 1' (ticks 17..31, 0'); the same for `$0400` and `$FF00` (plain RAM) and for the 8K-mode `$8000` write, which asserts no select |
| VIC PHI2-low fetch from the cartridge (Ultimax): VIC address on `cart_a_o` | 2 | 3 t = +95 / +92 | -15 t = -476 / -458 | until edge 17; tick 1 shows the previous (PHI2-high) VIC address, tick 0 still the CPU address |
| ... `/ROMH` low | 1 | 2 t = +63 / +61 | -16 t = -507 / -489 | from edge 1 if the stale tick-0 address also decodes to ROMH (always so in this set-up), else edge 2; until edge 17 (stays low if the CPU access is ROMH) |
| ... data pins released (FPGA input) | 0 | 1 t = +32 / +31 | -17 t = -539 / -519 | live decode of `core_umax_romh` from tick 0 |
| VIC PHI2-low fetch: THE sample the VIC latches | 15 | 16 t = +507 / +489 | -2 t = -63 / -61 | **pin sample of edge 15** (`cart_in_d_q` in tick 15, VIC latches at edge 16 with enaData = 1, phi = 0); 318 of 318 fetches |
| VIC PHI2-high fetch from the cartridge (badline c-access, Ultimax): address on `cart_a_o` | 18 | 19 t = +603 / +581 | +1 t = +32 / +31 | one tick after R (VIC address registered in the VIC) |
| VIC PHI2-high fetch: THE sample the VIC latches | 31 | 32 t = +1015 / +978 | +14 t = +444 / +428 | pin sample of edge 31, like a CPU read; 50 of 50 fetches |
| `/DMA` sample that can start or stop the DMA (1) | 1 | 2 t = +63 / +61 | -16 t = -507 / -489 | `dma_active` changes at edge 2 (`sysCycle = CYCLE_EXT1`) |
| `/DMA` sample that can start or stop the DMA (2) | 9 | 10 t = +317 / +306 | -8 t = -254 / -244 | `dma_active` changes at edge 10 (`CYCLE_EXT5`). First low sample at edge 0..1 -> active from edge 2; at edge 2..9 -> from edge 10; at edge 10..31 -> from edge 2 of the next cycle. Stop: the same samples |
| DMA: FPGA releases address, control (BA/R/W/IO1/IO2) and data pins | any | - | - | at the edge that first samples `/DMA` low (any tick: `cart_in_dma_n_q` gates the enables combinationally); data pins stay driven while R/W is sampled high (DMA read). Re-driven at the edge that first samples `/DMA` high |
| DMA write into C64 RAM: THE sample of address, data and R/W | 28 | 29 t = +920 / +886 | +11 t = +349 / +336 | **pin samples of edge 28** (all three); RAM write strobe in tick 28 (`cpu_cyc` at `CYCLE_CPUC`), BRAM written at edge 29. Only the R/W sample of edge 28 matters (a one-sample R/W-low pulse wrote only at j = 28) |
| DMA read: RAM byte on `cart_d_o` with `cart_data_oe_o` = 1 | 17 | 18 t = +571 / +550 | +0 t = +0 / +0 | for the address sampled at edge 16 (follows the address sample one tick later); until edge 1'. `cart_data_oe_o = cart_in_rw_q`: the FPGA also drives the data pins in the PHI2-low half (VIC fetch data) whenever R/W is sampled high |
| DMA + VIC stall: FPGA drives BA low (`cart_ctrl_oe_o` = 1) | 1 | 2 t = +63 / +61 | -16 t = -507 / -489 | with `core_ba`; the data pins are undriven in tick 1, then read-grace cycles (data driven, R/W driven high) from edge 2 of the first BA-low cycle until edge 1 of the fourth (3 grace cycles after a read) |
| DMA + end of stall: BA driven high | 2 | 3 t = +95 / +92 | -15 t = -476 / -458 | core_ba rises at edge 1, the FPGA still drives BA low in tick 1, high in ticks 2..5, transceiver released at edge 6 |

Notes

- The registered pins (address, selects, R/W) change at the same clock edge as `cart_phi2_o`; with equal output delays
  they reach the connector together with the PHI2 rise, i.e. before a cartridge's earliest sensible read.
- Every read the core takes from a cartridge on the CPU side samples the pins at edge 31, the very edge at which
  `cart_phi2_o` falls: the cartridge must hold its data until PHI2 has fallen at the FPGA plus the input delay
  (T_IN), which at the connector is *before* the PHI2 fall arrives there (T_OUT).
- The VIC's PHI2-low cartridge fetch samples at edge 15, 16 ticks (507 / 489 ns) after F, i.e. 2 ticks (63 / 61 ns)
  before R. A cartridge that times its VIC-half data from the PHI2 fall therefore has to hold it for about 500 ns.
- The DMA write samples at edge 28, 3 ticks before F' (95 / 92 ns before the PHI2 fall).
- STATUS.md section 5 agrees with these measurements (PHI2, DOTCLK of A23, BA at edge 1, /DMA at ticks 1 and 9,
  RAM write in tick 28, BA recharge in ticks 2..5). One wording point: it says the DMA write uses "the registered pins of
  tick 27, about 130 ns before PHI2 falls". The register captures at edge 28 the value the pin had in tick 27; the
  sampling instant (edge 28) is 3 ticks = 95 / 92 ns before the PHI2 fall at the FPGA, not 130 ns (130 ns is the start
  of tick 27). Its stall description ("the bus floats at that value") predates the 3 read-grace cycles of A24X2: now the
  data pins are undriven only during tick 1 of the first BA-low cycle.

Evidence (excerpts of `runs/s1_base.txt`)

```
== (a) PHI2 and DOTCLK (test 11, cycle 150)
  tick  : 01234567890123456789012345678901
  PHI2  : 00000000000000000111111111111110
  DOTCLK: 00110011001100110011001100110011
  PHI2 rises at the edge into tick [17], falls at the edge into tick [31]
  DOTCLK rises at the edges into ticks [2, 6, 10, 14, 18, 22, 26, 30], falls at the edges into ticks [0, 4, 8, 12, 16, 20, 24, 28]

  cycle 102: CPU read $8000
    tick :   12   13   14   15   16   17   18   19   20   21   22   23   24   25   26   27   28   29   30   31   0'   1'   2'   3'   4'
    A    : 3FFF 3FFF 3FFF 3FFF 3FFF 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 0400 3FFF 3FFF 3FFF
    R/W  :    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1
    roml :    1    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    D_oe :    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    D_o  :   CC   CC   CC   CC   00   00   00   00   00   00   00   00   00   00   00   00   00   00   00   00   00   3C   CC   CC   CC
    hasbus    0    0    0    0    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0    0
    enaCpu    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    0    0    0    0    0
    -> address $8000 on cart_a_o from the edge into tick 17 until the edge into tick 1'
    -> roml low from the edge into tick 17 until the edge into tick 1'
    -> cart_data_oe_o = '0' (FPGA not driving) during ticks 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 0'
    -> the CPU stub latched $9F (on the edge into tick 0 of the next cycle, enableCpu in tick 31): the pin sample of the edge into tick 31

  cycle 108: CPU write $DE00 = $5A
    tick :   12   13   14   15   16   17   18   19   20   21   22   23   24   25   26   27   28   29   30   31   0'   1'   2'   3'   4'
    A    : 3FFF 3FFF 3FFF 3FFF 3FFF DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 DE00 3FFF 3FFF 3FFF 3FFF
    R/W  :    1    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    io1  :    1    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    D_oe :    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1
    D_o  :   CC   CC   CC   CC   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   5A   CC   CC   CC   CC
    hasbus    0    0    0    0    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0    0
    enaCpu    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    0    0    0    0    0
    -> address $DE00 on cart_a_o from the edge into tick 17 until the edge into tick 1'
    -> io1 low from the edge into tick 17 until the edge into tick 1'
    -> R/W low from the edge into tick 17 until the edge into tick 1'
    -> cart_d_o = $5A with cart_data_oe_o = '1' during ticks 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 0'
    -> cart_data_oe_o = '0' (FPGA not driving) during ticks none


  cycle 85: CPU write $8000 = $66
    tick :   12   13   14   15   16   17   18   19   20   21   22   23   24   25   26   27   28   29   30   31   0'   1'   2'   3'   4'
    A    : FFFF FFFF FFFF FFFF FFFF 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 8000 FC00 FFFF FFFF FFFF
    R/W  :    1    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    roml :    1    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    D_oe :    0    0    0    0    0    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0    0
    D_o  :   00   00   00   00   00   66   66   66   66   66   66   66   66   66   66   66   66   66   66   66   00   00   00   00   00
    hasbus    0    0    0    0    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0    0
    enaCpu    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    0    0    0    0    0
    -> address $8000 on cart_a_o from the edge into tick 17 until the edge into tick 1'
    -> roml low from the edge into tick 17 until the edge into tick 1'
    -> R/W low from the edge into tick 17 until the edge into tick 1'
    -> cart_d_o = $66 with cart_data_oe_o = '1' during ticks 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31
    -> cart_data_oe_o = '0' (FPGA not driving) during ticks 12, 13, 14, 15, 16, 0', 1', 2', 3', 4'


== (d) VIC-II fetches from the cartridge, Ultimax mode (test 12)
  PHI2-low fetches from the cartridge (VIC latch with enaData = '1', phi = '0'): (tick of enableVic, sample edge) -> count: {(15, 15): 318}
  PHI2-high fetches from the cartridge (badline c-access / sprite s-access): {(31, 31): 50}
  example, cycle 101 (previous cycle's tick 28 .. tick 20)
    tick :   28   29   30   31   0'   1'   2'   3'   4'   5'   6'   7'   8'   9'  10'  11'  12'  13'  14'  15'  16'  17'  18'  19'  20'
    A    : 0002 0002 0002 0002 0002 FC00 FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF FFFF 8000 8000 8000 8000
    vicA : 3C00 3C00 3C00 3C00 3C00 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3FFF 3C00 3C00 3C00 3C00
    romh :    1    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    umax :    0    0    0    0    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0    0
    D_oe :    1    1    1    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    1    1    1
    R/W  :    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0
    aec  :    0    0    0    0    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    0    0    0    0    0
    enVic:    0    0    0    1    0    0    0    0    0    0    0    0    0    0    0    0    0    0    0    1    0    0    0    0    0
    vicDi:   FF   FF   FF   FF   80   81   82   83   84   85   86   87   88   89   8A   8B   8C   8D   8E   8F   FF   FF   FF   FF   FF
    BA   :    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1    1

== (a) BA (test 13, badline at raster line 51)
  core_ba 1->0 at the edge into tick 1 of cycle 3214 (line 51); cart_ba_o 1->0, ctrl_oe 1, /DMA (sampled) 0
  core_ba 0->1 at the edge into tick 1 of cycle 3257 (line 51); cart_ba_o 0->0, ctrl_oe 1, /DMA (sampled) 0

    e= 1: dma_active rises at the edge into tick 2 of cycle +0; falls at the edge into tick 2 of cycle +6
    e= 2: dma_active rises at the edge into tick 10 of cycle +0; falls at the edge into tick 10 of cycle +6
    e= 9: dma_active rises at the edge into tick 10 of cycle +0; falls at the edge into tick 10 of cycle +6
    e=10: dma_active rises at the edge into tick 2 of cycle +1; falls at the edge into tick 2 of cycle +7
  phase B1 (R/W low all the time; address $C000 + 64*(cycle-900) + s, data $80 + s for the sample at the edge into tick s):
    (tick of the RAM write strobe, address sample edge, data sample edge, cycle offset of the address) -> count: {(28, 28, 28, 0): 64}
  phase B2 (in cycle 1000+j only the R/W sample at the edge into tick j is low):
    RAM writes (j, tick of the strobe, address, data): [(28, 28, 'C821', '9C')]
```

Release of the pins at DMA entry (episode e = 5: `/DMA` first sampled low at edge 5 of cycle 300); columns:
cycle, tick, PHI2/DOT/BA, ctrl/addr/data OE, `cart_a_o`, `/DMA` and R/W inputs during the tick (they change mid-tick),
cpuHasBus/aec/enableCpu/dma_active:

```
300  3  011  oe=111  A=3FFF  dma/rw_in=11  0100
300  4  001  oe=111  A=3FFF  dma/rw_in=01  0100
300  5  001  oe=001  A=3FFF  dma/rw_in=01  0100
300  6  011  oe=001  A=3FFF  dma/rw_in=01  0100
300  9  001  oe=001  A=3FFF  dma/rw_in=01  0100
300 10  011  oe=001  A=3FFF  dma/rw_in=01  0101
```
