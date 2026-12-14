# The RAM under the CPU port (issue #272)

A 6510 write to `$0000` or `$0001` goes into the port of the CPU. The 6510 does not drive the data bus in such a cycle, but it puts out the address and pulls R/W low, so the RAM cell underneath is written with what the bus still holds from the first half of the cycle: the byte that the VIC-II fetched. In the core this is one assignment in `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd`:

```
ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' else cpuDo;
```

This bench runs the real C64 core with the two test programs of VICE for this behavior (`tests/cpu-port`), with and without that assignment, and checks that the assignment changes nothing else. The record of the fix is `doc/dev-cpuport/STATUS.md`.

## How to run

```
CORE/vhdl/test/tb_cpuport/run.sh [quick|all] [--keep]
```

* `quick`: the six scenarios on the working tree (`new`) and on the same sources with the assignment as it was before the fix, `ramDout <= cpuDo` (`base`).
* `all` (default): `quick` plus the nine mutants of the assignment.
* `--keep`: keeps the build directory (sources, logs) and prints its path.

The runner prints every check and ends with `RESULT: PASS` or `RESULT: FAIL ...`; the exit status is 0 only on PASS. Requirements: nvc 1.21 (`NVC`, default `/usr/local/bin/nvc`), python3, `xxd`; `cl65` of cc65 is used if it is installed, to compare `portloop.prg` with a fresh build of `portloop.s`. `JOBS` (default 2) sets the number of parallel simulations. One simulation takes about 5 minutes on a core of an idle machine, most of it for the start of the KERNAL (2.2 seconds of C64 time), and up to twice as long on a busy one; `quick` has 12 simulations and `all` has 21, seven of them in the turbo scenario, which takes about 2 minutes; with `JOBS=6` on an idle machine `quick` takes about 10 and `all` about 15 minutes.

## Files

| File | Content |
|---|---|
| `run.sh` | Runner: makes the source sets, builds them, runs the scenarios |
| `evaluate.py` | The scenarios and what each source set has to show in them |
| `tb_cpuport.vhd` | The bench: the core, the RAM, the monitors, the DMA master |
| `portloop.s`, `portloop.prg` | Test program that writes the port in every cycle of the raster line that the CPU gets (cc65) |
| `../tb_turbo/tb_turbo_stubs.vhd` | The VHDL stand-ins for the CIAs and the SID, shared with `tb_turbo` |
| `../../../../tests/cpu-port/*.prg` | The two test programs of VICE |

## What is simulated

The DUT is the complete `fpga64_sid_iec` with the real T65, VIC-II, bus logic (PLA, BASIC, KERNAL, character ROM) and color RAM. The CIAs and the SID are Verilog, which nvc does not simulate: they are register-level stand-ins (ports and registers; no timers, no interrupts), so the KERNAL runs without its 60 Hz interrupt. Around the core the bench has the 64 KB RAM as `mega65.vhd` has it (start contents of `CORE/ram_init.hex`, one clock of latency, written while `ramCE` and `ramWE`), and it returns the lines of CIA 1 as `keyboard.vhd` does while no key is pressed.

Every simulation starts with a reset. The KERNAL (standard ROM) runs to the `READY.` prompt; then the bench puts the program into the RAM, sets the pointers of BASIC as `prg_loader.vhd` does, and types `RUN` or `SYS49152` into the keyboard buffer. `run.sh` applies three simulator patches to copies of the sources: the two of `tb_turbo` in `fpga64_sid_iec.vhd` (`'succ` of the last state of the cycle, and the power-up value of `rfsh_cycle`), and the power-up value of the refresh counter in `video_vicII_656x.vhd`. Without the third one the addresses of the VIC-II's refresh accesses are undefined during the first frame; the bench counts every clock with an undefined RAM address and fails if there is one.

| Scenario | Program | Machine |
|---|---|---|
| `test1` | `ram0001-test1.prg` | PAL |
| `test1_ntsc` | `ram0001-test1.prg` | NTSC |
| `ef2` | `ef2-inst4a.prg` | PAL |
| `loop_pal` | `portloop.prg` | PAL |
| `loop_ntsc` | `portloop.prg` | NTSC |
| `loop_turbo` | `portloop.prg` | PAL, CPU turbo at 4x from the reset on |

`portloop.prg` switches all eight sprites on and then writes `$0000` and `$0001` six times in a loop of 29 cycles (two `STA`, and `INC` and `DEC`, which write twice each), so that the writes meet every cycle of the raster line in which the CPU can write, the cycles after BA fell for a bad line or a sprite included. In the three `loop` scenarios the bench also becomes DMA master once, as an REU does: it writes `$5A` to `$0000` and `$C3` to `$0001`, reads both back and writes `$A6` to `$0000`. Request and state of the core are apart twice, because the core takes a request at two points early in a cycle. The request comes in the middle of a cycle in which the CPU writes the port, which stays a write of the CPU; without the turbo the bench picks the first of the two write cycles of `INC` or `DEC` for it, so the CPU is stopped with its second write pending. And the request ends in the middle of the cycle of the last DMA write, which stays a write of the DMA master.

## Checks

| Check | `new` | `base` |
|---|---|---|
| The two VICE programs report their result by a write to `$D7FF` (`$00` passed, `$FF` failed) and by the border color | `test1`, `test1_ntsc`: `$00` in every frame, green border; `ef2`: `$00`, green border, RAM `$0000`/`$0001` = `$A5`/`$42` (the two sprite pointers) | both fail: `$FF`, light red (`test1`) or red (`ef2`) border, RAM = `$2F`/`$35` (the CPU's bytes) |
| Rule: for every CPU write to `$0000`/`$0001` that reaches the RAM, the stored byte is the VIC-II's byte of that cycle | no exception in any scenario; in the `loop` scenarios at least 10000 writes, to both addresses, with bytes from the character ROM and from the RAM | exceptions (the CPU's byte is stored) |
| The same for `ramDout` in every clock in which the core shows such a write (`ramWE`): `main.vhd` puts it on the data lines of the hardware cartridge port for the whole write cycle | no exception | exceptions |
| DMA writes to `$0000`/`$0001` store the byte of the DMA master, and DMA reads return the RAM cells | yes; without the turbo, one CPU write to the port falls under the pending request, and the first CPU cycle after the DMA is the write that the CPU still owed | yes |
| `new` versus `base` in the `loop` scenarios | every output of the core in every clock is the same, and so is the RAM from `$0002` on | |

For the rule the bench uses the bus of the core and no signal inside it. It follows the C64 cycle with the PHI2 output, takes the address that the core shows at `ramAddr` in the last clock of the VIC half, and looks the byte up in its own copy of the RAM or, for `$1000`-`$1FFF` of the video banks 0 and 2, of the character ROM. So the rule checks the way from the VIC-II's fetch to the RAM cell. It follows the address of the core's VIC-II and cannot notice a VIC-II that fetches from a wrong address: `doc/dev-cpuport/STATUS.md` has a comparison with VICE for that, and the one difference it found.

For the comparison of `new` and `base` every output of the core goes into a hash in every clock, and the hash is printed and restarted once per frame, so a difference shows in the line of its frame. Two things are left out, because they are the subject of the fix:

* `ramDout` goes into the hash in every clock in which the core writes (`ramWE`), except for CPU writes to `$0000`/`$0001`. Outside of write cycles `ramDout` also differs between `new` and `base` while the CPU's address is `$0000` or `$0001` (for example during a read of the port); nothing uses it then, `doc/dev-cpuport/STATUS.md` lists its users in `main.vhd` and `mega65.vhd`.
* `dma_din`, the data bus as the CPU and a DMA master see it, is left out while the RAM delivers one of the two cells: it shows their contents there (the CPU itself takes its port).

This works for the `loop` scenarios because nothing reads the two RAM cells there. In the VICE programs the VIC-II displays them, so `new` and `base` part ways there, as they should.

If the hashes of two source sets differ, the generics `G_TRACE_FROM_US` and `G_TRACE_TO_US` of the bench write one line per clock with the values that go into the hash to `trace.txt`, for a `diff` of the two runs.

## Mutants

Most mutants run in `loop_turbo`, the shortest scenario; two need the DMA request in a chosen cycle, which the bench can only pick without the turbo.

| Mutant | Change of the assignment | Scenario | Noticed by |
|---|---|---|---|
| `m_dma` | without `dma_active = '0'`: a DMA write stores the VIC-II's byte, too | `loop_turbo` | the DMA check |
| `m_dmareq` | `dma_req = '0'` instead of `dma_active = '0'`: the request instead of the state of the core | `loop_pal` | the rule and the DMA check, in the two cycles in which request and state differ |
| `m_cpuwe` | `cpuWe_pre = '1'` instead of `dma_active = '0'`: the write strobe of the stopped CPU | `loop_pal` | the DMA check: the CPU is stopped with a write pending |
| `m_addr2` | `cpuAddr(15 downto 2) = 0`: `$0002` and `$0003` are treated like the port | `loop_turbo` | the comparison with `base` |
| `m_only0` | `cpuAddr = 0` | `loop_turbo` | the rule |
| `m_only1` | `cpuAddr = 1` | `loop_turbo` | the rule |
| `m_vicdi` | `vicDi` instead of `lastVicDi`: the VIC-II's data input of the moment of the write | `loop_turbo` | the rule |
| `m_cpuc` | with `sysCycle = CYCLE_CPUC`: the VIC-II's byte only for a write in the normal slot of the CPU | `loop_turbo` | the rule: the CPU also writes in the turbo slots |
| `m_wrclk` | with `cpu_cyc = '1'`: the VIC-II's byte only in the clock of the write | `loop_turbo` | the check of `ramDout` in every clock of the write cycle |

A mutant with `systemAddr` in place of `cpuAddr` is equivalent for every RAM write (while the core writes, both are the same address) and is not in the list.

## Not covered

The bench has no cartridge (no Ultimax mode, in which the VIC-II fetches from the cartridge), uses the standard character ROM and the video bank 0, and leaves the `pause` and `dma_grace` inputs of the core alone. Its CIAs have no timers, so the 60 Hz interrupt of the KERNAL, which writes `$01`, never runs. It does not contain `main.vhd`: what the cartridge port shows during these writes is in the per-clock traces of `tb_turbo`.
