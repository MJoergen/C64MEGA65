# The VIC-II, PAL and NTSC

This chapter is for people who know VHDL but have never looked inside a VIC-II.
It explains how the video chip of the C64 shares the bus with the CPU, cycle by
cycle, why the CPU sometimes has to stop, how the model in
`video_vicII_656x.vhd` does it, and what is different between a PAL and an
NTSC C64. The second half lists everything in the core that changes when the
user selects NTSC. Read [Clocks and resets](clocks-and-resets.md) first: it
explains the 32 ticks of a C64 cycle and the clocks of both standards.

## Contents

* [What the VIC-II does](#what-the-vic-ii-does)
* [A raster line is a row of cycles](#a-raster-line-is-a-row-of-cycles)
* [Who has the bus when](#who-has-the-bus-when)
* [Why BA falls three cycles early](#why-ba-falls-three-cycles-early)
* [Badlines](#badlines)
* [Sprites](#sprites)
* [The model](#the-model)
* [PAL and NTSC: 6569 and 6567R8](#pal-and-ntsc-6569-and-6567r8)
* [Fix 1 of Videodr0me](#fix-1-of-videodr0me)
* [What changes when you select NTSC](#what-changes-when-you-select-ntsc)
* [What the Kernal does with it](#what-the-kernal-does-with-it)
* [The picture in dots and lines](#the-picture-in-dots-and-lines)
* [Variants that the model has and the core does not use](#variants-that-the-model-has-and-the-core-does-not-use)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## What the VIC-II does

The VIC-II makes the picture: 40 x 25 characters or a 320 x 200 bitmap in the
middle, a border around it, and eight sprites on top. To do that it reads the
memory of the C64 all the time: the screen memory (which character is where),
the character or bitmap data, the color RAM, the sprite data, and it refreshes
the dynamic RAM on the way. It uses the same bus and the same RAM as the CPU.
So the VIC-II is a second bus master, and most of this chapter is about when
it uses the bus.

Programs care about this a lot. A raster split, a sprite multiplexer or a
stable raster routine counts CPU cycles from one raster line to the next. If
the VIC-II takes the bus one cycle earlier or later than on a real C64, such a
program flickers or breaks.

The model of the core is `CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd`,
written by Peter Wendrich for FPGA64 and extended by the MiSTer authors. Our
copy is the MiSTer file plus a fix by Videodr0me, see
[Fix 1 of Videodr0me](#fix-1-of-videodr0me).

## A raster line is a row of cycles

The VIC-II draws 8 pixels per CPU cycle. A raster line of a PAL C64 (VIC-II
6569) is 63 cycles long, so it has 504 pixel positions, and a frame has 312
lines. An NTSC C64 (VIC-II 6567R8) has 65 cycles per line (520 pixel positions)
and 263 lines. Only part of this is visible; the rest is the time the TV needs
to bring its beam back.

Each cycle has two halves. In the first half (PHI2 low) the bus always belongs
to the VIC-II. In the second half (PHI2 high) it belongs to the CPU, unless the
VIC-II needs it. In the core one cycle is 32 ticks of the core clock, and
`fpga64_sid_iec.vhd` derives everything from that:

```
tick          0       4       8       12      16      20      24      28      0'
PHI2 (port)   __________________________________/~~~~~~~~~~~~~~~~~~~~~~~~~~~\___
bus           |-------- VIC-II half ----------|---------- CPU half -----------|
enaData                                       ^                               ^
enaPixel              ^       ^       ^       ^       ^       ^       ^       ^
BA sampled                                    ^
reset sampled                                                                 ^
```

* `enaData` (`enableVic` in `fpga64_sid_iec.vhd`) comes at the end of each
  half. At these edges the VIC-II takes the byte that it fetched and moves its
  state machine on.
* `enaPixel` (`enablePixel`) comes every fourth tick: 8 pixels per cycle.
* `phi` of the VIC-II is `phi0_cpu`, which is 1 in the CPU half (ticks 16 to
  31). PHI2 at the Expansion Port rises a tick later and falls a tick earlier;
  see [Hardware cartridges](expansion-port.md), section "One C64 cycle in 32
  ticks".
* At the end of `CYCLE_VIC3` (the edge into tick 16) the core decides whether
  the CPU gets the second half (`cpuHasBus`): yes if BA is high, or if the CPU
  writes, or if a DMA master is allowed to use it (`ba_dma`, `dma_grace`).
* In the last tick the core samples its reset input, once per cycle (see
  [Clocks and resets](clocks-and-resets.md)).

## Who has the bus when

Here is a PAL raster line from the point of view of the bus. The VIC-II makes
six kinds of accesses:

| Letter | Access | Reads |
|---|---|---|
| r | refresh | a row of the dynamic RAM, the data is thrown away |
| c | character pointer and color | the screen memory and the color RAM (12 bits at once) |
| g | graphics | the character or bitmap data for the next 8 pixels |
| p | sprite pointer | one byte at the end of the screen memory (`$3F8` + sprite number) |
| s | sprite data | one of the three bytes of a sprite line |
| i | idle | `$3FFF`, nothing happens with the byte |

| Cycles (PAL) | First half: VIC-II | Second half |
|---|---|---|
| 1 to 10 | p and s of sprites 3 to 7 | s of sprites 3 to 7, if they are on; else the CPU |
| 11 to 14 | r | CPU |
| 15 | r | c on a badline, else the CPU |
| 16 to 54 | g | c on a badline, else the CPU |
| 55 | g | CPU |
| 56, 57 | i | CPU |
| 58 to 63 | p and s of sprites 0 to 2 | s of sprites 0 to 2, if they are on; else the CPU |

The first halves leave room for one access per cycle, 63 per line. A badline
needs 40 c- and 40 g-accesses, and a sprite needs four accesses in two cycles.
So the c-accesses and the sprite data go into the second half, and the CPU has
to wait.

## Why BA falls three cycles early

The VIC-II tells the CPU with the line BA (bus available) that it is going to
take the second half. The CPU of the C64, a 6510, can only stop in a read
cycle: its RDY input, which is connected to BA, does nothing while it writes.
And an instruction can write up to three times in a row (an interrupt pushes
the program counter and the status register onto the stack). So the VIC-II
pulls BA low three cycles before it needs the bus. Within these three cycles
the CPU is sure to reach a read cycle and stops there. In the fourth cycle the
VIC-II takes the second half.

Example: sprite 0 is on in this line (PAL).

```
cycle (PAL)   53    54    55    56    57    58    59    60
VIC-II half   g     g     g     i     i     p0    s0    p1
CPU half      cpu   cpu   cpu*  cpu*  cpu*  s0    s0    cpu
BA            ~~~~~~~~~~~\_____________________________/~~~~~~

cpu* = the CPU goes on only while it writes; its first read stops it
```

The model does the same in two places. `fpga64_sid_iec.vhd` connects BA to the
`rdy` input of the CPU and gives the second half to the CPU at the end of
`CYCLE_VIC3` only if BA is high or the CPU writes. The VIC-II counts the
BA-low cycles (`baCnt`) and drives the address of the second half
(`addrValid`) only after the third one.

DMA cartridges such as a genuine Commodore REU see BA at the Expansion Port
and stop in the same way. The core gives them some of the BA-low cycles in
which the VIC-II does not use the bus yet (`ba_dma`, `dma_grace`); see
[Hardware cartridges](expansion-port.md), section "DMA cartridges and the
VIC-II".

## Badlines

Each row of characters needs 40 c-accesses, one for each column, and they all
happen in one raster line: the first line of the row. This line is called a
badline, because the CPU loses 40 cycles in it, plus up to three for the BA
warning.

A line is a badline if:

* it is between line 48 and line 247 (`$30` to `$F7`),
* the lowest three bits of its number are equal to YSCROLL (bits 0 to 2 of
  `$D011`),
* DEN (bit 4 of `$D011`, display enable) was set at some time during line 48.

Example: a program writes the usual value `$1B` to `$D011`: YSCROLL = 3,
DEN = 1, 25 rows. Then lines 51, 59, 67, ..., 243 are badlines, 25 of them.
Line 51 is the first line of the display window, and every badline starts a
new row of characters.

```
cycle (PAL)   11    12    13    14    15    16    ...   54    55
VIC-II half   r     r     r     r     r     g     ...   g     g
CPU half      cpu   cpu*  cpu*  cpu*  c     c     ...   c     cpu
BA            ~~~~~\_________________________________________/~~~~~~
```

On a badline the CPU has 20 to 23 of the 63 cycles. Programs that move the
picture by writing YSCROLL in the right moment (FLD, FLI, VSP and similar
tricks) create or suppress badlines on purpose, and they depend on these
cycles being right.

In the model, `badLine` is a combinatorial process of `rasterY`, `yscroll`
and `rasterEnable`. `rasterEnable` is set when DEN is 1 in line 48 and cleared
in line 248.

## Sprites

A sprite is 24 x 21 pixels, three bytes per line. In each raster line in which
a sprite is shown, the VIC-II makes four accesses for it in two cycles: the
pointer p in the first half of the first cycle (where in memory the sprite
is), then the three data bytes s in the second half of the first cycle and in
both halves of the second. Two of the four accesses use the second half, so BA
has to fall three cycles before the first one.

Which sprites start is decided in two DMA checks near the end of a line (PAL:
cycles 55 and 56). A sprite starts when it is enabled in `$D015` and its Y
coordinate equals the lower eight bits of the raster line. From then on it is
fetched in every line until its 21 lines are done.

The sprites follow each other two cycles apart, but each one needs BA low for
five cycles, so the BA windows of neighboring sprites overlap. The model keeps
four BA registers, `baSprite04`, `baSprite15`, `baSprite26` and `baSprite37`:
sprite n and sprite n + 4 never overlap, so they can share one. BA is the AND
of these four and of `baChars`, the BA of the badline.

A program may enable a sprite so late that it misses the first DMA check but
makes the second one ("late enable", PAL: a write to `$D015` in cycle 55). Then
the sprite starts one check later, and BA has to fall from the second check on.
Programs that test the VIC-II to the cycle do this. In the first data cycle the
VIC-II does not get the CPU half yet, because BA has been low for only two
cycles; the first data byte comes from the bus, as in VICE.

Such a write to `$D015`, or to the Y register of sprite 0, in the cycle before
a DMA check can also make BA fall a few ticks into the VIC half (tick 5 instead
of tick 1). The DMA logic of the Expansion Port has to accept that; scenario
S20 of `tb_cartport` checks it.

## The model

`video_vicII_656x.vhd` steps through a raster line with the state machine
`vicCycle` in `vicStateMachine`. The process looks at `enaData` in both halves.
Each state lasts one cycle, except `cycleChar`, which lasts the 40 cycles of the
graphics. The sprite states change at the end of the CPU half, all others at
the end of the VIC half:

```
   +--> cycleRefresh1 .. cycleRefresh5   refresh; rasterX starts at 0 in Refresh3
   |         |
   |         v
   |    cycleChar                        the 40 graphics cycles, one state
   |         |          \ NTSC
   |         | PAL       v
   |         |      cycleIdle1           the extra idle cycle of NTSC
   |         v           |
   |    cycleCalcSprites <+              first sprite DMA check
   |         |
   |         v
   |    cycleSpriteBa1 .. Ba3            second DMA check; BA for sprites 0 and 1
   |         |
   |         v
   |    cycleSpriteA, cycleSpriteB       p and s of sprites 0 to 7 (sprite counts up)
   |         |          \ 6567R8
   |         | PAL       v
   |         |      cycleIdle2           the extra idle cycle after sprite 7
   |         |           |
   +---------+-----------+
```

The raster counters:

* `rasterX` counts the pixels of the line. It starts at 0 in `cycleRefresh3`.
  The hsync of the VIC-II (`hBlanking`) is high from `rasterX` 396 to 495.
* `rasterY` is the raster line (`$D012` and bit 7 of `$D011`). It counts up at
  `cycleLast`, the moment at which a new raster line starts: in PAL in
  `cycleSpriteB` of sprite 2, in the 6567R8 in `cycleSpriteA` of sprite 3.
  `lastLineFlag` marks the last line (311 in PAL, 262 in NTSC).
* The vsync of the VIC-II (`vBlanking`) is raster line 300 in PAL and 12 in
  NTSC.

The pixel output lags `rasterX` by `PIX_DELAY` = 6 pixels. The VIC-II gets
these inputs from `fpga64_sid_iec.vhd`:

| Input | Value in the core |
|---|---|
| `mode6569` | `not ntscMode` |
| `mode6567R8` | `ntscMode` |
| `mode6567old`, `mode6572` | `'0'` (old NTSC, PAL-N; not used) |
| `variant` | `"10"`, old HMOS (see the section on variants) |
| `phi`, `enaData`, `enaPixel` | `phi0_cpu`, `enableVic`, `enablePixel` |

## PAL and NTSC: 6569 and 6567R8

| | PAL C64 | NTSC C64 |
|---|---|---|
| VIC-II | 6569 (8565 in the C64C) | 6567R8 (8562 in the C64C) |
| Cycles per line, lines per frame | 63, 312 | 65, 263 |
| CPU clock | 985,248 Hz | 1,022,727 Hz |
| Frame rate | 50.125 Hz | 59.826 Hz |

The NTSC line has two cycles more. The 6567R8 uses them for two idle accesses:
one just before the sprite window, one right after the data of sprite 7. The
start of the line, the badline and the graphics accesses stay where they are
in PAL, and the sprite window moves one cycle later. This is the schedule of
both chips, as VICE and the bench `tb_vic_timing` have it:

| Cycle of | PAL 6569 | NTSC 6567R8 |
|---|---|---|
| Raster line starts, raster IRQ | 1 (line 0: 2) | 1 (line 0: 2) |
| BA falls for a badline | 12 | 12 |
| Refresh | 11 to 15 | 11 to 15 |
| VC reload | 14 | 14 |
| c-accesses (badline) | 15 to 54 | 15 to 54 |
| g-accesses | 16 to 55 | 16 to 55 |
| BA falls for sprite 0 | 55 | 56 |
| Sprite DMA checks | 55, 56 | 56, 57 |
| Idle accesses | 56, 57 | 56, 57, 58 and 10 |
| RC update | 58 | 58 |
| Pointers of sprites 0 to 7 | 58, 60, 62, 1, 3, 5, 7, 9 | 59, 61, 63, 65, 2, 4, 6, 8 |
| Last BA-low cycle of sprite 7 | 10 | 9 |

VC is the video counter (which column of the screen memory comes next), RC
the row counter (which of the 8 pixel lines of a character row).

## Fix 1 of Videodr0me

The VIC-II of MiSTer master puts the whole sprite window of the 6567R8 one
cycle too late: it has both extra idle cycles in front of the sprites. Our copy
carries a fix by Videodr0me, who maintains this file upstream: commit `10063c5`
in [his fork](https://github.com/Videodr0me/C64_MiSTer), "Fix NTSC VIC-II timing
and late sprite 0 BA", taken unchanged as commit `1d3585b` of our submodule
([issue #260](https://github.com/MJoergen/C64MEGA65/issues/260)).

| NTSC | MiSTer master | Our file, a real 6567R8, VICE |
|---|---|---|
| BA falls for sprite 0 | 57 | 56 |
| Sprite DMA checks | 57, 58 | 56, 57 |
| Pointers of sprites 0 to 7 | 60, 62, 64, 1, 3, 5, 7, 9 | 59, 61, 63, 65, 2, 4, 6, 8 |
| Cycle 10 | data of sprite 7, BA low | idle, BA high |
| RC update | 60 | 58 |

With BA one cycle late, the CPU now and then gets one cycle further before it
stops. The NTSC version of River Raid shows what this does: its status area
at the bottom jumps up by a line and back, at random every second or so,
because the CPU reaches its write to `$D011` early enough to cancel the reset
of the row counter (Videodr0me's analysis in
[MiSTer issue 69](https://github.com/MiSTer-devel/C64_MiSTer/issues/69)).

In the model the fix changes the NTSC path of `vicStateMachine` (`cycleIdle1`
leads directly to `cycleCalcSprites`, and after sprite 7 the 6567R8 goes
through `cycleIdle2`), `cycleLast`, the RC update (in `cycleSpriteBa2` for the
6567R8), the idle address in extended color mode and `baSpriteLast`. One part
applies to PAL as well: BA for sprite 0 falls at either DMA check, so a late
enable of sprite 0 stops the CPU, as on the real chip.

**Our file stays identical to his.** Videodr0me is the upstream author of the
file. If MiSTer takes Fix 1 unchanged, our file equals MiSTer master again; a
local edit would turn it into a fork that we have to carry and merge forever.
So we do not change `video_vicII_656x.vhd`, not even its comments. Findings go
to him, in issue #260 or upstream. To check the file:

```bash
git -C CORE/C64_MiSTerMEGA65 hash-object rtl/video_vicII_656x.vhd
# must print 4b6fa1b15b10e0dd45d6f4d27e5f210e3230b503, the file of 10063c5
```

He also published a larger "Fix 2" (mode changes in the middle of a line,
display timing, raster interrupts). We do not use it; the reasons and the
conditions for taking it are in [Ideas and known limits](ideas.md).

## What changes when you select NTSC

`Model > PAL / NTSC` in the menu sets the bit `C_MENU_MACHINE_NTSC`.
`mega65.vhd` turns it into `c64_ntsc` (main clock domain), and from there it
reaches almost every part of the core:

| What | PAL | NTSC | Where | Details |
|---|---|---|---|---|
| VIC-II | 6569 | 6567R8 | `ntscMode` of `fpga64_sid_iec.vhd` | this chapter |
| Core clock | 31.527778 MHz, flicker-free 31.448993 MHz | 32.727273 MHz, flicker-free 32.789700 MHz | `hr_core_speed`, `clk.vhd` | [Clocks and resets](clocks-and-resets.md) |
| `clk_main_speed_i` | 31,527,778 | 32,727,273 | `c64_clock_speed` in `mega65.vhd` | [Clocks and resets](clocks-and-resets.md) |
| CIA time-of-day clocks | 50 Hz | 60 Hz | TOD divider in `fpga64_sid_iec.vhd` | [Clocks and resets](clocks-and-resets.md) |
| Simulated drives, GEOS clock | 16 MHz enable | 16 MHz enable | `iec_drive_ce_proc` | [Disk drives](drives.md) |
| Frame of `video_sync` | 504 x 312, visible 382 x 270 | 520 x 263, visible 404 x 250 | `video_sync_inst` in `main.vhd` | [Video](video.md) |
| HDMI display modes | 720p, 576p at 50 Hz | 720p, 480p at 59.94 Hz | `qnice_video_mode_o` in `mega65.vhd` | [Video](video.md) |
| `HDMI Frame Sync` | its own radio group, `Raw 50.1 Hz` | its own radio group, `Raw 59.8 Hz` | `main_hdmi_ff` | [HDMI frame rates](hdmi-frame-sync.md) |
| Zoom-in window | around the display window at 33, 35 | at 44, 26 | `crop.vhd` | [Video](video.md) |
| On-screen menu | unchanged | smaller on VGA and 480p | `av_pipeline.vhd` | [Video](video.md) |
| Reset | every switch resets the C64 | every switch resets the C64 | `mode_change_reset_proc` | [Clocks and resets](clocks-and-resets.md) |
| Keyboard scanner, joystick debouncer | PAL constant | PAL constant, 3.8 % faster | `framework.vhd` | [Keyboard, joysticks, paddles and mice](keyboard-and-joysticks.md) |

The CPU, the SID and the CIA timers run 3.8 % faster in NTSC, because the
whole C64 runs on the faster clock. The menu remembers a display mode and a
frame sync setting for each standard. The video pipeline of M2M learns the
standard only through the HDMI mode: `mega65.vhd` selects one of the NTSC modes
(`video_mode_is_ntsc`) if and only if the C64 runs in NTSC.

## What the Kernal does with it

The C64 Kernal is the same in PAL and NTSC machines. It finds out on which one
it runs once, during its reset routine. In `CINT` (`$FF5B`) it initializes the
VIC-II, which sets the raster compare register to line 311 (`$D011 = $9B`,
`$D012 = $37`; bit 7 of `$D011` is bit 8 of the compare value). Then it waits
until `$D012` reads 0 and looks at the raster interrupt flag, bit 0 of `$D019`.
Only a VIC-II with 312 lines ever reaches line 311. The result goes to `$02A6`:
1 for PAL, 0 for NTSC. `PRINT PEEK(678)` shows it.

The Kernal uses the flag for two things:

* the timer A of CIA 1 that makes the interrupt of 60 per second (the jiffy
  clock, the keyboard scan): `$4025` cycles in PAL, `$4295` in NTSC,
* the RS-232 baud rates.

Because this happens only during the reset, a switch of the standard without a
reset would leave the C64 with a wrong interrupt rate. So the core resets the
C64 after every switch (see [Clocks and resets](clocks-and-resets.md), section
"Switching between PAL and NTSC").

## The picture in dots and lines

| | PAL 6569 | NTSC 6567R8 |
|---|---|---|
| Dots per line, lines per frame | 504, 312 | 520, 263 |
| Pixel clock (core clock / 4) | 7.88 MHz | 8.18 MHz |
| Line rate, frame rate (original clock) | 15.639 kHz, 50.124 Hz | 15.734 kHz, 59.826 Hz |
| Display window | 320 x 200, raster lines 51 to 250 | 320 x 200, raster lines 51 to 250 |
| Hsync of the VIC-II | `rasterX` 396 to 495 (12.7 µs) | `rasterX` 396 to 495 (12.2 µs) |
| Vsync of the VIC-II | raster line 300 | raster line 12 |
| What `video_sync` lets through | 382 x 270 | 404 x 250 |
| What a TV of the time shows, about | 403 x 284 | 418 x 235 |

The display window is in the same raster lines in both standards (with 25
rows). NTSC has 49 lines fewer, so less border remains above and below it. The
NTSC line is 16 dots longer, which moves the window to the right inside the
visible area.

`video_sync.vhd` of the MiSTer core cuts the visible area out of the frame;
its numbers are MiSTer's ("NTSC mode has 250 visible lines only"). Where the
display window sits in the visible area, how the picture continues to VGA and
HDMI and how it is framed as 4:3 is explained in [Video](video.md), section
"The picture that leaves the C64". The numbers of the last row come from
Christian Bauer's description of the VIC-II
([VIC-Article.txt](https://www.cebix.net/VIC-Article.txt)).

## Variants that the model has and the core does not use

The model can do more than the core uses:

| Input | What it would give | Why not |
|---|---|---|
| `mode6567old` | the first NTSC VIC-II, 6567R56A: 64 cycles x 262 lines, about 61 Hz | no menu item; 61 Hz is no HDMI rate |
| `mode6572` | PAL-N (the Drean C64 of Argentina): 65 cycles x 312 lines | needs its own core clock of about 32.75 MHz |
| `variant` | `"00"` NMOS, `"01"` HMOS, `"10"` old HMOS: how a write to a color register (`$D020` to `$D02E`) lands within the cycle; HMOS shows the gray dots of a C64C | fixed to `"10"` |

`variant` is fixed to old HMOS because the big regression run of paich64 used
it ([MiSTer issue 160](https://github.com/MiSTer-devel/C64_MiSTer/issues/160)),
so it is the tested setting. We decided not to put it into the menu
([issue #120](https://github.com/MJoergen/C64MEGA65/issues/120)): the
differences are small, and every deviation from the tested setting makes
reports harder to judge.

## Where to find it in the code

| File | What |
|---|---|
| `CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd` | the VIC-II: `vicStateMachine`, `badLine`, `baChars`, the `baSprite*` registers, `ba_dma`, `cycleLast`, `rasterX`, `rasterY` |
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` | `sysCycle`, `enableVic`, `enablePixel`, `phi0_cpu`, `cpuHasBus`; the mode inputs of the VIC-II |
| `CORE/C64_MiSTerMEGA65/rtl/video_sync.vhd` | the visible area of PAL and NTSC |
| `CORE/vhdl/main.vhd` | `c64_ntsc_i` into the core and into `video_sync_inst`, `mode_change_reset_proc` |
| `CORE/vhdl/mega65.vhd` | `c64_ntsc`, `c64_clock_speed`, `main_hdmi_ff`, `qnice_video_mode_o` |
| `M2M/vhdl/av_pipeline/crop.vhd` | the zoom-in window of both standards |
| `CORE/vhdl/test/tb_vic_timing/vicii-chip-model.c` | VICE's cycle tables, the reference for the bench |

## How to test a change

`CORE/vhdl/test/tb_vic_timing/` is the regression for any change of the cycle
behavior of the VIC-II. It runs the VIC-II alone, with the clock enables of
`fpga64_sid_iec.vhd`, in 30 scenarios in PAL and NTSC (sprite masks, DMA start
and end, the frame wrap, extended color mode, late enables, a late enable on a
badline). `compare.py` checks every cycle (BA, both accesses, RC, VC, the raster
interrupt) against a model of VICE's VIC-II that reads the cycle tables of
`vicii-chip-model.c`, and checksums guard the rest, the picture included.

```bash
CORE/vhdl/test/tb_vic_timing/run.sh                 # RESULT: PASS or FAIL, about a minute
CORE/vhdl/test/tb_vic_timing/run.sh diff OTHER.vhd  # our VIC-II against another file
CORE/vhdl/test/tb_vic_timing/mutants.py             # proves that it can fail, about 25 min
```

It needs nvc; GHDL 5.1 crashes on the external names of the bench. When a new
version of the file comes from upstream, run `run.sh diff` on it first: every
difference has to be one that the change describes. Then take the file, run
`run.sh --update-golden` and commit the new `golden.sha256` with it. The
`README.md` of the bench has the details.

Other benches that contain the real VIC-II:

| Bench | What |
|---|---|
| `CORE/vhdl/test/tb_ntsc/run.sh video` | the real VIC-II with `video_sync.vhd`: dots, lines, visible area and frame rate of PAL and NTSC |
| `CORE/vhdl/test/tb_ntsc/run_w2.sh crop` | the same plus `crop.vhd`: the zoom-in window |
| `CORE/vhdl/test/tb_turbo/` | the whole `fpga64_sid_iec.vhd` |
| `CORE/vhdl/test/tb_vicdma/run.sh` | the VIC-II with a DMA cartridge under badlines and sprites; with `EXTRA=-gNTSC=1` in NTSC |
| `CORE/vhdl/test/tb_recirq/run.sh` | the interrupt step of the CMD REU test: the real CPU and VIC-II in front of the port logic |

On the hardware: NTSC River Raid, whose status area must not jump, and the
demos of `tests/demos.md`.

## Known limits

These differences to VICE remain:

* NTSC: the sprite Y expansion check is in cycle 57, VICE has it in 56
  (MiSTer master in 58).
* NTSC: the X counter of a real 6567R8 stays at `$184` for three half cycles
  (see VICE's table), the model counts on. Sprites at X positions from `$188`
  on, among them the NTSC-only positions `$1F8` to `$1FF` at the left edge, are
  very likely shown 8 pixels too far left (read from the code and from VICE's
  table, not simulated). MiSTer has the same.
* PAL: on a badline on which sprite 0 is active, the VIC-II takes the second
  half of cycles 55 to 57 and reads `$3FFF` there, where VICE does no access.
  The CPU cannot notice it, because it is stopped there. MiSTer has the same.
* PAL and NTSC: if sprite 0 is enabled with its Y on the current line and the
  CPU clears its bit in `$D015` in the cycle before the first DMA check, BA
  still falls for five cycles although no DMA starts. VICE does not stop the
  CPU there.
* A switch between PAL and NTSC in the middle of a line makes one line of a
  wrong length. The C64 is reset right after the switch, so this does no
  harm.
* Old NTSC and PAL-N are not offered, and the HMOS variants are not
  selectable (previous section).
