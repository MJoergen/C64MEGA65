# `tb_joyports`: the bi-directional joystick ports

Benches of [issue #98](https://github.com/MJoergen/C64MEGA65/issues/98). The C64 pulls a line of its control ports low while its CIA 1 bit is an output with a 0: `keyboard.vhd` delivers these ten bits (with a guard for power-up), and `debouncer.vhd` registers them into the open-drain drivers of R4 to R6. The way back from a socket goes through a synchronizer, and while the board pulls a line (and for `G_GUARD` = 96 clock cycles after the release) the C64 sees the value from before, so that it never reads the echo of its own pull-down. How it works: `doc/developers/keyboard-and-joysticks.md`.

## How to run

```
CORE/vhdl/test/tb_joyports/run.sh [cond|keyb|chain|wiring|synth|all]
                                  [--quick] [--keep] [--jobs N] [--no-mutants]
```

Needs GHDL 5.1.1 (`$GHDL`, or `ghdl` on the `PATH`), python3 and git. `--quick` runs one seed per part with shorter runs, `--no-mutants` leaves the mutants out, `--jobs N` sets the simulations in parallel (default 4, or `$JOBS`). With 6 jobs `all --quick` takes one to three minutes depending on the load of the machine, `all` somewhat longer (its two runs of the `kernal` part take the longest). The last line is `RESULT: PASS` or `RESULT: FAIL ...` with the names of the failed runs; `--keep` keeps one log per run.

The references `debouncer_ref` and `keyboard_ref` are the entities of the base commit `8398d05` (the last one before this change), taken from git and renamed by `run.sh`. `debouncer_ref` uses the current `debounce.vhd` and `amiga_mouse.vhd`, so `run.sh` fails if their code differs from `8398d05` (changes of whole comment lines do not count).

## What the parts cover

* Before the build: the CIA of the core is Verilog, so `tb_cia_model.vhd` models its ports, and `tb_chain.vhd` copies the connections of `main.vhd`. Every copied or translated line is marked (`--SRC <file>|<line>`, `VERBATIM-BEGIN`/`END`), and `run.sh` fails if it cannot find one of them in its source. `romcheck.py` checks the KERNAL model of `tb_chain.vhd` against the ROM (below).
* `cond` (`tb_cond.vhd`): `debouncer.vhd` alone, in every clock cycle against `debouncer_ref` and against a model written from the rules. Parts: `identity` (Amiga mode and paddles unchanged), `outputs` (the pins one clock cycle after the bits, all settings), `inputs` (random pulls and pins), `edges` (the first and the last masked cycle for `G_GUARD` 96, 1 and 150), `echo` (pin models that rise slowly: no echo, and a control run that must see one), `powerup`.
* `keyb` (`tb_keyboard.vhd`): `keyboard.vhd` alone: the power-up guard of the ten outputs, and all other outputs equal to `keyboard_ref`.
* `chain` (`tb_chain.vhd`): the CIA model, `keyboard.vhd`, `debouncer.vhd`, ten pin models (`tb_pin.vhd`) and device models, driven by the bus cycles of real routines. `keyboard_ref`, fed with the devices directly, is the machine without any delay that the reads are compared with. Parts: `guard` (power-up and 256 resets of every length and phase), `snes` (SNES pad on the Trap Them adapter), `multijoy`, `keypad` (Atari CX21), `protopad`, `kernal` (the keyboard scan of the KERNAL with a joystick on port 2), `filter` (the case that a 1 ms filter gets wrong), `timing` (from a write of the CIA to the next read, PAL and NTSC).
* `wiring` (`wiring.py`): the board files analyze and elaborate, a differential analysis against `8398d05`, and the static path of the ten outputs from `keyboard.vhd` to the pins (R3 leaves them open).
* `synth`: `ghdl synth` of `debouncer` and `keyboard` and of their base versions: no latch, and the expected difference in flip-flops.

## Models

* The access sequences of Joyride (release 1.8) come from its sources, with the cycle counts of the 6502.
* The interrupt of the KERNAL is translated from the ROM of the core (`CORE/C64_MiSTerMEGA65/rtl/roms/std_C64.mif`), one statement per instruction with a marker `--ROM $<address> <bytes>`. `romcheck.py static` checks bytes, cycles, flow and operands against the ROM, `selftest` proves that it finds ten planted errors, and `trace` checks the instructions that the part `kernal` executed.
* The Protopad follows its Developer Guide; its real reaction times are not published.
* A released line rises within a time drawn anew for every release. The budget from the release to the sample of a read 4 cycles after the write is 122 clock cycles. MultiJoy gets 1 us for its address lines (TTL inputs) and 2 us for the data lines.

## Mutants

`mutants.py` holds the mutants of `debouncer.vhd`, `keyboard.vhd` and of the KERNAL model, each with the bench run that has to reject it. `held_initially_low` is equivalent (the comment in `mutants.py` explains why), and the `starved_*` runs are too short on purpose: their coverage checks must fail. `wiring.py` holds the mutants of the wiring and one equivalent change (`G_GUARD => 96` in `framework.vhd`) that has to pass.

## What it does not cover

Vivado synthesis and timing, the electrical behavior of the board (rise times are a model), devices with push-pull outputs, and the CPU in turbo mode apart from the `timing` part.
