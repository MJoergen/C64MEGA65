# `tb_joyports`: the bi-directional joystick ports

Benches of GitHub issue [#98](https://github.com/MJoergen/C64MEGA65/issues/98): the C64 pulls the lines of its control ports low through the open-drain drivers of R4 to R6, and the lines of a socket reach the C64 through a synchronizer instead of the 1 ms filter. The specification is `doc/dev-joyports/SPEC.md`; its section 7 lists what has to be verified, and this folder verifies it in simulation. Nothing here is synthesized with Vivado or tested on hardware.

## Running

```
CORE/vhdl/test/tb_joyports/run.sh [cond|keyb|chain|wiring|synth|all] [--quick] [--keep] [--jobs N] [--no-mutants]
```

The last line is `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...` with the names of the failed runs (exit status 1). `--quick` runs one seed per part with shorter runs, `--no-mutants` leaves the mutants out, `--jobs N` (default 4, or `$JOBS`) sets the number of simulations in parallel, `--keep` keeps the build directory (in `$TMPDIR`) with one log per run. Every simulation has a timeout of 15 minutes. GHDL 5.1.1 (`$GHDL`, or `ghdl` on the `PATH`), python3 and git are needed.

Run times on the Mac Studio (M5 Max) with `--jobs 3` under `taskpolicy -b`:

| Command | Runs | Wall time |
|---|---|---|
| `run.sh all --jobs 3` | 44 runs, 49 mutants of the simulations (44 to reject, 4 starved runs, 1 equivalent), 21 of the wiring, synthesis | 528 s |
| `run.sh all --quick --jobs 3` | 34 runs and the same mutants | 329 s |
| `run.sh all --quick --no-mutants --jobs 3` | 34 runs, the wiring check, synthesis | 71 s |

The longest single runs of the complete set: `chain_kernal_f0` and `_f1` (400 interrupts, about 130 s each), `cond_identity_pal` (8 million clock cycles, 64 s), `chain_keypad_f0` and `_f1` (33 s each); every part of `cond` and `keyb` takes 0 to 16 s.

## Files

| File | What it is |
|---|---|
| `run.sh` | the runner: the source check, the build, the runs, the mutants, the wiring, the synthesis |
| `tb_cond.vhd` | `debouncer.vhd` alone against the entity of commit `8398d05` and against a model of `SPEC.md` sections 4.1 and 4.2 (items 1 to 5) |
| `tb_keyboard.vhd` | `keyboard.vhd` alone against the entity of commit `8398d05` and against a model of the guard of `SPEC.md` section 3 (item 6, section 6) |
| `tb_chain.vhd` | the CIA model, `keyboard.vhd`, `debouncer.vhd`, ten pin models and the device models, driven by the access sequences of the real routines (items 6 to 12, the numbers of `RESEARCH-board.md` section 10) |
| `tb_cia_model.vhd` | the port part of CIA 1 (`mos6526.v`, translated) and the strobes and the reset register of `fpga64_sid_iec.vhd` (copied) |
| `tb_pin.vhd` | one line of a socket: low while the board or a device pulls it and for a rise time after the last release |
| `mutants.py` | the mutants of `debouncer.vhd` and `keyboard.vhd` with the bench run that has to reject each |
| `wiring.py` | GHDL analysis and elaboration of the files around the change, the static path of the ten outputs, the mutants of the wiring |

`debouncer_ref` and `keyboard_ref` are the entities of commit `8398d05` (WIP-V6-A29, the last commit before this change), taken from git and renamed by `run.sh`. `debouncer_ref` uses the current `debounce.vhd` and `amiga_mouse.vhd`; `run.sh` fails if they differ from those of `8398d05`.

## What each part proves

### Before the build: the copied source

The CIA of the core is Verilog, and GHDL simulates VHDL only. `tb_cia_model.vhd` models what the joystick ports need: the data and direction registers of ports A and B, `pa_out` and `pb_out` (taken at `phi2_p`), the read of `pa_in` and `pb_in` (at `phi2_n`), the cycle state machine, `enableCia_n`, `enableCia_p` and the reset register of `fpga64_sid_iec.vhd`. Each translated line of `mos6526.v` and `fpga64_sid_iec.vhd` stands next to its translation as a comment `--SRC <file>|<line>`, and the copied VHDL blocks are framed by `--VERBATIM-BEGIN` and `--VERBATIM-END`; `tb_chain.vhd` has the same comments for the connections of `main.vhd` and `fpga64_sid_iec.vhd` between the CIA and `keyboard.vhd`. `run.sh` checks that every such block (consecutive `--SRC` lines of one file) is still in its source, whitespace normalized, and fails otherwise. The cycle state machine is translated and not copied because GHDL checks the bound of `sysCycleDef'succ` of the last value before the source overrides it. In the same step `run.sh` checks the model of the interrupt of the KERNAL in `tb_chain.vhd` against the ROM of the core (bytes and cycles of every instruction, the decode tables; see the notes on the models below).

### cond: `debouncer.vhd` (items 1 to 5)

In every part and in every clock cycle, `tb_cond.vhd` checks the pin outputs against the model of section 4.1, the lines of each C64 port against the model of section 4.2 (socket in C64 mode), against `debouncer_ref` (socket in Amiga mode) or `'1'` (port off), the four paddle outputs against `debouncer_ref`, and that a socket that is and was in Amiga mode is not pulled low. The model of the mask is written from the sentence of the specification ("masked in every clock cycle in which pull is `'0'` and in the `G_GUARD` cycles that follow such a cycle", as the number of the last cycle with pull at `'0'`), not as a counter. `framework.vhd` maps no `G_GUARD`, so the default of the entity is the value that ships: with `G_DEFAULT` true (the default of the bench) the DUT is instantiated without a mapping of `G_GUARD`, and the model takes 96, the value of the specification; the runs that sweep the mask (`G_GUARD` 1, 10 and 150) set `G_DEFAULT` false and map `G_GUARD`. A run with `G_DEFAULT` true and another `G_GUARD` fails at once.

| Part | Proves | Runs (complete / `--quick`) |
|---|---|---|
| `identity` | item 1: the Amiga mode and the paddles are those of `8398d05` with the mice in use (random settings, pins with presses shorter and longer than the 1 ms filter, paddle values that press and release the right and the middle button, the MEGA key, the right click switch); coverage: every line of a socket in Amiga mode seen at `'0'` and `'1'`, the paddle outputs of a mouse changing | 2 seeds at a tenth of `CLK_FREQ` and 1 at the PAL clock / 1 |
| `outputs` | item 2: the pin outputs one clock cycle after the bit of the C64 port of the socket, for all settings changing at random clock cycles; coverage: all 64 combinations of port switcher, two Amiga settings, two on/off switches and reset with a pulled bit, every output at `'0'` | 2 seeds / 1 |
| `inputs` | item 3: the lines against the model under random pulls (one cycle to long, gaps shorter and longer than `G_GUARD`) and pins that change at random times; coverage per line: cycles in which the mask decides, re-triggers of the mask, both settings of the port switcher | 2 seeds at `G_GUARD` 96, one each at 1 and 150 / 1 |
| `edges` | item 3: the first and the last masked cycle. The synchronized line changes in the cycle before the mask, in its first cycle, in the cycle after, in its last cycle, in the one before and in the first unmasked cycle; the expected line is computed from the cycle numbers alone. Every line, both port switcher settings, pulls of 1 to 12 cycles | `G_GUARD` 96, the default of the entity (2 seeds), 1 and 150 mapped / 96, 1, 150 |
| `echo` | item 4: pin models that are low while the board pulls and rise within 0 to `G_GUARD` minus 3 cycles: with no device the C64 never sees a line low; a device that starts to hold a line during a pull or its mask is seen at `'1'` up to the last masked cycle and at `'0'` from the first unmasked cycle; a device that holds the line before the pull is seen at `'0'` throughout. Control: with rise times of `G_GUARD` plus 1 to 4 cycles the bench has to see the echo, or the part fails | `G_GUARD` 96 and 10 / 96 |
| `powerup` | item 5: from time 0, before the first clock edge, all ten pin outputs and all ten lines are `'1'` with the pins high; without a reset, with a reset at the start, and with a reset while the core asks to pull every line | 3 variants |

### keyb: `keyboard.vhd` (item 6 without the CIA, section 6)

| Part | Proves |
|---|---|
| `guard` | the ten outputs against the model of section 3 in every clock cycle from time 0: the CIA outputs at 0 for 1000 cycles, each of the ten combinations with exactly one of the ten bits at 0, all ten bits at `'1'` for one clock cycle and back to 0 (the outputs pull from the next cycle), 200 resets while the CIA holds zeros or random values, through which the outputs keep following the CIA (a reset is not part of the rule) |
| `ident` | `cia1_pai_o`, `cia1_pbi_o`, `restore_n` and `freeze_n` are those of `8398d05` in every clock cycle under random CIA outputs, keys, joystick inputs, freezer key settings, resets and the autostart sequence; the ten outputs against the model at the same time |

### chain: CIA, `keyboard.vhd`, `debouncer.vhd`, pins and devices (items 6 to 12)

`tb_chain.vhd` connects the CIA model to `keyboard.vhd` as `main.vhd` does, the ten outputs of `keyboard.vhd` to `debouncer.vhd` as `framework.vhd` does (with the default of `G_GUARD`), and the pin outputs to ten `tb_pin` models whose levels are the pins of the debouncer and the inputs of the device models. A CPU process performs bus cycles on the CIA: every instruction is its cycles without an access followed by the cycle that accesses the CIA, with the cycle counts of the 6502 (no page crossings); `STA abs,X` has its dummy read of the target. In every clock cycle the bench checks the ten outputs of `keyboard.vhd` against the model of section 3 and the pin outputs against those outputs one clock cycle earlier, routed by the port switcher. `keyboard_ref` (`8398d05`) is fed with the same CIA outputs and keys and with the devices themselves, without any pin, synchronizer or mask: "the machine without any delay".

| Part | Proves | Runs |
|---|---|---|
| `guard` | item 6: the outputs of `keyboard.vhd` are `'1'` while the CIA's registers are 0 after the start (until its first `enableCia_p`, clock cycle 32), with and without the C64 in reset at the start, and the CIA bits from then on, in and out of reset (the check of every cycle). Then 256 resets while a program pulls all ten lines, at every phase of the C64 cycle, of 1 to 31, 32 to 64 (half of them) and 65 to 200 clock cycles. Through a reset that reaches the CIA (every reset of at least 32 cycles, and some shorter ones) every pin changes exactly once, to released, at the latest 66 clock cycles after the start of the reset (65 for the output of the CIA and one for the register of `debouncer.vhd`; the bench requires that the worst phase reaches 66), and stays released for the 400 cycles that follow the reset; through a reset that does not reach the CIA no pin changes. With `G_KBCHECK` false the check of every cycle is left out, so that the checks of the pins alone have to find a mutant of the guard | 2 |
| `snes` | item 7: a SNES pad on the Trap Them adapter (two CD4021: latch on pin 6, clock on pin 4, data on pin 3, 250 ns from a change to the data output) read with the routine of Joyride (`display-trapthem.s`): no button, all, each alone, random patterns, two reads per pattern; released lines rise within 0 to 2 µs | C64 port 1 and 2, port switcher off and on |
| `multijoy` | item 8: MultiJoy (a 74LS138 and diodes; the device only pulls low): the address on one C64 port, the joystick read 4 cycles after the write on the other (Joyride, `multijoy.s` and `protovision_multijoy_top`); eight joysticks with different states; control lines rise within 1 µs (TTL inputs), data lines within 2 µs | original and Protovision variant, port switcher off and on |
| `keypad` | item 9: the CX21 keypad (A2600-Keyboard) on C64 port 1 with the routine of Joyride (`keypad-cx21.s`, `extra_read_pots`, the wait of 12 to 13 raster lines): bit 4 of `$DC01` for every row and every single key; the paddle columns as the levels of pins 5 and 9 at the moment Joyride reads the SID, stable for at least 512 µs before; random sets of keys against the machine without delay | port switcher off and on |
| `protopad` | item 10: the handshake of the Protopad (`display-protopad.s`): all five lines low, bits 0 to 2 released, read 10 cycles later (checked: 320 clock cycles after the write): `0` with a pad, `7` with a released passive joystick; with a pad also the four groups of three buttons that follow the toggles of bit 3 | C64 port 1 and 2, port switcher off and on |
| `kernal` | item 11: the interrupt of the KERNAL, translated instruction by instruction from the ROM of the core (see below): `UDTIM` reads `$DC01` for the STOP key (and with RUN/STOP held writes `$BD` and the value it read to `$DC00`), `SCNKEY` writes `$00` to `$DC00` and reads `$DC01` 4 cycles later; without a key it writes `$7F` 38 C64 cycles after the `$00`, with a key it walks the eight columns with the double reads of `$DC01` and ends with `$FF` and then `$7F`. Between the interrupts a program reads `$DC00` and `$DC01` at 1 MHz distances; a joystick on C64 port 2 changes at random (presses of 1 to 2000 µs), keys and RUN/STOP are pressed at random. Every read equals the machine without delay, where a bit whose joystick line changed less than its rise time plus 4 clock cycles before the sample may have either value; the pins of the socket of C64 port 2 show the scan, those of the other socket are never pulled. Coverage: scans without and with a key, interrupts with the STOP key | port switcher off and on |
| `filter` | item 12: the five lines of C64 port 2 held low by the program for 5 ms (reads during the hold give 0), released, read four cycles later with a released joystick: all five released | port switcher off and on |
| `timing` | `RESEARCH-board.md` section 10 and `SPEC.md` section 4.2, measured: `pa_out` changes 3 clock cycles after the edge that takes the write; the read 4 cycles after the write samples 125 clock cycles after that change; the pin register has released the pin for 124 cycles, the mask ended 28 cycles before the sample, and the pin had 122 cycles to rise. A sweep of the rise time (100, 121, 121.9, 121.99, 122.01, 122.1 and 130 clock cycles) shows that the read sees the line high up to 122 cycles and low beyond. A read 2 cycles after the write (as in turbo mode) samples 61 cycles after the change and gets the value from before the pull-down | PAL and NTSC clock |

Notes on the models:

* The access sequences of Joyride are taken from its sources (release 1.8) with the cycle counts of the 6502. The interrupt of the KERNAL is translated from the ROM of the core, `CORE/C64_MiSTerMEGA65/rtl/roms/std_C64.mif` (BASIC and KERNAL, the KERNAL at offset `0x2000`): the entry at `$FF48` and `$EA31`, `UDTIM` from `$F69B`, the rest of the interrupt routine up to `JSR $EA87`, `SCNKEY` from `$EA87` to `$EB47` with the decoding that it reaches through `JMP ($028F)` (`$EB48`), and the end of the routine up to `RTI`. Each instruction is one statement of the bench with its cycles, the access to `$DC00` or `$DC01` in its last cycle, and a comment `--ROM $<address> <bytes>`; the four decode tables and their address table are constants `C_ROM_<address>`. Before the build, `run.sh` checks every marked line against the ROM: its bytes, the length of its instruction, and its cycles against the 6502 (a branch 2 cycles when not taken, 3 when taken, 4 when taken to another page): 205 instructions with 67 branches, and the five tables. The paths through the routine depend on the state of the KERNAL, which the bench keeps (`$028D`, `$CB`, `$C5`, `$028E`, `$028C`, `$028B`, `$C6`, `$A2`), starting with the values that the KERNAL sets at its start (`$E518`). What rests on assumptions: the 7 cycles of the interrupt sequence of the 6502 and the program between the interrupts (the bench's own); no `BRK`; a running program, so no blinking cursor (`$CC` not 0); no cassette button; the jiffy clock below 24 hours and `$A1` not wrapping; `$028A` (repeat) and `$0291` (switch of the character set) 0; the program does not read the keyboard buffer. The read of `$DC0D` at `$EA7E` is a cycle without an access in the model, because the model of the CIA has no interrupt register.
* The Protopad model follows the description of its Developer Guide (latch after the five lines were low for 1 µs, 1 µs from a toggle of bit 3 to the next group); the real reaction times of the pad are not published.
* The rise time of a released line is drawn anew for every release. The budget from the release of a pin to the sample of a read 4 cycles after the write is 122 clock cycles (3.87 µs at the PAL clock, 3.73 µs at the NTSC clock). MultiJoy needs the rise of an address line and then the rise of a data line within it: with up to 2 µs for both, 1 or 2 of 320 reads came too early in two runs; the bench gives the address lines up to 1 µs, because they reach TTL inputs whose threshold a line with 325 pF crosses after about 0.55 µs.

### wiring

`wiring.py check`: the four board files analyze and elaborate against the entity declarations of the working tree; `framework.vhd` (with the real `debouncer.vhd`, so that the port map of `i_joy_debouncer` is checked), `main.vhd` (with the real `keyboard.vhd`), `mega65.vhd` and the board files are analyzed next to their versions of `8398d05` in identical libraries, and the working tree may not show a diagnostic that the base does not show (only `unit "X" not found` for entities outside the library); `keyboard.vhd` and `debouncer.vhd` analyze without any diagnostic. The static checks follow the ten outputs from `keyboard.vhd` through `main.vhd`, `mega65.vhd` and the board files to the bits of `c64_pull_*_n_i`, and from the bits of `sock_pull_*_n_o` through `framework.vhd` to the pins `fa_*_n_o` and `fb_*_n_o` of R4 to R6; on R3 the outputs stay open. Each of the twenty names in `framework.vhd` appears only in its port declaration and in its association (no second driver), and both synchronizer stages carry `async_reg`. All 37 associations of `i_joy_debouncer` in `8398d05` (the generic `CLK_FREQ`, clock, reset, port switcher, the two on/off switches, the ten pins, the ten lines to the core, the two Amiga settings, the MEGA key and the eight paddle values) are still there, unchanged, and the only new associations are the bits of the four new ports. `framework.vhd` maps no `G_GUARD` (or 96), and the default of `G_GUARD` in `debouncer.vhd` is 96. `wiring.py mutants` applies 21 mutants of the wiring; each has to fail a check.

### synth

`ghdl synth` of `debouncer` and `keyboard` and of their versions of `8398d05`: no error and no latch, and the number of flip-flops, compared with an expected difference: `debouncer` loses eight debouncers of 1 ms and gains 20 synchronizer flip-flops, 10 pin registers, 10 held values and 10 counters of 7 bits; `keyboard` gains the flag of the guard. At `CLK_FREQ` 31,527,778: `debouncer` 430 flip-flops (112 of its own, two mice of 141, two debouncers of 18) against 464 in `8398d05` (2 of its own, two mice, ten debouncers), a difference of 110 minus 8 x 18 = -34; `keyboard` 123 against 122. GHDL ignores `async_reg`; Vivado uses it.

## Mutants

Each mutant of `mutants.py` is a text replacement in a copy of `debouncer.vhd` or `keyboard.vhd`, built and run with `G_STOP` (the bench stops at the first error); it is rejected if the run does not end with `TB: RESULT PASS`. A replacement whose old text is not found exactly once fails the build of the mutant, and that fails the run. Kinds: `mutant` (must be rejected), `survivor` (an equivalent mutant with the reason in `mutants.py`, reported and not judged), `starved` (no change of the source and a run too short for the coverage requirements: must fail, which shows that the coverage checks work).

| Mutant | Change | Run | Result |
|---|---|---|---|
| `out_other_port` | the pins of socket 1 follow the other C64 port | `tb_cond -gG_PART=outputs` | rejected |
| `out_other_bit` | the pins of socket 1 take the bits of the C64 port rotated by one | `tb_cond -gG_PART=outputs` | rejected |
| `switch_inputs_only` | the port switcher does not act on the outputs | `tb_cond -gG_PART=outputs` | rejected |
| `switch_inputs_only_snes` | the same, seen by the SNES pad with the port switcher on | `tb_chain -gG_PART=snes -gG_PORT=2 -gG_FLIP=1 -gG_ROUNDS=2` | rejected |
| `switch_outputs_only` | the port switcher does not act on the inputs | `tb_cond -gG_PART=inputs` | rejected |
| `switch_outputs_only_multijoy` | the same, seen by MultiJoy with the port switcher on | `tb_chain -gG_PART=multijoy -gG_FLIP=1 -gG_ROUNDS=2` | rejected |
| `amiga_still_pulled` | socket 1 is pulled low in Amiga mode | `tb_cond -gG_PART=outputs` | rejected |
| `off_still_pulled` | socket 2 is pulled low while its C64 port is off | `tb_cond -gG_PART=outputs` | rejected |
| `not_released_in_reset` | the pins are not released while the framework is in reset | `tb_cond -gG_PART=outputs` | rejected |
| `polarity_inverted` | the pins of socket 1 inverted | `tb_cond -gG_PART=outputs` | rejected |
| `pull_not_registered` | the pins of socket 1 without the register | `tb_cond -gG_PART=outputs` | rejected |
| `mask_missing` | no mask: the echo of the own pull-down reaches the C64 | `tb_cond -gG_PART=echo` | rejected |
| `mask_missing_inputs` | no mask, against the model | `tb_cond -gG_PART=inputs` | rejected |
| `mask_missing_timing` | no mask: the read 2 cycles after the write sees the device instead of the value from before | `tb_chain -gG_PART=timing` | rejected |
| `mask_start_one_short` | the mask starts one cycle late (only the counter) | `tb_cond -gG_PART=edges` | rejected |
| `mask_end_one_short` | the mask ends one cycle early (`G_GUARD` 96) | `tb_cond -gG_PART=edges` | rejected |
| `mask_end_one_short_g1` | the same with `G_GUARD` 1 | `tb_cond -gG_PART=edges -gG_GUARD=1 -gG_DEFAULT=false` | rejected |
| `guard_default_64` | the default of `G_GUARD` in the entity (the value that ships) 64 | `tb_cond -gG_PART=edges` | rejected |
| `guard_default_0` | the default of `G_GUARD` 0: no mask | `tb_cond -gG_PART=edges` | rejected |
| `mask_per_socket` | the mask of a line starts with a pull of any line of its socket | `tb_cond -gG_PART=inputs` | rejected |
| `held_not_held` | held takes the pin also while masked | `tb_cond -gG_PART=edges` | rejected |
| `input_behind_debouncer` | the fire line of socket 1 in C64 mode from behind the 1 ms filter | `tb_cond -gG_PART=inputs` | rejected |
| `input_behind_debouncer_filter` | the same for socket 2, seen by the program of item 12 | `tb_chain -gG_PART=filter -gG_ROUNDS=2` | rejected |
| `one_synchronizer_stage` | one synchronizer stage | `tb_cond -gG_PART=inputs` | rejected |
| `pins_in_wrong_order` | left and down of socket 1 exchanged at the pins | `tb_cond -gG_PART=inputs` | rejected |
| `pull_initially_low` | the pin registers start at '0' | `tb_cond -gG_PART=powerup -gG_SEED=1` | rejected |
| `synchronizer_initially_low` | the first synchronizer stage starts at '0' | `tb_cond -gG_PART=powerup -gG_SEED=1` | rejected |
| `live_initially_low` | the second synchronizer stage starts at '0' | `tb_cond -gG_PART=powerup -gG_SEED=1` | rejected |
| `held_initially_low` | held starts at '0' (equivalent, see below) | `tb_cond -gG_PART=inputs` | survives (equivalent) |
| `amiga_fire_not_debounced` | the left button of a mouse without the 1 ms filter | `tb_cond -gG_PART=identity -gG_FREQ=3152778` | rejected |
| `amiga_up_from_the_pin` | the up line of socket 1 in Amiga mode from the pin | `tb_cond -gG_PART=identity -gG_FREQ=3152778` | rejected |
| `paddle_not_inverted` | a paddle value of a mouse not inverted | `tb_cond -gG_PART=identity -gG_FREQ=3152778` | rejected |
| `kb_guard_missing` | the flag of `keyboard.vhd` starts at `'1'`: no guard, seen in the chain at power-up | `tb_chain -gG_PART=guard -gG_SEED=1` | rejected |
| `kb_guard_missing_directed` | the same, directed | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_reset_forces_release` | the ten outputs forced to `'1'` while `reset_i` is `'1'` | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_reset_forces_release_pins` | the same, found by the checks of the pins alone: a pin released, pulled low again and released through one reset | `tb_chain -gG_PART=guard -gG_SEED=1 -gG_KBCHECK=false` | rejected |
| `kb_guard_port_a_only` | the flag looks at port A only | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_guard_one_bit_ignored` | the flag ignores bit 4 of port B | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_guard_not_sticky` | the flag is cleared again | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_output_other_port` | `joy_1_up_n_o` from port A | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_output_other_port_multijoy` | the same, seen by MultiJoy | `tb_chain -gG_PART=multijoy -gG_ROUNDS=2` | rejected |
| `kb_output_other_bit` | `joy_2_left_n_o` from bit 3 | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_output_other_bit_snes` | the same, seen by the SNES pad | `tb_chain -gG_PART=snes -gG_PORT=2 -gG_ROUNDS=2` | rejected |
| `kb_output_polarity` | `joy_2_fire_n_o` inverted | `tb_keyboard -gG_PART=guard` | rejected |
| `kb_matrix_changed` | a joystick input of the keyboard matrix exchanged | `tb_keyboard -gG_PART=ident` | rejected |
| `starved_outputs` | part outputs with 3000 cycles: the coverage requirements must fail | `tb_cond -gG_PART=outputs -gG_CYCLES=3000` | fails, as required |
| `starved_inputs` | part inputs with 3000 cycles | `tb_cond -gG_PART=inputs -gG_CYCLES=3000` | fails, as required |
| `starved_identity` | part identity with 3000 cycles | `tb_cond -gG_PART=identity -gG_FREQ=3152778 -gG_CYCLES=3000` | fails, as required |
| `starved_kernal` | part kernal with 2 interrupts | `tb_chain -gG_PART=kernal -gG_ROUNDS=2` | fails, as required |

No mutant removes a reset term from the guard of `keyboard.vhd`: the guard has none. A guard that holds the outputs at `'1'` only during a reset and has no flag fails at power-up like `kb_guard_missing`, and during a reset like `kb_reset_forces_release`.

`held_initially_low` is equivalent: `held_n` is selected only while a line is masked; in the first clock cycle `pull_n` and `guard_cnt` hold their initial values `'1'` and 0, so no line is masked and `held_n` takes `live_n` at the first clock edge, before any cycle in which it could be selected.

The 17 mutants of the wiring (`wiring.py`): two bits, two C64 ports, two pin outputs and the two sockets exchanged in `framework.vhd`; one bit of `c64_pull_2_n_i` and all bits of `c64_pull_1_n_i` not associated (the second one compiles, because the port has a default); the direct assignment kept beside the debouncer; an output left open and driven directly; an input of the core read a second time; two pins exchanged in the board file of R6, an output left open in R5, an output of the core on the signal of another line in R4, an output of the core connected in R3; two outputs exchanged in `main.vhd` and in `mega65.vhd`; an output of `keyboard.vhd` assigned twice; `async_reg` missing on a synchronizer stage; the reset of the debouncer and the on/off switch of C64 port 2 tied to `'1'` in `framework.vhd`; `G_GUARD` mapped to 64 in `framework.vhd`; the default of `G_GUARD` 64 in `debouncer.vhd`. All are rejected.
