# VIC-II timing regression (issue #260)

This bench simulates the VIC-II of the core, `CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd`, alone and cycle by cycle, in PAL (6569) and NTSC (6567R8). `tb_vic.vhd` drives it with the clock-enable pattern of `fpga64_sid_iec.vhd` (32 ticks of `clk32` per C64 cycle: `phi`, `enaData`, `enaPixel`; the CPU samples BA at the edge that ends `CYCLE_VIC3`) and writes one text line per C64 cycle plus a dump of every pixel. `compare.py` checks each trace against an abstract model of VICE's VIC-II, driven by VICE's cycle tables (`vicii-chip-model.c`, see `REFERENCE.md`). A list of SHA-256 checksums of all traces and pixel dumps (`golden.sha256`) makes any later change of cycle behavior or picture in these scenarios visible, also where VICE has no opinion (for example `ba_dma`, the sprite data counters or the picture).

## How to run

```
CORE/vhdl/test/tb_vic_timing/run.sh                  # the regression
CORE/vhdl/test/tb_vic_timing/run.sh --update-golden  # the regression, then rewrite golden.sha256
CORE/vhdl/test/tb_vic_timing/run.sh diff OTHER.vhd   # repo VIC-II against another video_vicII_656x.vhd
CORE/vhdl/test/tb_vic_timing/mutants.py              # proves that the regression can fail
```

The regression prints one line per scenario and ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`. It passes only if every scenario passes the VICE checks and every checksum matches. `--update-golden` writes the list only if the VICE checks pass.

Requirements: nvc 1.21 or later (VHDL-2008; GHDL 5.1 crashes on the external names that the bench uses to look at `RowCounter`, `ColCounter`, `idle` and `rasterX`), python3, bash 3.2 or later. Environment: `NVC` (default: `nvc` in `PATH`, else `/usr/local/bin/nvc`), `PYTHON` (`python3`), `JOBS` (simulations in parallel, default 4), `VIC` (test another VIC-II file instead of the repo file), `ONLY` (space-separated scenario names), `KEEP` (a directory that keeps the traces, pixel dumps and logs; otherwise a temporary directory is used and removed).

Runtime with `JOBS=2`: the regression 52 s on an idle Mac (175 s while other simulations ran), `diff` about twice as long, `mutants.py` 23 minutes (on the busy machine). A scenario with a frame wrap simulates a whole frame (about 12 s), a late-enable scenario a third of one (about 5 s); with more `JOBS` the regression gets faster in proportion.

## Trace columns

One line per C64 cycle, `KEY=value` pairs:

| Column | Meaning |
| ------ | ------- |
| `L`, `C` | raster line and cycle; cycle 1 is the first cycle after RASTER changed. Line 0 starts one cycle later than the others, so in the trace the last line of a frame has 64 (PAL) or 66 (NTSC) cycles and line 0 has 62 or 64; `compare.py` converts to VICE's numbering, in which every line has 63 or 65 cycles and the RASTER value 0 appears in cycle 2 |
| `BA` | BA as the CPU samples it (edge that ends `CYCLE_VIC3`) |
| `BD` | `ba_dma` at the same moment (DMA grant quirk used by `fpga64_sid_iec.vhd`) |
| `P1` | VIC access in the VIC half (VICE "Phi1"): `P0`..`P7` sprite pointer, `S` sprite data, `R` refresh, `G` graphics (g-access in display state), `I` idle read of `$3FFF`, `E` idle read of `$39FF` (g-access in idle state with ECM) |
| `P2` | CPU half (VICE "Phi2"): `-` the CPU owns the bus, `C` c-access, `S` sprite data, `I` the VIC owns the bus but reads `$3FFF` |
| `RC`, `IDLE` | row counter and idle state at the end of the cycle |
| `IRQ` | `irq_n` at the end of the cycle |
| `X8` | `rasterX / 8`, the VIC's internal X counter in cycle units |
| `VC` | video counter (`ColCounter`) at the end of the cycle |
| `M1`, `M2` | low 6 bits of the address of a sprite data access in the VIC half and the CPU half (the sprite's MC), `..` otherwise |

The pixel dump has one text line per logged raster line: `line: ` followed by one character per pixel, the color index in hex, `h` during hsync, `v` during vsync.

## Stimulus

All scenarios: VM = `$0400`, CB = `$1000`, `$D011` = `$1B` (badlines on the lines where Y AND 7 = 3), sprite pointers to `$2000`, all eight sprite Y positions 100, X positions spread over the screen, raster IRQ on line 100, border and background colors set; the screen holds character 1. Register writes happen in the CPU half of cycle 3 of lines 5 to 36 of frame 0, before anything is logged. The scenarios with a frame wrap also acknowledge the raster IRQ in line 130 and set the raster compare to 0 in line 131, so that the IRQ of line 0 appears in frame 1.

## Scenarios

For PAL (`pal_...`) and NTSC (`ntsc_...`), 30 in all:

| Scenario | What it covers |
| -------- | -------------- |
| `m00`, `m01`, `m06`, `m08`, `m80`, `m81`, `mff` | `$D015` = `$00`, `$01`, `$06`, `$08`, `$80`, `$81`, `$FF`. Logged: lines 98 to 122 (badlines 99, 107, 115; sprite DMA starts in line 100 and ends in line 121, where sprites 3 to 7 fetch their last row in cycles 1 to 10), the last two lines of frame 0 and lines 0 to 2 of frame 1 |
| `ecm` | as `mff` with `$D011` = `$5B` (extended color mode): idle g-accesses read `$39FF`, Idle cycles `$3FFF` |
| `wrapdma` | `mff` with sprite Y = 250: the DMA runs in the lower border, where the VIC goes to idle state (line 250, cycle 58); in NTSC it crosses the frame wrap. Logged up to line 52 of frame 1, which includes the first badline (51) |
| `late53` .. `late57` (PAL), `late54` .. `late58` (NTSC) | `$D015` = `$00`, then `$01` written in that cycle of line 100. Logged: lines 100 to 122 |
| `latebad` | sprite Y = 107, `$D015` = `$00`, then `$01` written in the first check cycle (PAL 55, NTSC 56) of badline 107: the DMA starts at the second check, BA is high in the first check cycle, so the CPU still runs in the cycles after it. Logged: lines 105 to 110 |

## What is checked

`compare.py` runs the VICE model from line 1 of frame 0 on, applies the same register writes and compares every logged cycle:

* BA and both accesses (`BA`, `P1`, `P2`) against the model. The model follows `vicii-cycle.c` and `vicii-fetch.c`: sprite DMA is switched on at a ChkSprDma cycle (PAL 55 and 56, NTSC 56 and 57) and off at UpdateMcBase (cycle 16) once MCBASE reached 63; a g-access in idle state reads `$3FFF`, or `$39FF` with ECM, an Idle cycle always `$3FFF`; a CPU-half access (c-access, sprite data) takes place only after BA has been low for three cycles (VICE: `prefetch_cycles`); a register write lands after the DMA check of its cycle.
* `RC` and `IDLE` in every cycle, `VC` in every cycle in display state (in idle state the VIC does not use it). The RC update must be in cycle 58 and the VC reload in cycle 14.
* `IRQ` in every cycle: the raster IRQ falls in cycle 1, on line 0 in cycle 2.
* The length of every logged line: 63 (PAL) or 65 (NTSC) cycles; every logged cycle must exist in VICE's frame (no line 312 in PAL, no cycle 64 in line 0) and must be logged only once.
* Late enable: the DMA of sprite 0 must start at the first check for a write before the first check cycle, at the second check (BA low from the second check on) for a write in the first check cycle, and not at all for later writes; when it starts at the second check, the VIC does not own the CPU half of the first sprite data cycle (PAL 58, NTSC 59), as in VICE.

The checksums of `golden.sha256` guard what VICE has no model for: the `BD` (`ba_dma`), `X8`, `M1` and `M2` columns, `VC` in idle state, and the pixel dumps (the picture).

NTSC must match VICE without any difference. PAL has exactly one accepted difference class, older than the NTSC fix of issue #260 (`accepted_pal_quirk` in `compare.py`): on a badline on which sprite 0's DMA is active, the VIC owns the CPU half of cycles 55 to 57 and reads `$3FFF` there, where VICE does no access. The CPU cannot notice it, because BA has been low since cycle 12. The rule applies only where BA has been low for at least four cycles in the model, that is where the CPU is stopped (`latebad` shows that the VIC does not take the CPU half while the CPU still runs). Every other difference fails the run.

Known differences to VICE that these scenarios do not reach: the sprite Y-expansion check in NTSC is one cycle late, and sprite X positions from `$188` on are not modeled (the X counter of the real chip stalls at `$184`).

## Judging a change of the VIC-II

`run.sh diff OTHER.vhd` runs the 30 scenarios for the repo file (A) and for `OTHER.vhd` (B). For each scenario it prints the result of the VICE checks of both files, the trace columns that differ (`L<line>C<cycle>:<A>><B>`, bench numbering), and where the pixel dumps differ, as "dot after the VIC hsync rise" relative to the visible window of the core (PAL dots 107 to 488 of raster lines 17 to 286, NTSC dots 112 to 515 of lines 26 to 262 and 0 to 12; from `CORE/vhdl/test/tb_ntsc/run.sh video`). For a new upstream version of the VIC-II:

1. Copy the new file somewhere outside the repo and run `run.sh diff` on it.
2. Every difference must be intended: a VICE check that turns from FAIL to PASS, or a difference that the change describes. Pixel differences inside the visible window change the picture.
3. Take the new file into the submodule, run `run.sh --update-golden`, then `run.sh`, and commit the new `golden.sha256` with the change.

## Mutants

`mutants.py` applies one textual change at a time to the repo VIC-II file and runs `run.sh` with `VIC` pointing to the mutant: the reverts of the functional hunks of the upstream NTSC fix (Videodr0me/C64_MiSTer commit `10063c5`) and single-line changes of cycle constants, BA conditions, the RC update, the raster line end and the idle fetch address, in PAL and NTSC. First it checks that the unmutated file passes `run.sh`; otherwise it stops with `RESULT: FAIL`. A mutant counts as killed only if a VICE check or a checksum fails; any other failure of `run.sh` makes it INVALID. A mutant that cannot change the simulation is marked equivalent, with the reason. The runner calls `run.sh` first with six scenarios and only if they pass with the others (same verdict as a full run, `--full` runs all at once), prints a table and ends with `RESULT: PASS` only if every other mutant is killed. `--list` lists the mutants, `--only F1,T3` runs some of them.

With the VIC-II of WIP-V6-A29 all 22 mutants were killed except F3, which only removes `mode6567R8` from a sensitivity list (equivalent). This full run was made with the 28 scenarios before `latebad`, the completeness checks, the narrower PAL rule and the baseline check of `mutants.py` were added; after these changes F1, F5, F6, T5, T6, T11 and T13 were run again and killed. Every killed mutant fails a VICE check, not only the checksums. Two of them show why the single-sprite masks are needed: a late BA of sprite 1 (T5) is only caught with `$06`, a late BA of sprite 3 (T6) only with `$08`; with all sprites on, the BA of the neighboring sprites covers the change.

## Files

| File | Content |
| ---- | ------- |
| `tb_vic.vhd` | the bench (nvc, VHDL-2008) |
| `compare.py` | the VICE checks of one trace |
| `tracediff.py` | trace and pixel differences of two runs of a scenario (`run.sh diff`) |
| `run.sh` | the runner |
| `golden.sha256` | checksums of all traces and pixel dumps of the repo VIC-II |
| `mutants.py` | the mutant runner |
| `vicii-chip-model.c`, `REFERENCE.md` | VICE's cycle tables and their origin |
