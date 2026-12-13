# Bi-directional joystick ports (issue #98): status

The C64 pulls the lines of its control ports low on R4, R5 and R6, and the 1 ms filter of the joystick lines is gone on all boards. `SPEC.md` is the design, `RESEARCH-board.md` and `RESEARCH-devices.md` are the facts behind it. This file records the state of the work, the decisions, the numbers, the verification and what is open.

## 0. State

As of 2026-12-13:

* The change is on `develop` as WIP-V6-A30, on top of `8398d05` (WIP-V6-A29), built from `d738a0e`. It is simulated, reviewed and confirmed on hardware (section 3.5); issue #98 is closed.
* The documentation issue for the user's manual is https://github.com/Kugelblitz360/C64MEGA65DOCS/issues/44, with the confirmed devices in a comment. It offers a sentence on devices with strong outputs (section 4) and leaves the choice to the author of the manual.

| Commits | Content |
|---|---|
| `4c061616` | the research and the specification |
| `39f58f69`, `f497c15e` | the logic: `CORE/vhdl/keyboard.vhd`, `M2M/vhdl/debouncer.vhd`, `M2M/vhdl/framework.vhd`; the second one is the reset rule of `keyboard.vhd` (decision D7) |
| `e3cf47eb`, `3a5621e5`, `a5d4133e`, `e1284936`, `624a9ba8`, `25fd1fc7`, `471c1cdb`, `76e2e185`, `bb52b409`, `b338fbb8` | the bench `CORE/vhdl/test/tb_joyports/` |
| `27c8d98b`, `f57ef22c`, `c48bc2e6` | the adapted benches `doc/dev-input/issue266/` and `CORE/vhdl/test/tb_amiga_mouse/` |
| `dea09ccf` and the commits after `c48bc2e6` | `AGENTS.md`, `doc/dev-input/SPEC.md`, the documents of this folder, the version string, `VERSIONS.md`, `doc/inofficial.md`, the test plan in `tests/README.md`, the two BASIC programs in `tests/input-devices` |

## 1. Decisions

| # | Decision | Why |
|---|---|---|
| D1 | The outputs are always on; there is no menu item. | Decided by the owner on 2026-12-11: a real C64 needs no setting either. The MEGA65 core drives the same pins without a switch since its release 0.96. A switch can follow if the hardware tests ask for one; a menu line costs two of the 49 words that the deepest stack chain has left. |
| D2 | A line is pulled low exactly while its bit of CIA 1 is an output with a 0. The keyboard matrix is not echoed to the pins of port 1. | The rule of the MEGA65 core and of VICE; no device needs the echo of the matrix. |
| D3 | The 1 ms filter of the lines goes on all boards for a socket in C64 mode, R3 included. | Decided by the owner on 2026-12-11 for consistency. Every protocol reads within microseconds, a real C64 has no filter, and the Amiga core for the MEGA65 runs with plain synchronizers on R3 and R6 in the field. One input path on all boards. |
| D4 | A socket in Amiga mode is untouched: never pulled low, and its left button keeps the 1 ms filter. | The mouse drives its lines; the behavior of WIP-V6-A26 is confirmed on hardware and stays provably identical. |
| D5 | The core never reads its own pull-down back from the pin: a line is masked while the board pulls it and for 96 clock cycles after the release, and shows the value from before during that time. | Read back through any delay, the own pull-down looks like a pressed joystick. 96 clock cycles are invisible at 1 MHz (the earliest read is 125 clock cycles after the change) and cover the estimated rise time of socket 2; in the turbo modes, where a read can come after 61 or 93 clock cycles, they prevent phantom presses. |
| D6 | The port switcher exchanges outputs and inputs together; a port that the Shell switched off releases the lines, and so does the reset of the core's clock domain. | Devices with fixed roles of the two ports (MultiJoy, Ninja SNES Pad) need the pair; the MEGA65 core switches the inputs only, which is a defect there. While the menu is open the socket is passive in both directions. |
| D7 | The outputs of the core are held released until the CIA has shown all ten bits high once. A reset has no rule of its own: it clears the CIA, and the lines follow. | The output registers of the CIA are 0 after configuration. In a reset they clear within 65 clock cycles, so a line that was low is released once, as on a real C64. Releasing the lines for the duration of the reset signal instead pulls them low a second time after a short reset (the one of the PRG loader lasts 32 to 35 clock cycles) and drops the lines of a running program in a reset that is too short to reach the CIA; the first version of the logic (`39f58f69`) did that, and `f497c15e` corrected it. |
| D8 | The logic is the same on all boards; the board file of R3 leaves the outputs open. | No board generic, one configuration to verify. |
| D9 | The hardware test uses Joyride for the devices and two short BASIC programs of `tests/input-devices`: `joylow.prg` holds a line low for a multimeter, `joyecho.prg` counts how often a released line still reads low 4 µs later. The test plan is kept to what a tester can do in a quarter of an hour. | Joyride knows every device. The programs are built with `petcat` of VICE and short enough to check by reading: the machine routine of `joyecho.prg` (43 bytes) was disassembled twice independently, and its loader checks a weighted sum of the bytes before and after it adapts them to the port. Neither program has run on a C64 or in an emulator: the emulator of VICE does not start on the machine of this work, which has no desktop session. The owner asked for the short plan on 2026-12-11. |

## 2. Numbers

Flip-flops (`ghdl synth` at the PAL clock, not Vivado):

| Entity | `8398d05` | With the change | Difference |
|---|---|---|---|
| `debouncer` (with its two `amiga_mouse` and its `debounce` instances) | 464 | 430 | -34: eight debouncers of 18 flip-flops go; 20 synchronizer flip-flops, 10 pin registers, 10 held values and 10 counters of 7 bits come |
| `keyboard` | 122 | 123 | +1: the flag of the guard |

Timing, measured in the bench with the translated CIA and the strobes of `fpga64_sid_iec.vhd`, at the PAL and the NTSC clock (`RESEARCH-board.md` section 10):

* The output of the CIA changes 3 clock cycles after the write. A read four C64 cycles after the write samples 125 clock cycles after that change (3965 ns PAL, 3819 ns NTSC). By then the pin has been released for 124 clock cycles, the mask has ended 28 clock cycles before, and the pin has had 122 clock cycles to rise: a sweep of the rise time reads high at 121.99 and low at 122.01 clock cycles.
* A read two C64 cycles after the write samples after 61 clock cycles and gets the held value. In the turbo modes a read can come that early: after 61 clock cycles at 3x and 4x and after 93 at 2x (derived from `cpu_cyc` and `io_enable` twice independently, not simulated); the mask ends after 97.
* After configuration the CIA shows `$FF` from clock cycle 32. Into a reset it keeps its outputs for up to 65 clock cycles; the pins follow one clock cycle later. A reset shorter than 32 clock cycles can fall between two samples of the reset register of `fpga64_sid_iec.vhd` and then does not reach the CIA.
* The keyboard scan of the KERNAL, from the ROM of the core: without a key the five lines of C64 port 2 are low for 38 C64 cycles; with a key held, a step of the walk through the matrix takes 157 cycles (154 for the first one) while no key of that step is pressed.

Run times on the Mac Studio (M5 Max) under `taskpolicy -b`: `tb_joyports/run.sh all` 471 s with 6 jobs, 604 s while 6 jobs of other work ran next to it; `--quick --no-mutants` 72 s. `tb_amiga_mouse/run.sh all` 39 minutes with 3 jobs, `all --no-mutants` 737 s with 6 jobs, `ports` with its mutants 1018 s with 6 jobs.

## 3. Verification record

Sections 3.1 to 3.4 are simulation with GHDL (and nvc for the bench of issue #266). Section 3.5 is the test on hardware.

The logic and its bench were written by one agent on a clone of its own, from `SPEC.md`. A second agent adapted the existing benches. A third, the reviewer, got the specification and the commits only and looked three times, each time with mutants of its own; its findings went back for follow-up commits.

### 3.1 The bench of the change

`CORE/vhdl/test/tb_joyports/run.sh all` ends with `RESULT: PASS`. Its README says what each part proves; in short, by the items of `SPEC.md` section 7:

| Items | Part | How |
|---|---|---|
| 1 | `cond identity`, `keyb ident` | Amiga mode and paddles of `debouncer.vhd`, and `cia1_pai_o`, `cia1_pbi_o`, `restore_n`, `freeze_n` of `keyboard.vhd`, against the entities of `8398d05` taken from git, in every clock cycle, with random settings and stimulus (up to 8 million clock cycles at the PAL clock) |
| 2 to 5 | `cond outputs`, `inputs`, `edges`, `echo`, `powerup` | every clock cycle against a model written from sections 4.1 and 4.2 (the mask as "the last cycle with a pull", not as a counter); all 64 combinations of the settings with a pulled bit; the first and the last masked cycle with the default of `G_GUARD`, instantiated without a mapping as `framework.vhd` does, and at 1 and 150; pin models with rise times; a control run that has to see the echo |
| 6 | `keyb guard`, `chain guard` | the guard of `keyboard.vhd` alone and with the CIA model. 256 resets of 1 to 200 clock cycles at all 32 phases of the C64 cycle while a program pulls all ten lines: through a reset that reaches the CIA every pin changes exactly once, at most 66 clock cycles after its start; a reset that does not reach it changes nothing |
| 7 to 10, 12 | `chain snes`, `multijoy`, `keypad`, `protopad`, `filter` | the CIA model, `keyboard.vhd`, `debouncer.vhd`, pin models and device models, driven with the access sequences of Joyride 1.8; both sockets, port switcher off and on |
| 11 | `chain kernal` | the interrupt of the KERNAL, translated instruction by instruction from `CORE/C64_MiSTerMEGA65/rtl/roms/std_C64.mif`, with a joystick on C64 port 2: every read (about 61,000 per run) against a machine without any delay; the pins of the other socket are never pulled. Before every run `romcheck.py` checks the 205 translated instructions and 5 tables against the ROM file: bytes, cycles, that each line is the successor of the one before it, the operands; the trace of the executed instructions (800 interrupts, about 330,000 instructions) is checked against the ROM afterwards; the part asserts the 38 and the 157 cycles of section 2 |
| section 10 | `chain timing` | the numbers of section 2, measured and asserted |
| wiring | `wiring.py` | the path of the ten outputs from `keyboard.vhd` through `main.vhd`, `mega65.vhd`, `framework.vhd` and the four board files to the pins (open on R3); the 37 associations of `i_joy_debouncer` of `8398d05` unchanged, no mapping of `G_GUARD` other than 96, the default 96; every line of `framework.vhd` and of the board files that names a signal connected to `i_joy_debouncer` or its source across the clock domain crossing as in `8398d05`; the changed files analyzed next to their versions of `8398d05` without a new diagnostic |
| synthesis | `ghdl synth` | no latch in `debouncer.vhd` and `keyboard.vhd`; the flip-flop counts of section 2 |

Mutants: 48 of the logic and of the KERNAL model, all rejected; 4 runs that are too short for the coverage requirements and fail as they have to; 26 of the wiring, all rejected; a self-test of the ROM check with ten changed copies of the model, all rejected. Two equivalents behave as predicted: the initial value of the held register is never visible (nothing is masked in the first clock cycle, and the register takes the synchronized pin at the first clock edge), and a mapping `G_GUARD => 96` in `framework.vhd` is accepted.

What rests on assumptions: the reaction times of the Protopad model (1 µs); the address lines of the MultiJoy are given 1 µs to rise (with 2 µs on the address lines and 2 µs on the data lines, 1 or 2 of 320 reads come too early: the limit of `SPEC.md` section 1); the program between the interrupts of the KERNAL and the state of the KERNAL that the model does not keep (its README lists it).

### 3.2 The existing benches

| Bench | On the new logic, before the adaptation | After |
|---|---|---|
| `CORE/vhdl/test/tb_amiga_mouse/` | `ports`: all 7 runs fail, every mismatch on a socket in C64 mode (the references still have the 1 ms filter); `synth`: fails (430 flip-flops, the check expected 2 more than the 462 of its reference); `wiring`: one mutant no longer applies | complete set `all --jobs 3`: PASS in 2356 s on the logic of `39f58f69` (the bench does not compile `keyboard.vhd`): 35 runs, 92 mutants of the simulations and 57 of the wiring rejected, the 2 expected survivors survive. After `c48bc2e6`: `ports` with its mutants PASS in 1018 s, 52 mutant runs rejected |
| `doc/dev-input/issue266/` | passes (it did not look at the pins) | wired as `framework.vhd` is; in every state of the port switcher of the variants 1, 2 and 4 a program pulls one C64 port at a time, and the pins have to follow the setting of the socket: PASS (212, 302, 16 and 82 checks), the control run fails as it has to |
| `tb_shortcuts`, `tb_capslock` | pass | unchanged |
| `doc/dev-ntsc/tools/analyze.sh` and `w2_checks.py`, `doc/dev-hdmi-raw/tools/old_modes_diff.sh` | pass | unchanged |

`tb_amiga_ports.vhd` checks the lines of a socket in C64 mode and the ten pin outputs against a model written from `SPEC.md` sections 4.1 and 4.2 where it compared with the 1 ms filter of its references before; the identity with the earlier entity is as strict as before for a socket in Amiga mode, a port that is off and the paddles. In two parts the core pulls random lines in bursts, and resets fall into three of ten bursts (`c48bc2e6`), so that a pin register that ignores the reset fails. A property that is always checked: a socket that was in Amiga mode at the last clock edge is never pulled. Six mutants were re-targeted to the new code, five are new, and one became equivalent (the right-click term is only read where the socket is in Amiga mode).

Documents: `AGENTS.md` (the layout entries of section 2, the digital lines in both directions in section 3.9, the bench in the tables of section 7, a row in the table of section 9) and `doc/dev-input/SPEC.md` (ten statements on the 1 ms filter and on "the core never drives the lines").

### 3.3 The independent review

First pass, on `3a5621e5`: the three RTL files line by line against `SPEC.md` sections 3 to 6, every consumer of the lines, the timing of `RESEARCH-board.md` section 10 derived from `mos6526.v` and `fpga64_sid_iec.vhd` by itself, the complete bench (PASS), 37 mutants of its own, the device models against the sources of Joyride and VICE and against the KERNAL ROM of the core.

Result: no functional defect in `keyboard.vhd`, `debouncer.vhd` and `framework.vhd`; Amiga mode and paddles are those of `8398d05`. Confirmed by its own derivation: the only consumers of the lines are CIA 1 and the light pen input of the VIC-II (the firmware does not read the joysticks); no constraint and no build script names a removed cell; the Shell changes the port switcher and the mouse settings only while the ports are switched off, also in the invisible sessions of the keyboard shortcuts; the numbers 125, 28, 122 and 61 of the timing, and for the turbo modes 61 clock cycles at 3x and 4x and 93 at 2x.

| Finding | What was done |
|---|---|
| A second pull-down of up to 33 clock cycles after a reset of fewer than 65 clock cycles, demonstrated with a bench of its own (found at the same time from the reset numbers of the bench of the change) | `f497c15e`, `a5d4133e`: decision D7. Against the logic of `39f58f69` the check of item 6 fails for 125 of its 256 resets |
| The default of `G_GUARD`, which is the value that ships, was never exercised: mutants with a default of 64 and of 0 survived the simulations | `e1284936` |
| `wiring.py` did not check `reset_n`, `joy_1_on` and `joy_2_on` of `i_joy_debouncer`: two mutants survived | `e1284936` |
| The model of the keyboard scan was not compared with the KERNAL ROM, which is in the repository; its path without a key was about 105 cycles long, the real one is 38 | `624a9ba8` |
| The parts `ports` and `synth` of `tb_amiga_mouse` fail on the new logic; every mismatch is on a socket in C64 mode, none on a socket in Amiga mode | section 3.2 |
| Untrue sentences: the duration of the keyboard scan (`SPEC.md` section 1, `RESEARCH-board.md` section 7), "thirty registers" (`SPEC.md` section 8), the outputs of a socket in Amiga mode "in every clock cycle" (`SPEC.md` section 6) | corrected |
| The BASIC program of the test plan pulled all five lines of port 1 low for a moment (direction register written before the data register) | corrected |
| Missing in the test plan: an echo check without a device, the Protopad view of Joyride without a pad, the reset button, R4 and R5, an idle joystick next to a busy cartridge, `ASYNC_REG` | the echo check is `tests/input-devices/joyecho.prg`; the other steps were not kept when the plan was shortened (decision D9) |
| Risks that only the hardware can show: the rise time of socket 2 against the bus hold of its level shifter, glitches without the filter, devices with push-pull outputs | section 4 |

35 of its 37 mutants were rejected by the bench of `3a5621e5`; the two survivors were the two defaults of `G_GUARD`.

Second pass, on the commits `f497c15e` to `25fd1fc7` and on the corrected documents and the revised test plan:

* The reset rule is closed and judged better than the hold time that the first pass had proposed: every source of `reset_core_n` reaches the CIA only through the register of `fpga64_sid_iec.vhd` that samples it once per C64 cycle, so the CIA sees a reset of at least 32 clock cycles or none; with a hold time a reset that the CIA does not see would drop the lines of a program that keeps running. Its own bench of 126 resets of 1 to 100 clock cycles at 9 phases: the pins change exactly once where the CIA clears and never where it does not. The only way to freeze the output of the CIA in a reset is the pause of the core, which the release firmware never sets.
* Nothing was broken or weakened: the 35 mutants of the first pass that still apply are rejected again, and five new mutants of the guard (the reset term back on one output, the flag cleared by a reset, the hold time, the flag set during a reset, an output one register later) are rejected.
* The scan without a key lasts 38 cycles; the 37 of the first pass missed the page crossing of the branch at `$EAFB`.
* Two holes of the bench: the translated KERNAL routine could change its control flow and its timing without a failing check (four mutants of the model passed), and `wiring.py` saw the text of the port map of `i_joy_debouncer` but not who drives its signals (three mutants passed). Closed by `471c1cdb` and `76e2e185`; all seven are rejected now. Four untrue sentences of the README of the bench: `bb52b409`.
* The loader of `joyecho.prg` checked a plain sum of the routine's bytes only; it checks a weighted sum now, before and after the program has adapted the routine to the port.

Third pass, on the commits of section 3.2 and on `471c1cdb` to `b338fbb8`:

* The adapted benches: no check was weakened or dropped. Compared check by check, only the oracle of the lines of a socket in C64 mode changed (the model in place of the entity with the 1 ms filter); the identity for a socket in Amiga mode, a port that is off and the paddles, the properties of the right click and the mutant list are as strict as before. 13 of its 14 mutants of `debouncer.vhd` are rejected by `tb_amiga_ports.vhd`, and a model with a mask of 95 or of 97 clock cycles fails against the logic. The mutant that became equivalent is equivalent: the right-click term has two readers, both only where the socket is in Amiga mode. Five of its six mutants are rejected by the bench of issue #266; the sixth (no mask) is not the subject of that bench.
* One hole in the adapted bench: its stimulus never had `reset_n` active while the core asked for a pull, so the reset term of the pin register could not fail there (it could in `tb_joyports`). Closed by `c48bc2e6`.
* `AGENTS.md`: three corrections (what the `reset_n` of `debouncer.vhd` is; a device with push-pull outputs is stress for the driver and not the cause of a line that reads pressed; the bench of issue #266 in the scope table).
* The two holes of the second pass are closed, and nothing of the earlier ROM check was lost. What stays, at the level of a note: section 4, the last two points.

### 3.4 The suites on the integrated tree

On `f57ef22c`, which holds every commit of the logic and of the benches except `c48bc2e6`, with 6 jobs:

| Suite | Result | Wall time |
|---|---|---|
| `CORE/vhdl/test/tb_joyports/run.sh all` (97 simulation runs, 26 wiring mutants, synthesis) | PASS | 604 s |
| `CORE/vhdl/test/tb_amiga_mouse/run.sh all --no-mutants` (35 runs, wiring, synthesis) | PASS | 737 s |
| `doc/dev-input/issue266/run.sh` | PASS: 212, 302, 16 and 82 checks | 51 s |
| `doc/dev-input/issue266/run.sh control` | fails as it has to (693,643 failures) | 29 s |
| `CORE/vhdl/test/tb_shortcuts/run.sh all` | PASS | 68 s |
| `CORE/vhdl/test/tb_capslock/run.sh all` | PASS | 46 s |

On `c48bc2e6`, which changes `tb_amiga_ports.vhd` only, with 12 jobs: `CORE/vhdl/test/tb_amiga_mouse/run.sh ports --no-mutants`: PASS, all 7 runs, 414 s.

The commits after `c48bc2e6` change no file that a bench reads, apart from the version string in `CORE/vhdl/config.vhd`, which no bench of this list compiles.

### 3.5 Hardware test of WIP-V6-A30

Reported in issue #98 on 2026-12-12 by dillof (R6) and paich64 (R6 and R3A), with the protocol of the comment there.

| Test | Board | Result |
|---|---|---|
| SNES pad on the Trap Them adapter in Joyride 1.8 | R6 (both testers) | works in both ports and with `Flip joystick ports` on: every button and every combination, the pad is found when it is plugged in, no button appears by itself |
| Atari CX21 keypad in Joyride | R6 (both testers) | every key, no other key with it |
| `joylow.prg` | R6 (dillof) | pulls each line of each port low; lines that were not chosen stayed high in the combinations that were checked |
| `joyecho.prg`, nothing in the ports | R6 (both testers), R3A (paich64) | 0 low reads of 200 on both ports |
| `joyecho.prg` with the turbo | R6, R3A (paich64) | 0 on both ports, but Caps Lock could only be switched on after the port was entered, so the count (about 8 ms) was most likely over before the turbo was on: this step did not test the mask in turbo mode |
| A game with two joysticks, typing with both plugged in | R6, R3A (paich64); a joystick with three buttons on R6 (dillof) | as in WIP-V6-A29 |

Not tested on hardware: R4 and R5, the mask in turbo mode, a multimeter reading of the voltages (dillof does not say how he observed the lines), and the devices other than the two above.

## 4. Open points

* The rise time of a line is not measured on the hardware; what is known is that a released line reads high again 3.9 µs later on R6 and R3A with nothing plugged in (section 3.5).
* The schematics of R4 and R5 are not public; their output circuit is taken to be the one of R6 (`RESEARCH-board.md` section 6).
* The rise time of a released line is an estimate (0.14 to 1.84 µs, `RESEARCH-board.md` section 7); on socket 2 the bus hold of the level shifter works against the pull-up. `tests/input-devices/joyecho.prg` shows on the hardware whether a line is high again 3.9 µs after its release; if it is not, `G_GUARD` is the value to raise.
* A device that drives a line high with a push-pull output works against the board's driver while a program holds that line low (`RESEARCH-board.md` section 7). The keyboard scan of the KERNAL does that on socket 2 sixty times per second (38 cycles, more while a key is held), so every running C64 program is such a program. The data output of a SNES pad on its adapter is such an output too, but a weak one: about 6 mA by the model of that section, against about 5.5 mA on a real C64. The case to watch is a strong output of a device that was never meant for a C64 port; the review names a Sega Mega Drive pad (74HC157) as an example, which nobody checked against a schematic. The MEGA65 core has the same exposure on the same boards.
* Without the 1 ms filter a glitch on a line reaches the C64. On R5 and R6 the lines of socket 2 share their level shifter with lines of the cartridge port; the test plan has no step of its own for an idle joystick next to a busy cartridge.
* A REU transfer with `$DC00` as its fixed C64 address could read one cycle after a write, inside the mask. No software is known that does this.
* Not simulated: the real turbo slots of the CPU (`cpu_cyc`), metastability and slow edges at the synchronizer, and the devices outside of items 7 to 11 of `SPEC.md` section 7.
* The model of the KERNAL in `tb_joyports`: the index of the reads of the decode tables and the argument of the cycle count of `LDA ($F5),Y` are not tied to the ROM; two mutants of the review in the path with a pressed key pass. The effect is limited to the decoding of a pressed key and to one cycle per such load.
* `wiring.py` of `tb_joyports` follows the signals of `i_joy_debouncer` through `framework.vhd` and the board files, not further back: three mutants of the review in `mega65.vhd` and `qnice_wrapper.vhd` pass (the two Amiga menu bits exchanged, the two on/off switches exchanged at their source, a second driver of the reset of the clock domain). These paths are older than this change.
