# Amiga mouse benches (issues #190 and #193)

`M2M/vhdl/amiga_mouse.vhd` turns the Amiga mouse of one joystick socket into a Commodore 1351 in proportional mode: a synchronizer and a glitch filter per line, a quadrature decoder per axis, a backlog with a rate limiter, the position as POT values, and the right and middle button derived from the measured paddle values. `M2M/vhdl/debouncer.vhd` conditions both joystick ports: two Amiga mice, the right click with the MEGA key (which `m2m_keyb.vhd` delivers), the lines of a socket in C64 mode, the port switcher and the on/off switches. The settings "Amiga", "MEGA+left = right" and "Atari CX30" travel from `MEGA65_Core` through the board files and `framework.vhd`, and the paddle values cross from the QNICE clock to the core clock through `cdc_stable`. How it works: `doc/developers/keyboard-and-joysticks.md`.

## How to run

```
CORE/vhdl/test/tb_amiga_mouse/run.sh [decoder|buttons|ports|keyb|wiring|synth|all]
                                     [--keep] [--jobs N] [--no-mutants]
```

Needs GHDL 5.1.1 (`/usr/local/bin/ghdl` or `$GHDL`), python3 and git. `--jobs N` sets the simulations in parallel (default 4, or `$JOBS`), `--no-mutants` skips the mutants, `--keep` keeps one log per simulation. `all` takes about 39 minutes at 3 jobs, most of it for building the mutants; `ports` alone about 17 minutes at 6 jobs; `decoder`, `buttons`, `keyb` and `wiring` a few minutes each. The runner ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`.

## What the parts cover

* `decoder` (`tb_amiga_mouse.vhd`, parts `dir`, `double`, `pulse`, `model`, `rate_follow`, `rate_sat`, `rate_tick`, `driver`, `powerup`, `enable`, `times`): `amiga_mouse` alone, seen only through its ports, at the PAL and the NTSC clock. A mouse model with speed profiles, phases of 60 to 120 degrees between the lines, chatter and slow edges; a checker per axis that follows the true position; the movement routine of the 1351 manual, called once per frame, which must never lose or invent a unit. The POT value has full units only (two counts), so the bench checks it against `64 + position` with bit 0 cleared.
* `buttons` (parts `buttons`, `defaults`): the right and the middle button on the paddle pins. Below 128 is released, 192 and above is pressed, a button counts only after its pin was seen pulled up, a change is confirmed after 10 ticks, and a press that never ends is released after the stuck time (5 s).
* `ports` (`tb_amiga_ports.vhd`, parts `identity`, `modes`, `rule`, `directed`): `debouncer.vhd` against `debouncer_prev` (commit `756677a`, before the right click), against `debouncer_ref` (commit `6845596`, before the mice) as the debounced lines of each socket, and against models written from the rules: a socket in C64 mode with its pin outputs and mask (issue #98), and the right click. `rule` changes the key and the settings in the clock cycles around every edge of the debounced fire line, `directed` walks the cases one by one.
* `keyb` (`tb_amiga_keyb.vhd`, runs `keyb`, `keyb_start`, `keyb_e2e`): the MEGA key output of `m2m_keyb` with a copy of the keyboard model of `../tb_capslock`. All other outputs equal those of commit `756677a`; a press reaches `mega_key_n_o` within 1.6 ms, a release within 2.7 ms; end to end with the real `debouncer` a MEGA key + left click is a right click.
* `wiring`: `wiring.py` (GHDL and static checks of the settings, the crossings and the project files against `6845596`), `tb_amiga_cdc.vhd` (the paddle values through `cdc_stable` between two unrelated clocks: never a torn value, while a plain two flip-flop synchronizer must show torn values), `tb_amiga_flip.vhd.in` (`run.sh` copies `correct_and_flip_paddles` out of `qnice_wrapper.vhd`: inversion and port switcher of the paddle values).
* `synth`: `ghdl synth` without a latch; flip-flop counts of `amiga_mouse` (141), `debouncer` and `m2m_keyb` compared with `756677a`. `keyb_synth_stubs.vhd` stands in for the sub-entities of `m2m_keyb`, which `ghdl synth` does not take.

## Mutants

`mutants.py` holds the mutants of `amiga_mouse.vhd`, `debouncer.vhd`, `cdc_stable.vhd`, `qnice_wrapper.vhd` and `m2m_keyb.vhd`, each with the bench run that has to reject it; `wiring.py` the mutants of the wiring. Two are expected to survive, with the reason next to them in `mutants.py`: `one_synchronizer_stage` (no simulation sees metastability) and `rc_amiga_missing_in_r` (equivalent). The job `mutant_rule_starved` runs `rule` with too few episodes and must fail its coverage check.

## What it does not cover

Metastability and the real electrical behavior of mice and adapters, Vivado synthesis and timing. The paddle measurement itself is in `../tb_paddles`.
