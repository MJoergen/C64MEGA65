# Bench: the Action Replay V6.0 with its ROM on the real RTL (issue #69)

The Action Replay V6.0 (`.crt` type 1) as a simulated cartridge: its start menu, F7 ("INSTALL FASTLOAD"), `LOAD"*",8,1` with the fastloader, the freezer, the Restore key. Issue #69: with the RAM of the cartridge switched on, `$DF00-$DFFF` is the last page of that RAM, the same bytes as `$9F00-$9FFF`; the fastloader writes a byte through `$DFB9` and executes it at `$9FB9`, and a Restore must not lock the cartridge. Without these, `LOAD"*",8,1` ends in the freezer menu.

```
AR_CRT=<path>/Action_Replay_V6.0_6.0_1989_PAL.crt CORE/vhdl/test/tb_actionreplay/run.sh [quick|all|negative|<scenario> ...]
```

`quick` runs scenario `load` (1 simulation), `all` every scenario (6 simulations), `negative` the negative controls (2 simulations, see below). The last line is `RESULT: PASS` or `RESULT: FAIL ...`; the exit status is 0 only on PASS. Environment: `AR_CRT` (required), `MAIN_VHD`, `CART_VHD`, `WRAPPER_VHD` (the files under test, default: this tree), `NEG_MAIN_VHD`, `NEG_CART_VHD` (default: the files of commit `308b945a`, before the fix), `VICE_DE00` (the reference of check E, default `vice_de00_nodrive.txt` of this folder), `JOBS` (parallel simulations, default 2), `SIM` (`nvc`, the default if found, or `ghdl`), `KEEP=1`, `BUILD`. Requirements: nvc 1.21 or GHDL 5.1.1, python3.

The cartridge image
-------------------

`AR_CRT` names `Action_Replay_V6.0_6.0_1989_PAL.crt` (32896 bytes, sha256 `dffd3d3eea4f91e054671953fcc5bbb42cf9480b8b67fbf28221368db33e6618`) from the archive `Action_Replay_binaries_rr.c64.org_2022-08.rar` on https://rr.pokefinder.org/wiki/Action_Replay. It is copyrighted and not in the repository; `run.sh` warns if the file has another hash.

What the bench is
-----------------

Real RTL: `fpga64_sid_iec.vhd` (the CPU `cpu_6510.vhd` with T65, the PLA and the ROMs of `fpga64_buslogic.vhd` with the standard KERNAL and BASIC, the VIC-II; PAL), `cartridge.vhd`, `sw_cartridge_wrapper.vhd` with everything in it (CSR, clock domain crossings, parser, bank cacher, bank cache RAMs with the DMA hold of a bank fill, `cartridge_ram`, `iof_ram`, `ioe_ram`), and from `main.vhd`, spliced verbatim by `gen_tb.py`: `hard_reset_proc` to `c64_ram_we_o` (the reset logic and `cpu_data_in_proc`), `cart_soft_reset`, `fpga64_sid_iec_inst`, the Expansion Port logic to the end of `handle_cores_expansion_port_signals_proc`, and the whole section "Simulated Cartridge" (`cartridge_inst` and the write enables after it). The declarations come from `main.vhd` itself by following the identifiers, so a change there needs no change of the bench. Expansion port mode "Simulate cartridge", no REU, no RR-Net. `gen_tb.py` changes the copies in the build directory only: power-up `'0'` for registers without an initial value, the two GHDL workarounds of `tb_ef3reset`, no color lookup (`fpga64_rgbcolor` does not analyze in GHDL), read-only probes, and in `avm_arbit.vhd` its unread statistics counters widened (they leave their range after 2 s of simulated time).

Models: the CIAs (`tb_ar_models.vhd`, a translation of `mos6526.v` with the same register timing: ports, both timers, time of day, FLAG, interrupt control; the serial port is a plain register) and a SID stub, both bound to the unchanged components of `fpga64_sid_iec.vhd`; the keyboard matrix between the ports of CIA 1 (decode table from the KERNAL at `$EB81`); the C64 RAM (`CORE/ram_init.hex`); the HyperRAM (8 clocks latency, one word per clock at 100 MHz); the QNICE bus, which loads the `.crt` like the Shell (as `tb_crt_eject`). The freeze key and Restore drive `freeze_key_n` and `restore_key_n` of `main.vhd`. Keys go through the matrix and the KERNAL's own scan in the timer interrupt (a key is held until the next scan is done, then released until the scan after it); the cartridge relies on that: in Ultimax mode its IRQ vector leads into the freezer. No IEC device: with a correct cartridge, `LOAD"*",8,1` ends with `?DEVICE NOT PRESENT  ERROR`.

Every scenario starts like the board when the user loads the `.crt` in the menu: power-on, BASIC starts, QNICE loads the `.crt` and the wrapper resets the C64 after the parse.

Scenarios and checks
--------------------

* `boot`: BOOT, without a `.crt` BASIC starts (`38911 BASIC BYTES FREE`, `READY.`).
* `load`: A, the start menu (`F7 - INSTALL FASTLOAD`); B, F7 gives BASIC with `FASTLOAD V6.0` and `READY.`; C, `LOAD"*",8,1` + RETURN gives `SEARCHING FOR *`, `?DEVICE NOT PRESENT  ERROR` and `READY.` below it (with the freezer menu on the screen instead, C fails with "the bug of issue #69"); E, the 408 writes to `$DE00-$DEFF` (value and address of the instruction) from the start of the cartridge to that `READY.` equal those that VICE 3.10 recorded for the same steps (`vice_de00_nodrive.txt`; groups that repeat are compared collapsed, the exact comparison is printed).
* `freeze`: A, B; D1, the freeze key draws the complete freezer menu; D2, F3 (RESTART) brings back the screen of before; D3, BASIC takes input (`?6*7` prints `42`); D4a, D4b, a second freeze and F3; D5, Restore alone does not enter the freezer.
* `monitor`: A, B, M1 (freeze key); M2, M opens the monitor (its register line `ADDR AR XR YR SP 01 NV-BDIZC`). The screen after X and RETURN is printed, not judged.
* `reset`: A; R, F3 (NORMAL RESET) in the start menu gives plain BASIC without the fastload line.
* `restore`: A, B; F1a, Restore alone does not enter the freezer; F1, then `LOAD"*",8,1` as in C; F2, the freeze key still works.

`negative` runs `load` with the `main.vhd` of before the fix (C must fail with the freezer menu on the screen) and `restore` with the `cartridge.vhd` of before the fix (F1 or F2 must fail); it PASSES when both fail like that.

Every checkpoint prints the screen (`SCREEN` lines). The build directory has, per scenario, `trace_<scenario>.txt` (every CPU access to `$DExx`, `$DFxx`, every write to `$8000-$9FFF`, with cycle, instruction address and value; marks at the steps; access counts per value of `$DE00`). The log has `EVID` lines (the cartridge signals of `main.vhd` at every access to `$DFB9`, `$9FB8`, `$9FB9`) and `AFRZ` lines (every change of `allow_freeze` and `nmi_o` of `cartridge_inst`).

Not covered: no disk drive is on the bus, so the bench ends every `LOAD` before the first byte; a complete `LOAD` from a drive is covered by the replay bench in `doc/dev-actionreplay/tools/`.

Wall times
----------

On an Apple M5 Max with nvc 1.21 and an otherwise idle machine: `quick` 6 min; `all` 15 min with `JOBS=6` (reset 3 min, load 6, monitor 9, boot 10, restore 11, freeze 15). `negative` 17 min with `JOBS=2`. With the machine loaded by other simulations everything took up to 2.5 times as long. A simulation needs about 0.25 s of CPU time per simulated millisecond with nvc, GHDL about a quarter more.
