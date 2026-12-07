# Upstream VIC-II "Fix 2": assessment for the C64 core (issue #260)

Videodr0me published two VIC-II changes for the MiSTer C64 core on 2026-11-07. The first one ("Fix 1") is WIP-V6-A29 of this core, see `STATUS.md` in this folder. The second one ("Fix 2") is in no version. This document says what Fix 2 changes, whether the new behavior is right, what it would mean for this core and what it would need before it ships. The yardsticks are the VIC-II of A29 (compared in simulation, clock by clock) and the cycle-exact VIC-II of the VICE emulator (x64sc, compared by reading and by directed simulations). Nothing here was tested on hardware. State: 2026-12-07.

## 0. Verdict

**Recommendation: do not take Fix 2 into V6 as it stands today. Keep it as a candidate for an alpha of its own, to be built when the four conditions below are met. If they are not met before the regression test of the V6 beta starts, Fix 2 waits for the version after V6.**

What speaks for Fix 2:

- **It goes in the right direction and is easy to check.** Each of its five mechanisms has a counterpart in VICE's cycle-exact VIC-II (section 2). For the pixel at which a write to ECM, BMM or MCM changes the picture there is a second reference: VICE's PAL reference pictures, made by hand and matched against one C64 with a 6569 and one C64C with an 8565. In the positions that were measured in these pictures (where the mode switches of three test sections take effect), the branch of Fix 2 that our core would run agrees with the 8565 picture to the pixel and the other branch with the 6569 picture; A29 agrees with neither. VICE's notes warn that such delays can vary with the chip and its temperature, so this supports Fix 2 but does not prove it.
- **In simulation, ordinary use shows no difference.** The two VIC-II versions were compared clock by clock under generated register writes (section 3). A picture without register writes was identical in all legal modes, except for a strip of at most 7 pixels at the left edge of the first display line in two of them. Raster splits that write in the border or in the blanking made no difference. Writes to the mode bits made a difference when they happened inside the visible part of a line: one fetch and up to 29 pixels, healed after one or two lines. Writes to the mode bits outside the visible part and writes to XSCROLL and CSEL made no difference of their own. Every raster interrupt of A29 also happens with Fix 2, in the same clock; Fix 2 adds interrupts only when a program makes the compare value match a second time within one raster line, which is also what VICE does. No program has run with Fix 2 in this core yet: the demo regression on hardware has to confirm this.

What speaks against taking it now:

- **It contains one proven regression.** When a program switches DEN on in the middle of raster line 48 and line 48 is itself a bad line (YSCROLL 0), the VIC-II starts that bad line one cycle later than A29 and VICE do, and the whole picture of that frame is shifted by one character (section 4.2). The cause is one line of code, and a one-line correction has been simulated. It should come from upstream, not from us.
- **Our core would run the part of Fix 2 that MiSTer does not run by default.** MiSTer's default VIC-II setting is `656x`; our core is hard-wired to `Early 856x`, which takes another branch in three places (section 5.2). Mid-line mode splits would then follow the timing of a C64C, and the two demos that the commit message names possibly need the `656x` branch.
- **No test of it has been published, and it has never run on a MEGA65.** There is no pull request upstream and no test report from anybody. The author himself calls it "more extensive" and asks for thorough testing.
- **The gain for users is small.** It corrects what four of VICE's 21 DEN test programs check, the pixel timing of mid-line mode splits, a rare interrupt case and what is shown when the side border is kept open inside the upper or lower border. Whether it cures any of the small glitches that our demo list records is not known.

The conditions for an alpha with Fix 2:

1. A29 (Fix 1) is confirmed on hardware first, so that a later finding can be attributed.
2. The DEN regression is reported to Videodr0me, and the corrected version comes from him (our VIC-II file stays identical to a version that he published).
3. VICE's test programs have run in a simulation of our core with `variant` "10", A29 against Fix 2 (section 6.1; estimated: two to four days of work for the harness, one night of simulation).
4. A decision on the chip variant (issue #120): stay with `Early 856x` and accept C64C timing for mode splits, or make the variant selectable.

If Fix 2 is then built, it should be an alpha of its own, with nothing else in it, and early enough for the 220-demo regression of the V6 beta. It is one submodule commit and can be taken back at any time.

One step costs nothing and helps now: whoever tests Videodr0me's MiSTer build of Fix 2 should select `Early 856x` in the MiSTer menu. With the default setting the test runs a branch that our core does not use.

The risks in plain words. If Fix 2 is taken too early: a demo or game that relies on today's behavior in one of the changed corners shows a glitch that it did not show before, and the cause is hard to find because pixel pipeline, bad line logic and raster interrupt all changed at once. If Fix 2 is not taken: nothing gets worse than it has been for years; four of VICE's DEN test programs keep failing, and mid-line mode splits stay two to three pixels away from what VICE's reference picture shows for an 8565.

## 1. What Fix 2 is

| | |
|---|---|
| Commit | `b507c8ace7b11f2124408c45ed7e51399bf0955c` in https://github.com/Videodr0me/C64_MiSTer, "Fix VIC-II mode changes, display timing and raster IRQs", 2026-11-07, on top of Fix 1 (`10063c5`). The tip of his branch `vic-display-timing`, `e08fc06`, has the same sources and adds two test bitstreams for MiSTer. |
| Size | `rtl/video_vicII_656x.vhd`: 141 lines added, 68 removed. `rtl/fpga64_sid_iec.vhd`: one line, a new VIC port (section 5.1). |
| His results (commit message) | VICE test programs in his RTL simulation, MiSTer master against this commit: dentest PAL 17 of 21 programs before, 21 of 21 after; dentest NTSC 21 of 21 before and after; vicii_reg_timing PAL 0 of 3 before, 3 of 3 after; rasterirq_hold PAL fails before and after; an own test for a second raster interrupt within one line 2 of 6 before, 6 of 6 after. "This restores the flashing letters in Errata part 2 and Conclusion and improves Modesplit output." |
| His own rating | Issue #260, 2026-11-07: "Please test thoroughly, then I will create PR in Mister-devel. [...] Fix1 should be relatively safe, fix2 is more extensive." MiSTer issue 69, 2026-10-30: "Changing vic timing is extremely delicate and needs lots of verification against critical demos and games." |
| Upstream state on 2026-12-06 | No pull request for either fix in MiSTer-devel/C64_MiSTer (master is `88354ba`). No commit in his fork after 2026-11-07. Nobody has posted a test result for Fix 2, neither in issue #260 nor in MiSTer issue 69. |

**What kind of change it is.** Fix 2 is not a tuning of constants. It replaces five mechanisms of the VIC-II model by the way VICE models them, and in the pixel generator by what VICE's reference pictures of real machines show (section 2). For each of the five there is a function in VICE's source that does the same thing. That makes the change easy to check and is the main reason to trust its direction.

## 2. What changes, group by group

Terms used below. A raster line has the cycles 1 to 63 in PAL and 1 to 65 in NTSC, counted as VICE and the VIC-II literature count them. "A write in cycle n" means: the CPU writes the register in the second half of cycle n. Pixels are counted on a scale p: p0 is the first pixel that shows the new color when the CPU writes a color register (for example `$D021`) in the same cycle, in our core with `variant` "10"; p8 is the same position one cycle later. Line numbers are those of the Fix 2 file (`rtl/video_vicII_656x.vhd` at `e08fc06`) and of VICE's sources at commit `72b2ec5` of github.com/VICE-Team/svn-mirror, folder `vice/src/viciisc/`.

| Group | Fix 2 file | What changes | VICE counterpart |
|---|---|---|---|
| Raster interrupt | lines 849 to 861 | The interrupt flag is set on every change of the raster compare from "no match" to "match". A29 sets it at most once per raster line. | `vicii-cycle.c`, lines 472 to 483 |
| DEN and bad lines | lines 602 to 616 | DEN is looked at once per cycle on line 48 and once more in the first cycle of line 49. A29 looks at it in every clock of line 48. | `vicii-cycle.c`, lines 228 to 233 and 532 to 535 |
| Vertical border | lines 959 to 969 and 1044 to 1051 | The top of the display window is checked once per cycle. While the vertical border is on, the pixel shifter gets zero bits. | `vicii-cycle.c`, lines 165 to 173 and 486 to 491; `vicii-draw-cycle.c`, lines 272 to 298 |
| Graphics fetch after a mode change | lines 444 to 522 | The fetch that follows a write to BMM or ECM uses the address of the old mode (856x) or a mixed address (656x). A29 uses the new mode at once. | `vicii-fetch.c`, lines 266 to 315; `vicii-cycle.c`, line 617 |
| Pixel generator | lines 746 to 747, 1004 to 1103, 1379 to 1431, 1717 | The pixel at which a write to ECM, BMM or MCM changes the picture moves, by chip variant. Multicolor pairing restarts when MCM is switched on. The scroll value is latched per character cell. | `vicii-draw-cycle.c`, lines 147 to 200 and 231 to 299 |

### 2.1 Raster interrupt

A29 sets the raster interrupt flag (bit 0 of `$D019`) when the raster line equals the compare value and the flag has not been set in this line yet; a lock (`rasterIrqDone`) is released when the next line starts. Fix 2 has no lock: it sets the flag in the clock after the comparison changed from "not equal" to "equal". VICE does the same once per cycle ("Trigger a raster IRQ if the raster comparison goes from non-match to match").

The two rules were compared in simulation with random writes to `$D011` (bit 7), `$D012`, `$D019` and `$D01A` in 30 percent of all cycles (20 PAL frames and 12 NTSC frames, 19 million clocks; with further runs that include resets and the complete Fix 2, 35 million clocks), with the start values of an FPGA:

- Every setting of the flag in A29 also happens with Fix 2, in the same clock (5053 cases in PAL, 2570 in NTSC; none the other way).
- Fix 2 sets the flag in further cases (4859 in PAL, 2649 in NTSC). Every one of them is a second or later match within the same raster line: the compare value was moved away from the current line and back to it. Software sees such a case only if it has acknowledged the first interrupt of the line in between.
- Against a model of VICE's rule, Fix 2 has no difference of this kind left. Both fixes differ from VICE in one other case, which Fix 2 does not touch: a write of the compare value in the last cycle of a line (section 4.3).

The reason is simple: the compare value changes four clock ticks after a cycle boundary and the raster line changes exactly at one, so a match can never continue across a line change. The first match of a line is therefore always an edge, and the lock of A29 only suppressed later ones.

What this means for software: the usual idioms (acknowledge by `STA`, `ASL`, `INC` or `DEC` on `$D019`; setting the next line in `$D012` in the handler; the double interrupt for a stable raster; interrupts on line 0 and on the last line; the KERNAL's own setting `$D011 = $9B`, `$D012 = $37`) behave the same with both fixes. This follows from the argument above and from the random runs, which also contained read-modify-write accesses; the idioms were not simulated one by one. A different result needs two writes that move the compare value away and back within one line, for example a handler that sets bit 7 of `$D011` and clears it again while the low eight bits match. According to VICE that gives a second interrupt, and Fix 2 delivers it. No test on a real chip is known for this case.

### 2.2 DEN and the bad lines

Bad lines are possible in a frame if the DEN bit of `$D011` was set at some time during raster line 48. A29 checks this in every clock while the raster counter shows 48. Because a register write takes effect four clock ticks after the cycle boundary, the window of write cycles that count is one cycle early at both ends. Fix 2 checks once per cycle, in every cycle of line 48 and once more in the first cycle of line 49, which is what VICE does. The result for the write cycles at the edges (PAL; read from the sources and confirmed by the DEN sweep of section 3):

| Write to `$D011` | VICE | A29 | Fix 2 |
|---|---|---|---|
| DEN 0 to 1 in cycle 62 or 63 of line 47, or in cycle 1 of line 48 | bad lines on | on | on |
| DEN 1 to 0 in cycle 63 of line 47 | off | **on** | off |
| DEN 1 to 0 in cycle 1 of line 48 | on | on | on |
| DEN 0 to 1 in cycle 63 of line 48 | on | **off** | on |
| DEN 0 to 1 in cycle 1 of line 49 | off | off | off |

These are the cases that VICE's dentest programs `den01-49-1` and `den10-48-1` test. The new sampling has a side effect that is a regression, see section 4.2.

### 2.3 Vertical border

**Top of the display window.** The vertical border flip-flop is reset when the raster line is the first line of the window (51 with 25 rows, 55 with 24 rows) and DEN is set. A29 checks this at every pixel. Right after a write to `$D011` it sees the new RSEL and still the old DEN for four ticks, which can open the border although the write cleared DEN. Fix 2 checks once per cycle, after both bits have changed, as VICE does. The two fixes differ only for a write to `$D011` in the last cycle of line 50 or 54; VICE's dentest programs `den10-51-0` and `denrsel-0` test this.

**Graphics under the vertical border.** While the vertical border flip-flop is set, Fix 2 feeds zero bits into the pixel shifter and keeps the colors and the scroll value of the last displayed cell. VICE does the same. A29 has no such rule: it relies on the main border, which normally covers the graphics. The difference shows only where a program keeps the side border open inside the upper or lower border: A29 shows the idle pattern there (the byte at `$3FFF`), Fix 2 and VICE show the background color. VICE's test `border/hvborder2` and a remark in `vicii_reg_timing.asm` ("no idle graphics is displayed") describe the real chip this way.

### 2.4 Graphics fetch right after a mode change

When the CPU writes BMM or ECM in cycle n, exactly one graphics fetch is affected: the one of cycle n+1 (one byte, eight pixels).

- A29 builds the address of this fetch from the new mode.
- Fix 2 with `variant` "01" or "10" (856x) builds it from the old mode: the fetch logic sees `$D011` one cycle late. This is VICE's rule for the 8565 (`reg11_delay`).
- Fix 2 with `variant` "00" (656x) follows VICE's rule for the 6569: the bitmap address if the old or the new mode is bitmap mode, and on a change from RAM to the character ROM the high address byte of the new mode with the low byte of the old one. For this rule the VIC needs to know whether the character ROM is visible in the current video bank: the new port `charRomBank`.

Our core runs `variant` "10" (section 5.2), so only the second rule is live in it.

### 2.5 Pixel generator: mode changes in the middle of a line

For a write in cycle W the picture changes at these pixels (p scale; read from the sources and confirmed by directed simulations for `variant` "10" and "00"; the special case in the last column was read only):

| Write | A29 | Fix 2 in our core (`variant` "10") | VICE's PAL reference picture of an 8565 | VICE's 8565 code | VICE's PAL reference picture of a 6569, and Fix 2 with `variant` "00" |
|---|---|---|---|---|---|
| MCM, effect on the colors | p6 | p4 | p4 | p4 | p4 |
| ECM or BMM switched on | p6 | p8 | p8 | p8 | p4 |
| ECM or BMM switched off | p6 | p9 | p9 | p8 | p6 (p5 for BMM while ECM is set) |
| XSCROLL, first cell with the new value | the cell fetched in cycle W | same | not measured | same, except the last cell of a line | same |

The columns for the reference pictures come from VICE's test `split-tests/modesplit`. Its pictures are made by hand; the maintainer matched them against one C64 with a 6569 and one C64C with an 8565 in December 2025. The test switches ECM on and off six cycles apart, so the width of the region with the ECM background is 48 pixels plus the difference of the two delays: 50 pixels in the 6569 picture, 49 in the 8565 picture, 48 with A29, 49 with Fix 2 and `variant` "10", 50 with Fix 2 and `variant` "00" (the last three simulated). The positions of the black regions of the illegal modes in these pictures also equal Fix 2's prediction to the pixel, for both chips. A29 matches neither picture. A caution from VICE's own notes on the neighboring `videomode` tests: the delays of mid-line splits may depend on the type of the chip and on its temperature.

Three more changes in this group:

- When MCM is switched on, Fix 2 holds the pixel in front of the next cycle boundary and then restarts the pairing of the multicolor pixels, a construction taken from VICE's code. In A29 the pairing continues in the phase of the last cell load, without the hold. Simulated for XSCROLL 0 and 1: with XSCROLL 0 the pairs of Fix 2 start at p8, with XSCROLL 1 at p9, together with the next cell. What VICE does for odd XSCROLL values was not compared.
- XSCROLL is latched once per cell, together with the cell's data, and only while a cell is displayed. In A29 the shifter compares against the register directly. For a write at any cycle this gives the same first cell with the new value.
- In the illegal mode ECM = 1, BMM = 0, MCM = 1 the picture is black with both fixes, but the foreground bit (it decides sprite priority and sprite-background collisions) is taken per pixel in Fix 2 and per pixel pair in A29 for characters whose color RAM bit 3 is clear. VICE and Fix 2 agree. Apart from the strip of class S1 (section 3), this is the only case in which a picture without any register write differs inside the display window.

The delay of the pixel pipeline does not change: `PIX_DELAY` stays 6, and characters, sprites and border keep their alignment.

## 3. Footprint: where a core with Fix 2 behaves differently from A29

**Method.** A lockstep bench (`tools/lockstep/`, section 8) runs the VIC-II of A29 and the VIC-II with Fix 2 side by side. Both get the same inputs in every clock, from a model of the core's bus (32 ticks per cycle, the CPU's read and write timing, the data the VIC sees when it does not own the bus, pseudo-random RAM and color RAM). Every output is compared in every clock: `ba`, `ba_dma`, `vicAddr`, `addrValid`, `do`, `irq_n`, `colorIndex`, `hSync`, `vSync`, `turbo_state`, `vicRefresh`. The runs reported here use `variant` "10"; shorter runs with "00" and "01" showed the same classes. The bench was checked against itself: the same file on both sides gives no difference; MiSTer master against Fix 1 in NTSC differs on every line; a mutant of Fix 2 with one wrong color in ECM text mode is found in the ECM configuration and nowhere else.

**What was run and what was identical.**

| Stimulus | Amount | Result |
|---|---|---|
| No register write after the setup: all 8 combinations of ECM, BMM and MCM (two configurations each), random XSCROLL, YSCROLL, CSEL, RSEL, DEN, `$D018`, memory, sprites | NTSC: 16 configurations, 2 frames each. PAL: the same 16, 1 frame each. | Compared after the setup writes. NTSC: 14 identical in every clock, 2 show class S1. PAL: 15 identical, 1 shows S1. |
| The illegal mode ECM = 1, MCM = 1 with sprites behind the foreground | PAL: 3 configurations | All 3 differ: class S2. |
| Writes to ECM, BMM, MCM, XSCROLL and CSEL at all cycles of display lines, one trial every four lines | PAL: 72 frames, 3,306 trials; evaluated per write: 3,936 writes to the mode bits, 1,300 to XSCROLL, 1,280 to CSEL. NTSC: 24 frames, 1,131 trials. | Mode bits: 1,830 of the 3,936 writes fell together with a difference: classes M1 and M2 for writes that the CPU executes in cycles 15 to 56, and nine cases of class S2. XSCROLL and CSEL: no difference of their own. See below. |
| Writes to DEN, RSEL and YSCROLL in lines 47 to 56 and in lines 246 to 252, within full frames | PAL: 72 and 70 trials | Top: 4 trials differ, all class S1. Bottom: none. |
| DEN switched on in every cycle of line 48 (with YSCROLL 0 and with YSCROLL 3) and switched off in every cycle of lines 47 and 48 (with YSCROLL 0), one short run per write | PAL: 256 runs | 48 differ: classes D1 and D2, see below. |
| Raster splits: writes to `$D011`, `$D016`, `$D018`, `$D012`, `$D019`, `$D01A`, the color registers and the sprite registers, only in cycles 58 to 63 and 1 to 15 (border and blanking) | PAL: 4 frames, about 616 writes | No difference caused by these writes. |
| Raster compare moved away from the current line and back, or onto it and away, with and without an acknowledge | PAL: 228 trials. NTSC: 128. | 109 differ: class I1. |
| Raster compare, acknowledge and enable at random, in the raster interrupt bench | PAL 20 frames, NTSC 12 frames, and runs with resets: 35 million clocks | Class I1 only. |
| Everything at random: writes and reads of all registers, light pen pulses | PAL: 4 frames. NTSC: 3 frames. | Differences in `vicAddr` and `colorIndex` only; never in `ba`, `ba_dma`, `irq_n`, `do`, the sync signals or `turbo_state`. The single differences were not classified. |

Writes outside the visible part, XSCROLL and CSEL. The evaluation assigns a difference to the latest write before it. In PAL it assigned a difference to nine writes to the mode bits that were executed outside cycles 15 to 56, to 2 of the 1,300 writes to XSCROLL (NTSC: 2 of 444) and to 4 of the 1,280 writes to CSEL (NTSC: 0 of 446). None of these is an effect of the write. All nine mode writes switch into the illegal mode of class S2; for two of them a run without the write, with that mode set from the start, gave the same differences record for record. All XSCROLL and CSEL cases lie in two frames that are in that mode and differ without any write. So no write to the mode bits outside cycles 15 to 56 and no write to XSCROLL or CSEL made a difference of its own. A directed sweep with one XSCROLL write in each of the 63 cycles of lines that are not bad lines showed no difference either, and a VIC-II with only the changed XSCROLL write strobe of Fix 2 showed no difference to A29 at its outputs.

The amounts are small. They show where differences are, and they support "no difference" only as far as they go. On a bad line the CPU is stopped in cycles 13 to 55, so a write aimed there executes in cycle 56; on other lines every cycle was hit 1 to 5 times per bit and direction.

**Classes of differences.**

| Class | Trigger | What differs | Extent | Cause, assessment |
|---|---|---|---|---|
| R | Reset in simulation, raster interrupt enabled without an acknowledge before the first frame is over | `irq_n` | Until the first acknowledge of `$D019` | Start values of the simulation. Not expected in hardware (section 4.4). |
| S1 | No write needed: 40 columns, XSCROLL N greater than 0, hires bitmap mode or ECM text mode, and a YSCROLL value with which a text row is already displayed in the line above the first visible line (so not with the normal YSCROLL 3 and 25 rows) | `colorIndex` | N pixels at the left edge of the first display line (51 or 55), one line per frame | Pixel generator: under the vertical border the colors of the last cell are kept, as in VICE (2.3). Section 4.3. |
| S2 | No write needed: illegal mode ECM = 1, BMM = 0, MCM = 1, characters with color RAM bit 3 clear | The foreground bit. The graphics are black in both; sprites behind the foreground are shown or hidden differently (35 to 246 pixels per frame in the three configurations that were run). The sprite-background collision register differs too: a directed test read `$00` with A29 and `$01` with Fix 2. | Whole display window | Pixel generator, as in VICE (2.5). |
| S3 | Side border kept open inside the upper or lower border (this needs writes to CSEL in every line) | `colorIndex` | The opened part of those lines | Zero bits under the vertical border, as in VICE (2.3). In a directed test A29 showed the idle pattern in lines 251 to 255; Fix 2 showed it only in one cell (40 columns) or two cells (38 columns) at the start of line 251. |
| M1 | Write to BMM or ECM that the CPU executes in cycles 15 to 56 of a line | `vicAddr` of one fetch, then `colorIndex` | 1 to 29 pixels, healed after one or two lines. In idle state and under the border only the fetch address differs. | Fetch address and pixel generator (2.4, 2.5): intended. |
| M2 | Write to MCM in the same cycles | `colorIndex` | 1 to 4 pixels, in one case 16 | Pixel generator (2.5): intended. |
| D1 | Write to DEN in the last cycle of line 47 (1 to 0) or of line 48 (0 to 1) | Whether the frame has bad lines | The whole frame | DEN window (2.2): intended, equals VICE. |
| D2 | DEN switched from 0 to 1 by a write in cycles 11 to 53, 57 or 62 of line 48, with YSCROLL 0 | For the cycles 11 to 53 `ba` falls one cycle later; in all cases fetch addresses and pixels differ | The rest of the frame: the video counter is off by one from then on | DEN sampling: **regression** (4.2). |
| B1 | Write to `$D011` in the last cycle of line 50 or 54 that clears DEN | Vertical border opens or not | The whole frame | Top border check (2.3): intended, equals VICE. Confirmed by a directed test: `$0B` written over `$1B` in the last cycle of line 50 opens the border with A29 and not with Fix 2. |
| I1 | Compare value moved away from the current line and back within one raster line, with an acknowledge in between | `irq_n`, bit 0 and bit 7 of `$D019` | Until the next acknowledge | Raster interrupt (2.1): intended, equals VICE. |

**The DEN sweep.** One simulation per write cycle, 256 runs in PAL: DEN switched on in each cycle of line 48 with YSCROLL 0 and with YSCROLL 3, and switched off in each cycle of line 47 and of line 48.

- DEN off in line 47: only the write in cycle 63 differs (A29 keeps the bad lines, Fix 2 has none). DEN off in line 48: no cycle differs.
- DEN on in line 48 with YSCROLL 3: only the write in cycle 63 differs (A29 has no bad lines in this frame, Fix 2 has them at lines 51, 59 and so on).
- DEN on in line 48 with YSCROLL 0: the write in cycle 63 differs in the same way. In addition, for a write in cycles 11 to 53 the first cycle with BA low is the cycle after the write with A29 and one cycle later with Fix 2; for a write in cycle 53 BA does not fall in line 48 at all with Fix 2. Writes in cycles 57 and 62 lead to differences from line 49 on. Writes in cycles 1 to 10, 54 to 56 and 58 to 61 make no difference.

## 4. Findings

### 4.1 Where Fix 2 agrees with VICE and A29 does not

| Item | Evidence |
|---|---|
| The DEN window of line 48 (two write cycles) and the top border check (one write cycle): four of VICE's 21 dentest programs for PAL (`den01-49-1`, `den10-48-1`, `den10-51-0`, `denrsel-0`) | Read from the sources; the write cycles of the programs were derived from their source code, the programs themselves were not run. The DEN window is confirmed by the sweep of section 3 and the top border case by a directed test. The commit message's "17 of 21 before, 21 of 21 after" fits. |
| The fetch after a mode change uses the old mode (856x) | Equals `vicii_fetch_graphics` of VICE line by line; seen in the lockstep bench (class M1). |
| The pixels at which ECM, BMM and MCM change the picture | Agree with VICE's hand-made PAL reference pictures for both chip types in the measured positions (2.5). VICE's own 8565 code is one pixel off its 8565 picture when a bit is switched off; Fix 2 follows the picture. |
| A second raster interrupt within one line | Equals VICE's rule; shown in simulation against a model of that rule (2.1). No test on a real chip is known for this case. |
| No graphics under the vertical border when the side border is kept open | Equals VICE's code and its test `border/hvborder2`. |
| The foreground bit in the illegal mode ECM + MCM text | Equals VICE's code. |

### 4.2 Where A29 agrees with VICE and Fix 2 does not: DEN in the middle of line 48

Fix 2 looks at DEN once per cycle, at the end of the first half of the cycle (line 606 of the Fix 2 file: `enaPixel = '1' and rasterX(2 downto 0) = "111"`). The logic that pulls BA low and starts the display of a text row runs in the first half of a cycle. So when a write switches DEN on in line 48 and line 48 is a bad line (YSCROLL is 0), the bad line starts one cycle later than in A29. In VICE and in A29, DEN acts as fast as YSCROLL: in the cycle after the write.

- **Proven in simulation** (the DEN sweep of section 3 and directed tests, PAL and NTSC): for a write in cycles 11 to 53 of line 48, BA falls in the cycle after the write with A29 and one cycle later with Fix 2, and the VIC-II leaves the idle state one cycle later. The rest of the frame differs because the video counter is off by one: the picture is shifted by one character. For a write in cycle 13 the reset of the row counter in cycle 14 is missed (it stays 7 instead of 0). Writes in cycles 57 and 62 change the picture from line 49 on, without a change of BA in line 48.
- **Who is affected.** Only a program that switches DEN on in the middle of line 48 while YSCROLL is 0, for example a DMA delay or VSP effect that starts the first bad line of the frame with DEN. The usual form of such tricks (FLD, line crunch, DMA delay) creates the bad line with YSCROLL and does not go through this path. With YSCROLL 3, the value of a normal screen, nothing changes apart from the intended case of cycle 63 (2.2). No program is known that needs it, but no search for such programs was made. None of VICE's dentest programs tests it.
- **Correction.** Sampling DEN two pixels earlier (`rasterX(2 downto 0) = "101"` in line 606, nothing else) lets the result arrive before the bad line logic runs. Simulated with a copy of Fix 2 that has only this change: in all tested write cycles of line 48 (PAL and NTSC) BA, row counter and idle state behave as with A29; the seven edge cases of 2.2 come out as with Fix 2; a static frame is identical to Fix 2 in every clock.
- **What to do.** Report it to Videodr0me. Do not patch our copy.

### 4.3 Where Fix 2 still differs from VICE, without being worse than A29

- **A write of the compare value in the last cycle of a line** (cycle 63 in PAL, 65 in NTSC). In the core the new value arrives four ticks after the line has changed. With both fixes this gives an interrupt that VICE does not give in two cases: the old value equals the new line and the new value does not; or the old value matched the old line and the new value matches the new line (VICE treats that as one continued match). VICE's test `rasterirq_hold` very likely writes `$D012` in this cycle in every line (its reference pictures fit only that), which explains why it fails before and after Fix 2, as the commit message says. In the random simulation of 2.1 this was the only kind of difference between Fix 2 and VICE's rule (68 cases in PAL, 25 in NTSC). Letting the comparison see the value that is being written while the line changes would probably remove it; that is an idea for upstream, not part of Fix 2 and not tested.
- **Line 251 (or 247) with the side border kept open:** the core sets the vertical border flip-flop at the left edge of the window, VICE in the first cycle of the line. With Fix 2 one cell (40 columns) or two cells (38 columns) at the start of that line still show graphics. With A29 the whole opened area shows graphics.
- **Opening the display window in the middle of line 51 or 55 with the side border open:** Fix 2 shows graphics one cell earlier than VICE.
- **The strip of class S1** (section 3): the N pixels at the left edge of the first display line take their color from the last cell that was displayed before the vertical border with Fix 2 (in the simulated cases an idle cell: black in bitmap mode, background color 0 in ECM text mode), and from the last cell of the line above, which is hidden under the border, with A29. VICE's code does what Fix 2 does; its own comment calls this part of the model a stopgap ("It should probably be done somewhere around the fetch instead"), so what a real chip shows there is not certain.
- **NTSC:** when ECM or BMM is switched off, Fix 2 with `variant` "10" is one pixel later than VICE's reference picture of an NTSC 8562 (it equals the PAL 8565 picture). A29 is two pixels early.
- **XSCROLL written in cycle 55:** the last cell of the line takes the new value in the core (both fixes) and the old one in VICE.

### 4.4 Simulation against hardware at power-up

In a plain simulation Fix 2 has the raster interrupt flag set right after reset and A29 has not, because signals without a start value begin as undefined and block the first match in A29. With the start values of an FPGA (all zero) both set the flag in the first clocks, and no output differed after power-up or after a reset in the cases that were simulated (reset in PAL at line 100, during line 0 and across the last line; in NTSC at line 100 and across the last line). The KERNAL acknowledges all VIC interrupts during its start. A bench that compares the two fixes has to acknowledge `$D019` once after reset; then this class is gone.

## 5. Fix 2 in our core

### 5.1 The new port

Upstream adds one line to the VIC instance in `rtl/fpga64_sid_iec.vhd`: `charRomBank => not (vicAddr(14) or (exrom and not game))`. In our copy of that file the signals have the same meaning and polarity as upstream: `vicAddr(15 downto 14)` comes from CIA 2 (lines 700 to 710, the same text as upstream), `game` and `exrom` are the low-active lines that also feed the bus logic, for simulated cartridges, for hardware cartridges and for the RR-Net alike. Our bus logic gives the VIC the character ROM under exactly this condition (`fpga64_buslogic.vhd`, lines 341 and 451: `ultimax = '0' and vicAddr(14 downto 12) = "001"`; in Ultimax mode the VIC sees the cartridge instead). So the line is right for our core and can be inserted unchanged after `variant => "10",`.

It has no effect as long as the variant is hard-wired: the VIC reads the port in one place only, in the 656x branch of the fetch address (lines 480 to 488 of the Fix 2 file).

### 5.2 The chip variant: our core runs the branch that MiSTer does not run by default

MiSTer has a menu item `VIC-II` with the choices `656x`, `856x` and `Early 856x` (`c64.sv`, line 94); they are the values "00", "01" and "10" of the VIC's `variant` input, and `656x` is the default. Our core hard-wires "10" (`fpga64_sid_iec.vhd`, line 650), because the large demo regression that this core relies on (MiSTer issue 160, at the turn of 2023 to 2024) was run with that setting. Until now `variant` changed one thing: how a write to a color register shows in the picture (the grey dot of the 856x and its absence in the early 856x).

With Fix 2 the variant decides three more things: the address of the graphics fetch after a mode change (2.4), and the pixel at which BMM and at which ECM change the picture (2.5). In all three, "01" and "10" take the same branch. That is right as far as it can be checked: VICE's test bench defines "8565early" as an 8565 that shows the new color instead of the grey dot, and its modesplit reference picture for 8565early differs from the one for the 8565 in 26 pixels, all of them grey dots.

Two consequences:

- **Less testing upstream.** A MiSTer user who tests Fix 2 with default settings runs the 656x branches. The 856x branches, the only ones our core would run, are tested only by users who change the menu item. It is not known with which variant Videodr0me produced the results in his commit message.
- **The core changes character in one respect.** A29 switches ECM and BMM at pixel p6 in both directions, which matches neither chip: it is 2 and 0 pixels away from a 6569 and 2 and 3 pixels away from an 8565. Fix 2 with "10" is exact for the 8565 and therefore 4 and 3 pixels away from a 6569. A program whose mid-line mode split was tuned on a 6569 would look as it does on a C64C. The two demos that the commit message names, Errata and Conclusion, were written around differences between emulators and the 6569; whether their effects appear with "10" is not known. Possibly they need the `656x` branch (a guess, section 7).

If Fix 2 is taken, the question of issue #120 (a menu item for the VIC-II variant) comes up again, because the variant then has a visible meaning. `doc/vic_ii_variants.md` says that the variant changes exactly one thing; that sentence would have to be updated.

### 5.3 Who uses the VIC's outputs

| Output | Used by | Can a behavior change of Fix 2 matter there? |
|---|---|---|
| `ba` | CPU RDY, `cpuHasBus`, the cartridge port (`cart_ba_o`), the DMA logic for hardware cartridges and, on branch `reu1764`, `cart_dma_ba_proc` | Fix 2 does not touch the BA logic. BA moves only as a consequence of the DEN change (2.2, 4.2). The consumers handle any bad line pattern. |
| `ba_dma` | `cpuHasBus` during a DMA, and from there the simulated REU, the pause for the cartridge bank cache and hardware DMA | As `ba`. |
| `addrValid` | bus logic, `vicDiAec`, `colorDataAec` | Not changed. |
| `vicAddr` | bus logic, C64 RAM, the address pins of the cartridge port in the VIC half, /ROMH in Ultimax mode | One fetch address differs for one cycle after a mode change (2.4). Nothing in the core depends on the VIC's fetch addresses. A hardware cartridge in Ultimax mode can see one /ROMH access more or less in that cycle. |
| `irq_n` | the CPU only | A second raster interrupt within one line (2.1) reaches the CPU, nothing else. |
| `hSync`, `vSync`, `colorIndex` | the color table and the video path | Sync and blanking are not changed. Pixel differences go to the screen only. |
| `turbo_state` | the turbo logic | Not changed. |

No consumer needs to be adapted.

### 5.4 Synthesis view

Read from the source, nothing was built. Fix 2 adds about nine flip-flops and removes one. It adds one choice of four in front of the registered fetch address and a nine-bit comparison in front of one flip-flop; nothing that should become a critical path in a 32 MHz domain. No latch is inferred: every combinational process assigns its outputs on every path, and the sensitivity list of the address process is complete. With `variant` hard-wired to "10" the 656x branches are dead code and are removed by the synthesis.

Some new registers have neither a reset nor a start value (`rasterMatchPrev`, `fetchBMM`, `fetchECM`, `bitmapPixel`, `cellScroll`). In the FPGA they start at 0; in simulation they start undefined. All but `cellScroll` are rewritten within one cycle. The same class of difference exists in A29 (`rasterIrqDone`), see section 4.4.

Fix 2 is nowhere near the HyperRAM path. Like every RTL change it gives the placer a new start, and with it a new draw for the known hold-time margin of the HyperRAM pins (`doc/timing_closure.md`); `CORE/build_all.sh` handles that.

### 5.5 Benches that contain the VIC-II

| Bench | What to expect with Fix 2 |
|---|---|
| `CORE/vhdl/test/tb_vic_timing` (new in A29) | Fetches and BA against VICE's tables should still pass. The golden hashes of the traces and pixel dumps may change and have to be looked at one by one. |
| `CORE/vhdl/test/tb_ntsc` | Video geometry: no change expected, sync and blanking are untouched. Rerun. |
| `CORE/vhdl/test/tb_turbo` | Contains the whole C64 with the real VIC and compares a trace per clock with a fixed baseline. Rerun; a change of the baseline has to be explained. |
| `tb_vicdma` and `tb_recirq` on branch `reu1764` | Rerun when that branch meets the change. |

## 6. What it needs before it ships

### 6.1 In simulation

1. **The lockstep bench of this assessment** (`tools/lockstep/`, section 8): rerun on the final file with more trials, PAL and NTSC, `variant` "10". Every class of differences must be one of the classes of section 3.
2. **The directed tests of this assessment** (`tools/directed/`): they pin the write cycles and pixels of sections 2 and 4.
3. **VICE's test programs in a simulation of the core.** This is how Videodr0me obtained his numbers, and it is the only way to check them for `variant` "10". What it takes:
   - The programs: dentest (21 programs for PAL), vicii_reg_timing (3), rasterirq_hold (1), split-tests/modesplit (1), videomode (7 and rmwtest), border (19). They end by writing `$D7FF`; then one frame is compared with a reference picture, pixel for pixel. For our variant the references with the suffix `-8565early` are the right ones where they exist, otherwise those for the 8565.
   - A harness: `CORE/vhdl/test/tb_turbo` already simulates the whole `fpga64_sid_iec` in nvc with the real CPU, VIC, PLA and ROMs and with stubs for the CIAs and the SID. To be added: loading a PRG into the RAM image, a start without the KERNAL's memory test, a frame dump after the write to `$D7FF`, a comparison with the reference PNG, and a timer model for the CIA (modesplit needs one).
   - Cost, estimated from run times that the repository documents (nothing was run): two to four days of work for the harness. A PAL frame of the whole core takes 20 to 40 seconds, a test program 4 to 15 minutes; the first set (dentest PAL, vicii_reg_timing, rasterirq_hold, modesplit, each on A29 and on Fix 2) about 7 CPU hours, all 75 programs of the changed areas about 20 CPU hours.
   - Limit: the readme of the mode split tests says that the reference pictures were made by hand and may contain errors, and several are marked "unsafe reference" in VICE's test list. A pixel difference in these tests is a question, not a verdict.

### 6.2 On hardware

- The regression run over the demo list of `tests/demos.md`, as planned for the V6 beta (more than 220 demos, according to the tester), on R3 and R6. Demos that have known small glitches in this core are the ones to watch, because Fix 2 may change them in either direction: Arise (ES1RA), Arsenic (Toxyc Taste), Atlantis (Eroismo), Bonzai (Christmas Megademo), Rivalry, Finnish Gold (Artificial Intelligence, Anniversary), Reflex (Mathematica), FLI demo of the year 2013, The Sprite Demo, Edge of Disgrace, Coma Light 13.
- To add: Errata and Conclusion (named in the commit message), Darklight and Kissmet (the other two demos that Videodr0me looked at, MiSTer issue 69); games with a scrolling play field under a fixed panel; FLI pictures; a demo that opens the upper and lower border, and one that also opens the side border there; a loader that blanks the screen with DEN.
- VICE's test programs themselves on the machine, compared by eye with the reference pictures for the 8565.
- NTSC: the list of A29.
- Method: the same part of the same demo recorded with A29 and with the Fix 2 build.

### 6.3 Upstream

- The findings of sections 4.2 and 4.3 are worth reporting to Videodr0me before he opens his pull request, above all the DEN regression with its one-line correction.
- This core should not carry a private version of Fix 2. If the correction is wanted, it should come from upstream, so that the VIC-II file stays identical to a version that upstream published.

## 7. Open points

- **Hardware.** Nothing of Fix 2 has run on a MEGA65. All statements come from simulation and from reading.
- **The chip variant behind the author's results.** It is not known whether his numbers for VICE's tests were taken with `656x` or with an 856x setting. For `variant` "10" they are unchecked until the test programs run in a simulation of our core (6.1).
- **The named demos.** Whether Errata and Conclusion show their effect with `variant` "10" is not known. Both were written around the 6569; the guess is that they need the `656x` branch.
- **"Early 856x" on a real machine.** VICE has no model of its own for it. Its test bench treats it as an 8565 without the grey dot, and Fix 2 does the same. No measurement of a real early 856x for the fetch after a mode change is known.
- **The real chip in the corner cases of 4.3.** They are differences to VICE, not to measurements.
- **The second raster interrupt on a real chip.** The rule comes from VICE's code. No test on real hardware is known for a second match within one line.
- **Coverage of the benches.** See the numbers in section 3. Not run: the DEN sweep and the raster splits in NTSC, the directed tests other than the DEN test in NTSC, and a sweep of every write cycle over the bottom lines 246 to 252 (70 trials there showed no difference).

## 8. Evidence and tools

| What | Where |
|---|---|
| Lockstep bench: two VIC-II versions side by side, stimulus classes, attribution of differences to the groups of section 2 (`mkvariant.py` builds Fix 1 plus single groups of Fix 2), the DEN sweep (`topsweep.py`) | `tools/lockstep/`, start with its `README.md` |
| Directed tests for the write cycles and pixels of sections 2 and 4 | `tools/directed/` |
| Raster interrupt bench with a model of VICE's rule | `tools/irq/` |
| Scripts that measure VICE's modesplit reference pictures | `tools/refpics/` |
| Fix 2 | https://github.com/Videodr0me/C64_MiSTer/commit/b507c8ace7b11f2124408c45ed7e51399bf0955c |
| VICE's VIC-II sources | https://github.com/VICE-Team/svn-mirror, `vice/src/viciisc/`, commit `72b2ec5` |
| VICE's test programs and reference pictures | https://svn.code.sf.net/p/vice-emu/code/testprogs/VICII/ (revision 46514), folders `dentest`, `vicii_timing`, `rasterirq`, `split-tests/modesplit`, `border`, `videomode` |

Simulator: nvc 1.21. A frame of the lockstep bench (two VICs) takes about 30 seconds; the 90 runs of the directed tests take about five minutes.
