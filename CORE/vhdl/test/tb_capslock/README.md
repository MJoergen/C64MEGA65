# Caps Lock turbo benches (issue #261)

While Caps Lock is on (its LED lights up), the C64 runs in `Smart` mode at `4x`, whatever the turbo setting of the menu says. The MEGA65 keyboard toggles Caps Lock by itself and sends its state on its serial link. `M2M/vhdl/m2m_keyb.vhd` filters it and passes it on as `capslock_n_o`, also while the Shell has the keyboard decoupled from the core. Through `framework.vhd` and the board top files it reaches `main_kb_capslock_n_i` of `mega65.vhd`, where the turbo decode applies it. Background: `doc/developers/turbo.md` and `doc/developers/keyboard-and-joysticks.md`.

## How to run

```
CORE/vhdl/test/tb_capslock/run.sh [keyb|decode|wiring|all] [--keep]
```

Needs GHDL (`/usr/local/bin/ghdl` or `$GHDL`), python3 and git. About 30 seconds. The runner ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`. `--keep` keeps the build directory.

## What the parts cover

* `keyb` (`tb_capslock_keyb.vhd`): the real chain `m2m_keyb` -> `mega65kbd_to_matrix` -> `matrix_to_keynum` at the PAL core clock, fed by a behavioral MEGA65 keyboard that answers the serial scan (bit 72 is Caps Lock). A calibration step proves that the model is aligned with the sampling. Checks: Caps Lock on and off reach `capslock_n_o` 4.0 to 4.5 ms later (filter plus at most one keyboard frame); with the keyboard decoupled (`enable_core_i = '0'`, menu open) `capslock_n_o` still follows while no key reaches the core; a Caps Lock bit inverted for 1 or 8 frames does not get through the filter; the key scan still reports key 72. Run twice: Caps Lock off and on at power-on. Two mutants of `m2m_keyb.vhd` must fail: Caps Lock gated by the decoupling, and no filter.
* `decode` (`tb_capslock_decode.vhd.in`): `run.sh` copies the `C_MENU_TURBO_*` constants and the turbo decode out of `mega65.vhd` into the template. All 3 x 3 x 2 combinations of mode, speed and Caps Lock, with all other menu bits at `'0'` and at `'1'`. Two mutants must fail: Caps Lock without clearing the `C128` bit, and without forcing `4x`.
* `wiring`: GHDL analysis and elaboration of the four `top_mega65-r*.vhd` against the real entity declarations of `framework` and `MEGA65_Core`, and a differential analysis of `framework.vhd` and `mega65.vhd` against the base commit `522e5fc`, with the XPM stub library of `CORE/vhdl/test/common/stubs`: no new diagnostic is allowed, and every XPM instance of the base commit (label and macro) must still be there. Four mutants must be caught: an unconnected `main_kb_capslock_n_i`, a wrong formal in the port map of `m2m_keyb`, and the XPM instances `i_sys2main` and `i_main2qnice` deleted from `framework.vhd`.

## What it does not cover

The turbo engine itself (`../tb_turbo`), and the keyboard of a real MEGA65: the model sends what the protocol describes, the timing of a real keyboard may differ.
