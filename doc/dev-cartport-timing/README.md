# What the TeensyROM "Timing Margins" document tells us about the C64MEGA65 cartridge port

Analysis of 2026-12-06 for branch `reu1764`, measured on WIP-V6-A24X2 (commit 48350ef, core submodule 98492d1). The figures hold for WIP-V6-A24X3 (commit da996b2) as well: it changes how the control lines are handed over at the start of a DMA and how a REU swap is served during a VIC stall, but none of the sample points, not PHI2 and not the core submodule. No source file was changed. Document analyzed: `https://github.com/SensoriumEmbedded/TeensyROM/blob/main/docs/Architecture/Timing-Margins.md` at commit e182a53 of 2026-12-03, with the firmware sources of the same revision (`Source/Teensy/MinimalBoot/Common/`: `Common_Defs.h`, `ISRs.c`, `DMAControl.c`, `IO_Handlers/IOH_KernalReplace.c`).

## Summary

- The document lists, for six real machines, the window of every nanosecond constant with which a TeensyROM samples and drives the bus. That makes it a measured reference for two things: when a real C64 puts its signals on the port, and when a modern microcontroller cartridge expects to read and stops driving.
- Read against our port, it confirms that CPU reads, CPU writes and DMA are in good shape: every TeensyROM constant passes on our core with margins equal to or better than on the real machines.
- It exposes one weak spot: a byte that the VIC-II fetches from a cartridge (Ultimax games served by a TeensyROM, Kung Fu Flash or SideKick64) is sampled by our core about 100 ns (PAL) or 83 ns (NTSC) after the cartridge has stopped driving it. Whether that works depends on how long the released data lines of the individual MEGA65 keep their level. Taking that sample two clock ticks earlier brings this down to about 39 ns (PAL) or 22 ns (NTSC), below anything that has been seen to fail, and still gives a slow ROM cartridge as much time as the most patient real C64 does. The TeensyROM author asked for this in December 2024.
- Nothing in the document touches the fix for the genuine REU (issue #259).
- From the same sources: TeensyROM's Kernal replacement cannot work on our core with its default method, for the reason it could not work on a C128. Its C128 method works on our core in simulation without any change to the core.

## How the comparison was made

1. The port timing of the core was read from the RTL and then measured in simulation (`sim/stage1_tick_table.md`).
2. A behavioral TeensyROM, timed in nanoseconds exactly as `isrPHI2()` and `DMAByte()` are, was attached to the real RTL in simulation, and each of its constants was swept until bytes arrived wrong (`reports/sim_summary.md`).
3. The conclusions were checked by an independent derivation against the 6510 data sheet, Giesel's PLA paper ("The C64 PLA Dissected"), the SN74LVCH16T245 data sheet and NXP's interrupt-latency note AN12078.
4. The firmware of Kung Fu Flash 1 and 2, SideKick64, 1541 Ultimate and EasyFlash 3 was read for the same timing points (`reports/carts_report.md`).
5. TeensyROM's Kernal replacement was simulated on the real RTL (`reports/kernal_summary.md`).

## Our port, measured

One C64 cycle is 32 clock ticks (31.7 ns each in PAL, 30.6 ns in NTSC). Tick 0 is the start of the PHI2-low half.

| Event | Clock edge | Meaning |
| --- | --- | --- |
| PHI2 rises / falls | into tick 17 / into tick 31 | high for 444 ns (PAL) or 428 ns (NTSC), low for 571 or 550 ns |
| Address, R/W, /ROML, /ROMH, /IO1, /IO2 of a CPU cycle | into tick 17, until tick 1 of the next cycle | they switch on the same edge as the PHI2 rise |
| Write data | into tick 16, until tick 1 of the next cycle | one tick before PHI2 rises, two ticks after it falls |
| CPU read from a cartridge | sample of the edge into tick 31 | the very edge that makes PHI2 fall |
| VIC-II fetch from a cartridge, PHI2-low half | sample of the edge into tick 15 | 507 ns (PAL) or 489 ns (NTSC) after the PHI2 fall |
| /DMA | samples of the edges into ticks 1 and 9 | |
| DMA write into the C64 RAM | samples of the edge into tick 28 | address, data and R/W together |

**Since WIP-V6-A24X4** /ROML, /ROMH, /IO1 and /IO2 of a CPU cycle fall at the edge into tick 18, one tick after the address and R/W, and are released as before (issue #259, `doc/dev-idun/README.md`). Every figure of this document that starts at the falling edge of a select is one tick (31.7 ns PAL, 30.6 ns NTSC) smaller since then: the selects are valid one tick after the PHI2 rise, the TeensyROM's select read in a CPU cycle (`nS_PLAprop`, release 178) keeps at least 135 ns, its /ROMH read in a VIC fetch (`nS_VICStart` 220) at least 82 ns, and its Kernal test by DMA 111 ns (PAL) or 109 ns (NTSC) instead of 143 and 140 ns. In the simulation of this folder the windows of `nS_PLAprop` and `nS_RWnReady` do not move (the TeensyROM model reads the selects at least 64 ns after the PHI2 rise). The sample points of the core and everything about released data lines are unchanged.

## The property of the MEGA65 that matters

On a real C64 a data line that nobody drives keeps its level for a very long time. Microcontroller cartridges rely on that: a TeensyROM stops driving a CPU read 390 ns after it noticed the PHI2 rise and a VIC fetch 370 ns after the PHI2 fall, in both cases about 100 ns before the real chip takes the byte.

On the MEGA65 every port line has a 4.7 kOhm pull-up to 5 V, against the weak bus hold of the level shifters. A released '0' therefore turns into a '1' after a time that differs from board to board and from line to line: by the data sheets between about 35 ns and never, in practice around 100 ns. Evidence from 2024: with core V5.1 a TeensyROM read `$FF` in 70 % of all attempts, and intermediate values such as `$3F` for `$09`, when the core sampled roughly 70 to 120 ns after the TeensyROM had let go (issues #161 and #143; the TeensyROM author's findings of December 2024 are attached to issue #143 as "Mega65+TeensyROM using C64 Core.pdf").

## TeensyROM's constants on our core

Simulated with the release values of TeensyROM 0.9.0.2. "Needs the released bus" says for how long a released line must keep its level for the release value to work.

| What | Real machines (document) | Our core | Needs the released bus |
| --- | --- | --- | --- |
| Address and R/W valid after the PHI2 rise | from about 75 ns | at the rise | no |
| Selects valid after the PHI2 rise | from 134 to 166 ns | at the rise | no |
| Latest select read for an I/O register read (`nS_PLAprop`, release 178) | 254 to 258 PAL, 214 to 222 NTSC | 254 PAL, 237 NTSC | no |
| End of the data drive in a CPU read (`nS_DataHold`, release 390) | never critical | must be at least 379 PAL, 362 NTSC | no (11 ns and 28 ns to spare) |
| End of the data drive in a VIC fetch (`nS_VICDHold`, release 370) | never critical (clean down to 250) | would have to be 472 PAL, 453 NTSC | **102 ns PAL, 83 ns NTSC** |
| End of the data drive in a DMA write (`nS_DMADataHold`, release 430 PAL, 424 NTSC) | above about 390 | would have to be 436 PAL, 427 NTSC | 6 ns PAL, 3 ns NTSC |
| /DMA after the PHI2 fall (`nS_DMAAssert`, release 40) | 0 to 420 | 0 to more than 1000 | no |

The two requests of the TeensyROM author of December 2024 against this table: "sample a ROM read about 25 ns sooner" is more than fulfilled, the core now samples about 95 ns sooner in the cycle than V5.1 did; "adjust the VIC cycle timing" for Ultimax cartridges was never addressed by design. A general shift of PHI2 by one tick made paich64's Ultimax test pass at the time, and today's timing of the VIC half is the same as then.

## The change worth making

Take the cartridge's byte of a VIC-II fetch in the PHI2-low half from the pin sample of the edge into tick 13 instead of tick 15, and hold it in a register until the VIC latches it. Only VIC fetches from a hardware cartridge in Ultimax mode are affected; CPU reads, DMA, simulated cartridges and the REU path are not.

The sample edge trades two things against each other: how long the byte of a microcontroller cartridge must survive on the released bus, and how much time a ROM cartridge gets from valid address to the sample.

| Sample edge | Released bus needed, PAL / NTSC | ROM time from valid address, PAL / NTSC |
| --- | --- | --- |
| tick 15 (today) | 102 / 83 ns | 385 to 399 / 370 to 384 ns |
| tick 14 | about 71 / 53 ns | 354 to 368 / 340 to 354 ns |
| tick 13 | about 39 / 22 ns | 322 to 336 / 309 to 323 ns |
| tick 12 | 7 ns / none | 290 to 304 / 279 to 293 ns |
| tick 11 | none | 258 to 272 / 248 to 262 ns |

Ticks 15, 12 and 11 are simulated; 14 and 13 are interpolated between them (the simulated edges are one tick apart to the nanosecond).

What a real C64 gives a ROM follows from the MOS 6567 specification (drawing 318014): read data must be valid 50 ns before the rising PHI0 edge, PHI0 is low for 475 to 510 ns, the row address is valid at least 35 ns before /RAS, which falls 155 to 190 ns after PHI0; PHI2 at the port is 30 to 40 ns behind PHI0. That is 252 to 322 ns from valid address in NTSC, about 264 to 335 ns in PAL (scaled from NTSC; no PAL data sheet was found), and 175 to 267 ns from /ROMH. With tick 13 the core gives a ROM as much time as the most patient real machine. With tick 12 it would be up to 30 ns short of that: a ROM that needs between about 300 and 335 ns (the 300 ns grades of the MOS 2332 and 2364 are in that range) could work in a real C64 and fail here. The TeensyROM's own measurement points the other way for NTSC (a byte that arrives later than roughly 320 to 380 ns after the PHI2 fall is already too late on its four NTSC machines), which would make tick 12 safe there, but nothing comparable exists for PAL.

On the other side, about 39 ns is well inside what a released line survives: against the 4.7 kOhm pull-up and 20 pF or more, a line needs about 35 ns to leave the guaranteed low level and about 65 ns to reach mid-level even if the bus hold did nothing, and the failures of 2024 happened with 70 to 120 ns.

Since WIP-V6-A24X4 /ROMH of a VIC fetch falls one tick later than assumed here. Measured from /ROMH, a ROM would then have 292 to 309 ns (PAL) or 280 to 297 ns (NTSC) with the sample at tick 13, still more than the 267 ns of a real C64; with tick 12 it would fall below that.

In simulation the REU regression benches pass with the earlier sample applied (tried with tick 12): `tb_vicdma` on WIP-V6-A24X2, `tb_cartport` and `tb_vicdma` with all nine checks on WIP-V6-A24X3. The text substitution used is in `sim/tools/mk_vicdma_variant.py`.

Whether a given MEGA65 shows the problem today can be seen without a new core: start an Ultimax game (Jupiter Lander, Radar Rat Race) from a TeensyROM in PAL and look for stray set pixels in the graphics. A TeensyROM debug build (`Dbg_SerTimChg`) can sweep `nS_VICDHold` over serial: the lowest value at which the picture is clean, subtracted from 472 (PAL), is the time that board's data lines keep their level.

## How necessary, how risky

Not necessary today: nothing is known to fail. Ultimax games from a TeensyROM worked in paich64's test of December 2024 with the VIC-half timing the core still has. The change is insurance for one corner (Ultimax games, well under 1 % of all cartridge images, run from a microcontroller cartridge) on boards whose data lines lose a released byte faster than his.

The risk is low. The change is a holding register and a multiplexer on one path, the REU benches pass with it, and with tick 13 no ROM cartridge that the 6567 specification allows to work in a real C64 gets less time than there. What remains is the ordinary risk of a new build and the fact that none of this has been on hardware: the regression has to include real Ultimax cartridges and Ultimax games from a TeensyROM, a Kung Fu Flash and a SideKick64.

## What should stay as it is

- **CPU reads.** The sample at the PHI2 fall edge sits where the real machines need the byte and just before the TeensyROM lets go.
- **The PHI2 waveform.** Letting PHI2 rise one or two ticks earlier gives the TeensyROM 31 or 63 ns on the side where it has enough, and makes CPU reads depend on 20 or 52 ns of released bus. A true 50 % duty cycle by letting PHI2 fall two ticks later would help the cartridges that time themselves from the falling edge (Kung Fu Flash) and the VIC half, but it changes what every cartridge sees and what the 1764 fix was proven with.

## Things to know, no action now

- **Order of the signals.** On the real machines PHI2 rises first, then the address becomes valid, then the selects (PLA delay about 25 ns). The comment at `fpga64_sid_iec.vhd` lines 455 to 471 and the summary of issue #204 assume the opposite. From WIP-V6-A12 to WIP-V6-A24X3 our port switched all of them on one clock edge (up to WIP-V6-A11 PHI2 rose one tick before the address and the selects). The Idun cartridge does not accept that when a select reaches it before the address (issue #259), so since WIP-V6-A24X4 a select follows its address by one tick, as in the C128 core.
- **DMA writes of a TeensyROM** end within a few nanoseconds of our capture. That works, because no released line moves that fast, but a DMA write into color RAM or an I/O register is captured one to three ticks later and is exposed to flipping bits.
- **Control lines at the start of a DMA: fixed in WIP-V6-A24X3.** In WIP-V6-A24X2 the FPGA lets go of R/W, /IO1 and /IO2 while it still drives them low, if /DMA is sampled within two ticks after the PHI2 fall of a CPU write cycle. A master that does not drive R/W for a read (the TeensyROM) then needs the pull-up to bring R/W high within about 0.85 us; with a level shifter whose bus hold keeps the line low the read turns into a write of `$FF` (754 false writes in 776 simulated tests). WIP-V6-A24X3 keeps the control lines for four ticks and drives them to their inactive levels before it lets go (commit 72d8445, found there through the interrupt step of the CMD REU test): the same simulation is clean on it, 776 of 776.
- **BA during the R/W sensing of WIP-V6-A24X3.** To serve the last write of a REU swap, A24X3 releases the transceiver of BA and R/W for two ticks (63 ns) in the middle of PHI2 high during a VIC stall. By the figures above a released low line can cross the input threshold after about 35 ns on a board with weak bus hold. The release is placed where a 8726 is least likely to look at BA; that placement, not the 63 ns, is what protects it.
- **Record corrections.** `doc/fix-issue-259/STATUS.md` section 5: the DMA write uses the sample of the edge into tick 28, 95 ns before the PHI2 fall (not "tick 27, about 130 ns"); section 3 gives a time constant of 0.3 to 1 us for a released line, while the 2024 evidence shows bits flipping after roughly 100 ns.

## TeensyROM Kernal replacement

The TeensyROM serves KERNAL reads by pulling /GAME low in the middle of the cycle. To know whether the KERNAL is banked in, it runs a test after every write to `$00` or `$01`. Its default test pulls address line A14 low against the computer's address driver and watches /ROMH. Behind the MEGA65's address transceivers nobody sees that: in simulation /ROMH never answered, so the TeensyROM always concludes "RAM" and never serves its image. This is why Kernal replacement does nothing on our core, and it is the reason the TeensyROM author gives for the C128.

For the C128 the firmware has a second test: one stolen DMA cycle that reads `$A000` with /GAME and /EXROM low. Our core as written answers it correctly in every simulated case (PAL and NTSC, both states of HIRAM, with badlines; WIP-V6-A24X2 and WIP-V6-A24X3), 140 ns before the TeensyROM samples, with no side effect, and then serves the replacement bytes with 7 to 46 ns of margin. The firmware chooses this test only when its menu detects a C128; a debug build can force it with the serial command `tx2`.

EasyFlash 3 uses the A14 method in hardware and has no alternative.

## Kung Fu Flash 2

Its firmware times everything from the PHI2 falling edge and passes on our port on paper; bus timing does not explain why it fails (issue #233). What differs from version 1 is the reset handling: it restarts on every falling edge of /RESET and needs a real C64 reset to start its menu.

## Suggested next steps

1. Hardware check on two or three boards: Ultimax games from a TeensyROM in PAL and NTSC.
2. A test core with the earlier VIC sample, kept apart from the 1764 test rounds so that their result stays attributable; regression with real Ultimax cartridges, TeensyROM, Kung Fu Flash and SideKick64.
3. Two requests to the TeensyROM author: a setting or an automatic fallback to the DMA test for machines on which the A14 test reads "RAM" right after reset, and a row for the MEGA65 in his charts (a sweep on our core), because his values are tuned to the machines he measures.

## Files in this folder

- `reports/sim_summary.md`: the windows of every TeensyROM constant on our core and the what-if variants. `reports/kernal_summary.md`: Kernal replacement. `reports/carts_report.md`: Kung Fu Flash 1 and 2, SideKick64, 1541 Ultimate, EasyFlash 3.
- `sim/stage1_tick_table.md`: the measured tick table with its evidence (`sim/runs/s1_base.txt`). `sim/runs/windows_*.json`: the sweep results behind the tables. `sim/bench/` and `sim/tools/`: generator of the bench (the `tb_vicdma` bench plus a behavioral TeensyROM and a port model), sweep and table scripts.
- `kernal/`: generator of the Kernal Replace bench, the list of runs with their parameters, the run and evaluation scripts.
- `carts/margins.py`: the margin arithmetic for the other cartridges.

The scripts take their work folder from the environment variable `CARTPORT_SIM_WORK` (`CARTPORT_KERNAL_WORK` for `kernal/`); the bench generators expect a clone of this repository (WIP-V6-A24X2 or later) at `repo` inside it. The table script runs on this folder as it is: `CARTPORT_SIM_WORK=doc/dev-cartport-timing/sim python3 -I doc/dev-cartport-timing/sim/tools/mk_tables.py base PAL`. The benches are built with `sim/bench/build.sh base` and `kernal/build.sh` (GHDL).
