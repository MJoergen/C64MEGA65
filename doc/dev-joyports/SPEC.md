# Bi-directional joystick ports

Specification of the feature of GitHub issue [#98](https://github.com/MJoergen/C64MEGA65/issues/98), first shipped in WIP-V6-A30. The facts behind it are in `RESEARCH-board.md` (the circuit of the boards, the MEGA65 core, timing of this core's CIA) and `RESEARCH-devices.md` (the devices and their protocols); the state of the work, the decisions and the verification record are in `STATUS.md`. `doc/dev-input/SPEC.md` describes the Amiga mice and the paddles on the same sockets.

Terms: "socket 1" and "socket 2" are the two joystick ports of the MEGA65 (`fa_*` and `fb_*` in the board files, index 0 and 1 in vectors). "C64 port 1" is CIA 1 port B (`$DC01`), "C64 port 2" is CIA 1 port A (`$DC00`). "Flip joystick ports" decides which socket is connected to which C64 port. A "line" is one of the five digital lines of a port, numbered like the bits of the CIA: 0 up, 1 down, 2 left, 3 right, 4 fire. All line signals are low active.

## 1. What the user gets

* **On R4, R5 and R6 the C64 can pull the lines of both control ports low, as a real C64 does.** A line is low exactly while its bit of CIA 1 is an output and holds a 0. Devices that are driven by the C64 through the port work: SNES pads on an adapter such as the Trap Them controller, keypads such as the Atari CX21, the native mode of the Protopad, MultiJoy, and the others of `RESEARCH-devices.md`. There is no setting; it is always on.
* **On all boards the lines of a socket reach the C64 without the 1 ms filter**, after a synchronizer of two clock cycles, as on a real C64: the input lag of joysticks is 1 ms shorter, and the bounce of a contact is visible to a program as it is on a real machine.
* "Flip joystick ports" exchanges the two sockets for the C64 in both directions.
* A socket whose mouse setting is "Amiga" is never pulled low, and what the C64 sees of it is exactly what it saw before (the mouse as a 1351; the left button keeps its 1 ms filter).
* While the Shell has switched a port off (the on-screen menu is open), the C64 neither sees the socket nor pulls its lines low.
* Paddles, the keyboard and all settings are unchanged. There is no new menu item.

Limits:

* R3 has no drivers: its sockets can only be read. The logic is the same on all boards; the board file of R3 leaves the ten outputs open.
* A line can only be pulled low; the high level is the pull-up of the board (4.7 kOhm to 5 V), which is also all that a CIA offers to a device. The paddle pins cannot be driven.
* A released line needs 0.5 to 2 µs to read high again (socket 2 is the slower one, `RESEARCH-board.md` sections 3 and 7). At 1 MHz a program cannot read sooner than 4 µs after its write.
* Where the answer of a device depends on a line that the C64 has just released (the address lines of a MultiJoy select the joystick whose lines are read), the rise of that line and the rise of the answer add up. A read four cycles after the write leaves 3.9 µs for both at the PAL clock and 3.7 µs at the NTSC clock (122 clock cycles from the release of the pin to the sample of the CIA).
* On a real C64 a pressed key connects a line of port A to a line of port B, so the keyboard scan also shows on the pins of port 1 while a key is held. The core pulls a line low only for the CIA bit of that line.
* A device that drives a line high with a push-pull output, which is not what the control ports of a C64 are made for, works against the driver of the board for as long as a program holds that line low (`RESEARCH-board.md` section 7). The keyboard scan of the KERNAL does that on the five lines of C64 port 2 sixty times per second, as on a real C64: for 38 cycles while no key is held; while one is held, all five lines for 26 cycles and then each line for one step of the matrix walk, 157 cycles.
* The fire line of C64 port 1 is the light pen input of the VIC-II: it follows the pin without the filter now.

## 2. Signal flow

```
 C64 core (main clock)                 framework (main clock)                         board

 CIA 1 pa_out, pb_out ──► keyboard.vhd ──► main, MEGA65_Core ──► debouncer.vhd ──────► open-drain drivers (R4 to R6)
   (bits 0 to 4)          power-up          (wires)               Amiga setting,        fa_*_n_o, fb_*_n_o
                          guard                                   on/off, port
                                                                  switcher, register
                                                                        │ own pull-down
                                                                        ▼
 CIA 1 pa_in, pb_in ◄── keyboard.vhd ◄── main, MEGA65_Core ◄── debouncer.vhd ◄──────── pins fa_*_n_i, fb_*_n_i
   (AND with the CIA       (keyboard       (wires)               synchronizer, mask
    output and the          matrix)                              of the own pull-down,
    keyboard matrix)                                             Amiga mice, port
                                                                 switcher, on/off
```

| File | Change |
|---|---|
| `CORE/vhdl/keyboard.vhd` | the ten outputs follow the CIA instead of being `'1'` (section 3) |
| `M2M/vhdl/debouncer.vhd` | conditioning of the outputs and the new input path (section 4) |
| `M2M/vhdl/framework.vhd` | the ten outputs of the core go through `debouncer.vhd` instead of straight to the pins (section 5) |
| `CORE/vhdl/main.vhd`, `CORE/vhdl/mega65.vhd`, `M2M/vhdl/top_mega65-r{3,4,5,6}.vhd`, the constraint files, the project files | none: the wires exist since V5.1, no source file is added |

## 3. The outputs of the core: `keyboard.vhd`

`joy_1_*_n_o` are the lines that the C64 pulls low on C64 port 1, `joy_2_*_n_o` those of C64 port 2 (`'0'`: pull low):

| Output | CIA bit |
|---|---|
| `joy_1_up_n_o`, `joy_1_down_n_o`, `joy_1_left_n_o`, `joy_1_right_n_o`, `joy_1_fire_n_o` | `cia1_pbo_i(0)` to `cia1_pbo_i(4)` |
| `joy_2_up_n_o`, `joy_2_down_n_o`, `joy_2_left_n_o`, `joy_2_right_n_o`, `joy_2_fire_n_o` | `cia1_pao_i(0)` to `cia1_pao_i(4)` |

`cia1_pao_i` and `cia1_pbo_i` are `pa_out` and `pb_out` of the CIA, "data register or not direction register": a bit is 0 exactly while it is an output and its data bit is 0.

Guard for power-up: the registers `pa_out` and `pb_out` of the CIA are 0 after configuration until the first `enableCia_p` (`RESEARCH-board.md` section 10). Therefore:

* A flag (a register with the initial value `'0'`, never cleared) is set at the first rising clock edge at which the ten bits `cia1_pao_i(4 downto 0)` and `cia1_pbo_i(4 downto 0)` are all `'1'`.
* Each of the ten outputs is `'1'` while the flag is `'0'`, and the CIA bit otherwise. This is a combinational function; the register of the path is in `debouncer.vhd`.

A reset needs no guard, and `reset_i` is not part of the function. A reset of the core clears the registers of the CIA, and `pa_out` and `pb_out` follow at most 65 clock cycles after its start (two C64 cycles and one clock cycle): a line that a program held low is released once, about 2 µs into the reset at the latest, as on a real C64, and stays released. Forcing the outputs to `'1'` for the duration of `reset_i` would release the line at once, pull it low a second time after every reset that ends before the CIA has cleared its outputs (the reset of the PRG loader lasts 32 to 35 clock cycles), and release it again. A reset that is too short to reach the CIA (fewer than 32 clock cycles: a reset that `prevent_reset` cuts short, or a short pulse on the reset line of a cartridge) changes nothing at the pins.

Nothing else in `keyboard.vhd` changes: `cia1_pai_o`, `cia1_pbi_o`, `restore_n` and `freeze_n` are the same functions of the same inputs.

## 4. Conditioning of the two ports: `debouncer.vhd`

The entity keeps its name, its generic `CLK_FREQ` and its ports, and gets one generic and four ports:

```vhdl
generic (
   CLK_FREQ           : in integer;
   G_GUARD            : in natural := 96      -- clock cycles for which a pin is not looked at after the board released it
);
...
   -- lines that the C64 pulls low, per C64 port, from the core ('0': pull low); bit 0 up, 1 down, 2 left, 3 right, 4 fire
   c64_pull_1_n_i     : in  std_logic_vector(4 downto 0) := (others => '1');
   c64_pull_2_n_i     : in  std_logic_vector(4 downto 0) := (others => '1');

   -- output enables of the open-drain drivers, per socket ('0': the board pulls the line low); same bit order
   sock_pull_1_n_o    : out std_logic_vector(4 downto 0);
   sock_pull_2_n_o    : out std_logic_vector(4 downto 0);
```

In the rules below, s is a socket and p the C64 port that it is connected to: socket 1 with C64 port 1 and socket 2 with C64 port 2 while `flip_joys_i` is `'0'`, crossed while it is `'1'`. "On" is `joy_1_on` for C64 port 1 and `joy_2_on` for C64 port 2.

### 4.1 Outputs

For every line k of every socket s there is a register `pull(s)(k)` with the initial value `'1'`; `sock_pull_1_n_o` and `sock_pull_2_n_o` are these registers. At every rising clock edge:

* `pull(s)(k)` becomes the bit k of `c64_pull_p_n_i` if `reset_n` is `'1'`, `amiga_i(s)` is `'0'` and the C64 port p is on;
* otherwise it becomes `'1'`.

So a pin follows the output of the core one clock cycle later, the port switcher exchanges the outputs together with the inputs, and a socket in Amiga mode, a port that is switched off and a framework in reset release all five lines. `reset_n` is `not main_rst_i` of `framework.vhd`, the reset of the clock domain of the core, which is active until the clocks of the core are locked; it is not the reset of the C64.

### 4.2 Inputs of a socket in C64 mode

Every pin passes a synchronizer of two flip-flops (attribute `async_reg`, initial values `'1'`, no reset); `live(s)(k)` is its output.

The board reads a pin that it pulls low itself as low, and after the release the pull-up needs up to 2 µs to raise the line. The C64 must not see this echo of its own output as a pressed joystick: the CIA input of a line already contains the CIA's own output (`keyboard.vhd`), so the pin is only asked for what the device does. Per line:

* The line is masked in every clock cycle in which `pull(s)(k)` is `'0'`, and in the `G_GUARD` clock cycles that follow such a cycle. (A counter per line: loaded with `G_GUARD` while `pull(s)(k)` is `'0'`, counting down to 0 otherwise; masked means `pull(s)(k)` is `'0'` or the counter is not 0.)
* A register `held(s)(k)` (initial value `'1'`) takes `live(s)(k)` at every rising clock edge at which the line is not masked.
* `line(s)(k)` is `live(s)(k)` while the line is not masked and `held(s)(k)` while it is.

So `line(s)(k)` is what the device does, as far as the board can know it: the pin, two clock cycles old, and while the pin shows the board's own pull-down, the last value from before. `line(s)(k)` passes no register between the synchronizer and the port switcher.

`G_GUARD` is 96 clock cycles, three C64 cycles, 3.05 µs at the PAL clock and 2.93 µs at the NTSC clock. The fastest read of CIA 1 after a write that released a line is 125 clock cycles after the change of the CIA output at 1 MHz (`RESEARCH-board.md` section 10): by then the register has released the pin for 124 clock cycles, the mask has ended 28 clock cycles ago, and the pin has had 122 clock cycles (3.9 µs) to rise before the sample that the CIA takes. At 1 MHz the mask is therefore invisible to a program, and the core behaves like a machine whose CIA reads the pin. In turbo mode a read can follow after 61 clock cycles (3x and 4x) or after 93 (2x), both before the mask ends 97 clock cycles after the change of the CIA output; it then gets the value from before the pull-down, which is right for everything that did not change in the few microseconds between.

The first value that the C64 sees after the mask is the pin as it was `G_GUARD` minus 1 clock cycles after the clock edge that released it (3.0 µs at the PAL clock, 2.9 µs at the NTSC clock). A pin that reads high again by then never shows the board's own pull-down to the C64, at any speed of the CPU.

For a socket in C64 mode (`amiga_i(s)` is `'0'`) the five lines in front of the port switcher are `line(s)(0)` to `line(s)(4)`: up, down, left, right, fire.

### 4.3 A socket in Amiga mode

Nothing changes: up is the right button and down the middle button of the mouse, left and right are released, fire is the fire line of the socket behind its 1 ms debouncer with the right click of `doc/dev-input/SPEC.md` section 5.1 (`handle_rclick` keeps working on the debounced fire line in both modes), and the paddle values are the position of the mouse. The two debouncers of the fire lines stay; the eight debouncers of the direction lines have no reader any more and are removed.

### 4.4 Port switcher, on/off, paddles

Unchanged: the port switcher and the on/off switches work on the five lines of each socket as before, whatever their source. The four paddle outputs do not depend on any of the new logic.

## 5. Wiring: `framework.vhd`

The ten inputs `main_joy1_*_n_i` and `main_joy2_*_n_i` of the framework (the outputs of the core, per C64 port) are connected to `c64_pull_1_n_i` and `c64_pull_2_n_i` of `i_joy_debouncer` with up, down, left, right and fire at the bits 0 to 4, and `sock_pull_1_n_o` and `sock_pull_2_n_o` to the ten outputs `joy_1_*_n_o` and `joy_2_*_n_o` of the framework in the same order. The ten direct assignments from the inputs to the outputs are removed. The board files already connect `joy_1_*_n_o` to `fa_*_n_o` and `joy_2_*_n_o` to `fb_*_n_o` on R4, R5 and R6 and leave them open on R3.

## 6. What must not change

* **Amiga mode.** For a socket in Amiga mode, the five lines of the C64 port that it is connected to are identical, in every clock cycle, to those of `debouncer.vhd` of commit `8398d05`, in all combinations of the port switcher, the on/off switches, the settings of the other socket and the right click; its five outputs to the pins are `'1'` in every clock cycle that follows a clock edge at which the socket was in Amiga mode (the register of section 4.1: one clock cycle after the setting changed, and the setting changes while the menu has the ports switched off).
* **Paddles.** The four paddle outputs of `debouncer.vhd` are identical to those of commit `8398d05` in every clock cycle, in all modes.
* **Keyboard.** `cia1_pai_o`, `cia1_pbi_o`, `restore_n` and `freeze_n` of `keyboard.vhd` are identical to those of commit `8398d05`.
* **Firmware and menu.** No file of the Shell and no menu line changes.
* **Board files, constraints, project files.** Unchanged, and no source file is added.

## 7. Verification

Bench `CORE/vhdl/test/tb_joyports/` with a `run.sh` that ends with `RESULT: PASS`, a README, and mutants that have to fail. The existing benches that compile the changed files are adapted where the new behavior is their subject (`CORE/vhdl/test/tb_amiga_mouse/`: parts `ports`, `wiring` and `synth`; `doc/dev-input/issue266/`) and have to pass.

The conditioning alone (`debouncer.vhd`), with random and directed stimulus at the real clock frequency:

1. The identities of section 6 against the entity of commit `8398d05`, taken from git.
2. Outputs: in every clock cycle, a pin is pulled low exactly if, one clock cycle earlier, the bit of the C64 port that the socket is connected to was `'0'`, the socket was in C64 mode, that port was on and `reset_n` was `'1'`; this in all combinations of the port switcher, the Amiga settings and the on/off switches, and with changes of them at random clock cycles.
3. Inputs against a model written from section 4.2: the line that the C64 sees is the pin of two clock cycles ago while the line is not masked, and the last such value while it is; the mask covers exactly the cycles of section 4.2 (the first and the last masked cycle are checked, for `G_GUARD` at its default and at two other values).
4. No echo: with a pin model in which a line is low while the board pulls it and stays low for up to `G_GUARD` minus 3 clock cycles after the release, and with no device, the C64 never sees a line low. With a device that holds the line low, the C64 sees it low again at the first cycle that is not masked.
5. Power-up: all ten pin outputs are `'1'` and all ten lines to the C64 are `'1'` from the first clock cycle, with the pins high.

The chain from the CIA to the pins and back (`keyboard.vhd`, `debouncer.vhd` and the port part of the CIA with the strobes of `fpga64_sid_iec.vhd`, see `RESEARCH-board.md` section 10; the bench checks that the lines of `mos6526.v` and `fpga64_sid_iec.vhd` that it models are unchanged), driven by sequences of CIA accesses with the cycle counts of the real routines (`RESEARCH-devices.md`):

6. The guard of section 3: the ten outputs of `keyboard.vhd` are `'1'` from the first clock cycle until the CIA has shown all ten bits high, and the CIA bits from then on, in and out of reset. Resets of random length and phase that begin while the CIA holds zeros: through a reset of at least 32 clock cycles every pin that was low changes exactly once, to released, at the latest 66 clock cycles after the start of the reset (the output of the CIA and the register of `debouncer.vhd`), and stays released until the next write; a shorter reset that does not reach the CIA leaves the pins as they are.
7. A SNES pad as the Trap Them controller, read with the sequence of Joyride (`display-trapthem.s`): every button alone, all, none, and random patterns arrive as pressed, on both sockets and with the port switcher on, with a pin model whose released lines rise within 2 µs.
8. MultiJoy: the address on one C64 port, the joystick on the other, read four cycles after the write, eight joysticks with different states, released data lines rising within 2 µs; original and Protovision variant, port switcher off and on.
9. The keypad: the rows on the bits 0 to 3 of C64 port 1, the column on the fire line read as Joyride does; the paddle columns are checked as levels of the pins (the paddle path itself is not part of this change).
10. The handshake of the Protopad: the five lines low, the bits 0 to 2 released, read ten cycles later: low with a pad that holds them, high without.
11. The keyboard scan of the KERNAL with a joystick on C64 port 2, pressed, released and changing at random: every read of `$DC00` and `$DC01` returns what a machine without any delay would return, for reads at 1 MHz distance; the pins of the socket of C64 port 2 show the scan and those of the other socket stay released.
12. The case that the 1 ms filter would fail: the five lines of C64 port 2 held low for 5 ms, released, and read four cycles later with a released joystick: all released.

Wiring: the four board files and `framework.vhd` analyze and elaborate against the real entities; a static check that every output of the core reaches its bit of `c64_pull_*_n_i` and every bit of `sock_pull_*_n_o` its pin, that R3 leaves the outputs open and R4 to R6 connect them; `ghdl synth` of `debouncer.vhd` and `keyboard.vhd` without latch, with the flip-flop counts in the record.

Mutants, each of which the bench has to reject: an output taken from the other C64 port or from another bit; the port switcher applied to the inputs only or to the outputs only; a socket in Amiga mode or a port that is off still pulled low; the output not released in reset; the mask missing, one cycle too short at its start or at its end, per socket instead of per line; `held` not held; the input taken from behind the 1 ms debouncer; the guard of `keyboard.vhd` missing; the outputs of `keyboard.vhd` forced to `'1'` while `reset_i` is `'1'`; the polarity of an output inverted; a wire of `framework.vhd` exchanged.

## 8. What the Vivado build needs to show

* No new file, no new clock, no new constraint. The ten output pins `fa_*_n_o` and `fb_*_n_o` of R4 to R6 are driven by registers of the main clock instead of a constant; as before they have no output delay constraint.
* No latch and no critical warning for `debouncer.vhd`, `keyboard.vhd` and `framework.vhd`; no net without a driver in them.
* The twenty synchronizer flip-flops keep their `async_reg` attribute.
* Timing as in WIP-V6-A29; the logic shrinks slightly (eight debouncers with their counters go; twenty synchronizer flip-flops, ten counters of seven bits, twenty registers and the flag of `keyboard.vhd` come).

## 9. What only the hardware can show

The test steps are the section "Version WIP-V6-A30" of `tests/README.md`, kept to what a tester can do in a quarter of an hour: a SNES pad on the Trap Them adapter and the keypad in Joyride on R6; `tests/input-devices/joyecho.prg`, which counts on every board how often a released line still reads low 4 µs later; a line measured with a multimeter while `tests/input-devices/joylow.prg` holds it low; and a regression with ordinary joysticks and the keyboard on R3 and R6, because the 1 ms filter is gone on all boards.
