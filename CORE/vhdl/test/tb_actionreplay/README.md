# Bench: the Action Replay V6.0 with its ROM on the real RTL (issue #69)

The Action Replay V6.0 (`.crt` type 1) as a simulated cartridge: its start menu, F7 ("INSTALL FASTLOAD"), `LOAD"*",8,1` with the fastloader, the freezer, the Restore key. The cartridge decodes its 8 kB of RAM itself: while the RAM is on, `$DF00-$DFFF` is its last page, the same bytes as `$9F00-$9FFF`. The fastloader writes a byte through `$DFB9` and executes it at `$9FB9`; if that window is missing, `LOAD"*",8,1` ends in the freezer menu. And a press of Restore must not lock the cartridge. Background: `doc/developers/simulated-cartridges.md`, section "Action Replay".

## How to run

```
AR_CRT=<path>/Action_Replay_V6.0_6.0_1989_PAL.crt CORE/vhdl/test/tb_actionreplay/run.sh [quick|all|negative|<scenario> ...]
```

* `quick` (default): scenario `load`, 1 simulation, about 6 minutes.
* `all`: every scenario, 6 simulations, about 15 minutes with `JOBS=6`.
* `negative`: the negative controls, 2 simulations, about 17 minutes (see below).

Ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`. Needs nvc 1.21 or GHDL 5.1 (`SIM`, default nvc if found) and python3. Environment: `AR_CRT` (required), `MAIN_VHD`, `CART_VHD`, `WRAPPER_VHD` (the files under test, default this tree), `NEG_MAIN_VHD`, `NEG_CART_VHD` (default: the files of commit `308b945a`, before issue #69 was fixed), `VICE_DE00` (the reference of check E, default `vice_de00_nodrive.txt`), `JOBS` (default 2), `KEEP=1`, `BUILD`.

## The cartridge image

`AR_CRT` names `Action_Replay_V6.0_6.0_1989_PAL.crt` (32896 bytes, sha256 `dffd3d3eea4f91e054671953fcc5bbb42cf9480b8b67fbf28221368db33e6618`) from the archive `Action_Replay_binaries_rr.c64.org_2022-08.rar` on https://rr.pokefinder.org/wiki/Action_Replay. It is copyrighted and not in the repository; `run.sh` warns if the file has another hash.

## What is real and what is a model

Real RTL: `fpga64_sid_iec.vhd` (CPU, PLA and ROMs with the standard KERNAL and BASIC, VIC-II; PAL), `cartridge.vhd`, `sw_cartridge_wrapper.vhd` with everything in it (CSR, clock domain crossings, parser, bank cacher, bank cache RAMs with the DMA hold, `cartridge_ram`, `iof_ram`, `ioe_ram`), and the pieces of `main.vhd` that `gen_tb.py` cuts out: the reset logic and `cpu_data_in_proc`, `cart_soft_reset`, `fpga64_sid_iec_inst`, the Expansion Port logic, and the whole section "Simulated Cartridge". Mode "Simulate cartridge", no REU, no RR-Net.

Models: the CIAs (`tb_ar_models.vhd`, a translation of `mos6526.v` with timers, time of day and interrupts), a SID stub, the keyboard matrix, the C64 RAM, the HyperRAM (8 clocks latency, then one word per clock), and the QNICE bus, which loads the `.crt` as the Shell does. Keys go through the matrix and the KERNAL's own scan in the timer interrupt, because the cartridge relies on it: in Ultimax mode its IRQ vector leads into the freezer. There is no IEC device, so with a correct cartridge `LOAD"*",8,1` ends with `?DEVICE NOT PRESENT  ERROR`.

Every scenario starts as on the board: power-on, BASIC starts, QNICE loads the `.crt`, and the wrapper resets the C64 after the parse.

## Scenarios and checks

| Scenario | Checks |
|---|---|
| `boot` | without a `.crt` BASIC starts (`38911 BASIC BYTES FREE`) |
| `load` | A: the start menu; B: F7 gives BASIC with `FASTLOAD V6.0`; C: `LOAD"*",8,1` gives `SEARCHING FOR *`, the error and `READY.` (the freezer menu instead means issue #69); E: the 408 writes to `$DE00-$DEFF` up to that `READY.` equal those that VICE 3.10 recorded (`vice_de00_nodrive.txt`; repeated groups are collapsed) |
| `freeze` | A, B; D1: the freeze key draws the freezer menu; D2: F3 (RESTART) brings back the screen; D3: `?6*7` prints `42`; D4: a second freeze and F3; D5: Restore alone does not enter the freezer |
| `monitor` | A, B, M1 (freeze); M2: M opens the monitor (`ADDR AR XR YR SP 01 NV-BDIZC`) |
| `reset` | A; R: F3 (NORMAL RESET) in the start menu gives plain BASIC |
| `restore` | A, B; F1: Restore alone, then `LOAD"*",8,1` as in C; F2: the freeze key still works |

`negative` runs `load` with a `main.vhd` that does not have the RAM window at `$DF00` (C must fail with the freezer menu on the screen) and `restore` with a `cartridge.vhd` in which Restore locks the cartridge (F1 or F2 must fail). It passes when both fail like that.

Every checkpoint prints the screen (`SCREEN` lines). The build directory has `trace_<scenario>.txt` (every CPU access to `$DExx` and `$DFxx`, every write to `$8000-$9FFF`, with cycle, PC and value). The log has `EVID` lines (the cartridge signals of `main.vhd` at every access to `$DFB9`, `$9FB8`, `$9FB9`) and `AFRZ` lines (every change of `allow_freeze` and `nmi_o`).

## Not covered

No disk drive is on the bus, so every `LOAD` ends before the first byte. A complete `LOAD` from a 1541 is covered by the replay of VICE bus logs in `replay/`.
