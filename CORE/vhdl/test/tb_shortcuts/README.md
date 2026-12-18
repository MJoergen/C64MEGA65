# tb_shortcuts: the keyboard shortcuts in VHDL

Tests the VHDL side of the keyboard shortcuts F9 to F14 ([issue #142](https://github.com/MJoergen/C64MEGA65/issues/142)): F10, F12 and F14 are Shift+F9, Shift+F11 and Shift+F13. `m2m_keyb.vhd` reports F9, F11, F13 and Shift to the Shell, `keyboard.vhd` handles the action Freeze itself, `main.vhd` passes the freezer key only to simulated cartridges with a freeze button, and `mega65.vhd` decodes the menu bits. Background: `doc/developers/keyboard-and-joysticks.md`, section "Special keys", and `doc/developers/menu.md`, section "Keyboard shortcuts run the menu invisibly".

```
CORE/vhdl/test/tb_shortcuts/run.sh [keyb|qnice|decode|wiring|all] [--keep]
```

About a minute. Ends with `RESULT: PASS` or `RESULT: FAIL ...`. Needs GHDL 5.1.1, python3 and git.

* `keyb`: `tb_shortcuts_keyb.vhd` plays the key scan of M2M (one key per clock cycle) and a CIA that scans the matrix in both directions, around the real `keyboard.vhd`. Shift is sampled when the function key goes down and decides between F9 and F10 for the whole press, with left and right Shift; two shortcut keys at once; the physical Shift keys are hidden from the CIA while F9, F11 or F13 is held, the Shift that cursor up and cursor left add is not; no Freeze when no key is set to Freeze; the autostart still types its first key.
* `qnice`: `tb_shortcuts_qnice.vhd` drives the real chain `m2m_keyb`, `mega65kbd_to_matrix`, `matrix_to_keynum` with the behavioral MEGA65 keyboard of `../tb_capslock/tb_capslock_keyb.vhd` and checks all 16 QNICE key bits after every step, also while the core is decoupled from the keyboard.
* `decode`: `run.sh` copies the volume decoder and the freezer key bits of `mega65.vhd` and the cartridge gate of `main.vhd` into `tb_shortcuts_decode.vhd.in`. The volume decoder is a register that holds its value while no item of its radio group is set, because the Shell writes the menu bits one at a time: all 420 transitions between two of the 21 items, torn both ways, may only show the old or the new value, and a timing check pins the decoder to one register on the rising clock edge. Also all picker and item combinations of the freezer keys, and the cartridge gate for the ids 0 to 300 and `0xFFFF`.
* `wiring`: a GHDL analysis of `main.vhd`, `mega65.vhd`, `keyboard.vhd` and `m2m_keyb.vhd` against the base commit `1470473` (the last one before the shortcuts) must show no new diagnostic, once with identical libraries and once with the entity declarations of the sub-entities, so that the port maps are checked (only the SystemVerilog `iec_drive` stays open).
* `all` (default): everything. Each part also runs broken copies of the RTL that have to fail.

Not covered: the actions that the Shell carries out (`M2M/rom/tests/shortcuts_test.py`) and the keyboard of the hardware.
