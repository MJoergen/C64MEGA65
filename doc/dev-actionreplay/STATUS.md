# The Action Replay as a simulated cartridge: `LOAD` with the fastloader, and the Restore key (issue #69)

In `develop` since 2026-12-14, as part of WIP-V6-A31 (branch `mh_fix_69`, made on top of the merge of `reu1764`). The subject is the Action Replay V4.x to V6 (`.crt` type 1) in "Simulate cartridge" mode, tested with `Action_Replay_V6.0_6.0_1989_PAL.crt` (sha256 `dffd3d3eea4f91e054671953fcc5bbb42cf9480b8b67fbf28221368db33e6618`) from the archive `Action_Replay_binaries_rr.c64.org_2022-08.rar` of https://rr.pokefinder.org/wiki/Action_Replay. The image is copyrighted and is not in the repository.

## Status

- Two defects of the simulated Action Replay are fixed. The first one, the report, is confirmed on hardware with WIP-V6-A31 (paich64, 2026-12-14), and issue #69 is closed. The second one is verified in simulation only.
- Defect 1 (the report): with the cartridge's fastloader installed, `LOAD` ended in the freezer menu. Cause: in the core, `$DF00-$DFFF` and `$9F00-$9FFF` were two memories; in the cartridge they are one.
- Defect 2 (found on the way): after the first press of the Restore key the cartridge was stuck, because the core treated that key like the freeze button when it locked the cartridge's mode bits.
- One intended change outside the Action Replay: a write to `$9Fxx` in Ultimax mode no longer changes the RAM of an EasyFlash at `$DFxx`.

## The report

Tester paich64, WIP-V6-A30 on a MEGA65 (issue #69, 2026-12-12): the cartridge starts with its menu, the freezer (F9) and its monitor work, F7 installs the fastloader and BASIC starts with the extra line `FASTLOAD V6.0  (C) DATEL 1989`. Then `LOAD"*",8,1` loads nothing: the texts of the freezer menu (`F1 - BACKUP  F3 - RESTART  F7 - SCREEN`, `M - MONITOR`, ...) are painted into the BASIC screen, which keeps its colors and its text. Nobody pressed the freeze key.

## The cartridge

Sources: the schematic by "The Non Stop Cracker" (https://www.zimmers.net/anonftp/pub/cbm/schematics/cartridges/c64/freezer/MK.gif), the table of the cartridge's PROM (`MK7PLA.txt` in `Ar6pla.rar` of the wiki page above), VICE 3.10 (`src/c64/cart/actionreplay.c`, `c64cartmem.c`).

32 kB of ROM in four banks, one RAM of 8 kB, a freeze button, and one register that is written through any address `$DE00-$DEFF`:

| bit | meaning |
|---|---|
| 0 | 1 = /GAME low |
| 1 | 1 = /EXROM high |
| 2 | 1 = disable the cartridge until the next reset |
| 3, 4 | ROM bank |
| 5 | 1 = RAM on |
| 6 | 1 = leave freeze mode |

The software of V6.0 uses the values `$00 $08 $10 $18` (8K configuration, bank 0 to 3), `$0A` (no ROM visible, bank 1: the state while BASIC runs), `$20` (8K, RAM on) and `$23` (Ultimax, RAM on), and `$06` for "NORMAL RESET".

**The cartridge decodes its memories itself.** An 82S129 PROM sees A13, A14, A15, /IO2, the register bits 0, 1 and 5 and the freeze flip-flop, and selects the RAM and the ROM; the PLA of the C64 only contributes /ROML, /ROMH and /IO2 as the output enable of the ROM. The RAM has the address lines A0 to A12 and the R/W line of the C64. Decoded from the PROM table, for a cartridge that is not frozen (`-` = nothing answers):

| configuration (bits 1:0) | RAM bit | `$8000-$9FFF` | `$A000-$BFFF` | `$DF00-$DFFF` | `$E000-$FFFF` |
|---|---|---|---|---|---|
| 8K (`00`) | 0 | ROM | - | ROM | - |
| 8K (`00`) | 1 | RAM | - | RAM | - |
| 16K (`01`) | 0 | - | ROM | - | - |
| 16K (`01`) | 1 | RAM | ROM | RAM | - |
| off (`10`) | 0 | - | - | ROM | - |
| off (`10`) | 1 | RAM | - | RAM | - |
| Ultimax (`11`) | 0 | ROM | - | - | ROM |
| Ultimax (`11`) | 1 | RAM | - | RAM | ROM |

Two things follow for the RAM:

1. While the RAM is on, `$DF00-$DFFF` is its page `$1F00-$1FFF`: the same bytes as `$9F00-$9FFF`, for reads and for writes.
2. While the RAM is on, it stores every write to `$8000-$9FFF` and to `$DF00-$DFFF`, in every configuration. Outside of Ultimax mode the PLA of the C64 sends a write to `$8000-$9FFF` into the RAM of the C64; the cartridge stores it as well.

The freeze button asserts /NMI and /IRQ, clears the register and sets the freeze flip-flop, which forces Ultimax mode with the ROM at `$E000-$FFFF` only, until the software writes bit 6. The Restore key of the C64 is not connected to any of this.

## Defect 1: `$DF00-$DFFF` was a memory of its own

The cartridge keeps its entry and exit routines in the page `$9F00-$9FFF` of every ROM bank and copies that page into its RAM, so that the same code is there whether ROM or RAM is switched on, at `$9Fxx` and at `$DFxx`. With the fastloader installed, the vectors of BASIC and of the KERNAL point into `$DFxx`. A `LOAD` then runs, among others, this sequence (addresses of V6.0; measured in VICE: 258 times in a session with two loads):

```
9FC6  STA $DE00     ; $20: RAM on, 8K configuration
9FC9  PLA
9FCA  STA $DFB9     ; the ROM bank to return to, written through the I/O area
...
9FB7  PHA
9FB8  LDA #$xx      ; the operand is the byte at $9FB9: the same RAM byte
9FBA  STA $DE00     ; select that bank
```

In the core, `$DF00-$DFFF` with the RAM on was `iof_ram`, a RAM of 256 bytes of its own in `sw_cartridge_wrapper.vhd`, while `$8000-$9FFF` was `cartridge_ram`. Since WIP-V6-A7 and A8 (commits `4409a196` and `adce33cf`) a write to `$9Fxx` was copied into `iof_ram`, but a write to `$DFxx` never reached `cartridge_ram`. So `$9FB9` kept the `$00` of the ROM page copy, the routine selected bank 0 instead of bank 1, and its `RTS` returned to `$80BA`, an address that was meant for bank 1. In bank 0 that address is in the cartridge's start code, at the call that draws the freezer menu: the menu was painted into the BASIC screen, with the cartridge not frozen.

The MiSTer original (`cartridge.v`) addresses one memory for both; the two small RAMs came with the port to the MEGA65.

A second difference of the same kind had no effect in the reported case and is corrected with it: a write to `$8000-$9FFF` outside of Ultimax mode did not reach the cartridge RAM, because the write enable needed ROML and the PLA selects ROML for a write only in Ultimax mode. The cartridge's own `LOAD` writes its RAM through `$8000-$9FFF` only in Ultimax mode (measured in VICE); other software for the cartridge's RAM may not.

## Defect 2: the Restore key locked the cartridge

`cartridge.vhd` raises `nmi_o` for the freeze key and for the Restore key (`suppress_freeze_i` tells them apart when the CPU acknowledges the NMI). The branch of the Action Replay cleared `allow_freeze` whenever `nmi_o` was set. While `allow_freeze` is 0, a write to `$DE00` without bit 6 changes only the ROM bank and not the configuration, and the freeze key is ignored: that is the cartridge's freeze mode. After a freeze, the freezer leaves it by writing bit 6. After Restore nothing did: the software sets bit 6 only in the freezer, so from the first press of Restore on, the cartridge could not switch its ROM or RAM in any more. The MiSTer original has the same line (`if(nmi) allow_freeze <= 0`).

## The change

`CORE/vhdl/main.vhd`:

- `crt_ar_ram` is 1 while the RAM of an Action Replay is on (`crt_roml_we` of `cartridge.vhd`, for cartridge type 1 only).
- `cpu_data_in_proc` (the byte that the CPU reads from a simulated cartridge): with `crt_ar_ram`, a read of `$DF00-$DFFF` comes from `cartridge_ram`. Its address is the bank `crt_bank_lo_o` and the low 13 bits of the CPU address, which are `$1Fxx` for `$DFxx`.
- `crt_we_o` (write enable of `cartridge_ram`): with `crt_ar_ram`, also for writes to `$DF00-$DFFF` and for every write to `$8000-$9FFF` (`crt_addr_roml`), not only for the writes for which the PLA selects ROML.
- `crt_ioe_we_o` and `crt_iof_we_o` (write enables of the two RAMs of 256 bytes in the I/O area) are back to "a write to `$DExx`" and "a write to `$DFxx`". The copy of writes to `$9Exx`/`$9Fxx` is gone. Only two cartridge types ever switch a RAM into the I/O area: the Action Replay, which no longer reads `iof_ram`, and the EasyFlash, whose RAM at `$DF00-$DFFF` was changed by that copy whenever a program wrote to `$9Fxx` in Ultimax mode (its EAPI code lives at `$DF80-$DFFF`).

`CORE/vhdl/cartridge.vhd`, Action Replay: `allow_freeze` is cleared while `nmi_o` is set and the Restore key is not held (`suppress_freeze_i = '0'`). For the freeze key nothing changes.

Nothing changes for the other cartridge types: `crt_ar_ram` is 0 for them, and the removed copy could only act on a type that sets `iof_wr_ena_o` or `ioe_wr_ena_o` (types 1, 20, 32; for type 20, the Super Snapshot V5, never together with a write through ROML).

## Verification in simulation

**The reference.** VICE 3.10, built headless (`x64sc-headless` on the development machine), PAL C64, 1541 with true drive emulation, the `.crt` above: after F7, `LOAD"*",8,1` prints `SEARCHING FOR *`, `LOADING $0801 $0E37`, `READY.`, and the loaded bytes equal the file (also for a second file of 30 blocks, and for `LOAD"$",8` with `LIST`). Without a drive on the bus it prints `?DEVICE NOT PRESENT  ERROR`. The freeze button brings the freezer menu, F3 returns to BASIC, which takes input again.

**The real CPU on the real RTL: `CORE/vhdl/test/tb_actionreplay/`.** The whole `fpga64_sid_iec.vhd` (CPU, PLA, ROMs, VIC-II), `cartridge.vhd`, `sw_cartridge_wrapper.vhd` with its parser, bank cache and RAMs, and the cartridge regions of `main.vhd` spliced verbatim, with the cartridge's ROM loaded like the firmware loads a `.crt`; models for the CIAs (a translation of `mos6526.v` to VHDL), the SID, the keyboard matrix, the RAM of the C64 and the HyperRAM; no disk drive.

- Before the fix: the start menu and F7 work; after `LOAD"*",8,1` the freezer menu is on the BASIC screen, as in the report. In the cycle of `STA $DFB9` the write enable of `iof_ram` is active and the one of `cartridge_ram` is not; the fetch of `$9FB9` then reads `$00` while `iof_ram` holds `$08`. The writes to `$DE00` equal those of VICE for the first 76 writes; the 77th is `$00` instead of `$08`.
- With the fix: `SEARCHING FOR *`, `?DEVICE NOT PRESENT  ERROR`, `READY.`, and all 408 writes to `$DE00` from the start of the cartridge to that `READY.` equal those of VICE without a drive, value and program counter.
- The Restore key: before the fix `allow_freeze` falls with the press and stays 0, and the `LOAD` after it and the freeze key fail; with the fix it stays 1, the `LOAD` behaves as above and the freeze key works.
- Unchanged by the fix, and passing before and after it: the freeze key draws the complete freezer menu, F3 restarts and BASIC takes input, a second freeze, the monitor with its register line, "NORMAL RESET" from the start menu, and BASIC without a cartridge.
- `run.sh all` passes with the fix; `run.sh negative` passes, i.e. the bench fails in the expected way with the `main.vhd` or the `cartridge.vhd` of before.

**A complete load from a drive: the replay of `doc/dev-actionreplay/tools/`.** VICE records every bus access of the CPU; a bench without a CPU plays the recording into the real `fpga64_buslogic.vhd`, `cartridge.vhd`, the cartridge regions of `main.vhd` and the RAM instances of the wrapper, and compares every byte that the core gives to the CPU. With the fix there is no mismatch in 5,225,187 compared reads of two loads from a 1541, 2,711,892 of a directory load with `LIST`, and 1,576,890 of a freeze with restart. Before the fix there are 372, 183 and 2 mismatches, every one of them a read of `$9FB9` or `$9FAA`. With the Restore key pressed before the first load: no mismatch with the fix, 191,301 with the `cartridge.vhd` of before (the ROM is not switched in any more). `tools/README.md` has the method, its limits and the commands.

**An independent review of the change** (its own clone, its own bench: the changed statements of base and fix side by side around the real `cartridge.vhd`, the real `fpga64_buslogic.vhd` and the RAMs, random bus traffic with loads, resets, the freeze key and Restore): no difference between base and fix for the 19 other cartridge types in "Simulate cartridge" mode with and without the simulated REU and RR-Net and in "Use hardware slot" mode, in about 5 million bus cycles; for the EasyFlash only the bytes of the removed copy; for the Action Replay the RAM as specified. Of its 17 mutants of the changed lines 14 are caught; the other three are equivalent (the copy into `ioe_ram` could never be observed; the check of the cartridge type in the new line of the read multiplexer is a second fence, because the only other type with `roml_we_o`, the Super Snapshot V5, never answers at `$DFxx`; `nmi_o` and `freeze_armed` of the Action Replay always change together).

**The other benches** that compile or splice the changed files pass with the change: `tb_crt_eject`, `tb_cartport`, `tb_cartsel`, `tb_cartquiet`, `tb_idun`, `tb_recirq smoke`, `tb_vicdma`, `tb_turbo`, `tb_capslock`. Five of their generators splice `cpu_data_in_proc` and tie the new signal `crt_ar_ram` to '0' (`tb_cartquiet`, `tb_idun`, `tb_ef3reset`, `tb_recirq`, `tb_vicdma`); `tb_ef3reset` was not run (it needs the sources of the EasyFlash 3, which are not on the development machine).

## Hardware test

Done by paich64 on 2026-12-14 with WIP-V6-A31 (board not named), reported in issue #69:

- The fastloader installs, and a game loads from drive 8 with it; the freezer menu no longer appears by itself.
- In the running game (Sensible Soccer) F9 opens the freezer menu, `K` shows the sprites, `Q` leaves them, and F3 continues the game where it was; three times in a row.

Not reported yet: steps 2, 4, 5 and 7 of the test plan, i.e. the directory, the Restore key (defect 2), the freezer and the monitor from BASIC, and an EasyFlash game as a control. The test plan, with the same `.crt`, a `.d64` in drive 8 and the standard Kernal:

1. Start the cartridge, F7: BASIC with the line `FASTLOAD V6.0`.
2. `LOAD"$",8` and `LIST`: the directory.
3. `LOAD"*",8,1` and `RUN`: the program loads and starts. This is the reported failure.
4. Press Restore alone, then Run/Stop + Restore, then load again: still works. This is the second defect.
5. F9 in BASIC: the complete freezer menu (it begins with `ACTION REPLAY V6.0  PROFESSIONAL`); `M` and `X` for the monitor and back; F3: BASIC again, and it takes input.
6. Freeze a running game, F3: the game continues.
7. Start one EasyFlash game that is known to work.

## Corner cases that are older than this change and still there

None of them is the reported failure; the first three need an NMI that the CPU does not acknowledge at once.

- **Restore released before the CPU acknowledges its NMI.** Both keys reach `cartridge.vhd` through one input and one request flip-flop (`nmi_o`). The logic comes from MiSTer, where one key is the Restore key and the freeze button at once and a modifier key means "NMI without freeze". Since the freeze function has its own key (issue #217), which became configurable (issue #142), `main.vhd` feeds "Restore or freezer key" into the key input and the Restore key into the modifier input. So `cartridge.vhd` tells Restore from the freezer key by the level of the Restore key at the acknowledge (`freeze_crt`), and the lock of the Action Replay does the same while `nmi_o` is set. The acknowledge normally comes within a few cycles. If it comes after the key is up again (a DMA of the simulated REU can hold the CPU for up to 66 ms), the press counts as a press of the freeze button, for all three freezer types, and it locks the mode bits of the Action Replay. A flip-flop that remembers at the press which key it was would close it (`freeze_armed` set only by a press without `suppress_freeze_i`; `freeze_crt` and the lock from `freeze_armed` instead of the key level); it touches the part that the Final Cartridge III and the Super Snapshot V5 share, so it is left for a decision. While one of the two keys is held, a press of the other one is not seen (one edge detector).
- **An NMI line that is already low.** In "Simulate cartridge" mode `nmi_o` is the NMI of the Restore key and of the freeze key for every cartridge type, and it stays set until the CPU acknowledges an NMI. While CIA 2 holds the line low (programs disable Restore that way), a press creates no edge: `nmi_o` then stays set for good and no further NMI reaches the CPU until the cartridge is loaded again or the machine is reset; with an Action Replay the mode bits are locked from the release of the key on. A real C64 just loses that one press.
- **The real freeze buttons do not wait for the CPU.** According to the reverse-engineered schematics, the button of the Action Replay Mk V/VI sets a flip-flop that pulls /NMI and /IRQ, and a counter switches the cartridge to its freeze mode a few cycles later. The Super Snapshot V5 pulls /NMI and /IRQ as well (two transistors driven by its PAL, which also runs the delay). The Final Cartridge III pulls /NMI only, and its counter pulls /GAME seven cycles later. In freeze mode the vectors come from the ROM of the cartridge, and they lead to the freezer for an NMI and for an IRQ (seen in the ROM of the Action Replay and in the disassembly of the Final Cartridge III for its bank 0), so the real cartridges also stop a program that keeps the NMI line low, at its next interrupt. VICE does not pull /IRQ either, but it enters the freeze mode three cycles after the press in any case. The core pulls only the NMI, for all three types (`cartridge.vhd` has no IRQ output), and enters the freeze mode with the acknowledge of that NMI, so a program that keeps the NMI line low cannot be frozen. Sources: `MK.gif` and `fc3.gif` at zimmers.net in `/pub/cbm/schematics/cartridges/c64/freezer/`, the schematic of the Super Snapshot V5 at ar.c64.org (`File:Super_Snapshot_v5_Schematics.gif`), "How the Final Cartridge III Freezer works" at pagetable.com, and `bank0/freezer.s` of github.com/mist64/final_cartridge.
- **A register write between the press of the freeze key and the acknowledge.** The lock begins at the press. A write to `$DE00` without bit 6 in the one or two instructions before the NMI is taken changes only the ROM bank; if the RAM was on, it stays on, and its address then uses that bank number (`cartridge_ram` has four banks of 8 kB for the Super Snapshot V5), so for these few cycles the cartridge shows another, empty RAM. The real cartridge has no such window (its register works until its freeze flip-flop is set).
- **The simulated REU together with an Action Replay.** While the cartridge is active, it answers reads of `$DF00-$DFFF`, so the registers of the REU cannot be read there (unchanged). New with this change, and as the real cartridge would do it: with the cartridge's RAM on, a DMA write of the REU to `$8000-$9FFF` or `$DF00-$DFFF` and a CPU write to the REU's registers also land in the cartridge's RAM.

## What stays different from the real cartridge

None of these is used by the cartridge's software; they are listed so that nobody takes them for defects.

- A read of `$DE00-$DEFF` does not change the register (on the real cartridge the register latches the data bus on every access to that area, reads included; VICE emulates it; the software never reads there).
- With the RAM off, `$DF00-$DFFF` shows the ROM page in the 16K and Ultimax configurations too (the real cartridge: nothing; VICE: as the core).
- A cartridge that disabled itself (bit 2) does not answer at `$DF00-$DFFF` any more (as in VICE; by its PROM the real cartridge still shows the ROM page there). The simulated REU can use the area then.
- The configuration `$22` (off, RAM on) makes the real cartridge and the C64 drive the data bus together at `$8000-$9FFF`; the core reads the RAM of the C64.
- While frozen and before its first register write, the core shows ROM bank 0 at `$8000-$9FFF` and at `$DF00-$DFFF` (the real cartridge: nothing; VICE: the RAM). The freezer writes the register first.

## Properties of the cartridge's software that matter for tests

- **An interrupt in Ultimax mode is a freeze.** The vectors at `$FFFA-$FFFF` of the ROM lead into the freezer's entry (`$EB80` for NMI, `$EB77` for IRQ). The copy routine that the cartridge starts at power-on and with F7 (at `$0400`, register `$23`) runs with interrupts enabled and relies on the timer interrupt not falling into it: on a PAL C64 it ends 5,590 cycles before the next timer interrupt at power-on, and about 10,000 cycles before it after F7, because the key arrives through the KERNAL's keyboard scan inside that interrupt (measured in VICE). A test that puts keys into the keyboard buffer at an arbitrary time ends in the freezer menu, in VICE as well. During a `LOAD` the Ultimax phases run with interrupts disabled.
- The CPU modes "turbo" of the core change the relation between the code and the timer; whether the cartridge's start then hits the interrupt is not examined.
- After F7 the idle loop of BASIC is in RAM (`$0216`), and the vectors `$0302`, `$030A`, `$0316`, `$0330`, `$0332` point into `$DFxx`.
