# tb_hdmi_raw_menu

Truth table of the two decoders in `CORE/vhdl/mega65.vhd` that turn the menu `HDMI Frame Sync` (`Off`, `Flicker-free`, `Raw`, one radio group per machine mode) into hardware signals ([issue #184](https://github.com/MJoergen/C64MEGA65/issues/184)):

* `main_hdmi_ff` (core clock domain): `Flicker-free` of the active machine mode and not its `Raw`. It switches `hr_core_speed` to the flicker-free clock.
* `qnice_video_mode_o` (QNICE clock domain): with `Raw` of the active machine mode the raw twin of the selected display mode, otherwise the standard one.

Background: `doc/developers/hdmi-frame-sync.md`, section "Raw: the HDMI picture follows the C64".

```
CORE/vhdl/test/tb_hdmi_raw_menu/run.sh [table|mutants|all] [--keep]
```

About 20 seconds. Ends with `RESULT: PASS` or `RESULT: FAIL ...`. Needs GHDL 5.1.1 (or `GHDL`), python3 and git. `--keep` keeps the build directory and prints its path.

* `table`: `run.sh` copies the constants and the decoders out of `mega65.vhd` of the working tree and of the base commit `669e75d` (the last one before the Frame Sync radio groups) into `tb_hdmi_raw_menu.vhd.in`. The bench addresses the menu with the flat indices of the golden model `M2M/rom/tests/menu_test.py`, so a constant that points to the wrong line fails. It applies every combination of the 13 menu bits involved (machine mode, six display modes, six Frame Sync items), with all other bits at `'0'` and at `'1'`. Without `Raw` both outputs have to equal the base commit, with `Raw` of the active machine mode the raw twin, with `Raw` of the other machine mode again the base commit. A second pass feeds the other clock domain a different combination, so a decoder that reads the wrong domain fails.
* `mutants`: eleven broken decoders and constants that the table has to reject.
* `all` (default): both.

`VIDEO_MODES_PKG` can name another `video_modes_pkg.vhd`. The bench does not test how the Shell writes the bits; `M2M/rom/tests/menu_test.py` does.
