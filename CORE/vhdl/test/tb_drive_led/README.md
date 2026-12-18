# tb_drive_led: the drive LED and the error blink of the 1581

Tests how the drive LED shows the error blink of a 1581 ([issue #257](https://github.com/MJoergen/C64MEGA65/issues/257)). The DOS of a 1581 toggles its power LED every 100 ms while an error is pending; `CORE/vhdl/c1581_error_led.vhd` detects the toggling, and `main.vhd` ORs the result into the drive LED. Background: `doc/developers/drives.md`, section "The drive LED".

```
CORE/vhdl/test/tb_drive_led/run.sh [detect|wiring|all] [--keep]
```

One to two minutes. Ends with `RESULT: PASS` or `RESULT: FAIL ...`. Needs GHDL 5.1.1, python3 and git.

* `detect`: `tb_c1581_error_led.vhd` runs the real detector with the window scaled to 200 clock cycles and a blink of 100 cycles per phase (the real ratio). A steady LED, one edge, two edges of a short reset and slow changes are no blink; the third toggle starts the blink, whatever the level; the output shows lit and dark phases without a gap; after the toggling stops the output goes off, at the latest when the window ends. Six broken copies of the detector have to fail.
* `wiring`, four parts:
  * `run.sh` copies the assignments `drive_led_col_o`, `drive_led_o` and `img_drive_busy` out of `main.vhd` into `tb_drive_led_wiring.vhd.in` and checks all 256 combinations of two drives (activity, error blink, unsaved data, internal drive). The error blink must not reach `img_drive_busy`.
  * It copies the generate block `drive_err_led_gen` into `tb_drive_led_inst.vhd.in` and runs it in real time at the fastest core clock (32.79 MHz, the shortest window): the blink of a drive appears in its own bit only, and the output is off 250 ms after the last toggle. The bench declares only the signals that the block may use, so a block that takes another clock or source does not analyze.
  * A text check that the port map of `iec_drive` connects `led` and `pwr_led`.
  * A GHDL analysis of the whole `main.vhd`, against the base commit `f9f3ca1` (the last one before the error blink), must not show a new diagnostic.
  * Each part has broken copies that have to fail.
* `all` (default): both.

Not covered: that `pwr_led` follows CIA PA5 of the right drive inside the SystemVerilog files (`c1581_drv.sv`, `c1581_multi.sv`, `iec_drive.sv`, three assignments to read) and the LED on the hardware.
