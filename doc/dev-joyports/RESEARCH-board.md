# Bi-directional joystick ports: the board, the MEGA65 core, other cores (issue #98)

Fact base behind `SPEC.md` for GitHub issue [#98](https://github.com/MJoergen/C64MEGA65/issues/98). **[S]** means a source states it (file and line, sheet, or URL), **[I]** means it is inferred. Local paths are relative to the repository. "MEGA65 core" is https://github.com/MEGA65/mega65-core, branch `development`, commit `6c7cae53a` (2026-12-11). "Socket 1" and "socket 2" are the MEGA65's joystick ports 1 and 2 (`fa_*` and `fb_*` in the board files); "C64 port 1" is CIA 1 port B (`$DC01`), "C64 port 2" is CIA 1 port A (`$DC00`).

## 1. Key findings

1. R4, R5 and R6 can pull each of the five digital lines of both sockets low; R3 cannot. Per line there is one 74AHCT1G125 (5 V supply) whose data input is tied to ground and whose low-active output enable is the FPGA pin: FPGA output `'0'` pulls the line to ground, `'1'` releases it. Each line has a 4.7 kOhm pull-up to the switched 5 V of the ports. Nothing can drive a line high.
2. The two sockets are read through different parts. Socket 1 has one NC7SZ126 per line (threshold 2.31 V). Socket 2 is read through the level shifter of the expansion port, an SN74LVCH16T245 with bus hold (threshold 3.5 V), so a released line of socket 2 reaches its high level up to 1.7 times later than on a real C64.
3. The MEGA65 core pulls a line low exactly when the bit of CIA 1 is an output and its data bit is 0, without any enable register or gating, in every release since 0.96. The keyboard scan of the KERNAL is therefore visible on the pins of socket 2 of every R4 to R6 machine that runs the MEGA65 core, also in its C64 mode.
4. No other core for the MEGA65 drives these outputs: every core on the M2M template ties them to `'1'` or leaves them unassigned.
5. With the debouncer out of the way, a C64 program at 1 MHz reads a line at the earliest 125 core clock cycles (3.97 µs PAL, 3.82 µs NTSC) after its own write changed an output; a released line with a cable of 1.5 m is high after 0.5 to 1.8 µs.
6. A device that drives a line high with a push-pull output while the board pulls the same line low sees a stronger pull-down than on a real C64: 16 to 71 mA by a linear model, against 12 to 33 mA through a CIA; the continuous limit of the driver is 25 mA.

## 2. The circuit of a digital line

Schematics of the Trenz board TE0765 in `assets/` of https://github.com/MEGA65/mega65-user-guide: `TE0765-06.PDF` (R6, Rev 06, 2023-12-14) and `TE0765-03.PDF` (R3, Rev 03, 2020-06-29). The schematics of R4 and R5 are not public; section 6 says what is known about them.

Socket 1, line "up", on R6 [S: sheet 14 `JOY.SchDoc`]; the other four lines of socket 1 are the same:

```
DB9 J7 pin 1 -- net JA_UP --+-- R169 4K7 -- 5V_JOY
                            |
                            +-- U26 NC7SZ126 (3.3 V, always enabled): A = JA_UP, Y = FA_UP -> FPGA (input)
                            |
                            +-- U45 74AHCT1G125 (5 V): Y = JA_UP, A = GND, /OE = FA_UP_O <- FPGA (output)
```

* Polarity [S]: `/OE` low makes Y equal to A, which is ground; `/OE` high puts Y into high impedance. This is the comment of the board files: "0: Drive pin low (output). 1: Leave pin floating (input)". The 74AHCT1G125 has TTL input levels, so the 3.3 V FPGA pin drives `/OE` correctly.
* Nothing else is on the line [S]: no series resistor, no ESD diode, no capacitor between the DB9 pin and the two buffers.
* DB9 pin 7 is `5V_JOY`, pin 8 is ground, pins 9 and 5 are the paddle pins (`JA_AX`, `JA_AY`).
* Socket 2 has the same pull-ups and the same drivers on `JOY.SchDoc`, but no input buffers there: its five lines are read through U9 on sheet 5 `EXP_Slot.SchDoc` (section 3).

The ten lines [S: `JOY.SchDoc`, `EXP_Slot.SchDoc`, `EXT_HEADER.SchDoc`; the FPGA pins agree with `M2M/MEGA65-R6.xdc`]:

| Line | DB9 | Pull-up | Input path | FPGA in | Driver | FPGA out | Header J21 |
|---|---|---|---|---|---|---|---|
| socket 1 up | J7-1 | R169 | U26 NC7SZ126 | C14 | U45 | G16 (DBG1) | pin 2 |
| socket 1 down | J7-2 | R166 | U24 NC7SZ126 | F16 | U48 | K14 (DBG3) | pin 4 |
| socket 1 left | J7-3 | R165 | U23 NC7SZ126 | F14 | U51 | K13 (DBG2) | pin 3 |
| socket 1 right | J7-4 | R164 | U22 NC7SZ126 | F13 | U53 | L16 (DBG5) | pin 6 |
| socket 1 fire | J7-6 | R167 | U25 NC7SZ126 | E17 | U46 | J17 (DBG0) | pin 1 |
| socket 2 up | J3-1 | R175 | U9, 1B8 to 1A8 | W19 | U47 | N20 (DBG4) | pin 5 |
| socket 2 down | J3-2 | R173 | U9, 1B6 to 1A6 | P17 | U49 | M18 (DBG6) | pin 7 |
| socket 2 left | J3-3 | R172 | U9, 1B5 to 1A5 | F21 | U50 | M17 (DBG9) | pin 10 |
| socket 2 right | J3-4 | R171 | U9, 1B4 to 1A4 | C15 | U52 | E18 (DBG8) | pin 9 |
| socket 2 fire | J3-6 | R174 | U9, 1B7 to 1A7 | F15 | U54 | N19 (DBG7) | pin 8 |

The ten FPGA outputs are also the pins 1 to 10 of the debug header J21 (through 0 Ohm resistors R191 to R200) [S: `EXT_HEADER.SchDoc`]. Whatever is plugged onto J21 is connected to the ten output enables. The user guide describes J21 as "direct access to the joystick output lines" [S: `appendix-target-specific.tex`, section "Revision 4"].

Parts [S: datasheets]:

* **74AHCT1G125** (TI SCLS378P): output low 0.36 V typical and 0.44 V maximum at 8 mA and 4.5 V supply, which is an on-resistance of about 45 to 55 Ohm; recommended output current 8 mA; absolute maximum "continuous output current" 25 mA; enable and disable times 5 to 9 ns at 50 pF; output capacitance 10 pF.
* **NC7SZ126** (onsemi): inputs tolerate 5.5 V at any supply; at 3.3 V the high threshold is 2.31 V and the low threshold 0.99 V; no Schmitt trigger (input edges of at most 10 ns/V are specified).
* **MOS 6526** for comparison (datasheet at archive.6502.org): pull-up resistance of a port pin 3.1 kOhm minimum and 5.0 kOhm typical; output low at most 0.4 V at 3.2 mA; high threshold 2.4 V; "On a READ, the PR reflects the information present on the actual port pins (PA0-7, PB0-7) for both input and output bits."

## 3. Socket 2 is read through the level shifter of the expansion port

[S: `EXP_Slot.SchDoc`; TI SCES635B]

* U9 is an SN74LVCH16T245. Its first half carries `C64_NMI`, `C64_IRQ`, `C64_DMA` and the five lines of socket 2 from the 5 V side (B) to the FPGA side (A); the direction pin is tied to ground.
* The two output enables of U9 are low only while `EXP_SLOT_EN` is `'1'` (U65, marked "REV05"). `EXP_SLOT_EN` is `cart_en_o` of this core, which `main.vhd` holds at `'1'` because joystick port 2 fails otherwise (`AGENTS.md` section 4.2).
* Thresholds of the 5 V side: high at 3.5 V, low at 1.5 V (0.7 and 0.3 of the supply).
* The inputs have bus hold, which keeps the last level with up to 900 µA at 5.5 V; the datasheet does not recommend pull-ups together with bus hold. The pull-up of the board delivers 1.06 mA at 0 V and 0.32 mA at 3.5 V. Passive joysticks work on socket 2 of every R5 and R6, so the pull-up overcomes the bus hold in practice [I]; a released line of socket 2 may still stay low a little longer than the pure RC time of section 7 says [I].
* How the five lines of socket 2 are read on R4 is not known (`EXP_SLOT_EN` came with Rev 05).

## 4. The 5 V supply of the sockets

[S: `JOY.SchDoc`, `B16.SchDoc`; MP5010B datasheet Rev. 1.0]

One MP5010B electronic fuse (U33) feeds pin 7 of both sockets and the ten pull-ups. Its limit resistor of 22 Ohm in the wiring of the datasheet's "direct current sensing" gives a hold current of about 2.8 A and a trip current of about 4.3 A for both sockets together. `EN_5V_JOY_N` (`joystick_5v_disable_o`) at `'1'` switches the supply off; the board files of this core hold it at `'0'`. With the supply off, the pull-ups end at 0 V and every line reads as pressed. `5V_JOY_PG` (`joystick_5v_powergood_i`) is not used by this core; by the circuit it reads low while the supply is on and has no fault [I]. R3 has the same supply circuit.

## 5. The paddle pins

Pins 9 and 5 of each socket have 1 kOhm in series, 1.2 nF to ground with a discharge transistor, and a buffer; no pull-up, and the FPGA cannot drive them [S: `B15.SchDoc`]. `doc/dev-input/SPEC.md` section 2 has the details and the consequence (a pin that is open and a pin that is grounded look the same). The bi-directional lines are the five digital pins only.

## 6. Board revisions

* **R3** [S: `TE0765-03.PDF`, `JOY.SchDoc`]: input buffers only, no 74AHCT1G125. The board file leaves the ten outputs of the framework open.
* **R4** [S: user guide, `appendix-target-specific.tex`, "Revision 4"]: "The joystick ports now have the ability to be driven low by the MEGA65. This should allow devices such as the protopad to be used with the MEGA65." and "A new 16-pin header, J21, has been added that has direct access to the joystick output lines".
* **R5 and R6** [S: same file]: the list of changes names no change of the joystick ports, and "R6 is electrically identical to R5". R6A is "functionally identical" to R6 [S: article "MEGA65 mainboard revision (R3, R6, etc.) FAQ" on files.mega65.org].
* The constraint files of the MEGA65 core use the same ten FPGA pins for R4 and for R5/R6 (`mega65r4.xdc`, `mega65r5.xdc`), as do `M2M/MEGA65-R4.xdc`, `M2M/MEGA65-R5.xdc` and `M2M/MEGA65-R6.xdc` of this core.
* The output circuit of R4 and R5 is therefore taken to be the one of R6 [I]; no schematic of them was available to confirm it.

## 7. Estimates: edges and currents

Assumptions: a cable of 1.5 m with 150 to 300 pF plus 25 pF on the board; on-resistance of the driver 45 to 55 Ohm; pull-up 4.7 kOhm to 5.0 V.

**Falling edge** (the board pulls low): time constant 8 to 18 ns, 90 % to 10 % in 17 to 39 ns, with some ringing on a long cable. While a line is held low, 1.06 mA flow through its pull-up.

**Rising edge** (the board releases the line, RC only):

| Capacitance | Time constant | to 2.31 V (socket 1) | to 3.5 V (socket 2) |
|---|---|---|---|
| 25 pF (no cable) | 0.12 µs | 0.07 µs | 0.14 µs |
| 175 pF | 0.82 µs | 0.51 µs | 0.99 µs |
| 325 pF | 1.53 µs | 0.95 µs | 1.84 µs |

A real C64 reaches its threshold of 2.4 V in 0.35 to 1.06 µs with the same capacitances (3.1 to 5.0 kOhm in the CIA). Socket 1 is in the same range, socket 2 is up to 1.7 times slower. The Protopad Developer Guide 2.2 recommends "a delay of 10 µs ... between two port writes or between a port write and a port read" on a real C64, "Due to weak CIA port drivers, bad signal quality, bus noise and damping".

The slow rising edge (about 600 ns/V near the threshold at 325 pF) is far outside the edge rate that the input buffers specify. That is the case today with every passive joystick; with the outputs in use there are many more such edges, for example at every keyboard scan on socket 2, and the FPGA input may toggle a few times during one of them [I].

**Contention**: the board pulls a line low while a device drives it high with a push-pull output. Linear model, current = device voltage / (resistance of the pull-down + output resistance of the device); for the C64 the pull-down is the CIA at its specification point (0.4 V at 3.2 mA, 125 Ohm). The device classes and their resistances are assumptions:

| Output of the device | Resistance | MEGA65 R4 to R6 | C64 |
|---|---|---|---|
| 5 V, strong CMOS (AC, AHCT, AVR pin) | 25 Ohm | 62 to 71 mA, line at 3.2 to 3.4 V | 33 mA, line at 4.2 V |
| 5 V, 74HC typical | 50 Ohm | 48 to 53 mA, 2.4 to 2.6 V | 29 mA, 3.6 V |
| 5 V, 74HC worst case | 130 Ohm | 27 to 29 mA, 1.3 to 1.5 V | 20 mA, 2.5 V |
| 3.3 V, strong (74LVC) | 15 Ohm | 47 to 55 mA, 2.5 to 2.6 V | 24 mA, 3.0 V |
| 3.3 V, pin of a microcontroller | 50 Ohm | 31 to 35 mA, 1.6 to 1.7 V | 19 mA, 2.4 V |
| 3.3 V, weak pin (4 mA class) | 150 Ohm | 16 to 17 mA, 0.8 to 0.9 V | 12 mA, 1.5 V |
| 5 V, CD4000 class (CD4021B of a SNES pad) | about 780 Ohm | about 6 mA, 0.3 V | about 5.5 mA, 0.7 V |

* The board sinks 1.1 to 2.3 times the current of a CIA by this model and pulls the line much lower: where a strong push-pull device wins against a CIA (the line stays above 2.4 V), it loses against the board or ends between the thresholds.
* The model overestimates where a driver saturates; the datasheet of the 74AHCT1G125 gives no short-circuit current. The strong classes are above its absolute maximum of 25 mA for as long as the contention lasts.
* There is no contention when the device only pulls low (switches, open-collector outputs), which is what the C64's control ports are made for, and none while the board releases the line.
* The keyboard scan of the KERNAL holds the five lines of C64 port 2 low sixty times per second. While no key is pressed: for 38 cycles, from `STA $DC00` at `$EA90` to the one at `$EB44`, through the branches at `$EA98`, `$EAFB` and `$EB32`. While a key is pressed: all five for 26 cycles (until `STA $DC00` at `$EAA5`), then each line in turn for one step of the matrix walk, 157 cycles [I, cycles counted from the routine at `$EA87` in `CORE/C64_MiSTerMEGA65/rtl/roms/std_C64.mif`]. A program can hold the lines low for as long as it likes.

## 8. The MEGA65 core

[S: `src/vhdl/iomapper.vhdl` lines 1746 to 1796, `cia6526.vhdl` lines 713 to 715, `mega65r4.vhdl`, `mega65r5.vhdl`, `mega65r6.vhdl`, `keymapper.vhdl` lines 230 to 274]

```
if cia1porta_out(0)='0' and cia1porta_ddr(0)='1' then
  fb_up_drain_n <= '0';
else
  fb_up_drain_n <= '1';
end if;
```

* The same for the bits 1 to 4 (down, left, right, fire) and for port B with the `fa_*` pins: CIA 1 port A drives socket 2, port B drives socket 1. `cia1porta_out` is "data register or not direction register", like `pa_out` of this core's CIA.
* The assignment is combinational and has no enable register and no gating. Whatever a program writes into `$DC00` to `$DC03` reaches the pins, including the keyboard scan.
* The joystick swap of the MEGA65 core acts on the inputs only: with the swap on, a CIA port reads one socket and pulls the lines of the other. That is a mismatch, not a precedent to follow.
* History: added on 2023-04-18 (`35cac8eea`), corrected on 2023-04-29 (`25f732fa9`, "fix bugs with R4 bi-directional joystick operation"); part of the releases 0.96 and 0.97.
* Its CIA does not clear the data and direction registers at a reset, only at power-up.

**Issue #773 of the MEGA65 core** (January 2024, R5: "Joystick misbehavior witnessed in several Intro Disk games"): programs for the MEGA65 that were developed on R3 wrote arbitrary values into `$DC00` ("BLASTER itself writes \$FE to \$DC00 ... On R3 this didn't cause a problem, but it does explicitly ask for the up line of joy 2 to be held low"), and routines of the BASIC 65 ROM left port bits low. On R5 the lines were then really low and the joystick seemed stuck. The ROM was corrected; a proposed enable register for the outputs was not built. For C64 software this class of problem does not exist: it was written for a machine whose CIA pulls the pins, and in this core a CIA 1 input already is the AND of the CIA's own output, the keyboard matrix and the joystick line (`CORE/vhdl/keyboard.vhd`), so a program that writes a 0 reads a 0 back today.

**What the MEGA65 documentation says**: the mainboard FAQ on files.mega65.org expects the "native mode" of the Protopad to need an R6; Dan Sanderson's MEGA65 Digest of October 2024 (https://dansanderson.com/mega65/up-up-down-down/) describes the bi-directional lines of the R6 and knows no Commodore-compatible controller that uses them. No report of a device tested with the outputs was found.

## 9. Other cores for the MEGA65

| Core | What it does with the ten outputs |
|---|---|
| MiSTer2MEGA65 template (`sy2002/MiSTer2MEGA65`, branches `master`, `develop`, `research`) | `'1'` (`CORE/vhdl/mega65.vhd`); its migration notes: "If not used, tie them to '1'." |
| C128 (`eilers/c128Mega65`, all branches that touch the ports) | `'1'` (`CORE/vhdl/keyboard.vhd`, `mega65.vhd`) |
| Amiga (`sy2002/AExp`) | `'1'`; its documentation: "AExp keeps their outputs released" |
| Game Boy (`sy2002/gbc4mega65`), ZX-Uno, and about 25 further cores on the template | `'1'` |
| four arcade cores and one core that is not built on the template | declared, never assigned |

The MEGA65 core is the only implementation that drives the lines. From the Amiga core comes the experience with the input side on the same boards: its copy of `debouncer.vhd` is reduced to two-flop synchronizers, and joysticks and mice work with that on R3 and R6 (`doc/dev-input/RESEARCH-amiga-mouse.md` section 7).

## 10. When this core's CIA changes an output and reads an input

[S: `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` (the process that produces `enableCia_n` and `enableCia_p`, the type `sysCycleDef`), `rtl/mos6526.v`]

* A C64 cycle has 32 core clock cycles, named `CYCLE_EXT0` (the first) to `CYCLE_CPUF` (the last).
* `enableCia_n` is `'1'` during `CYCLE_CPUD`, `enableCia_p` during `CYCLE_EXT0`.
* A CPU write is taken into the data or direction register at the clock edge that ends `CYCLE_CPUD`. `pa_out` and `pb_out` ("data register or not direction register") follow at the clock edge that ends the next `CYCLE_EXT0`, three clock cycles later.
* A CPU read takes `pa_in` or `pb_in` at the clock edge that ends `CYCLE_CPUD` of the read cycle.
* The fastest sequence of a write and a read of CIA 1 at 1 MHz is `STA $DC00` followed by `LDA $DC00`: the read is four cycles after the write. From the change of `pa_out` to the sampling of `pa_in` that is 4 x 32 - 3 = 125 clock cycles: 3.97 µs at the PAL clock, 3.82 µs at the NTSC clock.
* In turbo mode an access to the CIA still runs in a 1 MHz slot, but the opcode and the operands of the next instruction can run in turbo slots, so the read can follow the write sooner: after two cycles at 3x and 4x (61 clock cycles, about 1.9 µs) and after three cycles at 2x (93 clock cycles, about 2.9 µs) [I, from the rules for `cpu_cyc` and `io_enable` in `fpga64_sid_iec.vhd`, derived twice independently; not simulated]. Both reads come before the mask of `SPEC.md` section 4.2 ends, 97 clock cycles after the change of the output.
* After configuration `pa_out` and `pb_out` are 0 until the first `enableCia_p` (a register without initial value), and during a reset they keep their value until the CIA has seen the reset and one `enableCia_p`: logic that drives pins from them needs its own guard for power-up and reset.

## 11. Not known

* The schematics of R4 and R5 (section 6), and the input path of socket 2 on R4.
* The real short-circuit current of the 74AHCT1G125 and of the devices of section 7.
* The level of the FPGA's configuration pin PUDC_B on R6 (it sits on a net with an LED), and so whether the lines are released while the FPGA is being configured. The core cannot influence that phase.
* Whether a C64 mainboard has pull-ups on these lines in addition to those of the CIA.
