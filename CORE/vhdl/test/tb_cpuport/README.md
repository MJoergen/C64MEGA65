# The RAM under the CPU port (issue #272)

A 6510 write to `$0000` or `$0001` goes into the port of the CPU. The 6510 does not drive the data bus in such a cycle, but it puts out the address and pulls R/W low, so the RAM cell underneath gets what the bus still holds from the first half of the cycle: the byte that the VIC-II fetched. In the core this is one assignment in `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd`:

```
ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' else cpuDo;
```

The bench runs the real core with the two test programs of VICE (`tests/cpu-port`), once with this assignment (`new`) and once with `ramDout <= cpuDo` (`base`), and checks that the assignment changes nothing else. Background: `doc/developers/pla.md`, section "The RAM under the CPU port".

## How to run

```
CORE/vhdl/test/tb_cpuport/run.sh [quick|all] [--keep]
```

* `quick`: the six scenarios on `new` and on `base` (12 simulations).
* `all` (default): `quick` plus the nine mutants of the assignment (21 simulations).
* `--keep`: keeps the build directory and prints its path.

Ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`. Needs nvc (`NVC`, default `/usr/local/bin/nvc`), python3 and `xxd`; `cl65` of cc65 (`CL65`) if it is installed, to compare `portloop.prg` with a fresh build of `portloop.s`. `JOBS` (default 2) sets the number of parallel simulations. One simulation takes about 5 minutes, most of it for the start of the KERNAL (2.2 seconds of C64 time); with `JOBS=6` on an idle machine `quick` takes about 10 and `all` about 15 minutes.

## What is simulated

The complete `fpga64_sid_iec` with the real T65, VIC-II, bus logic, ROMs and color RAM. The CIAs and the SID are the register stubs of `../tb_turbo/tb_turbo_stubs.vhd` (no timers, so the KERNAL runs without its 60 Hz interrupt). Around the core: the 64 kB RAM as in `mega65.vhd`, and CIA 1 as `keyboard.vhd` shows it with no key pressed. The KERNAL runs to `READY.`, then the bench puts the program into the RAM as `prg_loader.vhd` does and types `RUN` or `SYS49152`. `run.sh` patches copies of the sources for the simulator: the two patches of `tb_turbo`, and the power-up value of the refresh counter of the VIC-II (the bench fails on any clock with an undefined RAM address).

| Scenario | Program | Machine |
|---|---|---|
| `test1`, `test1_ntsc` | `ram0001-test1.prg` | PAL, NTSC |
| `ef2` | `ef2-inst4a.prg` | PAL |
| `loop_pal`, `loop_ntsc` | `portloop.prg` | PAL, NTSC |
| `loop_turbo` | `portloop.prg` | PAL, turbo 4x from the reset on |

`portloop.s` switches on all eight sprites and writes the port in a loop of 29 cycles, so that the writes meet every cycle of the raster line in which the CPU can write, also the cycles after BA fell. In the `loop` scenarios the bench also acts once as a DMA master, as an REU does: it writes, reads and writes `$0000` and `$0001`. The request comes in the middle of a cycle in which the CPU writes the port, and it ends in the middle of the last DMA write.

## Checks

* The VICE programs report by a write to `$D7FF` and by the border color: `new` passes (green border), `base` fails.
* For every CPU write to `$0000`/`$0001` the RAM gets the byte of the VIC-II of that cycle, and `ramDout` shows it in every clock of the write (`main.vhd` puts it on the data lines of the cartridge port). The bench takes the address from `ramAddr` in the last clock of the VIC half and looks the byte up in its own copy of the RAM and the character ROM. `new`: no exception, and at least 10000 such writes in the `loop` scenarios; `base`: exceptions.
* DMA writes to `$0000`/`$0001` store the byte of the DMA master, DMA reads return the RAM cells.
* `new` against `base` in the `loop` scenarios: a hash of every output of the core in every clock, printed per frame, has to be the same. Left out: `ramDout` of a CPU write to the port, and `dma_din` while the RAM delivers one of the two cells. The generics `G_TRACE_FROM_US` and `G_TRACE_TO_US` write a trace for a `diff`.

The mutants (`evaluate.py`) change the condition of the assignment: no DMA condition, the DMA request or the write strobe instead of `dma_active`, `$0002`/`$0003` included, only `$0000` or only `$0001`, `vicDi` instead of `lastVicDi`, only in `CYCLE_CPUC`, only in the clock of the write. Each one has to be noticed.

## Not covered

No cartridge (no Ultimax mode), only the standard character ROM and video bank 0, no `pause` and `dma_grace`, no CIA timers. The check follows the address of the VIC-II of the core, so it cannot notice a VIC-II that fetches from a wrong address (the known difference to VICE is in `doc/developers/pla.md`, section "Known differences"). What the cartridge port shows during these writes is in the traces of `tb_turbo`.
