# VIC-II lockstep bench

Two VIC-II models (`video_vicii_656x`) run side by side with identical inputs in every `clk32` tick. Every output is compared in every tick: `ba`, `ba_dma`, `vicAddr`, `addrValid`, `do`, `irq_n`, `colorIndex`, `hSync`, `vSync`, `turbo_state`, `vicRefresh`, `debugX`, `debugY`. The bench answers: for which register writes, in which line and cycle, do two VIC versions behave differently at their ports?

Simulator: nvc 1.21 (VHDL-2008). The trace uses external names.

## Files

- `tb_lockstep.vhd`: the bench. The header comment describes the clocking, the bus model and the file formats.
- `vic_wrap_nocrb.vhd`, `vic_wrap_crb.vhd`: a wrapper with one port list for every VIC version. The second one passes `charRomBank` on (only for sources that have the port).
- `build.sh`: compiles side A into library `vica` and side B into library `vicb`, then elaborates the bench.
- `run.sh`: runs the bench in a run folder. `queue.sh`: runs several run folders one after the other. `dynqueue.sh`: a worker that takes run folders from a shared job file (one line `<build_dir>:<run_dir>` per run; `STOP` ends it).
- `gen.py`: writes a run folder (`lockstep.cfg`, `cpu.txt`, `lp.txt`, `trials.json`) for one stimulus class.
- `topsweep.py`: writes one short run per write cycle for the DEN sweep around line 48 and summarizes the BA pattern of both sides.
- `analyze.py`: attributes the differences of one or more run folders to their trials. `summarize.py`: groups the trials of `analyze.py --tsv` files by stimulus and reports the cycle coverage of the DENSE class.
- `perwrite.py`: assigns every difference to the latest register write before it (trial writes and restore writes alike) and lists, per changed bit, direction and line type, the executed cycles with and without a difference.
- `repro.py`: replays one trial of a run as a short directed run with a trace of both sides. `showtrace.py`: prints the trace rows in which the two sides differ.
- `mkvariant.py`: builds an intermediate VIC version, Fix 1 plus chosen hunk groups of Fix 2, to attribute a difference to a hunk group.

## Bus model

The bench replicates `fpga64_sid_iec.vhd` and `fpga64_buslogic.vhd`:

- 32 ticks per C64 cycle (tick = `sysCycle` index); `phi` is high in ticks 16 to 31, `enaData` in ticks 15 and 31, `enaPixel` in ticks 3, 7, 11, 15, 19, 23, 27 and 31.
- CPU address, data and write enable change at the end of tick 31. `cpuHasBus` is set at the end of tick 15 if BA is high or the CPU writes, and cleared at the end of tick 31. `cs` is high when the address is in `$D000` to `$D3FF` and the CPU has the bus.
- `di` is the `vicBus` register (CPU write data to the VIC, else `$FF`) while `addrValid` is low, else the RAM output. RAM and color RAM are read in every tick with one tick of latency at `systemAddr`.
- `diColor` is the low nibble of the CPU data bus while `addrValid` is low.
- The CPU stimulus runs an access in every cycle. A read that finds BA low stalls and is repeated (RDY); a write is never stalled. Idle cycles read a pseudo-random RAM address.
- RAM (16 KB, one VIC bank) and color RAM hold pseudo-random data; every trial reseeds them.
- Light pen pulses go to `lp_n` at any tick.

Line and cycle are counted by the bench: cycle 1 of a line is the cycle in whose tick 0 `debugY` shows the new line; on line 0 `debugY` changes one cycle later.

## Stimulus classes

Every trial frame starts with a restore block in lines 2 and 3: `$D01A` := 0, all registers, reads of `$D01E` and `$D01F`, `$D019` := `$FF`, `$D01A` := value. Lines 2 and 3 are in the vertical border and are never bad lines, in PAL and in NTSC.

| Class | Stimulus |
| --- | --- |
| RESET | reset, then `$D01A` := `$01` without an acknowledge of `$D019` first |
| STATIC | a random configuration (all 8 combinations of ECM, BMM and MCM, XSCROLL, YSCROLL, CSEL, RSEL, DEN, `$D018`, sprites anywhere including the borders and X of `$180` and above, expansion, multicolor, priority, colors), then no write for `--hold` frames |
| SINGLE | a random configuration, then one write at a random line and cycle between line 4 and line 1 of the next frame; the lines 47 to 56, 246 to 252 and the first and last lines of the frame are drawn more often; targeted values (single-bit toggles of ECM, BMM, DEN, RSEL, MCM, CSEL, XSCROLL and YSCROLL changes, `$D012` set to the current line and its neighbors) or random values |
| DOUBLE | two writes to the same register 1 to 10 cycles apart: a bit toggled and toggled back; for `$D012` and `$D011` bit 7 the compare line is moved away from the current line and back, with an acknowledge of `$D019` before, in between or none |
| SPLIT | writes in every second line, only in the given cycles (horizontal border or blanking) |
| RANDOM | random writes and reads at random cycles, light pen pulses |
| DENSE | per frame: one top trial (DEN, RSEL or YSCROLL changed in lines 47 to 56, restored two lines later), one mode-bit trial every 4 lines from line 60 to line 240 (ECM, BMM, MCM, CSEL toggled or XSCROLL changed at a stratified cycle, restored one or two lines later; bad lines and other lines alternate), one bottom trial (lines 246 to 252) |
| IRQD | one raster IRQ trial every 4 lines: the compare value is set in line k-1 and `$D019` acknowledged; in line k two writes 1 to 10 cycles apart move the compare value away from line k and back, or onto line k and away (`$D012`, or bit 7 of `$D011`), with no acknowledge, one just before the first write or one in between; `$D019` is acknowledged in line k+2 |

The DEN sweep (`topsweep.py`) starts a fresh run per write cycle: the VIC starts at line 0 after reset, so a run that stops at line 60 costs about a fifth of a frame. Cases: DEN 0 to 1 in every cycle of line 48 with YSCROLL 0 and 3, DEN 1 to 0 in every cycle of lines 47 and 48, DEN 0 to 1 in the last cycle of line 47 and the first cycle of line 49.

A trial of STATIC, SINGLE, DOUBLE, SPLIT and RANDOM lasts one frame, from the restore block to the next restore block; DENSE and IRQD trials last 4 lines. `analyze.py` reports differences before the trial's first stimulus as SETUP (state carried over from the previous trial) and marks differences that last until the next restore block as persisting.

## How to run

```
./build.sh ../../vic/vic_fix1.vhd ../../vic/vic_fix2.vhd build/f1f2
python3 gen.py SINGLE runs/single_pal --ntsc 0 --seed 201 --trials 30
./run.sh build/f1f2 runs/single_pal
python3 analyze.py runs/single_pal --tsv single_pal.tsv
python3 repro.py runs/single_pal 7 runs/repro7 --frames 1 --trace 50,52
./run.sh build/f1f2 runs/repro7          # trace in runs/repro7/trace.txt
python3 showtrace.py runs/repro7/trace.txt --fields col,a,di,rx
python3 topsweep.py gen runs/sweep       # then run every folder below runs/sweep
python3 topsweep.py sum runs/sweep
python3 mkvariant.py ../../vic/vic_fix1.vhd ../../vic/vic_fix2.vhd f1_H4.vhd H4
```

`mkvariant.py` adds the `fetchBMM` register process of the H1 hunk when H6 is chosen without H1, because H6 reads it. A CPU write cannot be executed while the VIC holds the bus: on bad lines, writes aimed at cycles 13 to 55 run in cycle 56; `log.txt` records the executed cycle.

`gen.py --variant` selects the `variant` input (0 NMOS, 1 HMOS, 2 old HMOS as in the core) and `--crb` the `charRomBank` input. A PAL frame takes about 30 seconds of simulation for both sides together.

Validity checks: the same source on both sides must give no difference; the original VIC against Fix 1 in NTSC must give differences on every line; a one-line mutant of the pixel path must be caught by STATIC.
