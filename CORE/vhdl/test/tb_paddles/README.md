# Paddle measurement benches (issue #193)

`M2M/vhdl/controllers/M65/mouse_input.vhdl` measures the four paddle pins of the two joystick sockets in the QNICE clock domain (50 MHz, one tick is 1 us). The comparator outputs pass a synchronizer of two flip-flops. A measuring cycle starts with a discharge of 256 ticks. A socket in C64 mode counts the ticks 258 to 512 in which its pin reads `'0'`. A socket in Atari mode (the 1 MOhm potentiometers of the Atari CX30) counts the ticks 258 to 767 and delivers half the count. While one socket is in Atari mode, a cycle has 769 instead of 514 ticks. The modes are latched at the end of a cycle. Background: `doc/developers/keyboard-and-joysticks.md`.

## How to run

```
CORE/vhdl/test/tb_paddles/run.sh [identity|atari|mixed|modes|powerup|synth|mutants|all] [--keep]
```

Needs GHDL (`/usr/local/bin/ghdl` or `$GHDL`), python3 and git. `all` takes about 9 minutes, with at most two simulations at a time. The runner ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`.

## How the bench works

The reference is `mouse_input.vhdl` of the base commit `6845596` (before the Atari mode), with its entity renamed and two flip-flops in front of it. `tb_paddles_board.vhd` models the board for each pin: the comparator reads `'0'` during the discharge and until the charge time has passed. It also models a 1351, chatter around the crossing, signals that fall back to `'0'`, and noise. The stimulus of a pin is a function of the part, the seed, the pin and the number of the cycle (`get_stim` in `tb_paddles_pkg.vhd`), so the DUT and the reference get the same stimulus although their cycles have different lengths.

The checker sees only the ports. An observer samples each pin where the synchronizer of the DUT samples it and counts the `'0'` samples; the result has to equal that count (Atari: half of it). For a pin that charges once after the time t, the result also has to follow the formula, which is easy to check by hand:

```
C64 mode:    min(255, max(0, floor((t + 40 ns) / 1 us) - 1))
Atari mode:  floor(min(510, max(0, floor((t + 40 ns) / 1 us) - 1)) / 2)
never charging: 255 in both modes; a 1351 at position p: 63 + 2 x p in C64 mode
```

## What the parts cover

* `identity`: both sockets in C64 mode, every output of the DUT equal to that of the reference at every change, 2000 cycles with random signals of every kind, random joystick inputs and short pulses on the mode inputs, then 100 cycles with random Amiga inputs.
* `atari`: both sockets in Atari mode: non-monotonic signals, charge times from 0 to 600 us around every sampling point, the saturation to the nanosecond, a pin tied to +5 V. Every result from 0 to 255 has to appear.
* `mixed`: one socket in each mode. The C64 socket has to deliver what the reference delivers, although the DUT runs long cycles.
* `modes`: random changes of the mode inputs, some aimed at the clock edges around the ends of the cycles.
* `powerup`: the first cycles with each combination of modes from the first clock cycle on.
* `synth`: `ghdl --synth` without a latch, `async_reg` on both synchronizer stages, and the flip-flop count.
* `mutants`: 23 mutants of `mouse_input.vhdl`, listed with their description in `mutant_def` of `run.sh`, each with the runs that all have to fail. A mutant whose text cannot be found or that does not build fails the suite.

## What it does not cover

The way of the paddle values behind `mouse_input.vhdl` (inversion and port switcher in `qnice_wrapper.vhd`, `cdc_stable`, `debouncer.vhd`, `fpga64_sid_iec.vhd`): `../tb_amiga_mouse` has a part of it. The analog circuit of the board is only a model. GHDL 5.1.1 cannot read internal signals through VHDL-2008 external names, so the bench looks at the ports only.
