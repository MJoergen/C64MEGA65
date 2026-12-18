# tb_vic_timing: the VIC-II cycle by cycle

Regression for every change of the cycle behavior of `CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd` ([issue #260](https://github.com/MJoergen/C64MEGA65/issues/260)). Background: `doc/developers/vic-ii.md`, sections "Who has the bus when" and "Fix 1 of Videodr0me".

```
CORE/vhdl/test/tb_vic_timing/run.sh                  # the regression, under a minute
CORE/vhdl/test/tb_vic_timing/run.sh --update-golden  # the same, then rewrite golden.sha256
CORE/vhdl/test/tb_vic_timing/run.sh diff OTHER.vhd   # our VIC-II against another file
CORE/vhdl/test/tb_vic_timing/mutants.py              # broken copies, about 25 minutes
```

Needs nvc 1.21 (GHDL 5.1 crashes on the external names of the bench) and python3. Environment: `NVC`, `PYTHON`, `JOBS` (default 4), `VIC` (another VIC-II file), `ONLY` (scenario names), `KEEP` (a directory for traces and logs). Ends with `RESULT: PASS` or `RESULT: FAIL ...`, `diff` with `RESULT: IDENTICAL` or `RESULT: DIFFERENT ...`.

`tb_vic.vhd` runs the real VIC-II alone, with the clock enables of `fpga64_sid_iec.vhd`, and writes one line per C64 cycle and a dump of every pixel. `compare.py` checks every trace against a model of VICE's VIC-II that reads VICE's cycle tables (`vicii-chip-model.c`, origin in `REFERENCE.md`). The checksums in `golden.sha256` guard everything that VICE has no opinion about, the picture included. `--update-golden` writes them only if the VICE checks pass.

## Scenarios

30 in all, the same 15 in PAL (6569) and in NTSC (6567R8): the sprite masks `$00`, `$01`, `$06`, `$08`, `$80`, `$81`, `$FF` (some BA changes show only with single sprites), extended color mode, sprite DMA across the frame wrap, sprite 0 enabled in each cycle around the DMA checks, and enabled in the first check cycle of a badline. The register writes happen in frame 0 before anything is logged.

## Trace columns

| Column | Meaning |
|---|---|
| `L`, `C` | raster line and cycle (cycle 1 is the first one after RASTER changed; `compare.py` converts to VICE's numbering) |
| `BA`, `BD` | BA as the CPU samples it (end of `CYCLE_VIC3`), and `ba_dma` |
| `P1` | access in the VIC half: `P0`..`P7` sprite pointer, `S` sprite data, `R` refresh, `G` graphics, `I` idle read of `$3FFF`, `E` idle read of `$39FF` (ECM) |
| `P2` | CPU half: `-` CPU, `C` c-access, `S` sprite data, `I` the VIC-II owns the bus and reads `$3FFF` |
| `RC`, `IDLE`, `VC`, `IRQ` | row counter, idle state, video counter and `irq_n` at the end of the cycle |
| `X8`, `M1`, `M2` | `rasterX / 8`, and the sprite data address (MC) in the VIC half and the CPU half |

## What `compare.py` checks

BA and both accesses in every cycle; `RC`, `IDLE`, `VC` (in display state) and `IRQ`; the length of every line (63 or 65 cycles); the start of sprite 0's DMA for each enable cycle. NTSC has to match VICE without a difference. PAL has one accepted difference (`accepted_pal_quirk`): on a badline with sprite 0 active the VIC-II reads `$3FFF` in the CPU half of cycles 55 to 57, where the CPU is stopped anyway. The known differences to VICE are in "Known limits" of the chapter.

## A new VIC-II from upstream

1. Put the new file outside the repository and run `run.sh diff` on it. It prints the VICE verdict of both files, the trace columns that differ and where the pixels differ.
2. Every difference has to be one that the change intends. A pixel difference inside the visible window changes the picture.
3. Take the file into the submodule, run `run.sh --update-golden` and `run.sh`, and commit the new `golden.sha256` with it.

`mutants.py` (`--list`, `--only F1,T3`, `--full`) reverts the hunks of Fix 1 and changes cycle constants, BA conditions and fetch addresses one at a time; each has to fail a VICE check or a checksum.
