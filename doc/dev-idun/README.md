# The Idun cartridge and the order of address and selects on the Expansion Port (issue #259)

Branch `reu1764`, version WIP-V6-A24X4. The Idun cartridge (a Raspberry Pi with a Propeller P8X32A microcontroller on the Expansion Port, github.com/idun-project) worked with WIP-V6-A9X2, A9X3 and A16X1 and fails with WIP-V6-A24X2 and A24X3 on a MEGA65 R6. This record describes the cause, the change that removes it (a select line is asserted one clock tick after the address), what was done to keep every other cartridge unaffected, and what has been confirmed on hardware.

## Status

- The cause is a property of the port since WIP-V6-A9X2, not one of the REU or Kung Fu Flash 2 changes of this branch: the address and the four selects (/ROML, /ROMH, /IO1, /IO2) left the FPGA at the same clock edge, and which of them a cartridge saw first was decided by a few nanoseconds of routing, different for every build. The mechanism is proven in simulation with a model of the cartridge that follows its firmware. The routing delays of the failing builds were not measured.
- WIP-V6-A24X4 asserts a select one `clk_main_i` tick (31.7 ns in PAL, 30.6 ns in NTSC) after its address and releases it as before. Nothing else on the port changes.
- Verified in simulation and confirmed on hardware for the Idun: its author tested WIP-V6-A24X4 extensively on an R6 in PAL and NTSC, and the cartridge worked as expected in all tests (issue #259, 2026-12-08). The retests of the other cartridges are not complete (see "What is not proven").

## The report

Idun's author, MEGA65 R6:

| Core | Resets with the cartridge's button | Result |
|---|---|---|
| WIP-V6-A24X2 | 10 | 5 x BASIC with "30719 BASIC BYTES FREE" (cartridge ROM not started), 2 x freeze on a black screen, 2 x freeze on a blue screen, 1 x good boot. A booted system works, but the reload of the ROM by NMI freezes the machine |
| WIP-V6-A24X3 | about 24 | no good boot, mostly the 30719 case |

The same author confirmed Idun on WIP-V6-A9X2 and A9X3 (May 2026) and on A16X1 (2026-06-07, issue #227). Nobody tested Idun on A17 to A24.

## How the Idun reads the bus

Facts from the cartridge's public schematic and from its Propeller firmware (`idun64.binary` of the public package idun-1.3.3-r1), disassembled with `tools/pasm_dis.py` and checked with a second, independent decoder:

- The Propeller runs at 100 MHz and looks at its pins every 10 ns. The cartridge connects PHI2, R/W, /ROML, /IO1, /IO2, A0 to A8 and D0 to D7 and drives /RESET, /NMI, /IRQ and /EXROM. It does not connect the dot clock, BA, /DMA, /GAME, /ROMH or A9 to A15.
- Two program loops ("cogs") serve the cartridge ROM. One answers `$8000`-`$80FF` and starts the moment it sees PHI2 high, R/W high, /ROML low and A8 low; the other answers `$8100`-`$81EF` and waits for the same with A8 high. A loop that has started reads A0 to A7 about 40 to 50 ns later and puts its byte on the data bus about 220 ns after its start. The outputs of all loops are ORed onto the pins.
- A third loop serves the registers at `$DE00` and `$DE01` in the same manner, keyed on /IO1.

## The cause

From WIP-V6-A9X2 to WIP-V6-A24X3 (A9X2 and A9X3 were the test builds of issue #204 with the port of WIP-V6-A12) the core put the address, R/W, the selects and PHI2 of a CPU access on the port at the same clock edge. A real C64 shows the address first and /ROML 25 to 40 ns later, because the PLA derives /ROML from the address.

```
Real C64                                  This core, WIP-V6-A9X2 to A24X3
                                          (all leave the FPGA on one clock edge)

PHI2   ____/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾          PHI2   ____/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
address ======X==================          address ====?X=================
/ROML  ‾‾‾‾‾‾‾‾‾‾‾\______________          /ROML  ‾‾‾‾?\__________________
              |<->|                                    ^
          25 to 40 ns: the address                which of the two comes first is
          is valid before /ROML falls             decided by about 1 ns of wiring
```

When /ROML and PHI2 reach the cartridge before A8 has changed, both ROM loops start. The loop that should not have started then reads the address, finds a position of its own memory there and outputs what it holds: for the positions `$000`-`$02F` that is its own program code, above that zero. The C64 reads the right byte ORed with that code:

```
loop "low"  waits for: PHI2=1, R/W=1, /ROML=0, A8=0   -> answers $8000-$80FF
loop "high" waits for: PHI2=1, R/W=1, /ROML=0, A8=1   -> answers $8100-$81EF

CPU reads $8004. Before it, the video chip had the bus with A8 = 1.

                    one look of the Propeller falls into the gap
                                   v
/ROML  ‾‾‾‾‾‾‾‾‾‾\_______________________________
A8     ‾‾‾‾‾‾‾‾‾‾‾‾‾‾\___________________________     (arrives 1 ns late)
                  |gap|
loop "high":      starts (it still sees A8 = 1)  -> 50 ns later it reads the address,
                                                    finds A8 = 0 and outputs what is at
                                                    ITS position $004: a piece of its
                                                    own program code ($24)
loop "low":       starts 10 ns later (A8 = 0)    -> outputs the right byte ($C3)

data bus = $C3 OR $24 = $E7      the KERNAL compares with "CBM80", finds a mismatch:
                                 "no cartridge", BASIC starts, 30719 bytes free
```

The chance per read is the gap divided by 10 ns: a gap of 1.3 ns damages 13 % of the reads. Only reads of `$8000`-`$802F` can be damaged: the CBM80 signature, the start vector and the first instructions of the boot code. Everything above, all of `$81xx` and the register reads are immune as long as the video chip's address before the read has A8 high, which is the case during the boot. That explains the report: with 12 to 15 % damaged reads about half of the resets end in BASIC with 30719 bytes free, a quarter to a third freeze and one in four to six boots; a booted system runs from RAM and from the immune part of the ROM; the reload by NMI reads the signature and the vectors again.

Which signal arrives first is not designed. The port's output registers are flip-flops in the FPGA fabric with unconstrained routes to pins on different sides of the device, so the order of /ROML and A8 can differ by a few nanoseconds from build to build. Seen this way WIP-V6-A9X2, A9X3 and A16X1 were builds in which the address happened to arrive first. For a cartridge that does not use /DMA the port's logic towards the Idun's pins is the same in A16X1, A24X2 and A24X3, with three exceptions that the Idun does not see or that lie far inside its margins: the dot clock (not connected), the moment the core samples the data bus (one tick earlier since A17) and the quiet port during reset (A24X3).

## Evidence

| Statement | How it was established |
|---|---|
| The Idun's pins, its ROM loops, their start conditions, its reset sequence | Disassembly of the firmware by two independent decoders (no difference in 2252 instructions), pin assignment from the schematic |
| A Propeller lets both loops start, and the pins carry the OR of both | Parallax's published Verilog of the P8X32A: every waiting cog compares the pins on every clock, a match is registered and always completes; the outputs of all cogs are ORed |
| The loop that should not have started outputs its own code for `$8000`-`$802F` and zero above | Contents of its registers at run time, worked out from the firmware |
| Address, /ROML and PHI2 switch at the same clock edge in A9X2, A16X1, A24X2 and A24X3; the video chip's address before every read of the boot has A8 high; PHI2, /ROML, /IO1, /IO2, R/W, the address, /EXROM and /RESET are identical tick for tick in the four versions from the reset to the start of the boot code | Simulation of the real RTL of each version with the real CPU, video chip and KERNAL after a reset from the cartridge |
| Wrong reads occur only if /ROML arrives before A8, at a rate of gap / 10 ns, always as "right byte OR other loop's byte"; a damaged signature read sends the real KERNAL to BASIC with 30719 bytes free | The same simulation with a model of the cartridge that follows the Propeller's timing, gap and clock phase swept |
| The mix of outcomes of the report | Two independent C64 models with the real KERNAL and the Idun's boot ROM, thousands of boots per error rate (table below) |
| The reload by NMI reads `$8004`-`$8007` and then jumps through `$8002` or to `$8009` | The Idun's public source `cbm/idun-io.asm` |
| No output timing constraint on the port, output registers not in the I/O blocks | XDC files and the reports of a build |

Outcome of 4000 simulated boots per error rate:

| Damaged reads | BASIC, 30719 | Freeze, black | Freeze, blue | Boot |
|---|---|---|---|---|
| 10 % | 39 to 40 % | 15 to 22 % | 6 to 9 % | 32 to 38 % |
| 12.5 % | 44 to 48 % | 16 to 24 % | 6 to 10 % | 23 to 30 % |
| 15 % | 49 to 57 % | 17 to 22 % | 5 to 10 % | 17 to 24 % |
| 20 % | 59 to 67 % | 18 to 21 % | 4 to 9 % | 8 to 15 % |
| 30 % | 80 to 83 % | 14 % | 1 to 3 % | 2 to 3 % |
| Report, A24X2 (10 resets) | 50 % | 20 % | 20 % | 10 % |
| Report, A24X3 (about 24) | "mostly" | | | 0 % |

The counts of A24X2 fit 12.5 to 20 % damaged reads (a gap of 1.2 to 2 ns), A24X3 needs 25 to 30 % or more (2.5 to 3 ns).

## What is not known about the cause

- The delays themselves. The board's drivers lean the other way: /ROML passes a slower single-gate buffer (74AHCT1G125), the address a faster transceiver (SN74LVCH16T245), so with equal departure from the FPGA the address arrives 1 to 2 ns before /ROML. The failing builds therefore need A8 to leave its FPGA pin about 2 to 4 ns later than /ROML. Routes of that length occur for unconstrained registers, but the figures of the A24X2 and A24X3 builds are not known. `tools/pad_skew.tcl` (written without access to Vivado, untested) reports the clock-to-pad times of the port pins of a routed checkpoint.
- A correlation that supports it: A9X2, A9X3 and A16X1 were built with the implementation strategy `Performance_ExtraTimingOpt`, A24X2 and A24X3 with `Performance_ExplorePostRoutePhysOpt` on a much larger design.
- The cartridge's side since June: the firmware of January 2024 had the same two loops, but split by A0 instead of A8, so it raced on another address line; when that changed, and which firmware and board revision the tester's unit had in June, is not public.
- "A24X3 is worse than A24X2" (0 of 24 against 1 of 10) is not statistically significant.

A check that proves the mechanism on a failing build without any tool: on WIP-V6-A24X3, at the "30719 BASIC BYTES FREE" prompt, load and run `tester_peek_test/idunpeek.prg` (also on `idunpeek.d64`, listing `idunpeek.bas`). It reads `$8004`-`$8008` 5000 times and then compares repeated reads of the whole ROM. The mechanism predicts errors at all five addresses, always with the same wrong value that has only additional bits (231, 198, 253, 255, 50), and differing reads only in the rows 32768, 32784 and 32800.

## The fix: address before select

Rule: the select of a CPU access (/ROML, /ROMH, /IO1, /IO2) is asserted one `clk_main_i` tick after the address and R/W of that access reach the pins, and it is released as before. One C64 cycle has 32 ticks of 31.7 ns (PAL) or 30.6 ns (NTSC).

```
tick             15   16   17   18   19  ...  30   31    0    1    2
PHI2           _____________/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\_________________
address, R/W   ====VIC======X=======CPU access================X==VIC==
/ROML before   ‾‾‾‾‾‾‾‾‾‾‾‾‾\_________________________________/‾‾‾‾‾‾
/ROML now      ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\____________________________/‾‾‾‾‾‾
                            |<-->|
                            one tick: the address is on the port
                            31.7 ns (PAL) / 30.6 ns (NTSC) before the select
```

Implementation, `CORE/vhdl/main.vhd` only: each select has a second register in `cart_output_pipeline_proc` (`cart_pin_roml_n_q`, `cart_pin_romh_n_q`, `cart_pin_io1_n_q`, `cart_pin_io2_n_q`) that samples the decode ORed with its registered copy, so that it falls one tick after the registered copy and rises with it, and the four pins are driven from these registers. The registers sit inside the gate of the quiet port in reset. PHI2, the address, R/W, BA, the dot clock, the write data, the data bus direction, the sample points of the read data, /RESET, the handling of /DMA and the core submodule are untouched. Against the previous version every select pin is, tick for tick, the old pin value ORed with the old value of one tick before; nothing else on the port differs.

The port, measured in simulation (edge n = the clock edge into tick n; tick 0 is the start of the PHI2-low half):

| Event | WIP-V6-A24X3 | WIP-V6-A24X4 |
|---|---|---|
| PHI2 rises / falls | edge 17 / edge 31 | same |
| Address and R/W of a CPU cycle | edge 17 to edge 1 | same |
| /ROML, /ROMH, /IO1, /IO2 of a CPU cycle | low from edge 17 to edge 1 (16 ticks) | low from edge 18 to edge 1 (15 ticks) |
| Write data | edge 16 to edge 1 | same |
| The core takes the cartridge's byte of a CPU read | edge 31 | same |
| The core takes the cartridge's byte of a VIC-II fetch | edge 15 | same |
| Address of a VIC-II fetch | from edge 2 (in tick 1 the pins show the VIC-II's address of the cycle before) | same |
| /ROMH of a VIC-II fetch in Ultimax mode | from edge 1 if the address of the cycle before selects ROMH as well, else from edge 2 | from edge 2, else from edge 3 |

Two consequences of the last rows:

- For VIC-II fetches the rule is not exact. The usual case in Ultimax mode is that the VIC-II's address of the cycle before selects ROMH too (the idle address `$3FFF`, refresh addresses, graphics data in `$3000`-`$3FFF`): then /ROMH falls at the edge at which the address of the fetch appears. Before, it fell one tick ahead of that address. Making it exact would cost the cartridges that read /ROMH at a fixed time after the falling PHI2 edge a second tick; no cartridge is known that needs it, a ROM counts its access time from the later of address and select.
- A decode that is low for a single tick no longer reaches the pin. In Ultimax mode the previous versions put such one-tick /ROMH pulses on the port whenever the VIC-II's address of the cycle before selected ROMH and the new one did not (in a simulated Ultimax screen 285 times in 3000 cycles).

In the PHI2-high half (badlines, sprites) /ROMH of a VIC-II fetch falls one tick after its address, at edge 18 or 19. A VIC-II fetch from ROMH that is followed by a CPU access of ROMH keeps /ROMH low across the change of the address, before and now.

## What the rule costs

Every time that starts at the falling edge of a select is one tick shorter. Figures at the connector of an R6, with the delays of the board's drivers; the first two rows at the FPGA's registers (drivers and routing move them by a few nanoseconds):

| Budget | Before | Now | Real C64 |
|---|---|---|---|
| Address and R/W valid before the select | 0 | 31.7 ns PAL / 30.6 ns NTSC | 25 to 40 ns (/ROML, /ROMH), 59 to 91 ns (/IO1, /IO2) |
| Select after the PHI2 rise | 0 | one tick | 134 to 166 ns measured, from about 100 ns by the data sheets |
| CPU read: select to the core's sample | 419 to 436 ns PAL / 402 to 420 ns NTSC | 387 to 404 / 372 to 389 ns | 223 to 273 ns by the data sheets, up to about 350 ns in practice |
| VIC-II fetch in Ultimax mode: /ROMH to the core's sample | one tick more than now | at least 355 ns PAL / 341 ns NTSC | 175 to 267 ns |
| Width of a select | 16 ticks: 507 / 489 ns | 15 ticks: 476 / 458 ns | about 330 to 440 ns |
| Select after the falling PHI2 edge of the cycle before | 566 to 584 ns PAL / 545 to 563 ns NTSC | 597 to 615 / 575 to 593 ns | 624 to 694 ns PAL / 609 to 676 ns NTSC measured (by the data sheets from about 594 / 575 ns) |

In every row the port stays on the generous side of the real C64s that were measured; in the last row a C64 built from the fastest parts of the data sheets would have its select about as early as ours. The last row is the one that matters most: this core's PHI2 is low for 18 of 32 ticks, a real C64's for about half a cycle, so a select that comes one tick after the PHI2 rise comes 19 ticks after the PHI2 fall. No earlier version of the core had it later than 18 ticks (5.2 to WIP-V6-A11: 17; the test builds A9X2 and A9X3: 18), so for cartridges that time themselves from the falling edge this is new ground on the MEGA65, although the measured machines are later still.

## Cartridge by cartridge

Examined from firmware sources, HDL sources, schematics and data sheets, with the aim of finding a cartridge that the change breaks. None was found. One family loses margin:

| Cartridge | How it takes the selects | With the rule |
|---|---|---|
| Kung Fu Flash 2 (STM32H7, 280 MHz) | Timer restarted by the falling PHI2 edge; after 164 counts (PAL, 586 ns) or 154 counts (NTSC, 550 ns) it reads the address and then the control lines; a select that is not low yet means "not for me" | One tick less margin. Its constants alone place the read 17 ns (PAL) and 31 ns (NTSC) before the new select; what makes it safe is the microcontroller's own latency, which is not in the source. Estimated from its behavior on real machines (its default sits at the select edge of a C64C): about 88 ns, likely at least 56 ns. Margin with that: typically +68 ns PAL / +54 ns NTSC (before: +100 / +85), worst case of board and routing +28 / +14 ns. Likely safe, not provable. A negative PHI2 offset in `KFF2.cfg` (3.6 ns per count) takes from this margin |
| Kung Fu Flash 1 (STM32F4, 168 MHz) | The same scheme, 102 counts (PAL, 607 ns) / 98 counts (NTSC, 583 ns) | One tick less margin: typically +68 / +66 ns, worst case +16 / +14 ns. Likely safe |
| TeensyROM | CPU half: 178 ns after it noticed the PHI2 rise; VIC half: 220 ns after the PHI2 fall | At least 135 ns (CPU half) and 82 ns (VIC half) left. The DMA test of its Kernal replacement finds /ROMH valid 111 ns (PAL) or 109 ns (NTSC) before it samples (before: 143 and 140 ns; simulated with the TeensyROM model of `doc/dev-cartport-timing/`). Safe |
| SideKick64 | CPU half: at least 131 ns after its interrupt on the PHI2 rise; VIC half: at least 177 ns after the fall | At least 88 ns and 39 ns left. Safe |
| Idun, the other handlers | Every handler waits for its select; the handler for `$DE00`/`$DE01` had the same race as the ROM loops (PHI2, R/W, /IO1 and A1 to A7 in one comparison) | Safe; that race is closed too |
| ROM and EPROM cartridges, 8K, 16K, Ultimax | Access time from address and from chip enable | The time from the address is unchanged; the time from the select is at least 372 ns for a CPU read and 341 ns for a VIC-II fetch, more than a real C64 gives (at most about 350 and 267 ns). Safe |
| Bank switching, RAM and freezer cartridges with discrete logic (Magic Desk, Ocean, Action Replay, Final Cartridge III, Super Snapshot, Epyx FastLoad) | Latches and strobes on the trailing edge or gated with PHI2 | Trailing edges unchanged, strobes still longer than on a real C64; logic that uses the leading edge gains the address setup it has on a real C64. Safe |
| EasyFlash 1, flash writes (Am29F040) | Write and output enable from an RC-delayed PHI2, the selects only gate | Safe; the address setup of a flash write improves |
| EasyFlash 3 (CPLD, own 25 MHz clock) | Uses a select about 240 ns after the PHI2 rise at the earliest; releases /GAME at the first /ROMH after its own reset | Safe |
| 1541 Ultimate II / II+ | Samples about 340 to 380 ns after the PHI2 rise | Safe |
| Commodore 1764 / 1750 (MOS 8726) | Registers at `$DF00` through /IO2, synchronized to PHI2 | Likely safe. The C128 core for the MEGA65 asserts /IO2 two ticks after its PHI2 rise and passes all tests with a genuine 1764 |
| I/O chips on /IO1 or /IO2 (6551, 6850, 6821, a second SID, clock port devices) | Chip select against PHI2 as the E clock | A real C64 delivers the select 134 to 166 ns after PHI2 rises (measured; from about 100 ns by the data sheets); one tick is closer to their data sheets than that. Safe |
| GMod2, Retro Replay, IDE64, the CP/M cartridge, BackBit, Turbo Chameleon | Logic not public | Not examined; the general argument applies. IDE64: a published timing diagram shows a clocked sampler of /IO1 that would take the select one of its clocks later at worst, still earlier than on a real C64 |

Field evidence for the rule: the C128 core for the MEGA65 (github.com/eilers/c128Mega65), a descendant of this code, lets /ROML and /ROMH fall one clock after the address since November 2026, for the Idun; its maintainer reports that the Idun works reliably on an R6 with it. Measured from the falling PHI2 edge its selects come after 18 ticks, like this core's before the rule, so it is no precedent for the Kung Fu Flash figures.

One coincidence is new: the select of a CPU access now falls at the edge into tick 18, at which the port's dot clock rises (before, it fell one tick ahead of that edge). Only a cartridge that samples a select with the dot clock and without a synchronizer could notice; none is known (the 8726's register path, the EasyFlash 3 and the 1541 Ultimate do not; the IDE64 samples /IO1 with a clock of its own whose source is not public, see its row).

## Verification

Everything below is simulation with GHDL on the real RTL: the generators of the benches take the port and reset processes verbatim out of `CORE/vhdl/main.vhd` and put the real VIC-II and bus logic around them. Run times are for two parallel simulations.

- **The Idun on the port: `CORE/vhdl/test/tb_idun/run.sh`.** The real 6510, VIC-II and KERNAL run a cartridge whose ROM and registers are served by a model of the Idun's loops with the Propeller's timing and one delay per signal. Besides the model that drives the bus, a grid of observers judges every read for every combination of the select's lead over the address (-10 to +25 ns, up to 45 ns in the mode `margin`) and of the Propeller's clock phase (20 steps), in PAL and in NTSC, for reads of `$80xx` after a VIC-II address with A8 high, reads of `$81xx` after one with A8 low, and the register reads at `$DE00` to `$DE02`.
  - Previous version: from a lead of 0.25 ns on the other loop starts falsely in exactly lead / 10 ns of the reads at risk; every wrong byte is the right byte ORed with the other loop's byte (a false start whose byte adds no bit leaves the read right); the register loop starts falsely at the same rate and loses a byte of its stream each time.
  - With the rule: no wrong read and no start of a wrong loop up to a lead of 31.5 ns (PAL) or 30.5 ns (NTSC), that is one tick, where the protection ends by construction. The 1926 reads of the CPU per run are all right.
  - Boot runs with the address 1.5 ns after the select, 10 clock phases, PAL and NTSC: with the rule 20 of 20 read the signature and the vector correctly and start the cartridge; without it 4 of 20. With the cartridge's real tables (optional, `IDUN_DATA`) the previous version shows the wrong bytes the analysis predicts: `$8004` reads `$E7` for `$C3`, `$8006` `$FD` for `$CD`, `$8007` `$FF` for `$38`, `$8008` `$32` for `$30`.
  - The bench measures the time from the last change of an address pin or of R/W to the fall of the select of every CPU access, with the resolution of the simulator: exactly one tick with the rule (31.718 ns in PAL, 30.556 ns in NTSC), zero without it; less than a tick fails the bench. This is the check that tells one tick from half a tick; the two benches below look at the port once per tick.
  - The default run (about one minute) includes the previous version as a negative control; the mode `mutants` rejects five broken variants of the rule, among them pin registers on the falling clock edge (the select half a tick after the address).
- **Nothing else changes: the differential run.** `CORE/vhdl/test/tb_cartquiet/run.sh` with `DIFF=1 REF=a513108` runs the port logic of the previous version next to the new one on the same core and compares, in every tick, all 121 signals of the port and reset logic (every port output and output enable among them), the four select pins against "old value ORed with the old value of one tick before". 13,671,186 ticks in nine scenarios without a difference: about 1,950 resets beginning and ending at every tick of a cycle, all four memory maps, badlines and sprites, about 350,000 ticks with a cartridge holding /DMA low (grace cycles, the sensing of R/W, the BA recharge), PAL and NTSC, the reset logic of R3, R4 and R6, the port mode switched; about 184,000 select assertions. The DMA master of this bench is synthetic; the sequences of a MOS 8726 are covered by `tb_vicdma` and `tb_recirq` below.
- **The rule itself: `CORE/vhdl/test/tb_cartsel/run.sh`** (about 1.5 minutes). Checks without a reference, in every tick: the select of a CPU access falls one tick after its address and R/W and never at an edge at which they change; /ROMH of a VIC-II fetch never falls ahead of the fetch address (the falls together with it are counted); every select pin is the registered decode ORed with its value of one tick before, and a one-tick pulse of the decode never reaches a pin; a select stays low across an address change only where it did before; the data bus direction covers the whole select. It measures the tick table of "The fix" in PAL and NTSC and lists what else changes at the edge of a select: for a CPU access the dot clock, and nothing else that the FPGA drives (except /RESET where a reset begins at that very edge).
- **Mutants.** `tools/mutants_cartsel.py` applies 32 single changes to the rule (no delay; the release delayed too; the pin from the old register; a wrong start value; another line's register; the pin register outside the gate of the quiet port, each of these per line; the address delayed as well; two ticks of delay and others) and runs `tb_cartsel` and `tb_cartquiet` on each: 29 are rejected by both benches. The remaining three (the pin register of /ROML, /IO1 or /IO2 outside the quiet gate) cannot change anything: the only tick in which they could differ is the first tick of a reset, in which the VIC-II has the bus, and the VIC-II never selects these three lines; the runner lists them as equivalent. `doc/dev-kff2/tools/mutants_cartquiet.py` (25 mutants of the quiet port, six of them new for the pin registers) rejects all but the same three, which it lists as equivalent too, `doc/fix-issue-259/tools/mutants_cartport.py` all of its 34. Seventeen further mutants (among them the rule for CPU accesses only, a select that is also held back by an address change, other conditions for the gate, the old register in the DMA branches) were run once against `tb_cartsel` and the differential mode of `tb_cartquiet`: fourteen are rejected by both, one that differs only on a line the FPGA does not drive at that moment by the differential mode alone, and the two with pin registers on the falling clock edge pass both, as they must, and are rejected by `tb_idun`.
- **The port benches that existed.** `tb_cartport` and `tb_vicdma` (the REU's transfers under badlines and sprites) pass unchanged. `tb_recirq` (the interrupt step of the CMD REU test on the real CPU, and the hand-over of the control lines at the start of a DMA in 228 configurations) passes in its four modes after two expectations "/IO2 low in ticks 17 to 31" became "18 to 31". `tb_cartquiet` (the quiet port in reset) passes with the same rule applied to its reference; its check of the Kung Fu Flash 2's first vector fetch accepts /ROMH low for 15 ticks from tick 18 next to the 16 ticks from tick 17 of a /ROMH that continues from the VIC-II fetch before. `tb_ef3reset` (the EasyFlash 3's own reset logic on the port) passes. The minimum margin between the EasyFlash 3 releasing /GAME and the fetch of the reset vector is three cycles, as before; at 8 of 63 raster positions the release now always comes one cycle later, so the margin there is three cycles where it was four, or three to four.
- **Analysis.** GHDL analyzes `main.vhd` with the same diagnostics as before: the sixteen design units that the analysis is not given, and nothing else.

Not covered by any bench: delays in nanoseconds between the FPGA and the connector, the top-level files, and real cartridge firmware other than the Idun's loops.

## Alternatives that were examined

- **The rule for CPU accesses only.** It would not help the Kung Fu Flash, whose tight case is the select of a CPU access, and it would keep the one-tick /ROMH pulses on addresses of the cycle before.
- **Half a tick** (the select taken over once more at the falling clock edge and ORed with the first register, so that it falls about 16 ns after the address). In simulation it protects the Idun up to a difference of 15 ns instead of 31 and costs the Kung Fu Flash half as much. But a one-tick pulse of the decode then reaches the pin as a pulse of 15 ns (in Ultimax mode 285 times in 3000 cycles), each pin would be an OR of two registers on different clock edges, and there is no field experience with it.
- **Holding a select back whenever the address at the pins changes**, as the C128 core does. It makes the rule exact for VIC-II fetches, but /ROMH of such a fetch then falls two ticks later than before, which takes a second tick from the cartridges that read /ROMH at a fixed time after the falling PHI2 edge (the SideKick64 would keep about 7 ns), and a select that today stays low across an address change would get a high pulse of one tick.
- **The address one tick earlier instead of the selects one tick later.** The CPU's address would be on the port before PHI2 rises, which a real C64 never does, and it would need a change of the core's bus logic.

## What is not proven

- **Hardware, other cartridges.** On hardware only the Idun has run with the change so far (R6, PAL and NTSC). The Kung Fu Flash 2, the TeensyROM+, the genuine REUs and the other cartridges of the test list have not been reported yet.
- **The Kung Fu Flash margin.** It rests on the microcontroller's own latency between its timer and its pin read, which is not in the firmware source. The estimate comes from the cartridge's documented behavior on real machines. A Kung Fu Flash 2 has never been run in NTSC on this core in any version.
- **The delays between FPGA and connector.** The port's outputs are fabric flip-flops with a LUT in front of the pad and no output timing constraints. The rule makes the order of address and select independent of these delays as long as they differ by less than a tick; that they do is an expectation (clock-to-pad times of a few nanoseconds), not a measurement of a build.
- **Cartridges whose logic is not public** (GMod2, Retro Replay, IDE64, the CP/M cartridge, BackBit, Turbo Chameleon): covered only by the general argument that every select-related time stays on the generous side of a real C64.
- **The cause of the Idun's failure on the tester's machine** is proven as a mechanism in simulation and supported by the fact that the rule cured it on that machine; the delays themselves were not measured (see "What is not known about the cause").

## Hardware test

The complete list with the regression items is the section `Version WIP-V6-A24X4 - TBD` of `tests/README.md`. In short, in this order:

1. Idun on an R6, PAL and NTSC: 20 resets with the cartridge's button and 5 starts of the core. Expected: the cartridge starts every time, and the reload of its ROM by NMI works.
2. Kung Fu Flash 2 on an R6, NTSC first, then PAL, with its PHI2 offset at 0: launcher, PRG, D64, CRTs of several types, a freezer, its REU. A regression would show as sporadic wrong bytes, not as a cartridge that does not start. Then the Kung Fu Flash 1.
3. The genuine 1764/1750 with the test disks of issue #259.
4. EasyFlash 1 and 3, plain ROM cartridges including Ultimax games, TeensyROM, SideKick64, 1541 Ultimate, the freezer cartridges, cartridges with I/O chips.

## Side findings

- After every read from a cartridge the FPGA drives the data bus again two ticks (63 ns) after PHI2 fell, at the moment the select rises. A cartridge that keeps its driver on a little longer (the Idun: 60 to 90 ns) then works against the FPGA for that time. This has been so since WIP-V6-A16X1 at the latest (WIP-V6-A9X2 drove the bus again one tick earlier still) and happens after the core has taken the byte. A real C64 leaves the bus alone much longer. The rule does not change it.
- With a text screen the VIC-II's address before a CPU access can have A8 low. Then the roles of the Idun's two ROM loops are swapped: a read of `$81xx` could be answered by the loop for `$80xx` as well. The rule closes this direction too.
- The high level of the Idun's 3.3 V data driver is below the specified input high level (3.5 V) of the port's 5 V transceivers. It works through their real switching threshold of about 2.5 V, in all versions.
- Right after a cartridge releases /DMA in the middle of a cycle, the port can show a select for the address the cartridge had on the bus last: /ROML or /ROMH for two ticks before the rule and one tick with it, /IO1 or /IO2 for one tick in both versions.

## Files in this folder

- `tools/pasm_dis.py`: disassembler for Propeller 1 firmware images, used for the facts in "How the Idun reads the bus".
- `tools/mutants_cartsel.py`: the mutants of the rule (see "Verification").
- `tools/kff_margins.py`: the arithmetic behind the Kung Fu Flash figures of "Cartridge by cartridge" (the constants of the firmware, the delays of the board, the real machines).
- `tools/pad_skew.tcl`: reports the clock-to-pad times of the port pins of a routed Vivado checkpoint. Written without access to Vivado and never run.
- `tester_peek_test/`: the BASIC program for a failing build (`idunpeek.bas`, `idunpeek.prg`, `idunpeek.d64`).

The Idun's firmware, its boot ROM and listings of them are not in the repository (they have their own license). The bench `CORE/vhdl/test/tb_idun/` uses synthetic data and takes the real tables from a folder named by `IDUN_DATA`.
