# tb_drive_reset: which reset unmounts the disk images

Tests how `main.vhd` tells `vdrives.vhd` that a reset is a hard reset ([issue #275](https://github.com/MJoergen/C64MEGA65/issues/275)). A hard reset unmounts every disk image and clears the dirty flags, also for a drive whose "Unmount on reset" is off. Loading a `.prg` is a hard reset for the C64, but for the drives it is an ordinary reset: `drive_hard_reset_proc` remembers whether `drive_hard_reset_i` (the long press of the reset button and the start of the clocks, not the PRG loader) took part in the current hard reset, and only then `reset_hard_core_i` of `vdrives_inst` is high. Background: `doc/developers/drives.md`, section "Drive modes and resets", and `doc/developers/clocks-and-resets.md`.

```
CORE/vhdl/test/tb_drive_reset/run.sh [quick|rule|directed|random|wiring|all] [--keep]
python3 CORE/vhdl/test/tb_drive_reset/mutants.py [--keep] [name ...]
```

`all` takes about 40 seconds with `JOBS=3` on an idle machine and about 90 seconds under load, `quick` about 30 seconds, the mutants about four minutes (`JOBS=3 RUN_JOBS=2`). Ends with `RESULT: PASS` or `RESULT: FAIL ...`. Needs nvc 1.21 (`NVC`), GHDL 5.1.1 (`GHDL`, for the wiring), python3 and git.

## What is real

`gen_tb.py` builds the units under test from `CORE/vhdl/main.vhd` at every run: the declarations of the signals they use, the assignment of `prevent_reset`, `hard_reset_proc`, `drive_hard_reset_proc`, `combined_reset_proc`, `iec_drv_reset_gen` and the whole instance `vdrives_inst`, all as they are in the file. It does this twice, once with the working tree and once with the base commit `70db9bcd` (the last one before the fix, `reset_hard_core_i => not hard_reset_n`), so that both versions run side by side with the same stimuli. `vdrives.vhd` is the real file with one change: GHDL and nvc refuse the port map of `i_cdc_q2m_img_mounted` (formals sliced by the generic), so `gen_tb.py --vdrives` replaces its six associations by one vector with the same bits. The Xilinx CDC macros are the plain two flip-flop chains of `common/stubs/xpm_vcomponents.vhd`.

The bench plays everything around it: the reset sources (the long press, the PRG loader with its 51 QNICE cycles and the synchronizer of `mega65.vhd`, soft resets, the mode reset, the EF3 reset, `/RESET` of a cartridge), the Shell on the QNICE bus of `vdrives` (mount and unmount as `vdrives.asm` does it, the acknowledge of read and write requests, the write-back as `FLUSH_CACHE` does it) and the requests of the drives. The clocks are 31.53 MHz (PAL) and 50 MHz.

## What is checked

* `rule` (`tb_reset_rule.vhd`, without `vdrives`, random unsaved data): in every cycle, `hard_reset_n`, `reset_core_int_n`, `reset_core_n`, `prevent_reset`, the hard reset counter and the inputs `reset_core_i` and `unmount_on_reset_i` of `vdrives` are those of the base commit; a sampled `reset_hard_i` resets the C64 and opens the hard reset window, also with unsaved data; `reset_hard_core_i` is high exactly while `hard_reset_n` is low and `drive_hard_reset_i` was sampled high at an edge of this low phase; in a window that the reset button opened it equals `not hard_reset_n`. The stimuli are aimed at the last two cycles of a window (hard reset counter at 0 and 1) and at the first cycles after it as well. The QNICE clock of these units is tied to `'0'`, so a piece that runs on another clock than `clk_main_i` fails here (the faster QNICE clock of `tb_drive_reset` would hide it). Coverage counters fail a run in which one of these did not happen: three windows of the button; one each of: a window of the PRG loader alone with unsaved data and one without, the PRG loader inside a window of the button and in its last cycle, the button inside a window of the PRG loader, the PRG loader and the button right after a window, the power-on window (in the runs with the long press at power-on).
* `directed` (`tb_drive_reset.vhd`, the real `vdrives`):
  * the PRG loader alone, for the four combinations of "Unmount on reset" of two drives times the four combinations of unsaved data (drive 0 waiting for its write-back, drive 1 in the middle of it): the C64 is reset for the length of the pulse also with unsaved data; `reset_hard_core_i` stays low; a drive whose switch is off stays mounted in every cycle (also the register that the Shell reads), gets no strobe, keeps its dirty flag, its write-back state and its delay, and finishes its write-back afterwards; a drive whose switch is on is unmounted, gets the unmount strobe with size 0 for eight cycles and loses its write-back state. The base commit unmounts both (a control that the bench sees the difference).
  * for clean drives a soft reset and the PRG loader leave the same registers and strobes;
  * the PRG loader inside a long press, in the window after it, in the last cycle of the window (the edge that sees the hard reset counter at 0 while `hard_reset_n` is still low), in the cycle before it, and in the first cycle after the window (when `drive_hard_reset` is still high), and a long press inside the window of the PRG loader: equal to the base commit where the button takes part, the drives kept where it does not;
  * a write request that is pending at the reset: the PRG loader leaves the same state as a soft reset;
  * power-on with the long press high from the first cycle.
* `random` (`tb_drive_reset.vhd`): resets of all kinds in which the reset button takes part (the PRG loader only inside its windows), random Shell work and drive requests, three seeds. The working tree and the base commit agree in every port and every register of `vdrives` (through external names) on both edges of both clocks.
* `wiring`: in `mega65.vhd` the port map of `i_main` connects `reset_soft_i`, `reset_hard_i` and `drive_hard_reset_i` as intended (text), and a GHDL analysis of `mega65.vhd` against the real entity of `main` shows no diagnostic that the base commit does not show.

`mutants.py` breaks `drive_hard_reset_proc`, the actual of `reset_hard_core_i`, the reset logic around them and the wiring in `mega65.vhd`, and runs `run.sh quick` against each broken copy in a temporary folder (removed afterwards unless `--keep`); every mutant has to fail. One mutant is equivalent and listed as such: the power-on value of `drive_hard_reset` is never visible, because `hard_reset_n` powers on as `'1'` and the first clock edge overwrites the register.

## Not covered

The drives themselves (`iec_drive.sv` and below) are not simulated: the bench stops at the reset of each drive (`iec_drives_reset`) and at the strobe of `img_mounted`. The QNICE firmware is not part of it (its part of issue #275 has firmware tests). The CDC macros are behavioral models without the skew of real flip-flops.
