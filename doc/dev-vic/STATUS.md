# VIC-II: upstream fix of the NTSC sprite timing (issue #260): status record

This file records WIP-V6-A29: what changed in the VIC-II and why, what stays as it was, the decisions, how to verify the change and what is open. A session that takes over, or that touches the VIC-II, reads this file first.

## 0. State

**One RTL change: the upstream VIC-II "Fix 1", taken unchanged.** Branch `mh_fix_260` of C64MEGA65, started from `develop` at `ffdebdb` (WIP-V6-A28). Version `WIP-V6-A29`.

| Item | State |
|---|---|
| RTL: submodule `CORE/C64_MiSTerMEGA65` at `1d3585b` (Fix 1, section 1) | done |
| Version string, `VERSIONS.md`, `doc/inofficial.md`, `tests/README.md`, `doc/ntsc.md`, `AGENTS.md` | done |
| Bench `CORE/vhdl/test/tb_vic_timing/` (section 5) | see section 8 |
| Fix 2 (section 4, D2) | not in A29; assessed in `FIX2-ASSESSMENT.md` |
| Vivado build of R3 and R6 | open |
| Hardware test (`tests/README.md`, section `Version WIP-V6-A29`) | open |

## 1. What A29 is and where it comes from

- **The report.** MiSTer issue #69 (https://github.com/MiSTer-devel/C64_MiSTer/issues/69): in NTSC the status area at the bottom of River Raid jumps up by one line and back, at random every 0.5 to 2 seconds. On 2026-10-30 Videodr0me explained the cause there ("VIC lowers BA on cycle 57, versus 56 in VICE"). Issue #260 of C64MEGA65 tracks it for this core; Kugelblitz360 confirmed the glitch on the MEGA65 (WIP-V6-A23).
- **The source.** Videodr0me published two commits in his fork https://github.com/Videodr0me/C64_MiSTer on 2026-11-07, both on top of MiSTer master `88354ba`:
  - **Fix 1**, `10063c5264b1423261711078b0bfd6f4278b167c`, "Fix NTSC VIC-II timing and late sprite 0 BA": only `rtl/video_vicII_656x.vhd`, 23 lines added, 21 removed. His results with VICE test programs in RTL simulation (MiSTer master, then Fix 1): `phi1timing` PAL and NTSC 1/2 to 2/2, `spriteenable1` to `5` PAL and NTSC 6/10 to 10/10, `spritesteal` and `spritesteal_ntsc` 11/20 to 20/20.
  - **Fix 2**, `b507c8a`, "Fix VIC-II mode changes, display timing and raster IRQs" (on top of Fix 1; the same RTL is `e08fc06` at the tip of his branch `vic-display-timing`, which also adds his test bitstreams): 142 lines added and 68 removed, all in the VIC-II except one line of `fpga64_sid_iec.vhd`, with changes in PAL. Not part of A29 (section 4).
  - Videodr0me calls Fix 1 "relatively safe" and Fix 2 "more extensive", and plans a pull request to MiSTer-devel after testing. MiSTer master (`88354ba`) contains neither commit yet.

**A29.** Fix 1 is cherry-picked unchanged into our fork of the core: submodule commit `1d3585b` on the submodule branch `mh_fix_260` (author Videodr0me). The submodule pointer moves from `91090f1` to `1d3585b` (C64MEGA65 commit `c6f085a`). `rtl/video_vicII_656x.vhd` is the only file that changes:

| | Blob of `rtl/video_vicII_656x.vhd` | Identical to |
|---|---|---|
| before (WIP-V6-A28, also branch `reu1764`) | `1d52856` | MiSTer master `88354ba` |
| WIP-V6-A29 | `4b6fa1b` | Videodr0me's `10063c5` |

Our file stays identical to the upstream author's; it carries no local edit. If MiSTer merges Fix 1 unchanged, it is identical to MiSTer master again.

## 2. The bug in plain words

The VIC-II and the CPU share the memory bus. When the VIC-II needs extra cycles, for character data on a badline or for sprite data, it pulls the BA line low, and three cycles later the CPU must have stopped. Exactly *which* cycle BA falls in decides how far a tightly timed program gets before it is paused.

An NTSC C64 (VIC-II 6567R8) has 65 cycles per raster line, a PAL C64 (6569) has 63. The two extra NTSC cycles are idle cycles. On the real chip, and in VICE, one of them sits right before the sprite window and the other one at cycle 10, after the data of sprite 7.

Before 2023 the MiSTer VIC-II had the sprite slots in the right place, but in NTSC the raster line started one cycle too early relative to its fetch schedule. Upstream commit `dfa47f4` (Gyorgy Szombathelyi, 2023-03-31, "VIC-II: fix NTSC slots") corrected the line start by moving *both* extra idle cycles in front of the sprite fetches. According to Videodr0me this fixed the sprite alignment of *Super Mario Bros. 64*, but it pushed the whole NTSC sprite window one cycle too late:

| NTSC event (cycles 1 to 65 of a line) | Real chip and VICE | Before the fix (up to WIP-V6-A28) | WIP-V6-A29 |
|---|---|---|---|
| BA falls for sprite 0 | 56 | 57 | 56 |
| Sprite DMA checks | 56 and 57 | 57 and 58 | 56 and 57 |
| Idle accesses between the last g-access (55) and the pointer of sprite 0 | 56 to 58 | 56 to 59 | 56 to 58 |
| Sprite pointer fetches, sprites 0 to 7 | 59, 61, 63, 65, 2, 4, 6, 8 | 60, 62, 64, 1, 3, 5, 7, 9 | 59, 61, 63, 65, 2, 4, 6, 8 |
| Last BA-low cycle of sprite 7 | 9 | 10 | 9 |
| Cycle 10 | idle access, BA high | data of sprite 7, BA low | idle access, BA high |
| RC / VCBASE update | 58 | 60 | 58 |
| Sprite Y-expansion check | 56 | 58 | 57 |
| Start of the raster line (raster IRQ) | 1 (line 0: 2) | 1 (line 0: 2) | 1 (line 0: 2) |

Videodr0me's explanation of River Raid: because BA falls one cycle late, the CPU now and then reaches the game's `$D011` write early enough to cancel the reset of the character row counter; the non-scrolling status area jumps one line up and immediately back. On a real C64 the CPU is already stopped at that point. River Raid's own code has not been analyzed.

The second bug of Fix 1 exists in PAL and in NTSC: a sprite whose DMA starts at the second of the two DMA checks ("late enable", for example a write to `$D015` or `$D001` that lands in the cycle of the first check, PAL cycle 55). For sprite 0 the old VIC-II started the DMA but never pulled BA low: the CPU was not stopped, and the VIC-II did not take the CPU half of the cycles in which it fetches the sprite data. On the real chip and in VICE, BA falls.

## 3. What changes, and what does not

The complete list of intended behavior changes. State names are those of `video_vicII_656x.vhd`.

NTSC only (`mode6567R8 = '1'`):

- **N1.** The sprite schedule moves one cycle earlier, as in VICE's `cycle_tab_ntsc` (table in section 2). `cycleIdle1` now leads directly to `cycleCalcSprites`; after the data of sprite 7 the state machine goes through `cycleIdle2` (cycle 10) to `cycleRefresh1`.
- **N2.** The raster line still starts at cycle 1: `cycleLast` is now the CPU half of the first cycle of sprite 3 (`cycleSpriteA` with `sprite = 3`). The raster IRQ timing does not change.
- **N3.** The RC / VCBASE update happens in cycle 58 (state `cycleSpriteBa2`), not in cycle 60.
- **N4.** In the two idle slots of the 6567R8 (`cycleIdle2`, `cycleCalcSprites`) the idle fetch address is `$3FFF` also in extended color mode (the ECM masking of address bits 10 and 9 is skipped there).
- **N5.** `baSpriteLast`, which feeds `ba_dma` (the grant of the CPU half to an active DMA master on a badline, `fpga64_sid_iec.vhd`), is sampled in `cycleIdle2` as well as in `cycleRefresh1`. On an NTSC badline that follows sprite 7, `ba_dma` is 1 in cycles 10 to 13 instead of 11 to 13; BA is high in cycles 10 and 11, so the granted BA-low cycles stay 12 and 13.
- **N6.** Signals derived from the sprite counter move with the schedule: the internal border helper `hBlack` starts one cycle earlier (at `sprite = 2`) and ends half a cycle earlier (`cycleRefresh1` now begins in the CPU half of cycle 10). This changes 4 pixels per line, dots 101 to 104 after the rise of the VIC-II hsync, outside the window that the core shows (dots 112 to 516).

PAL and NTSC:

- **B1.** BA for sprite 0 is asserted at either sprite DMA check (`cycleCalcSprites` or `cycleSpriteBa1`). New behavior arises only when the DMA of sprite 0 starts at the second check. In PAL, with a `$D015` write that lands in cycle 55, BA is now low in cycles 56 to 59 (before: never); a write in cycle 53, 54, 56 or 57 behaves as before. The VIC-II takes the CPU half of cycle 59 but not that of cycle 58, in which BA has been low for only two cycles.

What does not change:

- **PAL** (`mode6569`), for every stimulus that does not start the DMA of sprite 0 at the second check, behaves bit-identically at every port of the VIC-II (`ba`, `ba_dma`, `vicAddr`, `addrValid`, `do`, `irq_n`, `colorIndex`, `hSync`, `vSync`, `turbo_state`, the debug ports) in every clock.
- The line length (63 or 65 cycles), the line count, the start of the raster line and the raster IRQ in both standards; the NTSC picture inside the window the core shows (404 x 250, same offsets).
- No file outside `rtl/video_vicII_656x.vhd` changes: the clocking of the VIC-II in `fpga64_sid_iec.vhd` (32 ticks of `clk32` per C64 cycle; the CPU samples BA at the edge that ends `CYCLE_VIC3`), the bus logic, `main.vhd`, the expansion port logic. Hardware cartridges see `cart_ba_o` for sprites one cycle earlier in NTSC, as on a real NTSC C64; the logic around it reacts to the edges of BA, not to their cycle number.
- `mode6567old` and `mode6572` (both constant `'0'` in this core) get only B1; their state sequence is unchanged.

## 4. Decisions

| # | Decision | Why |
|---|---|---|
| D1 | Fix 1 goes in unchanged, byte-identical to `10063c5`. | The upstream author's code, reviewed and measured here, stays the single version: no fork of the VIC-II that has to be carried and merged later. |
| D2 | Fix 2 is not part of A29. Its assessment is `FIX2-ASSESSMENT.md`. | It is about five times larger, changes PAL in several places (mode-switch fetches, display timing, raster IRQs) and touches `fpga64_sid_iec.vhd`; V6 puts PAL stability first. |
| D3 | Differences to VICE that remain with Fix 1 (section 6) are reported upstream, not patched locally. | Same reason as D1. |
| D4 | The NTSC-only prototype of the analysis of November 2026 is not used. | It predates the upstream source; Fix 1 has the same BA and fetch schedule in NTSC, and D1 applies. |
| D5 | B1 is accepted in PAL. | It moves the VIC-II towards the real chip and VICE, only in the late-enable case; the demo regression of `tests/README.md` covers PAL. |

## 5. How to verify

- **`CORE/vhdl/test/tb_vic_timing/`**: the regression for any change of the cycle behavior of the VIC-II. `run.sh` prints `RESULT: PASS` or `RESULT: FAIL ...`; `run.sh diff` with the path of another VIC-II file compares the two files clock by clock; `mutants.py` is its mutant runner. It needs nvc (GHDL 5.1 crashes on the external names of the bench). Its README describes the scenarios.
- **Benches that contain the real VIC-II:** `CORE/vhdl/test/tb_ntsc/run.sh all` (video geometry and crop in PAL and NTSC), `CORE/vhdl/test/tb_turbo/` (the whole `fpga64_sid_iec`).
- **Hardware:** `tests/README.md`, section `Version WIP-V6-A29`.

## 6. Known remaining differences to VICE

- **NTSC, sprite Y-expansion check:** cycle 57 instead of 56 (before the fix: 58).
- **NTSC, sprite X positions from `$188` on**, including the NTSC-only left-edge positions `$1F8` to `$1FF`: the X counter of a real 6567R8 holds `$184` for three half-cycles, the core counts on linearly, so such sprites are very likely shown 8 pixels too far left. Pre-existing, also in MiSTer, unrelated to River Raid; found by reading the code and VICE's table, not by simulation.
- **PAL, unchanged quirk:** after a badline with sprite 0 active, the VIC-II takes the CPU half of cycles 55 to 57 and reads `$3FFF` there; the CPU is stopped anyway.
- **A PAL/NTSC switch in the middle of a line** can give one line of a wrong length once; this does not matter in the core, which soft-resets the C64 on every switch (`mode_change_reset_proc` in `main.vhd`).

## 7. For the merge of branch `reu1764`

- `reu1764` has the old VIC-II file (blob `1d52856`). Its submodule commit `98492d1` branched off at `650c6b5` and changes only `rtl/fpga64_sid_iec.vhd`; A29 changes only `rtl/video_vicII_656x.vhd`, so the two submodule branches merge without overlap.
- Its benches `CORE/vhdl/test/tb_vicdma/` and `CORE/vhdl/test/tb_recirq/` contain the real VIC-II. Run them again with the VIC-II of A29 after the merge.
- With B1, BA can fall a few ticks into the VIC half when a sprite enable lands right before a DMA check. The DMA logic of that branch (`cart_dma_ba_proc`, `core_dma_grace`, `cart_ba_recharge`, `cart_ba_drive_high`) must tolerate a BA that falls there.

## 8. Verification results

@TODO

## 9. Independent reviews

@TODO
