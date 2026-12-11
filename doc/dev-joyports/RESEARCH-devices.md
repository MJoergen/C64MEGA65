# Bi-directional joystick ports: the devices and their protocols (issue #98)

Fact base behind `SPEC.md` for GitHub issue [#98](https://github.com/MJoergen/C64MEGA65/issues/98): every known device for which the C64 drives lines of a control port, what the C64 drives and reads, and how soon after its own edge the software reads the answer. `RESEARCH-board.md` has the board side. **[S]** means a source states it, **[I]** means it is inferred.

Sources: Joyride (https://github.com/T-Pau/Joyride, release 1.8 of 2024-08-31, with its documents in `docs/`), the Protopad Developer Guide 2.2 of 2023-06-18, the wiki of poly.play on the Trap Them controller (snapshot of 2022-10-01 in the Internet Archive), the files of multijoy.net, https://github.com/tebl/A2600-Keyboard, and the joyport devices of VICE (`src/joyport/`, commit `24875d3`). Cycle counts are 6502 cycles from the cycle in which a store writes the CIA register to the cycle in which a load reads the port; a PAL cycle is 1.015 µs.

Pin numbering: DB9 pins 1, 2, 3, 4 and 6 are the bits 0 to 4 of the CIA port (up, down, left, right, fire); pin 7 is +5 V, pin 8 ground, pins 9 and 5 are POT X and POT Y. C64 port 1 is CIA 1 port B (`$DC01`, direction register `$DC03`), C64 port 2 is port A (`$DC00`, `$DC02`).

## 1. Key findings

1. Software reads the answer of a device as early as four cycles after its own write (MultiJoy and the NEOS mouse in Joyride). In this core that is 125 clock cycles, 3.97 µs, from the change of the CIA output to the sampling of the input (`RESEARCH-board.md` section 10). A filter on the input lines has to be far shorter than that; the 1 ms debouncer breaks every protocol below.
2. No device needs the computer to drive a high level: a CIA has no strong high level either ("CIA ports are active only when 'zero'. There is no logic '1' (high) signal.", documentation of the Inception adapter). Pulling low plus a pull-up is what all of them are made for.
3. Two devices use both ports with fixed roles (Ninja SNES Pad, MultiJoy): the port switcher has to exchange outputs and inputs together.
4. On a real C64 the keyboard scan of the KERNAL reaches the pins of port 2, and the devices and their software cope with that (section 4).
5. The keypad uses the paddle pins as two of its three columns: the paddle setting of its port has to be "C64" and its mouse setting must not be "Amiga".

## 2. Timing

| Device, software | Shortest distance from an output edge to the read of the answer |
|---|---|
| MultiJoy, Joyride (`multijoy.s`: `sta CIA1_PRB`, `lda CIA1_PRA`) | 4 cycles; the select address goes out on one port, the joystick comes back on the other through a 74LS138 and diodes |
| NEOS mouse, Joyride (`mouse-neos.s`) | 4 cycles after each strobe edge |
| Trap Them controller, routine of the poly.play wiki | 4 cycles after the latch falls (the bit is valid since the latch rose 10 cycles earlier); 12 cycles after a rising clock edge; clock low for 6 cycles |
| Ninja SNES Pad, Joyride (`snespad.s`) | 6 cycles after the latch falls, 9 after the clock falls; latch and clock pulses of 6 cycles |
| Protopad, Developer Guide and Joyride | 10 cycles for every read, by design |
| Trap Them controller, Joyride (`display-trapthem.s`) | 12 cycles after the latch falls, 15 after the clock falls, 22 after it rises; pulses of 7 cycles |
| Inception, Joyride (`inception.s`) | 20 cycles after a SYNC edge; the example of its SDK reads after 6 and 8 cycles |
| Atari CX21/CX50 keypad, Joyride (`keypad-cx21.s`, `extra.s`) | row select to the read of POT X and POT Y: 12 to 13 raster lines, about 770 to 830 µs; the fire line right after that |

## 3. The devices

### 3.1 Trap Them controller (a SNES pad on a control port)

"The TrapThem Controller is a Super Nintendo Entertainment System (SNES) game controller modified for connecting to a control port of a Commodore 64. Basically it is the 8-player SNES adapter of Wolfram Sang, stripped down to just one controller." [S: poly.play wiki]. There is no electronics besides the pad: "Simply get a SNES controller ..., cut the original connector and solder on a 9 pin D-Sub female connector." The game Trap Them 64 (CSDb release 194740) supports it.

| DB9 pin | CIA bit | The C64 | Function |
|---|---|---|---|
| 3 | 2 | reads | data of the pad |
| 4 | 3 | drives | clock |
| 6 | 4 | drives | latch |
| 7, 8 | | | +5 V (needed), ground |

* The pad holds two shift registers of the CD4021 class: while the latch is high they take the buttons, and each rising clock edge shifts the next bit to the data line. The bits are low active, in the order B, Y, Select, Start, Up, Down, Left, Right, A, X, L, R; a pad sends 1 for the bits 12 to 15 and 0 for all later ones [S: wiki, VICE `trapthem_snespad.c`].
* Joyride 1.8 (`display-trapthem.s`), for port 2 (`$DC00`) or port 1 (`$DC01`): direction register `$18`; `$10` then `$00` to the port (latch high for 7 cycles); 24 times: read the port (bit 2 is the data), `$08` then `$00` (a clock pulse of 7 cycles); a last latch pulse. Joyride shows the pad only if the bits 17 to 24 are 0 or the bits 14 to 16 are 0; a clone pad that sends something else after bit 16 looks like "not connected" (Joyride's `TODO.md`: "Fix for 8BitDo SNES Adapter.").
* The wiki recommends port 2: in port 1 the pad "interferes with keyboard scanning".
* Electrical [I]: the data output of the pad is a weak push-pull output (`RESEARCH-board.md` section 7, CD4000 class); clock and latch are CMOS inputs that need about 3.5 V for a high level at a 5 V supply, which the pull-up of the board delivers after the rise time of the line (1 to 2 µs with the cable of a pad). No source gives a highest clock rate or shortest pulse of a pad.

The "Trap Them SNES Controller Adapter" of the tester (a small board with a DB9 socket and a SNES socket) is not documented anywhere; by the wiki, a passive adapter connects the SNES pins +5 V, clock, latch, data and ground to the DB9 pins 7, 4, 6, 3 and 8 [I].

### 3.2 Ninja SNES Pad (up to eight SNES pads)

[S: `docs/ninja_snes_adapter.txt` of Joyride (Wolfram Sang, 1997-98), VICE `ninja_snespad.c`]

* C64 port 1, pin 4 (bit 3): clock of all pads; pin 6 (bit 4): latch of all pads; both driven by the C64. Port 1 pins 1 to 3: data of the pads 1 to 3. Port 2 pins 1, 2, 3, 4 and 6: data of the pads 4 to 8. +5 V needed.
* The data outputs of the pads are wired straight to the port lines.
* Why port 1 carries the control lines: "we now reduced the chance that keyboard routines will disturb the pads since you normally write to \$dc00 and rarely to \$dc01."
* Its routine sets `$DC03` back to 0 for the keyboard scan of the KERNAL; then the latch line floats high and "we always have the status bit from button b present on \$dc01".

### 3.3 Protovision Protopad

[S: Developer Guide 2.2; VICE `protopad.c` agrees] In development; Joyride's support "has not been tested with real hardware".

* Compatibility mode: a joystick on the bits 0 to 4, two more buttons on POT X and POT Y.
* Native mode: "the C64 sets port bits 0-4 to output and its values to zero. Then it sets port bits 0-2 back to input and checks their values. A Protopad ... would recognize all five port bits to be zero, latch its button states and keep port bits 0-2 zero as a handshake." The mode is "kept alive by the C64 via keeping port bit 4 (Keep) zero"; "Every time port bit 3 is toggled, Protopad delivers the next three button states to port bits 0-2"; "the C64 sets port bits 0-4 back to input which terminates the Native Mode transaction".
* So the bits 0 to 2 are driven by the C64 first and read a moment later, on the same lines.
* "Due to weak CIA port drivers, bad signal quality, bus noise and damping, a delay of 10 µs should be considered between two port writes or between a port write and a port read"; the examples of the guide and Joyride keep exactly 10 cycles.
* The first step of the keyboard scan of the KERNAL (all five lines of port 2 low) is the start pattern of the native mode.
* Whether the pad drives its lines push-pull or open-drain is not published; Protovision: "CIA protection: may safely be attached or removed during operation".

### 3.4 MultiJoy (8 or 16 joysticks)

[S: schematics of multijoy.net, version 1.2c; Joyride `multijoy.s`; VICE `multijoy.c`]

* Control connector: pins 1 to 3 are the address of the joystick, pin 4 enables the decoder (low); all four go through 220 Ohm to a 74LS138 and are driven by the C64. Data connector: pins 1, 2, 3, 4 and 6 are the selected joystick, through 220 Ohm, with 10 kOhm pull-ups in the device. The ground pin of each joystick is an output of the decoder, and each line of a joystick reaches its data line through a BAT42 diode: the device only pulls low.
* "For the original variant, port 1 is used for control, port 2 for joysticks. The Protovision variant has the ports swapped." [S: Joyride documentation]
* A data line that the device pulls low sits at about 0.6 to 1.0 V (decoder output, diode, 220 Ohm) [I], near the low threshold of a CIA (0.8 V) and of socket 1 of the board (0.99 V guaranteed, about 1.5 V typical).

### 3.5 Atari CX21 / CX50 keypad and its reproduction A2600-Keyboard (the keypad of the tester)

[S: netlist of `tebl/A2600-Keyboard`; VICE `cx21.c` agrees] The green board labeled "Keyboard Controller" with twelve keys and a ribbon cable to a DB9 plug is this reproduction.

| DB9 pin | Signal | The C64 | Keys |
|---|---|---|---|
| 1, 2, 3, 4 | bits 0 to 3 | drives | the rows 1 2 3, 4 5 6, 7 8 9, `*` 0 `#` |
| 5 | POT Y | reads | column 1 4 7 `*`; 4.7 kOhm to pin 7 on the keypad |
| 9 | POT X | reads | column 2 5 8 0; 4.7 kOhm to pin 7 on the keypad |
| 6 | bit 4 | reads | column 3 6 9 `#`; no pull-up on the keypad |
| 7 | +5 V | | feeds the two pull-ups |

* A key connects its row to its column. The C64 pulls one row low; a pressed key of that row grounds its column: the paddle value turns from a low value (pull-up) to 255, or the fire line turns low.
* Joyride (`keypad-cx21.s`, port 1 only): direction register of port B `$0F`; for each of the row patterns `$FE`, `$FD`, `$FB`, `$F7` on `$DC01`: `$FF` to `$DC02` and `$7F` to `$DC00` (the paddles of port 1), wait until the raster line is 13 higher, read POT X and POT Y (bit 7 set: key pressed), read bit 4 of `$DC01`.
* The wait of Joyride is about as long as the worst case of a SID (a row change at the start of its count phase shows in the value 768 cycles later) and of the paddle measurement of this board (514 µs per cycle, `doc/dev-input/SPEC.md` section 6): now and then a read can still see the row before [I].
* On the board the pull-up of 4.7 kOhm charges the paddle pin within about 4 µs (a value of about 3), and a row that the board holds low keeps the pin near 0 V (255) [I].

### 3.6 Further devices

| Device | The C64 drives | The C64 reads | Source |
|---|---|---|---|
| CMD SmartMouse, SmartTrack: real-time clock DS1202 | pin 2 clock, pin 4 reset (low selects the clock), pin 3 data | pin 3 data (the same line), the mouse as a 1351 | VICE `mouse_1351.c`; no document of CMD was found |
| Inception (eight joysticks) | pin 6 SYNC, and the pins 1 to 4 in the start sequence | pins 1 to 4, "5 bidirectional open collector lines" with pull-ups | `docs/inception*.txt` of Joyride |
| NEOS mouse | pin 6 strobe (also the left button) | pins 1 to 4, one nibble per strobe edge | VICE `mouse_neos.c` |
| Chalkboard PowerPad | pin 2 clear, pin 3 clock | pin 1 data, pin 4 sense | VICE `powerpad.c` |
| Copy protection dongles (Paperclip, WaaSoft) | clock, clear or enable lines | data lines, WaaSoft on a paddle pin | VICE |

## 4. The keyboard scan and these devices on a real C64

* The KERNAL writes `$00` and then one pattern per column into `$DC00` with all bits of port A as outputs, sixty times per second. Every device in port 2 sees these edges on its five lines.
* The documentation of the Inception adapter describes "false starts" caused by this and filters them; the Ninja adapter puts its control lines on port 1 for this reason; a Trap Them pad in port 2 sees its latch and clock toggle, which only makes it reload and shift.
* An output of a device that is high while the scan pulls the line low fights the CIA for the time of the scan; the data outputs of SNES pads are wired straight to the port lines in both SNES adapters.
* Test and game programs keep the scan away from their own transfers: Joyride switches the interrupts of CIA 1 off and runs every device routine in raster interrupts of its own; the routine of the poly.play wiki masks interrupts and restores the direction register afterwards.

## 5. Joyride, the test program

[S: `README.md`, `Documentation/Joyride.md`, sources of release 1.8]

* Release file `Joyride-1.8.zip` (https://github.com/T-Pau/Joyride/releases/tag/release-1.8) with `joyride.d64`, `joyride.d81` and `joyride-c64.prg`. From the disk image: `LOAD"*",8` and `RUN`; its loader starts "JOYRIDE C64".
* "Joyride currently does not work on NTSC machines": the core has to be in PAL.
* Keys: F1 and F2 switch between the views; from the main view F1 opens the adapters for many joysticks and F2 the special controllers. Joyride ignores the keyboard while a line of port 2 reads low. Run/Stop does not leave the program in 1.8.
* Main view: port 1 in the top left window, port 2 in the top right one. F3/F4 change the device of port 1, F5/F6 that of port 2, in the order joystick, mouse, paddle 1, paddle 2, koalapad, light pen (port 1 only), protopad, trap them, raw. "trap them" is F6 twice for port 2 and F4 twice for port 1. A detected pad appears as a drawing of a SNES pad whose pressed buttons are inverted; without a pad the window stays empty. "raw" shows the five lines and the two paddle values.
* View of the special controllers (F2): F3/F4 select the device; "atari cx21/cx50" is F3 five times. These devices are read in port 1 only. A pressed key is highlighted, keys that were pressed before turn light gray.
* View of the adapters (F1): F3/F4 select among others "ninja snes pad", "inception", "multijoy" and "protovision multijoy".
* Joyride's notes on the MEGA65 ("On MEGA65, switch to 64 mode before loading") concern the MEGA65 core.

## 6. Not known

* The output stage, the levels and the supply current of the Protopad and of the NEOS mouse.
* The circuit of the tester's SNES adapter board.
* The highest clock rate and the shortest pulse of any of the devices; the only published rules are the 10 µs of the Protopad and the tables of the Inception adapter.
* A document of CMD about the real-time clock of the SmartMouse.
