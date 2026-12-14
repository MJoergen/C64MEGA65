# The RAM under the CPU port (issue #272)

A 6510 write to `$0000` or `$0001` goes into the port of the CPU (data direction register and data register). The RAM cell underneath is written as well, but not with the CPU's byte: it gets the byte that the VIC-II fetched in the first half of that cycle. Up to WIP-V6-A30 the core stored the CPU's byte; the fix is part of WIP-V6-A31. This is the record of the fix: what a real C64 does, the change, what else it touches, how it was verified and what remains different from a real C64.

The fix was proposed by enver-haase in https://github.com/MJoergen/C64MEGA65/issues/272 and, for the MiSTer core that ours derives from, in https://github.com/MiSTer-devel/C64_MiSTer/pull/241 (open as of 2026-12-14, not reviewed yet).

## 1. What a real C64 does

The sources agree on the mechanism. The 6510 decodes the addresses 0 and 1 internally. On a write to them it still puts out the address and pulls R/W low, but its data bus drivers stay off. The RAM is selected and stores what is on the data bus, and that is the charge left by the last device that drove it: the VIC-II's read in the first half (phi1) of the same cycle.

* 64doc by Marko Mäkelä and others (revision 1.8, 1994), section "Accessing the memory places 0 and 1", http://www.zimmers.net/anonftp/pub/cbm/documents/chipdata/64doc: the CPU "does not put the data on the data bus. Thus, it writes 'random' data. [...] Actually it is something that the video chip left on the bus on its clock half."
* Christian Bauer, "The MOS 6567/6569 video controller (VIC-II) and its application in the Commodore 64" (1996), section 4, https://ist.uwaterloo.ca/~schepers/MJK/ascii/VIC-Article.txt: "the byte read by the VIC in the first clock phase is written to RAM".
* VICE, the emulator `x64sc`: `zero_store()` in `src/c64/c64memsc.c` stores `vicii_read_phi1()`, which returns `vicii.last_read_phi1` (`src/viciisc/vicii-phi1.c`), the byte of the phi1 access of the cycle of the write. The older `x64` uses the approximation `vicii_read_phi1_lowlevel()` (`src/c64/c64mem.c`), which is the function that the issue and the upstream pull request name.
* The readme of the VICE test `testprogs/general/ram0001`, and the mailing list cbm-hackers, 2011-12-07, "6510 handling of \$00 and \$01 registers" (http://www.softwolves.com/arkiv/cbm-hackers/16/16167.html and the two following messages).

What follows from the mechanism, and how VICE's `x64sc` does it:

| Case | Byte in the RAM cell |
|---|---|
| CPU write to `$0000`/`$0001` | the VIC-II's phi1 byte of that cycle: graphics data, an idle access (`$3FFF`, or `$39FF` in extended color mode), a sprite pointer, a refresh access (`$3F00` to `$3FFF`). Not sprite data: in the cycles in which the VIC-II fetches it, the VIC-II has the bus in the second half as well |
| Read-modify-write instruction (`INC $01`) | both write cycles store the VIC-II's byte of their own cycle; the second one stays |
| Write while the VIC-II has pulled BA low | as above: the CPU finishes its write cycles, the VIC-II's own accesses in the second half begin after them |
| DMA write (an REU fetches to `$0000`/`$0001`) | the byte of the DMA master, which drives the bus |
| CPU read of `$0000`/`$0001` | the CPU reads its port; the RAM cell is only seen by the VIC-II and by a DMA master |

The effect is not equally clean on every real machine. The bus is not driven during the write, so the value depends on its capacitance: 64doc says that the trick "does not work reliably on all computers", and one message of the cbm-hackers thread reports "mostly 1 bits" for a C64C. Emulators, and the core, store the VIC-II's byte exactly.

Who needs it: programs that test whether they run on a real C64. The known one is Emu-Fuxx0r v2 by Plush (2001, https://csdb.dk/release/?id=55745), a tool that protects a program against emulators; this is one of its tests. No game or demo is known that depends on it, and none is known that would need the former behavior of the core. Hoxs64 and VirtualC64 store the VIC-II's byte like `x64sc`; the cores for the C128 (`MiSTer-devel/C128_MiSTer`, `eilers/c128Mega65`) store the CPU's byte, the MEGA65's own core does not write the RAM at all.

## 2. The change

One assignment in `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd`, the same as in the upstream pull request:

```
ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' else cpuDo;
```

before: `ramDout <= cpuDo;`.

* `ramDout` is the data byte of the core for a write: `c64_ram_data_o` of `main.vhd`, which goes to the C64 RAM in `mega65.vhd`.
* `lastVicDi` is a register that takes the byte delivered to the VIC-II (`vicDi`: the RAM, the character ROM, or a cartridge in Ultimax mode) in `CYCLE_VIC3`, the last clock of the VIC half of every cycle. It already was the core's value of the open bus for CPU reads of unmapped addresses. The CPU runs after it: at `CYCLE_CPUC`, and with the CPU turbo also at `CYCLE_CPU0`, `CYCLE_CPU4` and `CYCLE_CPU8`. So every CPU write of a cycle sees the VIC-II's byte of that cycle.
* `cpuAddr` and `cpuDo` are the address and the data of the CPU, or of the DMA master while `dma_active = '1'`. The condition `dma_active = '0'` leaves DMA writes as they are.

The port itself is not touched: `cpu_6510.vhd` takes the CPU's byte into its two registers as before.

With the CPU turbo, all CPU writes of one 1 MHz cycle store the VIC-II's byte of that cycle. There is no real C64 to compare this with.

## 3. What else the change touches

`ramDout` now differs from before in every clock in which the address of the CPU is `$0000` or `$0001` and no DMA is active, also outside of write cycles (during a read of the port, or while the VIC-II holds the CPU at such an address). These are all users of the signal:

| User | Uses `ramDout` when | Effect |
|---|---|---|
| C64 RAM (`c64_ram` in `mega65.vhd`) | `c64_ram_we_o`: `ramCE and ramWE` | the intended one |
| Data lines of the hardware cartridge port (`cart_d_o` in `handle_hardware_expansion_proc`, `main.vhd`; "Use hardware slot" only) | in write cycles (`exp_port_we`): the core mirrors the write data of every CPU write on the port | during a CPU write to `$0000`/`$0001` the port shows the VIC-II's byte instead of the CPU's byte |
| `cart_out_d_q` (`cart_output_pipeline_proc`) | one clock after a write to the cartridge (`cart_out_rw_q = '0' and cart_out_sel_q = '1'`) | none: such a clock follows a write to a cartridge address |
| Simulated cartridges (`cartridge.vhd`, `wr_data_i`) | writes to `$DE00`-`$DFFF` (`ioe_i`, `iof_i`) | none |
| RAMs of the simulated cartridges (`sw_cartridge_wrapper.vhd`) | `crt_we_o`, `crt_ioe_we_o`, `crt_iof_we_o`: ROML, `$DE00`-`$DFFF` | none |
| Simulated REU (`reu.v`, `cpu_dout`) | register writes at `$DF00`-`$DF1F` (`cpu_cs`) | none |
| Simulated RR-Net (`rrnet.vhd`, `wr_data_i`) | writes at `$DE02`-`$DE0F` (`cs_i`) | none |
| Reset request of the EasyFlash 3 (`handle_cartridge_triggered_resets_proc`) | a write to `$DE0F` | none |

`cartridge_heuristics.vhd` looks at addresses and at the write strobe, not at data.

So one thing changes besides the RAM: with a hardware cartridge, the data lines of the Expansion Port carry the VIC-II's byte during a CPU write to `$0000`/`$0001`, in all 16 clocks of the write cycle. On a real C64 nobody drives the data bus in such a cycle and it holds that same byte; the core drives it. Either way a cartridge cannot learn the value of the port from the bus there, and with the core before the fix it could. No cartridge is known that looks at the data of these writes: the TeensyROM, for example, notices them by the address and R/W (`doc/dev-cartport-timing/README.md`).

The contents of the two cells become visible in three ways, all of which now show what a real C64 shows:

* The VIC-II displays them if a program puts graphics there (sprite block 0, a character set, a bitmap or a screen at `$0000`).
* A DMA master reads them: an REU (simulated or real) that stashes, swaps or verifies `$0000`/`$0001`, or the monitor or freezer of a cartridge that reads the memory by DMA. Before the fix it found the last values that the CPU wrote to the port there.
* During a CPU read of the port the RAM drives the data bus with the cell, on a real C64 and in the core (`dma_din` of the core, and the data lines of the hardware cartridge port, where the core mirrors the read data). The CPU takes its port instead. The data lines of the port show the cell in every other cycle with the address `$0000` or `$0001` in which the core drives them, too, for example in the last clocks before it hands the bus to a DMA master.

The Shell and `prg_loader.vhd` reach the C64 RAM through its second port, which the change does not touch, and neither reads the two cells.

## 4. Verification

Nothing of this is synthesized or tested on hardware (section 6).

### 4.1 The two VICE test programs on the RTL

`CORE/vhdl/test/tb_cpuport` runs the real `fpga64_sid_iec` (T65, VIC-II, bus logic, ROMs; CIAs and SID are stand-ins) from the reset through the start of the KERNAL, loads a program and starts it. Its README describes the checks. `new` is the working tree, `base` the same sources with the old assignment.

| Program | Machine | With the fix (`new`) | Before (`base`) |
|---|---|---|---|
| `ram0001-test1.prg` | PAL | passed in all 18 frames (`$00` to `$D7FF`), green border | failed in all 18 frames (`$FF`), light red border |
| `ram0001-test1.prg` | NTSC | passed in all 22 frames | failed in all 22 frames |
| `ef2-inst4a.prg` | PAL | passed, green border; the RAM cells hold `$A5` and `$42`, the two sprite pointers that the test expects | failed, red border; the RAM cells hold `$2F` and `$35`, the CPU's bytes |
| `portloop.prg` | PAL | all 48495 CPU writes to the two cells stored the VIC-II's byte (20355 times a byte of the character ROM, 28140 times one of the RAM) | 48491 of them stored another byte |
| `portloop.prg` | NTSC | all 50650 | all 50650 stored another byte |
| `portloop.prg` | PAL, CPU turbo 4x | all 204461 | 204453 stored another byte |

The VIC-II's byte of a write is derived by the bench itself, from the address that the core shows in the VIC half of the cycle and from its own copy of the RAM and of the character ROM. So this check covers the way from the VIC-II's fetch to the RAM cell; it follows the VIC-II of the core and cannot notice a fetch from a wrong address, which section 4.2 is for. The bench makes the same comparison for the data output of the core in every clock of these write cycles, because `main.vhd` shows it at the cartridge port for the whole cycle: no exception with the fix (775920 clocks in the PAL scenario of `portloop.prg`). `portloop.prg` writes the port six times in a loop of 29 cycles with all sprites on, so its writes meet every cycle of the raster line in which the CPU can write. In its three scenarios the bench also acts as DMA master: its writes to the two cells are stored and read back, with and without the fix. Its request comes in the middle of a cycle in which the CPU writes the port, and ends in the middle of its last write: the first is still a write of the CPU, the second still one of the DMA master.

In VICE 3.10 (`x64sc`, with its test cartridge that reports the byte written to `$D7FF`) `ram0001/test1.prg` passes in PAL and in NTSC and `ef2-inst4a.prg` passes in PAL; in NTSC the latter waits for a raster line that does not exist there.

### 4.2 The stored byte against VICE

One program ran in VICE 3.10 (`x64sc`) and on the RTL, and the bytes that it leaves in the two cells were compared position by position (raster line and cycle). The program writes the port 13 times in a loop of 43 cycles (`STA`, `INC` and `DEC` on `$01`, `STX` on `$00`), in eight video configurations, each in PAL and in NTSC: text with the character ROM and with sprites, a character set in RAM, bitmap with sprites, extended color mode, the display switched off, an invalid mode, and two of them again in video bank 2. `$3F00` to `$3FFF`, the sprite data and the screen hold patterns, so that the address of the VIC-II's access shows in the byte. In VICE its monitor recorded every store to the two cells; in the simulation a copy of `tb_cpuport` logged the VIC-II's access of every cycle and every write.

| | Positions | Equal | Different |
|---|---|---|---|
| The byte that VICE stores against the VIC-II's byte of the core at the same position | 164529 | 164475 | 54 |
| Stored byte against stored byte, where both wrote at the position | 149419 | 149368 | 51 |

All differences are in the cycles 11 to 15 of the last raster line: the refresh accesses of section 5. Everywhere else the core stores what VICE stores: at 37934 positions a byte of the character ROM, at 68391 the byte of an idle access (`$3FFF`, and `$39FF` in extended color mode), at 25261 one of a character set or a bitmap in RAM, at 13294 the byte of a refresh access, at 19595 a sprite pointer. The writes of the read-modify-write instructions and the writes in the cycles after BA fell in a bad line are among them. Not compared: the CPU turbo and DMA (VICE has no reference for the first and was not set up for the second), the video banks 1 and 3, and programs that change the VIC-II's registers in the middle of a frame.

The program and the scripts of this comparison are not in the repository.

### 4.3 Nothing else changes

In the three scenarios with `portloop.prg` nothing reads the two RAM cells, so `new` and `base` have to behave alike. The bench hashes every output of the core in every clock; `ramDout` is left out for CPU writes to `$0000`/`$0001` and outside of write cycles, and `dma_din` while the RAM delivers one of the two cells. With and without the fix the hashes of all frames are equal in the three scenarios (123 frames in PAL, 143 in NTSC, 43 with the CPU turbo), and so is the RAM from `$0002` on.

### 4.4 Mutants

Each of the nine mutants of the assignment that `run.sh all` builds is noticed by a check of the bench:

| Mutant | Noticed by |
|---|---|
| without `dma_active = '0'` | the DMA check: the DMA writes store the VIC-II's byte |
| `dma_req = '0'` instead of `dma_active = '0'` (the request instead of the state of the core) | the rule, in the cycle in which the request comes, and the DMA check, in the cycle in which it ends |
| `cpuWe_pre = '1'` instead of `dma_active = '0'` (the write strobe of the stopped CPU) | the DMA check: the bench stops the CPU between the two writes of `INC` or `DEC` |
| `cpuAddr(15 downto 2) = 0` (`$0002` and `$0003` treated like the port) | the comparison with `base`: the RAM from `$0002` on differs |
| `cpuAddr = 0` | the rule: the writes to `$0001` store the CPU's byte |
| `cpuAddr = 1` | the rule: the writes to `$0000` store the CPU's byte |
| `vicDi` instead of `lastVicDi` (the VIC-II's data input of the moment of the write) | the rule: about half of the writes store another byte |
| with `sysCycle = CYCLE_CPUC` (only the normal slot of the CPU) | the rule in the turbo scenario |
| with `cpu_cyc = '1'` (only the clock of the write) | the check of `ramDout` in every clock of the write cycle: the RAM gets the right byte, the cartridge port would not show it |

More mutants were tried once and are not part of `run.sh`. Noticed: the VIC-II's byte only in PAL (by the NTSC scenario); `cpuAddr(14 downto 1) = 0`, which ignores bit 15 of the address, and the same treatment for `$D000`-`$D3FF` (by the comparison with `base`); the byte of the stopped CPU instead of the DMA master's for a DMA write (by the DMA check); no VIC-II's byte while BA is low (by the rule). Equivalent: `systemAddr` in place of `cpuAddr` (the same address whenever the core writes), and `lastVicDi` taken at `CYCLE_VIC0` instead of `CYCLE_VIC3`, which changes the value of the open bus only.

### 4.5 The benches that existed before

All benches that compile `fpga64_sid_iec.vhd`, splice text out of it or check its text ran with the fix, on top of `develop` at `308b945a` (submodule `882c0ad`):

| Bench | With the fix |
|---|---|
| `tb_turbo` | failed as it was, passes with the adaptation below |
| `tb_vicdma` (PAL and NTSC), `tb_cartport`, `tb_recirq` (`all` and `turbo`), `tb_cartquiet`, `tb_cartsel` (`full`), `tb_idun` (`all`), `tb_joyports` (`all`), `doc/dev-input/issue266`, `tb_shortcuts`, `tb_vic_timing`, `tb_ntsc` (its four runners), `tb_rrnet_probe` | pass |
| `tb_ef3reset` | not run: it needs `EF3_SRC`, the sources of the EasyFlash 3 |

`tb_turbo` had the former behavior in two of its checks. Its check of every RAM write expected the CPU's byte, and its per-clock comparison of the working tree with its baseline, the tree before the turbo work, met the three writes to the port of its test program. Its `run.sh` now gives the baseline the assignment as well, and the write check expects the VIC-II's byte for a CPU write to `$0000`/`$0001`.

Where a bench leaves traces, the traces with and without the fix were compared:

* `tb_turbo`, which has copies of the cartridge port logic of `main.vhd` around the core: in 16 traced scenarios with 27.8 million clocks the two trees differ in 94300 clocks, and there only in three signals: `ramDout` while the CPU addresses `$0000`/`$0001`, the data lines of the cartridge port during a CPU write to these addresses, and the output of the RAM, with the data lines that mirror it, while it delivers one of the two cells. The address and the strobes of the CPU and of the RAM, and the port's address lines, selects, R/W and data direction are the same in every clock.
* `tb_recirq`, 305 runs with the real CPU and an REU at the port: the results are the same. The logs differ in the byte that the data lines carry before the core releases them, `$2F` before and `$00` with the fix: the cell `$0000`.
* `tb_cartquiet`, `tb_cartsel` and `tb_idun` write byte-identical logs.

After these runs `develop` got the fix for the simulated Action Replay (issue #69, merge commit `4ef89a69`), and the fix of this record was merged on top of it. `tb_cpuport` and `tb_turbo` were not simulated again on the merged tree, because nothing that they simulate differs: the core files, the two RAM files, the stand-ins and the files of both benches are the same, and all 15 blocks of `main.vhd` that `tb_turbo` copies are still in `main.vhd` word for word. The other benches of the table have not run on the merged tree.

## 5. Known differences to a real C64

* **Refresh accesses in the last raster line.** `video_vicII_656x.vhd` holds its refresh counter at `$FF` during the whole last raster line (`lastLineFlag`), so the five refresh accesses of that line read `$3FFF`. VICE resets the counter in cycle 2 of line 0 and counts through the last line, where the accesses read `$3FEC` to `$3FE8` in PAL (line 311) and `$3FE1` to `$3FDD` in NTSC (line 262). A CPU write to the port in one of these five cycles (11 to 15 of the last line) therefore stores the byte at `$3FFF` instead of the byte at one of these addresses, and a read of the open bus in these cycles sees the same difference, as before the fix. The file is the upstream author's (`doc/dev-vic/STATUS.md`); this is a finding to report upstream, not to change here. In simulation the last refresh addresses of a frame other than `$3FFF` are `$3FF1` to `$3FED` in PAL and `$3FE6` to `$3FE2` in NTSC: those of the line before the last one.
* **Machines differ.** See section 1: the core stores the VIC-II's byte exactly, as VICE does.
* **CPU turbo.** See section 2.

## 6. Open

* Vivado: the change is one multiplexer of eight bits with a comparison of the 15 upper address bits, in front of everything that takes the write data of the core: the data input of the C64 RAM, the data lines of the cartridge port (which have no register and no timing constraint behind them), and the data inputs of the simulated cartridges, the REU and the RR-Net. `ghdl synth` of the core finds no latch and no loop. Timing has to be confirmed by a build of all four boards.
* Hardware test of WIP-V6-A31 (`tests/README.md`), on R3 or R3A and on R6, with the programs of `tests/cpu-port`: `ram0001-test1.prg` in PAL and in NTSC and `ef2-inst4a.prg` in PAL show a green border. The hardware cartridges of that test plan also cover the data lines of the port, which carry another byte during writes to the CPU port.
* The difference of section 5 in the refresh accesses is not reported upstream yet.
