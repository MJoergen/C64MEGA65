# Directed VIC-II experiments

Short directed simulations that run two VIC-II versions (`video_vicii_656x`) side by side on the lockstep bench and measure what a single register write does: when BA falls, which g-access is the first one in display state, when the vertical border opens, at which pixel a mode change becomes visible, and so on. They test the predictions that were made by reading Fix 1 (`vic_fix1.vhd`) and Fix 2 (`vic_fix2.vhd`) of issue #260.

Simulator: nvc 1.21 (VHDL-2008). The trace uses external names.

## Files

- `tb_lockstep.vhd`: the lockstep bench of `../lockstep` with three additions: the CPU stimulus can set RAM and color RAM (`F`, `V`, `P`, `C`), a read logs the data of both sides, and the trace shows more internal signals (`badLine`, `ColCounter`, `currentPixels`, `waitingPixels_r`, `pixelBgFlag`) and may cover frame -1. The header comment describes the clocking, the bus model and the file formats.
- `vic_wrap_nocrb.vhd`, `vic_wrap_crb.vhd`, `build.sh`, `run.sh`: as in `../lockstep`.
- `dgen.py`: writes one run folder per experiment and case (`lockstep.cfg`, `cpu.txt`, `lp.txt`, `meta.json`).
- `deval.py`: reads `trace.txt`, `ba.txt`, `log.txt` and `diff.txt` of every run folder and prints one result line per run. Each line starts with a check that every write ran in the requested line and cycle: the stimulus player delays an operation while a read of the CPU is stalled by BA, so a write that is meant for a bad line shows up as `MISSING`.
- `run_all.sh`: builds two benches (Fix 1 against Fix 2, and Fix 2 against `vic_fix2_den5.vhd`), runs every experiment one after the other and prints the results.

## Positions and the pixel scale

Line and cycle are counted as in the lockstep bench: cycle 1 of a line is the first cycle in which `debugY` shows the new line, so a regular bad line has BA low from cycle 12 on. Most runs take place in frame -1, the frame that runs from reset to the first wrap to line 0; the setup writes go to lines 2 to 40. `rasterEnable` has no initial value, but every reader compares it with `'1'`, so `'U'` acts as `'0'` there. Runs that need state left over from a display frame (`cellScroll`) run in frame 0.

The trace shows the signals at every `enaPixel` edge, with the values before the edge; `t` is the tick that the edge ends. `colorIndex` changes only at `enaPixel` edges. For a write in cycle W, the pixel scale of the reports is p = 8 (C - W) + (t - 23) / 4 for a sample in cycle C at tick t, so p0 is the `colorIndex` value registered at the edge that ends tick 19 of cycle W.

## Experiments

| Name | Stimulus | Measured |
| --- | --- | --- |
| `D1_pal_nNN` | YSCROLL 0, DEN 0; `$D011` := `$10` in cycle NN of line 48 | first BA-low cycle, first display-state g-access, RC in cycle 15, VC at the end of the line, first sample with `idle` = 0 |
| `D1c_pal_nNN` | the same with `$13` (YSCROLL 3) | BA in lines 47 to 52 |
| `D1_ntsc_nNN` | `D1` in NTSC | as `D1` |
| `D1_pal_n13_f0` | `D1` with NN = 13 in frame 0 | as `D1`; checks that frame -1 gives the same result |
| `D2_*` | DEN changed in the last two cycles of line 47, cycle 1 or the last cycle of line 48, or cycle 1 of line 49 (`up` = 0 to 1, `dn` = 1 to 0), YSCROLL 3 | bad lines in lines 50 to 59, `rasterEnable` at the end of line 49 |
| `D3_d011_XX` | `$D011` = `$1B`, then XX in the last cycle of line 50 | `TBBorder` in line 51, `MainBorder` in line 52 |
| `D6_*_vN` | static text screen, one write in cycle 30 of line 102 (`$D021`, ECM, BMM or MCM set or cleared; `ecm_win`: ECM set and cleared 6 cycles apart), variant N (2 = "10", 0 = "00") | first pixel that differs from line 101, the colors from p-2 to p12, the g-access addresses of cycles 30 to 33 |
| `D5_bmm_clr_rom_vN` | as `D6_bmm_clr_vN`, but with the character base at `$1000` (the character ROM window of banks 0 and 2) | as `D6` |
| `D7_modeXXX` | ECM, BMM, MCM = XXX, color RAM 6, character pattern `%01000000`, a hires sprite over it | `$D01F` read in line 140 |
| `D8_mcm_pair_xN` | MCM 0 to 1 in cycle 30 of line 102, pattern `%00110011`, color RAM 9, XSCROLL N | colors and `currentPixels` from p-2 to p16 |
| `D9_cselN` | side border kept open from line 249 on (CSEL toggled around the right compare), `$3FFF` = `$AA`, CSEL = N at the left edge | pixels of lines 251 to 255 that differ from line 250 |
| `D10_xscroll_sweep` | one `$D016` write in cycle k + 1 (k = 0 to 62) of the k-th line from line 60 on that is not a bad line, XSCROLL changes in every line | lockstep differences |
| `D11_yN` | bitmap mode, XSCROLL 3, YSCROLL N, screen code low nibble = column mod 15 + 1 | colors from the left border edge on in lines 51 and 52 (frame 0) |
| `D4_static` | DEN 1 from line 2 on, random memory, eight sprites, two frames | lockstep differences (Fix 2 against `vic_fix2_den5.vhd` only) |

`vic_fix2_den5.vhd` is `vic_fix2.vhd` with one change: the `rasterEnable` process samples DEN at `rasterX(2 downto 0) = "101"` instead of `"111"` (line 606), that is at the edge that ends tick 7 instead of tick 15.

## How to run

```
./run_all.sh <out_dir> [<folder with vic_fix1.vhd and vic_fix2.vhd>]
```

One simulator process runs at a time; the whole set takes about five minutes. Single experiments:

```
./build.sh ../../../vic/vic_fix1.vhd ../../../vic/vic_fix2.vhd build/f1f2
python3 dgen.py runs D6_ecm_set
./run.sh build/f1f2 runs/D6_ecm_set_v2
python3 deval.py runs --sides Fix1,Fix2 D6_ecm_set
```
