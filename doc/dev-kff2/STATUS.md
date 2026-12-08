# Kung Fu Flash 2 and the Expansion Port in reset (issue #233)

Branch `reu1764`, version WIP-V6-A24X3. The Kung Fu Flash 2 (KFF2, firmware github.com/KimJorgensen/KungFuFlash2, newer releases on Codeberg) does not start on the C64 core of the MEGA65 R6 (the R5 is electrically the same; untested) in "Use hardware slot" mode: right after the core starts the cartridge's LED blinks rapidly and the screen stays black. On the C128 core for the MEGA65 (github.com/eilers/c128Mega65) the same cartridge starts on the same machine. This record describes the cause as far as it can be established without an oscilloscope, the change that makes the port in reset equal to the C128 core's, its verification, and the hardware test.

## Status

- The fix: a quiet Expansion Port while the C64 is in reset (`CORE/vhdl/main.vhd`, `cart_quiet_proc`). Verified in simulation, built with Vivado for R3 and R6, and confirmed on hardware: with WIP-V6-A24X3 the KFF2 starts and works on an R6 (issue #233, 2026-12-07).
- Likely cause (not proven): since WIP-V6-A12 the address, the selects and R/W change on the port in the very clock edge in which PHI2 rises; in reset, with the VIC-II still fetching, that happens in every cycle of the KFF2's PHI2 check (see "Port timing by version").
- The change makes the port static in reset. Live cycles are unchanged by it, i.e. they keep the timing of WIP-V6-A12 and later; WIP-V6-A24X4 then moves the falling edge of the four selects one tick behind the address (issue #259, `doc/dev-idun/README.md`).

## The problem and the evidence

Sources: issue #233 of MJoergen/C64MEGA65 with its attachment; the tester's two videos (our core and the C128 core, same MEGA65 R6) linked in issue #259, comment 7260202245; the KFF2 firmware; the C128 core's history.

1. **The symptom is the KFF2's PHI2 check, measured.** In the video of our core (WIP-V6-A24X2, MEGA65 R6, "Use hardware slot", PAL) the KFF2's LED is dark for 0.30 s after the core is launched and then blinks as a regular square wave at 8.995 Hz (toggle every 55.6 ms, 50 % duty) for the rest of the video (11.5 s, phase continuous, no restart). That is exactly `c64_wait_valid_clock()` of the KFF2 firmware (`firmware/stm32h7b0xx/c64_interface.c`, lines 211-239): the loop needs 100 consecutive samples in which timer 1 has captured a new PHI2 falling edge and the captured period is 270 to 285 counts of 280 MHz (284 before firmware v2.05); one bad sample restarts the count; there is no timeout; the LED toggles every 25002 passes of about 2.2 µs. In the video of the C128 core the LED is dark for the same 0.30 s and then steadily on: the check passes at once.
2. **During that check the KFF2 holds the C64 in reset and asserts Ultimax.** An NPN transistor on the KFF2 pulls /RESET low whenever the microcontroller's reset output is high or floating, i.e. from the cartridge's power-up until the firmware releases it in `c64_reset_release()`, which happens only after the check. For its launcher, `kff_init()` drives /GAME low (Ultimax) before the check. On the R5/R6 the cartridge's 5 V is switched on by the FPGA at the end of configuration (`cart_en_o`), so the KFF2 boots at every core start and runs its check about 0.3 to 0.6 s later, while our core is in its own start-up reset (2.1 s or more: the Shell waits for the SD card) and afterwards in the reset that the KFF2 holds (the R5/R6 sense /RESET).
3. **Our PHI2 is correct on paper.** It runs from the first clock edges after configuration, also during reset, and is gated by nothing but the "Simulate cartridge" mode. Its four possible frequencies (985,243 / 982,781 / 1,022,727 / 1,024,678 Hz) are inside the KFF2's window, also with the tester's crystal offset, and its duty cycle (14 of 32 ticks high) does not enter the check (only falling edges are used; the timer input is unfiltered and sampled at 280 MHz). Our reset logic produces exactly one start-up low phase on /RESET and never echoes a reset that a cartridge started. In normal operation (the KFF2's diagnostic mode on an R6, which skips the check) the KFF2 measures our PHI2 to within 40 ppm, i.e. without extra or missing edges (measured on 5.2, V5.3A4 and WIP-V6-A2).
4. **Apart from the PHI2 waveform (C128 16 of 32 ticks high, ours 14; the check uses only falling edges) and the dot clock, the difference between the two cores in that phase is the port activity during reset.** The C128 core (tag `V2.0_Beta_2` and newer) freezes its cycle generator while the machine is in reset (`sysEnable` low, `sysCycle` stays at `CYCLE_EXT4`): on the port only PHI2 toggles (from 2.0 Beta 3 on also the dot clock); address bus, data bus and its direction, /ROML, /ROMH, /IO1, /IO2 and R/W are static. Our core keeps running in reset: the VIC-II's refresh and idle fetches go on, so the address bus switches between the VIC address and the CPU's reset address (`$0000`) twice per cycle; because the KFF2 asserts Ultimax, every VIC fetch at `$3xxx` is decoded as a cartridge access: /ROMH pulses in the PHI2-low half of most cycles, A15 and A14 are forced high in it (so in most cycles all 16 address lines change twice per cycle, 16 of them falling in the very tick in which PHI2 rises; A15 is the pin next to PHI2 on the connector), and the data bus direction switches every half cycle. Measured in the bench (scenario q6 below): per cycle in reset 22.9 port lines change in the tick in which PHI2 rises with Ultimax asserted, 16.5 with /GAME and /EXROM high. Everything else that decides the reset handshake is identical in both cores (top-level glue, XDC, reset manager, clocks, /RESET drive in hardware-slot mode, sensing, default mode).
5. **History that fits.** The C128 core had the same symptom between August and October 2026, there because PHI2 itself was frozen in reset; its commit `78373cf` ("Give the Expansion Port BA, full-cycle IO1/IO2, and PHI2 in reset": "The Kung Fu Flash 2's firmware holds RESET until it has seen PHI2 run (c64_wait_valid_clock), so it deadlocked") made the KFF2 work: PHI2 running, everything else still frozen. On the R3 (other electrical conditions: unswitched 5 V, push-pull /RESET, no sensing) the same busy port of our core does not stop the KFF2; on the R6 a cartridge extender makes it start. KFF2 firmware v2.05 ("Less restrictive frequency check", commit `b413984`) shows that this check is a known sore spot of the cartridge.

**Conclusion.** On the R6 the KFF2's PHI2 check does not pass while our port shows the reset pattern. The mechanism is electrical (the check is extremely strict, the capture is unfiltered and sees 3.6 ns) and cannot be proven without an oscilloscope. A port that is quiet during reset is what the C128 core shows, and the KFF2 starts there on the same machine. The change below is therefore a candidate fix: it makes our port in reset equal to the C128's (apart from the PHI2 duty cycle and the dot clock), and it changes nothing outside of reset.

A real C64 is not quiet in reset: its VIC-II keeps fetching, so the port shows `$Fxxx` in every VIC half. The KFF2 works there, so the suspect is the coincidence of many edges with the PHI2 rise on the MEGA65's port, not activity as such. The quiet port departs from a real C64 in this respect; none of the cartridges examined relies on bus activity in reset beyond PHI2, BA, the dot clock and /RESET.

## Field reports

These are reports of testers and of the KFF2's author, not our measurements (collected from the issue trackers on 2026-12-06).

- **glbyers, MEGA65 R6, several self-built KFF2** (our issue #201): with core 5.2, V5.3A4, WIP-V6-A1 and WIP-V6-A2 the KFF2 started "every single time" when the core was started with No Scroll from the core menu (issuecomment-4073898162, -4080901029). The automatic start by the cartridge detection failed already on 5.2 (garbled screens) and is a separate case. Since WIP-V6-A16 at the latest it fails: black screen, the LED flashes rapidly, and an oscilloscope on /RESET shows it "stuck in a reset loop" (issuecomment-4645067928). A passive right-angle cartridge extender makes it start; with the extender PRGs work, but many CRT starts and the cartridge's reset button end in the same loop (issuecomment-4647389079; issue #233, issuecomment-4779350295 and -4779958168). WIP-V6-A3 to A15 were never tested with a KFF2.
- **Kugelblitz360, the tester of issue #233:** his KFF2 did not start at reset on 5.2 either (only with flicker-free off, PHI2 offset 4 to 5 and the menu button) and not at all on WIP-V6-A1 and A2, while its diagnostic mode started (issue #201, issuecomment-4063778334 and -4070126604); it starts on the C128 core 2.0 Beta 2 on the same MEGA65 (issue #233, issuecomment-6818814302 and -6819062376).
- **The 100-sample rule was made against a noisy PHI2.** The KFF2's author introduced it in 2021 explicitly against noise and ringing on PHI2 (KimJorgensen/KungFuFlash issue #89, comments of 2021-10-14 and 2021-10-15; commit `ee5116d`, "Improve detection of C64 clock signal"). A real C64 board (250407 Rev.B) with a PHI2 standard deviation about ten times that of a working board fails the same check with the same LED (Codeberg KungFuFlash2 issue #34), fixed in v2.05 by one more count in the window.
- **No change on the cartridge side is to be expected:** the author declines changes for the MEGA65 (Codeberg KungFuFlash2 issue #6; KimJorgensen/KungFuFlash issue #195).

## Port timing by version

Tick n is the `clk_main_i` period in which the cycle generator `sysCycle` is at position n (`CYCLE_EXT0` = 0, `CYCLE_CPU1` = 17, `CYCLE_CPUF` = 31); edge n is the clock edge into tick n. PHI2 rises at edge 17 and falls at edge 31. The pin registers show in tick n what the core's bus had in tick n-1, so on the pins a cycle runs from edge 1 to edge 1 of the next cycle. This record uses this convention throughout.

Simulated from the real RTL of each version (scripts in `doc/dev-kff2/tools/history/`, method of `tb_vicdma`): the port in reset, with /GAME low and /EXROM high (situation a, the KFF2's launcher, Ultimax) and with both high (situation b, the KFF2's check before it starts a CRT), 200 cycles each. "up" and "down" are the edges at which PHI2 rises and falls; the columns list the lines that change at the edge before, at and after each PHI2 edge ("dir" = data bus direction, "D x8 (n cyc)" = data lines in n of the cycles). Zero-delay simulation: before WIP-V6-A12 the port outputs were combinational, so their glitches inside a tick are not shown.

| version | sit. | PHI2 up / down (edge into tick) | address changes in the PHI2-high half: tick (cycles) | address changes in the PHI2-low half: tick (cycles) | lines at up-1 | at up | at up+1 | at down-1 | at down | at down+1 | dot edges at up-1/up/up+1 | dot edges at down-1/down/down+1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5.2 (a69fc42) (200 cyc) | a | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | -/^/v | -/^/v |
| 5.2 (a69fc42) (200 cyc) | b | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x14 | 0 | 0 | A x14 | -/^/v | -/^/v |
| V5.3A1 (9a05018) (200 cyc) | a | 16 / 0 | 16 (201) | 0 (73), 1 (156) | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | A x16 + dir + /ROMH | ^/v/- | ^/v/- |
| V5.3A1 (9a05018) (200 cyc) | b | 16 / 0 | 16 (201) | 0 (73), 1 (156) | 0 | A x14 | 0 | 0 | A x14 | A x14 | ^/v/- | ^/v/- |
| V5.3A2 (8275ee5) (200 cyc) | a | 16 / 0 | 17 (201) | 1 (73), 2 (156) | 0 | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | -/^/v | -/^/v |
| V5.3A2 (8275ee5) (200 cyc) | b | 16 / 0 | 17 (201) | 1 (73), 2 (156) | 0 | 0 | A x14 | 0 | 0 | A x14 | -/^/v | -/^/v |
| V5.3A4 (635cae8) (200 cyc) | a | 16 / 0 | 17 (201) | 1 (73), 2 (156) | 0 | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | -/^/v | -/^/v |
| V5.3A4 (635cae8) (200 cyc) | b | 16 / 0 | 17 (201) | 1 (73), 2 (156) | 0 | 0 | A x14 | 0 | 0 | A x14 | -/^/v | -/^/v |
| A1 (b8d2971) (200 cyc) | a | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | -/^/v | -/^/v |
| A1 (b8d2971) (200 cyc) | b | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x14 | 0 | 0 | A x14 | -/^/v | -/^/v |
| A2 (71023b4) (200 cyc) | a | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | -/^/v | -/^/v |
| A2 (71023b4) (200 cyc) | b | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x14 | 0 | 0 | A x14 | -/^/v | -/^/v |
| A11 (557e414) (200 cyc) | a | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x16 + dir + /ROMH | 0 | 0 | A x16 + dir + /ROMH | -/^/v | -/^/v |
| A11 (557e414) (200 cyc) | b | 15 / 31 | 16 (201) | 0 (73), 1 (156) | 0 | 0 | A x14 | 0 | 0 | A x14 | -/^/v | -/^/v |
| A12 (1d8ec1c) (200 cyc) | a | 17 / 31 | 17 (201) | 1 (73), 2 (156) | dir | A x16 + D x8 (20 cyc) + /ROMH | 0 | 0 | 0 | dir | v/-/- | -/^/v |
| A12 (1d8ec1c) (200 cyc) | b | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x14 + D x8 (20 cyc) | 0 | 0 | 0 | 0 | v/-/- | -/^/v |
| A16 (b2e2e45) (200 cyc) | a | 17 / 31 | 17 (201) | 1 (73), 2 (156) | dir | A x16 + D x8 (20 cyc) + /ROMH | 0 | 0 | 0 | dir | v/-/- | -/^/v |
| A16 (b2e2e45) (200 cyc) | b | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x14 + D x8 (20 cyc) | 0 | 0 | 0 | 0 | v/-/- | -/^/v |
| A16X1 (fb08354) (200 cyc) | a | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x16 + D x8 (12 cyc) + dir + /ROMH | 0 | 0 | 0 | dir | v/-/- | -/^/v |
| A16X1 (fb08354) (200 cyc) | b | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x14 + D x8 (20 cyc) | 0 | 0 | 0 | 0 | v/-/- | -/^/v |
| A17 (c556cdc) (200 cyc) | a | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x16 + D x8 (12 cyc) + dir + /ROMH | 0 | 0 | 0 | dir | v/-/- | -/^/v |
| A17 (c556cdc) (200 cyc) | b | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x14 + D x8 (20 cyc) | 0 | 0 | 0 | 0 | v/-/- | -/^/v |
| today (af35472) (200 cyc) | a | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x16 + D x8 (12 cyc) + dir + /ROMH | 0 | 0 | 0 | dir | v/-/^ | ^/-/v |
| today (af35472) (200 cyc) | b | 17 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | A x14 + D x8 (20 cyc) | 0 | 0 | 0 | 0 | v/-/^ | ^/-/v |
| what-if: today with PHI2 set at CYCLE_VIC3 (200 cyc) | a | 16 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | 0 | A x16 + D x8 (12 cyc) + dir + /ROMH | 0 | 0 | dir | -/v/- | ^/-/v |
| what-if: today with PHI2 set at CYCLE_VIC3 (200 cyc) | b | 16 / 31 | 17 (201) | 1 (73), 2 (156) | 0 | 0 | A x14 + D x8 (20 cyc) | 0 | 0 | 0 | -/v/- | ^/-/v |

In every version in which glbyers's KFF2 started on his R6 (5.2, V5.3A4 and WIP-V6-A2; A1 and A11 are identical to A2 in reset) PHI2 rises one tick before the port switches to the CPU half. Since WIP-V6-A12 (`1d8ec1c`; commits `864f52e`, `33f2b45`, core submodule `405cf792`) the registered address, selects and R/W switch at the same edge as the PHI2 rise: in reset with Ultimax asserted 16 address lines, /ROMH and the data bus direction in most cycles, the data lines in some. The only earlier build with that coincidence, V5.3A1, broke six hardware cartridges on an R6 (issue #143) and was replaced by V5.3A2, which put PHI2 first again. Nobody tested WIP-V6-A3 to A15 with a KFF2, so A12 as the turning point is likely, not proven. With this change only PHI2, the dot clock (its edges one tick away from the PHI2 edges) and a static BA remain on the port in reset.

## What was ruled out

- **PHI2 frequency and duty cycle:** all four frequencies are in the KFF2's window; the check uses falling edges only.
- **A reset echo or a restart loop of our reset logic:** one start-up low phase on /RESET; a reset that a cartridge starts is never driven back onto the pin (`cart_reset_o` follows `reset_core_int_n`, not `reset_core_n`). The video shows one continuous blink phase without a restart.
- **BA, and the dot clock only in part:** BA is static in reset in both cores; the dot clock runs in reset in the C128 core from 2.0 Beta 3 on, where a KFF2 starts on an R6 (eilers/c128Mega65 PR #68), but stands still in the 2.0 Beta 2 of the tester's video.
- **PHI2 missing in reset:** the C128 core's old bug (`c236778`, fixed by `78373cf`) never existed in our core.

## The change as built

**Rule.** In hardware-slot mode, in the C64 cycles in which the core's reset is active, the Expansion Port is quiet: the address lines show `$0000` (what the CPU half of a reset cycle shows anyway), /ROML, /ROMH, /IO1, /IO2 and R/W are high, the data bus is released (FPGA side input). PHI2, the dot clock, BA, /RESET, the sensing of /GAME, /EXROM, /NMI, /IRQ and /DMA and the complete /DMA handling are unchanged; during a DMA inside a reset only /ROML and /ROMH stay high. The port switches into and out of the quiet state only at the edge at which the pins change from the CPU half of one cycle to the VIC half of the next, so the last cycle before a reset and the first cycle after it appear on the port complete and exactly as without the rule.

**Why `$0000` and not the last address.** After a reset at READY the last CPU address is usually a Kernal address. A 1541 Ultimate II/II+ with "Kernal replacement" probes, outside Ultimax mode, every PHI2-high read cycle with BA high (and every write) whose address is in `$E000`-`$FFFF`, without looking at a select line or at /RESET, and pulls /DMA, /GAME and /EXROM low and drives A15 to A8 while it probes (1541ultimate `slot_slave.vhd` line 112, `slot_server_v4.vhd` lines 1059-1098). A held Kernal address would make it probe in every cycle of a reset. Released address lines would float to `$FFFF` through the pull-ups.

**Implementation** (`CORE/vhdl/main.vhd`, nothing in the core submodule):

- `cart_quiet_proc`: `cart_quiet` is loaded with `not reset_core_n` in the tick in which PHI2 falls (`core_phi2 = '0' and cart_phi2_q = '1'`, tick 31, `CYCLE_CPUF`). That is the tick in which `fpga64_sid_iec` samples `reset_n` (`if preCycle = sysCycleDef'high then reset <= not reset_n`), with the same input, so `cart_quiet` equals the core's sampled reset and changes with it at the edge into tick 0. `cart_quiet_q` is `cart_quiet` one tick later. Both start as '1', like the core's `reset` (`fpga64_sid_iec.vhd` line 265). The tracking does not depend on the Expansion Port mode (`core_phi2` runs in "Simulate cartridge" mode too), so a switch of the mode during a reset never shows live cycles.
- `cart_output_pipeline_proc`: while `cart_quiet = '1'` the pin-facing registers get `$0000` and '1' (/ROML, /ROMH, /IO1, /IO2, R/W) instead of the live decode. The gate acts on the register inputs: the pins stay plain register outputs, without any combinational logic behind the registers. The registers start with these values, so the port is quiet from the first clock edge and also before it (until then the base commit drove /ROML and /ROMH low).
- `handle_hardware_expansion_proc`, non-DMA part only: `elsif cart_quiet_q = '1' then cart_data_oe_o <= '0';` in front of the existing data-direction branches. `cart_quiet_q` is in phase with the pins. `cart_out_sel_q` and `cart_out_d_q` are not gated: they only steer the data bus, which `cart_quiet_q` releases throughout the window (gating `cart_out_sel_q` as well would change nothing on the pins).

**Tick alignment.** The pins change from the CPU-half values of a cycle to the VIC-half values of the next at the edge into tick 1, not 2: the registered pins show in tick 1 the VIC address that the combinational bus has in tick 0 (`doc/dev-cartport-timing/sim/stage1_tick_table.md`), and an Ultimax VIC fetch asserts /ROMH from edge 1. A gate one tick later would let a one-tick /ROMH pulse through at the entry and shorten the first /ROMH of the first live cycle at the exit. The gate is therefore the core's sampled reset itself (it changes at edge 0, so the registers change at edge 1), and the data-bus release follows one tick later, so that tick 0 of the first reset cycle still holds the data of the last live cycle (the hold of a write).

**Tick tables of the port around a reset** (from the bench, under test = this change, base commit = `af35472`).

The columns: tick of the cycle; P = PHI2, D = dot clock, B = BA, R = /RESET at the pin; A = address; L H I J = /ROML /ROMH /IO1 /IO2; W = R/W; D = data bus driven by the FPGA; rst = the core's sampled reset, W = the quiet window on the pins (rst one tick later). A cycle on the pins runs from edge 1 to edge 1'.

Window exit (bench scenario q4, MEGA65 R6, Ultimax): the KFF2 model has released /RESET at the start of the last reset cycle; the core samples the released reset in its tick 31. In the last reset cycle the base commit shows what it shows in every reset cycle: the VIC fetch from the cartridge in the PHI2-low half (`$FFFF`, /ROMH low, data bus released) and `$0000` with the data bus driven in the PHI2-high half; the change shows `$0000`, all selects high, the data bus released. From edge 1 of the first live cycle both show the same: the stale VIC address `$3FFF` of tick 0 with the Ultimax override (`$FFFF`) and /ROMH low, from edge 2 the VIC's next address.

```
tick PDB R | under test: A    LHIJ W D | base commit: A LHIJ W D | rst W
 1  001 1 | 0000 1111 1 0 | FFFF 1011 1 0 | 11
 2  011 1 | 0000 1111 1 0 | FFFF 1011 1 0 | 11
  ...
16  001 1 | 0000 1111 1 0 | FFFF 1011 1 0 | 11
17  101 1 | 0000 1111 1 0 | 0000 1111 1 1 | 11
  ...
30  111 1 | 0000 1111 1 0 | 0000 1111 1 1 | 11
31  011 1 | 0000 1111 1 0 | 0000 1111 1 1 | 11
 0  001 1 | 0000 1111 1 0 | 0000 1111 1 0 | 01
 1  001 1 | FFFF 1011 1 0 | FFFF 1011 1 0 | 00
 2  011 1 | 03F9 1111 1 1 | 03F9 1111 1 1 | 00
  ...
16  001 1 | 03F9 1111 1 1 | 03F9 1111 1 1 | 00
17  101 1 | 0000 1111 1 1 | 0000 1111 1 1 | 00
```

Window entry (scenario q4): a soft reset whose last live cycle is a CPU read via /ROMH (`$E535`, Ultimax). The CPU half of that cycle is on the pins from edge 17 to edge 1', complete in both; from edge 1' the change shows `$0000` with all selects high, while the base commit goes on with the VIC fetches (`$0400`, then `$FFFF` with /ROMH low).

```
tick PDB R | under test: A    LHIJ W D | base commit: A LHIJ W D | rst W
 1  001 1 | 0400 1111 1 0 | 0400 1111 1 0 | 00
 2  011 1 | FFFF 1011 1 0 | FFFF 1011 1 0 | 00
  ...
16  001 1 | FFFF 1011 1 0 | FFFF 1011 1 0 | 00
17  101 1 | E535 1011 1 0 | E535 1011 1 0 | 00
  ...
30  111 0 | E535 1011 1 0 | E535 1011 1 0 | 00
31  011 0 | E535 1011 1 0 | E535 1011 1 0 | 00
 0  001 0 | E535 1011 1 0 | E535 1011 1 0 | 10
 1  001 0 | 0000 1111 1 0 | 0400 1111 1 0 | 11
 2  011 0 | 0000 1111 1 0 | FFFF 1011 1 0 | 11
  ...
16  001 0 | 0000 1111 1 0 | FFFF 1011 1 0 | 11
17  101 0 | 0000 1111 1 0 | 0000 1111 1 1 | 11
```

## Verification

**The bench** `CORE/vhdl/test/tb_cartquiet/run.sh` (generator `gen_tb.py`, GHDL) builds the port from the real RTL: the whole `fpga64_sid_iec.vhd` (cycle generator, reset sampling, PHI2, the real VIC-II, bus logic, color RAM; CPU, SIDs and CIAs replaced by stubs, the CPU stub restarting its program from the T65's reset state, address `$0000`, whenever the core's sampled reset is active), the C64 RAM, and the port and reset processes of `main.vhd` spliced verbatim (`cart_output_pipeline_proc`, `cart_quiet_proc`, `handle_hardware_expansion_proc`, `cart_dma_ba_proc`, `hard_reset_proc`, `mode_change_reset_proc`, `combined_reset_proc`, `handle_cartridge_triggered_resets_proc` and the rest of the port logic, 18 pieces). Next to them run the same processes of the base commit `af35472` (16 pieces) on the same core and the same port lines, and the bench compares the two in every tick: 119 outputs and internal signals. Outside the quiet window every one of them must equal the base commit. Inside it PHI2, the dot clock, BA, /RESET, all output enables and every internal signal except the silenced pins, their registers and the read data derived from the data bus must equal the base commit, and the port must be quiet: address `$0000`, /ROML, /ROMH, /IO1, /IO2 and R/W high, data bus released (with /DMA low: /ROML and /ROMH high, everything else equal to the base commit). The window must be the core's sampled reset one tick later, from edge 1 to edge 1'. A model cartridge answers on the lines; a watcher counts PHI2-high cycles in reset with a Kernal address, R/W high and BA high on the pins (what a 1541 Ultimate with Kernal replacement would probe). Scenarios:

- **q2, boundaries:** `reset_core_n` falling and rising at each of the 32 ticks of a cycle, from the soft reset and from a cartridge on /RESET (R5/R6 sense path), lengths of 1, 2, 3, 16, 31, 32, 33, 64, 100 and 250 ticks, in all four memory maps, with the CPU stub at varying places of a random program of cartridge accesses (reads and writes via /ROML, /ROMH, /IO1, /IO2, the Kernal and BASIC areas, the Ultimax unmapped region) while badlines and sprites stall the bus; pulses released and asserted again within one cycle; and everything of q7. 573 quiet windows (258 of exactly one cycle), 257 pulses the core never sampled, every one of the 32 ticks as the tick of the fall and of the rise of `reset_core_n` for both sources; the last live cycle before a window was a read or a write via each of /ROML, /ROMH, /IO1 and /IO2, an Ultimax VIC fetch, an access to the Ultimax unmapped region, a Kernal, BASIC, `$8xxx`, `$DExx` or `$DFxx` address, a cycle with BA low.
- **q3, random:** 1400 resets of random source, tick and length (1 to 3000 ticks), random memory maps, random /DMA windows of a DMA master. 9.2 million ticks, 1236 quiet windows (315 of one cycle), 166 unsampled pulses, /DMA low at 19 entries and 26 exits, 78 /DMA falls and 71 rises inside windows.
- **q4, the scenario of issue #233:** a model of the KFF2's start (R6, Ultimax): it holds /RESET low from the start and counts PHI2 periods; any change of another port line within a period restarts its count (the hypothesis, named as such in the bench); after 100 quiet periods it releases /RESET and the C64 must fetch the reset vector `$FFFC` via /ROMH, complete on the pins. Then a soft reset whose last live cycle is a CPU read via /ROMH (the tick tables above). With the change the model sees its 100 quiet periods after 101 periods and releases /RESET; the CPU's read of `$FFFC` shows /ROMH low for 16 ticks from edge 17 with the data bus released.
- **q5, other reset sources (R6):** the start-up reset (core reset and Shell reset from time 0), a soft reset of 64 ticks, a cartridge reset of 64 ticks, two 1024-tick mode resets (PAL to NTSC and back), a hard reset, a soft and a cartridge reset while `prevent_reset` is set (no window), a mode reset that waits for `prevent_reset`, a mode reset aborted by `prevent_reset` and re-armed: exactly 8 windows besides the start-up window. **q5r3, q5r4:** the same on R3 and R4 (the cartridge's /RESET is not sensed there), plus the EF3 reset counter started by the CPU program's write of `$07` to `$DE0F`. 8 windows on R6; 9 on R3 and R4 (the R6 windows without the cartridge reset (7), plus 2 EF3 reset requests whose last live cycle is the write to `$DE0F`).
- **q6, report:** the port lines that switch at the PHI2 edges in reset (table below).
- **q7, corners:** `prevent_reset` toggling 40 times while a cartridge holds /RESET low; a reset asserted and released while /DMA is low and /DMA low and high again inside a reset, at 32 positions each, while a DMA master drives addresses in the cartridge windows, reads and writes; /DMA pulses of 3 to 6 ticks in PHI2-high halves inside a reset; the Expansion Port mode switched from the hardware slot to "Simulate cartridge" and back inside resets, and resets that begin in one mode and end in the other. 117 windows, 32 entries and 25 exits with /DMA low, 56 /DMA falls and 63 rises inside windows, 345 ticks of VIC stalls, 125 of grace cycles and 257 of the BA recharge inside windows with /DMA low, 32 mode switches inside windows, 4080 ticks of windows in "Simulate cartridge" mode.

**Verdicts** (`JOBS=2`, idle machine):

```
  simulated q2 (108 s)
  simulated q3 (382 s)
  simulated q4 (2 s)
  simulated q5 (10 s)
  simulated q5r3 (12 s)
  simulated q5r4 (13 s)
  simulated q6 (2 s)
  simulated q7 (11 s)
q2 .. q7: ALL CHECKS PASSED (no data bus fight, 0 Kernal reads on the pins in reset)
KFF2 model: 100 quiet PHI2 periods after 101 periods, /RESET released
KFF2 model: reset vector fetch $FFFC with /ROMH low for 16 ticks from tick 17 (expected 16 ticks from tick 17, PHI2 rise)
RESULT: PASS
```

**The base commit fails the same bench** (the bench run with `MAIN` = the base commit's `main.vhd`; q2, q4 to q7), for the right reasons: in every reset cycle /ROMH low in the PHI2-low half with Ultimax asserted, the address switching between `$FFFF` and `$0000`, the data bus driven in the PHI2-high half; the KFF2 model sees 4300 PHI2 periods without a single quiet one and never releases /RESET:

```
RESULT: FAIL q4 q6 q5 q7 q2
q4: CHECKS FAILED: 199375   q6: 51447   q5: 99582   q7: 34487   q2: 88166
first checks: /ROMH not high in reset; address in reset is $FFXX, not $0000; data bus driven in reset;
              pin registers do not start as the quiet port
KFF2 model: PHI2 periods seen 4300, longest run of quiet periods while /RESET was held 0
```

**Port lines switching at the PHI2 edges in reset** (scenario q6; a cartridge holds the C64 in reset; per C64 cycle, average over 700 and 400 cycles; lines: A15 to A0, D7 to D0 as driven by the FPGA, /ROML, /ROMH, /IO1, /IO2, R/W, BA, dot clock):

| situation | code | at the PHI2 rise (edge 17) | one tick before or after it (16, 18) | at the PHI2 fall (edge 31) | one tick before or after it (30, 0) | in the whole cycle |
| --- | --- | --- | --- | --- | --- | --- |
| a: Ultimax (the KFF2's launcher) | base commit | 22.94 | 2.00 | 0.00 | 4.87 | 66.12 |
| a: Ultimax | this change | 0.00 | 2.00 | 0.00 | 2.00 | 16.02 |
| b: /GAME and /EXROM high (before a CRT start) | base commit | 16.47 | 2.00 | 0.00 | 2.00 | 51.58 |
| b: /GAME and /EXROM high | this change | 0.00 | 2.00 | 0.00 | 2.00 | 16.00 |

With the change the 2 changes next to each PHI2 edge and the 16 per cycle are the dot clock (its edges at 16, 18, 30, 0 and the other even ticks), which also runs in reset in the C128 core from Beta 3 on; the 0.02 of situation a is the entry into the window.

**Existing benches** (rule: verdicts unchanged):

```
CORE/vhdl/test/tb_cartport/run.sh                 RESULT: PASS                       5 s
JOBS=2 CORE/vhdl/test/tb_vicdma/run.sh            RESULT: PASS                    1218 s (loaded machine)
CORE/vhdl/test/tb_recirq/run.sh default           RESULT: PASS                     720 s (loaded machine)
CORE/vhdl/test/tb_recirq/run.sh release           RESULT: PASS                     352 s (loaded machine)
CORE/vhdl/test/tb_recirq/run.sh a24x2             RESULT: PASS (negative control: without the hand-over the release matrix fails, 624 releases of the control transceiver with a line low)   579 s
CORE/vhdl/test/tb_recirq/run.sh controls          RESULT: PASS                     315 s (loaded machine)
doc/fix-issue-259/tools/mutants_cartport.py       survivors: none (34 mutants)     147 s
```

`tb_vicdma` and `tb_recirq` splice `cart_output_pipeline_proc` and `handle_hardware_expansion_proc`, which now read `cart_quiet` and `cart_quiet_q`; both generators splice `cart_quiet_proc` as well (one entry in their lists of pieces, and the process named in their descriptions), so they test the new text and drive it with their own reset. `tb_cartport` and `mutants_cartport.py` splice only `cart_dma_ba_proc` and the DMA branch, which are unchanged.

**GHDL analysis of the whole `main.vhd`**, differential against the base commit (work library seeded with `M2M/QNICE/vhdl/tools.vhd`, `M2M/vhdl/av_pipeline/video_modes_pkg.vhd`, `CORE/vhdl/globals.vhd` and the package part of `M2M/vhdl/vdrives.vhd`; `ghdl -a --std=08 -frelaxed`): both texts give the same 17 diagnostics, all of them `unit "X" not found` for the 16 sub-entities that are not in the library, no warning; the location-normalized sets are identical. A deliberate typo in `cart_quiet_proc` is reported, so the analysis covers the new code.

**Mutants** (`doc/dev-kff2/tools/mutants_cartquiet.py`, 19 single changes of the new logic, each run through the bench):

```
lategate   killed by q4 q5 q6 q5r3 q7   (registers gated with cart_quiet_q: the window one tick late; first check: cart_a_o differs from the reference)
phirise    killed by q4 q5 q6 q5r3 q7   (reset sampled at the PHI2 rise instead of the PHI2 fall; first check: data bus driven in reset)
noalign    killed by q4 q5 q6 q5r3 q7   (reset sampled in every tick, not once per cycle; first check: /ROMH not high in reset)
intonly    killed by q5 q6 q7           (only the core's own resets, not a cartridge holding /RESET; first check: /ROMH not high in reset)
hwonly     killed by q7                 (quiet state frozen while "Simulate cartridge" is selected; first check: data bus driven in reset)
simclear   killed by q7                 (quiet state cleared while "Simulate cartridge" is selected; first check: data bus driven in reset)
addrhold   killed by q4 q5 q6 q5r3 q7   (address held at the last CPU address instead of $0000; first check: address in reset is $E535, not $0000)
addrlive   killed by q4 q5 q6 q5r3 q7   (address not gated; first check: address in reset is $XXXX, not $0000)
roml       killed by q7                 (/ROML not gated; first check: /ROML not high in reset)
romh       killed by q4 q5 q6 q5r3 q7   (/ROMH not gated; first check: /ROMH not high in reset)
io1        killed by q7                 (/IO1 not gated; first check: /IO1 not high in reset)
io2        killed by q7                 (/IO2 not gated; first check: /IO2 not high in reset)
rw         killed by q7                 (R/W not gated; first check: R/W not high in reset)
nodata     killed by q4 q5 q6 q5r3 q7   (data bus not released in reset; first check: data bus driven in reset)
dataearly  killed by q4 q5 q6 q5r3 q7   (data bus released one tick early (with cart_quiet); first check: cart_in_data differs from the reference)
datadma    killed by q7                 (data bus release placed in front of the /DMA branch; first check: cart_addr_oe_o differs from the reference)
init0      killed by q4 q5 q6 q5r3 q7   (cart_quiet starts as '0'; first check: address in reset is $XXXX, not $0000)
initsel    killed by q4 q5 q6 q5r3 q7   (/ROMH register starts as '0'; first check: pin registers do not start as the quiet port)
dmagate    killed by q4 q5 q6 q5r3 q7   (registers not gated while /DMA is low; first check: address in reset is $XXXX, not $0000)
survivors: none
run time: 443 s
```

A second set of 25 mutants of the new logic, written independently from the specification and the commit alone, is rejected by the bench as well. Two properties of the bench matter for reading it: the checks "quiet window begins at tick 1" and "ends at tick 1" cannot fail by construction (the window is derived from the core's sampled reset), so the boundary is proven by the comparison against the base commit outside the window, which every misplaced boundary fails; and the register `cart_out_sel_q` is compared in every tick, so a variant that also gates it, the same on the pins, is rejected too.

## Corner cases examined

Every case below runs in the bench against the base commit's text; "identical" means identical in every tick.

- **A reset that begins while a cartridge write is on the port:** the last live cycle is a write via /ROML, /ROMH, /IO1 or /IO2 in 88 (12 via /ROML, 11 via /ROMH, 23 via /IO1, 42 via /IO2) window entries of q2 (on R3/R4 also the EF3's write to `$DE0F`). /ROMx or /IOx, R/W low and the write data stay on the pins until edge 1', the data bus stays driven through tick 0': identical to the base commit; the quiet state begins at edge 1'.
- **/DMA low at the reset edges, a DMA inside a reset:** A DMA master that drives addresses in the cartridge windows, reads and writes: /DMA low at 32 window entries and 25 exits, 56 falls and 63 rises of /DMA inside windows, /DMA pulses of 3 to 6 ticks in PHI2-high halves inside a reset (q7), and random /DMA windows (q3: 19 entries, 26 exits, 78 falls, 71 rises). All enables, BA, R/W, /IO1 and /IO2 while the FPGA drives them, the data bus, the BA recharge and the grace cycles of the REU logic are identical to the base commit; /ROML and /ROMH stay high, and the address register holds `$0000` while the FPGA does not drive the address. When /DMA rises inside a reset, the FPGA drives the quiet values at once.
- **In a VIC-II stall, in a grace cycle, during the BA recharge:** windows that begin after a cycle with BA low: 42 in q2, 120 in q3, 12 in q7; inside windows with /DMA low: 345 ticks of VIC stalls, 125 of grace cycles, 257 of the BA recharge in q7, 1564, 46 and 342 in q3, all identical to the base commit.
- **Resets shorter than a cycle:** pulses the core never samples (none of their ticks is tick 31): 257 in q2, 166 in q3, no quiet tick at all; windows of exactly one cycle (a pulse that covers tick 31 once): 258 in q2, 315 in q3. Pulses released and asserted again within a cycle: 32 cases in q2.
- **`prevent_reset`:** a soft reset and a cartridge reset while it is set give no window (q2, q5); toggling it 40 times while a cartridge holds /RESET (q7): every window equals the core's sampled reset.
- **The EF3 reset counter on R3/R4:** 2 windows of an EF3 reset request in q5r3 and q5r4, each exactly the sampled reset cycles.
- **The 1024-tick mode reset, also aborted and re-armed by `prevent_reset`** (q5): the expected 8 windows besides the start-up window, PAL and NTSC.
- **A switch between "Simulate cartridge" and the hardware slot inside a reset** (q7): 32 switches inside windows, 4080 ticks of windows in "Simulate cartridge" mode, identical to the base commit there (the port is off). The quiet state follows the core's reset in both modes, so the hardware slot never shows a live cycle in reset.
- **Start-up:** the pin registers start with the quiet values and `cart_quiet`, `cart_quiet_q` with '1', like the core's `reset`. Before the first clock edge the base commit drove /ROML and /ROMH low (registers without initial value: 0); the other port lines are released then in both versions (`cart_in_dma_n_q` starts as 0, which selects the DMA branch). From the first edge on the port is quiet.
- **The EasyFlash 3 after its own reset:** the EF3 holds /GAME low during the resets it generates and releases it at the first /ROMH after them; with the quiet port only the first live cycles can give it that /ROMH. The bench `CORE/vhdl/test/tb_ef3reset/run.sh` (it needs `EF3_SRC`, the source folder of the EF3 core) runs the EF3's start of a slot on the real RTL with the real VHDL of the EF3's CPLD, a stand-in Kernal and a rebuilt menu routine: the reset vector is right at all 63 cycle positions of a PAL line and four phases of the EF3's clock, with this change and with the base commit; on R6 the margin between the release of /GAME and the fetch of `$FFFC` shrinks from 4 to 5 cycles to 3 to 4 (R3: 3 to 4 in both); a quiet window five cycles longer fails. NTSC and the real EF3 menu code were not simulated.
- **`pause_i`:** the two samplers agree as long as the core is not paused: with `pause_i = '1'` PHI2 stops, so `cart_quiet` keeps its value, while `fpga64_sid_iec` goes on sampling `reset_n`. A reset that begins or ends during a pause would reach the port only with the first PHI2 fall after the pause. This core never pauses the C64 (`OPTM_PAUSE` in `config.vhd` is false); whoever changes that has to give `cart_quiet_proc` a sampling condition that does not depend on PHI2. Not simulated.
- **Read data in reset:** while the data bus is released for quiet, `cart_in_data` keeps its default `$00`, so a cartridge read decoded in reset (the VIC's Ultimax fetches) delivers `$00` to the core instead of the bus. The CPU is in reset and the VIC's registers are reset, so this data should not matter after the reset (likely, not proven: the bench feeds the core from the code under test and cannot compare the core's internal state with the base commit).

## What is not proven

- **The electrical mechanism.** The KFF2 model of the bench encodes a hypothesis: any change of a port line other than PHI2, the dot clock and BA within a PHI2 period spoils that period. With that hypothesis the base commit never lets the KFF2 start and the change lets it start after 100 periods. Whether the real cause is ground bounce or crosstalk of the many lines that switch in the edge of the PHI2 rise (A15 is the pin next to PHI2), the Ultimax /ROMH strobes, or something else that the quiet port also removes, is not known. The bench guards the property "quiet port in reset"; it does not prove the mechanism.
- **What the hardware test covers so far.** Built with Vivado 2022.2 for R3 and R6 on 2026-12-07 (on both boards the 21 pin-facing registers form one control set with `cart_quiet` as synchronous set). On an R6 the KFF2 starts and works with WIP-V6-A24X3, and a TeensyROM+ still works (issue #233). The EasyFlash 3, the 1541 Ultimate's Kernal replacement and the other items of the protocol below have not been reported.
- **The live cycles stay as they are.** The quiet port removes every simultaneous switching during the KFF2's checks, which the KFF2 runs while it holds the C64 in reset (at its power-up and before it starts a CRT). Outside of reset the quiet port changes nothing, i.e. every CPU half still switches the address and R/W at the PHI2 rise as since WIP-V6-A12 (since WIP-V6-A24X4 the selects follow one tick later, issue #259); no measurement of PHI2 in the KFF2's diagnostic mode exists for these versions. Whether this coincidence disturbs a KFF2 while the C64 runs (field report: on A16 with an extender the menu and PRGs worked, most CRTs and the cartridge's reset button did not) is not known.
- **"PHI2 first" again** (PHI2 rising one tick before the CPU half reaches the pins, as up to WIP-V6-A11): its two possible forms and the requirements that constrain them (TeensyROM, Idun, issues #220, #222, #227, the 1764 REU work of issue #259) are described in section 4 of the history analysis (the simulation scripts are in `doc/dev-kff2/tools/history/`). It is NOT implemented.

## Plan B (not implemented)

1. Hold the C64 in reset for some milliseconds after a cartridge has released /RESET. The C128 reaches its first cartridge access long after the release, our CPU fetches the reset vector in its fifth cycle; the KFF2 arms its bus handler one to two cycles after it reads /RESET high.
2. PHI2 with a 50 % duty cycle. This changes what every cartridge sees and needs a full cartridge regression.
3. The KFF2's boot type KILL as a diagnostic: it skips the PHI2 check and keeps the reset detection.
4. "PHI2 first" in live cycles (see "What is not proven").

## Hardware test protocol (for the testers)

Build: this commit, MEGA65 R6 (and an R5 if available) first, then R3/R3A. "Use hardware slot" selected, cartridges directly in the slot (no extender). For every test report: board revision, PAL/NTSC, flicker-free on/off, cartridge and its firmware version, and for each step "works / black screen with blinking LED / other (what)". Compare with WIP-V6-A24X2 where a step fails (A24X3 also contains the REU changes of issue #259; see tests/README.md). Start the core with No Scroll from the core menu; the automatic start by the cartridge detection failed already on 5.2 (issue #201) and is a separate case.

1. **Kung Fu Flash 2, R6 then R3:** switch on with the KFF2 inserted and start the C64 core with No Scroll from the core menu, five times; expected on R6: the LED goes steady and the launcher appears (on R3 it always started; note any difference in starting a PRG or a CRT and in its buttons). Start a PRG and a CRT from the launcher (the CRT path runs the PHI2 check again with the C64 in reset); press the KFF2's menu button and the MEGA65's reset button (about 1 s, shorter than 1.5 s; a longer press restarts the whole core). If it still blinks: note PAL or NTSC, repeat once with HDMI flicker-free off, and report both.
2. **1541 Ultimate II+ on R6, Kernal replacement off and on:** power-on; the MEGA65 reset button at READY (about 1 s, shorter than 1.5 s; a longer press restarts the whole core); "Reset C64" from its menu; start a cartridge from its menu; a PRG by DMA load; its REU test. Expected: everything as on WIP-V6-A24X2.
3. **EasyFlash 3 on R3/R3A and on R6:** from its menu start an EasyFlash CRT, "C64 mode", the Action Replay and the Super Snapshot slot; its menu button and its reset button.
4. **TeensyROM+ on R6:** at power-on its menu must show the right video standard (it times PHI2 while it holds the C64 in reset); a reset from its menu, a CRT, a PRG.
5. **Freezers with a reset button** (Action Replay, Final Cartridge III, KCS Power Cartridge, Retro Replay): start at power-on, press the cartridge's reset button, freeze.
6. **DRAM across a long reset:** a GEOS RAM disk on a GeoRAM, a NeoRAM or a genuine REU (1700/1764/1750): copy a few files to it, press the MEGA65 reset button (about 1 s, shorter than 1.5 s), boot GEOS again; the RAM disk and its files must be intact.
7. **Ultimax and plain ROM cartridges** (for example Pinball Spectacular, Sea Wolves, Gridrunner, Avenger, a modern 8K/16K cartridge; Sam's Journey: save, reset, load): start at power-on and after the reset button.
8. **Cartridges with closed logic:** SideKick64, IDE64, Idun, Turbo Chameleon, TurboMaster V3, the CP/M cartridge, a SuperCPU if available: start at power-on and after the reset button.
9. **PAL/NTSC change with a hardware cartridge inserted** (the automatic mode reset): the cartridge must start after it.

If an oscilloscope is at hand: PHI2 and A15 at the connector during the first second after the core start, base build and this build.
