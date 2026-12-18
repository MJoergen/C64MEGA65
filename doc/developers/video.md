# Video: from the VIC-II to HDMI and VGA

This chapter follows the picture of the C64 from the VIC-II to the two video
connectors of the MEGA65: through the analog pipeline to VGA and through the
scaler to HDMI. It explains the display modes and their names, zoom-in, the
HDMI filters and how the on-screen menu gets into both pictures.

Read [Architecture](architecture.md) first. Why the HDMI frame rate is a
problem of its own and how `Flicker-free` and `Raw` solve it is the subject
of [HDMI frame rates](hdmi-frame-sync.md). The raster of the VIC-II itself is
in [The VIC-II, PAL and NTSC](vic-ii.md).

* [Two connectors, one picture](#two-connectors-one-picture)
* [The picture that leaves the C64](#the-picture-that-leaves-the-c64)
* [The analog path: VGA and 15 kHz](#the-analog-path-vga-and-15-khz)
* [The digital path: scaler and HDMI encoder](#the-digital-path-scaler-and-hdmi-encoder)
* [Display modes](#display-modes)
* [Why the modes are called 16:9, 4:3 and 5:4](#why-the-modes-are-called-169-43-and-54)
* [How a display mode is selected](#how-a-display-mode-is-selected)
* [Zoom-in](#zoom-in)
* [HDMI filters](#hdmi-filters)
* [The on-screen menu in both outputs](#the-on-screen-menu-in-both-outputs)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## Two connectors, one picture

A real PAL C64 makes a TV signal: 15.6 kHz line rate, 312 lines, a little more
than 50 frames per second. A CRT shows it as it arrives. A modern display wants
something else: 1280x720 at exactly 50 Hz on HDMI, or at least 31 kHz on a VGA
monitor.

The MEGA65 has both connectors, and both are active all the time. They show the
same picture, but they get it in two different ways:

* **VGA** gets the C64's own timing, line by line, as it comes out of the
  VIC-II. At most a scandoubler sends every line twice. There is no frame buffer
  and practically no delay.
* **HDMI** gets a new picture. The scaler `ascal.vhd` (the scaler of MiSTer)
  writes the C64 picture into a frame buffer and reads it out again with the
  timing of a standard HDMI mode, scaled to the size of that mode.

```
 CORE/vhdl/main.vhd      M2M/vhdl/av_pipeline/av_pipeline.vhd
 ------------------      -----------------------------------------------------------

                         analog_pipeline (core clock)
 +--------+  +--------+  +-------------+   +---------------+   +-------+
 | VIC-II |->| video_ |->| video_mixer |-->| video_overlay |-->| csync |--> VGA pins
 +--------+  | sync   |  | scandoubler |   | (menu)        |   +-------+    (ADV7125)
             +--------+  +-------------+   +---------------+
  7.88 MHz pixel     |
  enable (PAL)       |   digital_pipeline                  (HDMI pixel clock)
                     |   +------+   +-------+   +---------------+   +-------------+
                     +-->| crop |-->| ascal |-->| video_overlay |-->| vga_to_hdmi |--> HDMI
                         +------+   +-------+   | (menu)        |   | serializers |
                         zoom-in        ^       +---------------+   +-------------+
                                        |
                                        v
                                  frame buffer
                           HyperRAM (R3), SDRAM (R4-R6)
```

`av_pipeline.vhd` sits in the framework (`M2M/vhdl/framework.vhd`); the C64
part of the design (`CORE/vhdl/mega65.vhd`) delivers the picture and a few
settings of the menu to it.

## The picture that leaves the C64

The MiSTer core runs on the core clock, 31.527778 MHz in PAL and 32.727273 MHz
in NTSC (see [Clocks and resets](clocks-and-resets.md)). One pixel of the
VIC-II takes four of these clock cycles: `video_ce_proc` in `main.vhd` makes the
pixel clock enable `video_ce_o` from a 2-bit counter, which gives 7.88 MHz in
PAL and 8.18 MHz in NTSC. The video clock of the framework is the core clock
itself (`video_clk_o <= main_clk_o` in `mega65.vhd`).

The VIC-II delivers RGB and its two sync signals. `video_sync` (an instance in
`main.vhd`) adds the blanking signals that tell the framework which part of the
frame is visible, and shortens the hsync pulse of the VIC-II (12.7 µs in PAL)
to 4.8 µs:

```
        dot 0           107                                           489  503
   line  0  +-----------+---------------------------------------------+----+
            |           |              vertical blanking              |    |
   line 28  |           +---------------------------------------------+    |
            |           |             35 lines of border              |    |
            |  hblank   |  33  +-----------------------------+   29   |    |
            |           | dots |       320 x 200 screen      |  dots  |    |
            |           |      +-----------------------------+        |    |
            |           |             35 lines of border              |    |
   line 297 |           +---------------------------------------------+    |
            |           |  vertical blanking, vsync in lines 307-310  |    |
   line 311 +-----------+---------------------------------------------+----+
                        <-------------- 382 visible dots ------------->

   PAL:  504 dots x 312 lines, visible 382 x 270
   NTSC: 520 dots x 263 lines, visible 404 x 250 (dots 112-515, lines 13-262)
```

So the framework gets a picture of 382 x 270 pixels in PAL and 404 x 250 in
NTSC: the 320 x 200 screen of the C64 with a part of the border around it. These
are the numbers of MiSTer's C64 core. MiSTer crops the border this way, because
some demos show artifacts at its outer edges (for example the demo Border Intro).

`main.vhd` uses the `video_sync.vhd` of the MiSTer core
(`CORE/C64_MiSTerMEGA65/rtl/video_sync.vhd`). Its blanking positions belong to
the VIC-II of that core, so do not take a `video_sync` from somewhere else.
Its input `ntsc` follows the machine mode, `wide` stays `'0'`.

## The analog path: VGA and 15 kHz

`analog_pipeline.vhd` is short. MiSTer's `video_mixer` with its scandoubler
does the main work, then `video_overlay` puts the on-screen menu on top, and
`csync` makes the composite sync. The menu `VGA: %s` has three modes:

| Menu item | Scandoubler | Line rate PAL / NTSC | Lines with picture PAL / NTSC | Sync |
|---|---|---|---|---|
| `Standard` (default) | on | 31.28 / 31.47 kHz | 540 / 500 | HS on pin 13, VS on pin 14 |
| `15 kHz with HS/VS` | off | 15.64 / 15.73 kHz | 270 / 250 | HS on pin 13, VS on pin 14 |
| `15 kHz with CSYNC` | off | 15.64 / 15.73 kHz | 270 / 250 | CSYNC on pin 13, pin 14 high |

The two 15 kHz modes are for CRTs, for example a Commodore 1084 or a TV with
SCART; [retrotubes.md](../retrotubes.md) has the cables and the warning never to
feed a CRT with `Standard`. The CSYNC mode works with the
[VGA to SCART adapter of MiSTer](https://misterfpga.org/viewtopic.php?t=1811),
which expects the composite sync on pin 13. `mega65.vhd` turns the menu into
`qnice_scandoubler_o`, `qnice_retro15kHz_o` and `qnice_csync_o`.

The frame rate on VGA is the frame rate of the C64: 50.12 Hz in PAL, 59.83 Hz
in NTSC. With `HDMI Frame Sync` set to `Flicker-free` the whole core switches
between two clocks from time to time, and so does the VGA signal. Some analog
monitors do not like that, so the help page of the core tells VGA users to
choose `Off` or `Raw`. [HDMI frame rates](hdmi-frame-sync.md) has the details.

The VDAC of the MEGA65 (ADV7125) samples at the rising edge of the core clock.
So `analog_pipeline.vhd` registers RGB, HS and VS together on the falling edge
(block `VGA_OUT_PHASE_SHIFTED`, kept next to the pins by a PBLOCK in the board
XDCs); with HS and VS outside of these registers some analog screens show
artifacts. RGB is forced to zero outside of the visible window
(`vga_data_enable`), because the VDAC does not like color values in the
blanking, `vdac_syncn_o` is `'0'` (no sync on green) and `vdac_blankn_o` is `'1'`.

The analog path does not see zoom-in and not the HDMI filters.

## The digital path: scaler and HDMI encoder

`digital_pipeline.vhd` is the HDMI side. Its parts, in the order of the picture:

1. `crop.vhd` cuts the border away when `Zoom-in` is on (see [Zoom-in](#zoom-in)).
2. `ascal.vhd` writes the picture into the frame buffer in the core clock domain
   and reads it out in the HDMI clock domain, scaled to the rectangle that the
   display mode wants.
3. `video_overlay.vhd` puts the on-screen menu on top. It sits behind the
   scaler, so the menu is drawn with the pixels of the HDMI mode and is as
   sharp as the display allows.
4. `vga_to_hdmi.vhd` (by Adam Barnes) packs picture, sound and InfoFrames into
   TMDS symbols, and four `serialiser_10to1_selectio` (three data lanes and the
   TMDS clock) send them out with a clock of five times the pixel clock.
   `DVI (no sound)` sets `qnice_dvi_o`, and then it sends a plain DVI signal
   without audio and InfoFrames.

The pixel clock comes from `video_out_clock.vhd`, an MMCM that the framework
reprograms through its DRP port whenever the new mode needs another pixel clock
(`CLK_SEL` of the mode record). While it is being reprogrammed, the HDMI side
runs on a 50 MHz backup clock and is held in reset; the display loses the signal
for a moment. Between the 4:3 and the 5:4 mode of the same standard nothing is
reprogrammed.

### What ascal does

ascal is the scaler of MiSTer (by TEMLIB). For every frame of the C64 it does
two things:

* **Input side.** It measures the picture by itself (`iauto => '1'`): every
  pixel with `i_de = not (hblank or vblank)` belongs to it. It packs the pixels
  of a line into bursts of 128 bytes (24 bits per pixel) and writes them into
  the frame buffer. A PAL line of 382 pixels needs 1146 bytes, that is 9
  bursts, so the lines lie 1152 bytes apart.
* **Output side.** It runs its own counters with the timing of the HDMI mode
  (`htotal`, `hsstart`, `vtotal` and so on from the mode record). A few lines
  before an output line is needed, it fetches the input lines around it into
  line buffers and computes every output pixel from up to four input
  pixels in each direction. Inside the rectangle `hmin` to `hmax`, `vmin` to
  `vmax` it shows the scaled picture, outside of it the border color, which we
  set to black.

The frame buffer is 2 MB at address 0 of its memory. `RAMSIZE` is computed from
`VGA_DX x VGA_DY x 3` bytes (720 x 540, the canvas of the menu, not the C64
picture), rounded up to a power of two. A PAL picture uses 270 x 1152 bytes of it.

| Board | Memory of the frame buffer | Shared with |
|---|---|---|
| R3, R3A | HyperRAM | the core (simulated cartridges, REU, disk images) and QNICE |
| R4, R5, R6 | SDRAM | nobody |

On R3 the HyperRAM arbiter in `framework.vhd` shares the bandwidth, so a
simulated cartridge or the REU and the scaler compete for it. The first 3 MB of
the HyperRAM belong to the framework (`C_HMAP_M2M` up to `C_HMAP_CRT` in
`globals.vhd`); an assertion in `mega65.vhd` stops the build if the frame
buffer ever grows beyond `C_HMAP_CRT`. ascal fetches an input line (9 or 10
bursts) between the hsync of an output line and its display two lines later:
it has about 36 µs in 480p and 576p and about 26 µs in 720p. If the memory is
busier than that, single lines show the previous frame. `tb_hdmi_raw` has a
model of the R3 path with extra latency.

We run ascal with **one** frame buffer ("direct mode"): the HDMI side reads the
picture while the C64 side writes it. That keeps the delay on HDMI below a
frame, but it is also the reason why the frame rates of both sides have to
match. [HDMI frame rates](hdmi-frame-sync.md) explains it.

The mode register of ascal (`qnice_ascal_mode_i`, 5 bits) selects the
interpolator in bits 2 to 0 and triple buffering in bit 3. The firmware writes
it; see [HDMI filters](#hdmi-filters). Bit 3 is never set.

## Display modes

The submenu `HDMI: %s` offers three display modes per machine mode. The menu
shows only the three modes of the active machine mode (`Model` PAL or NTSC),
and each machine mode remembers its own choice.

| Menu item | Machine | HDMI signal | VIC | Totals | Pixel clock | Frame rate | C64 picture |
|---|---|---|---|---|---|---|---|
| `16:9 720p 50 Hz` (default) | PAL | 1280x720p, 16:9 | 19 | 1980 x 750 | 74.25 MHz | 50.000 Hz | 960 x 720, columns 160 to 1119 |
| `4:3 576p 50 Hz` | PAL | 720x576p, 4:3 | 17 | 864 x 625 | 27.000 MHz | 50.000 Hz | 720 x 576, the whole frame |
| `5:4 576p 50 Hz` | PAL | 720x576p, 4:3 | 17 | 864 x 625 | 27.000 MHz | 50.000 Hz | 720 x 541, rows 18 to 558 |
| `16:9 720p 59.94 Hz` (default) | NTSC | 1280x720p, 16:9 | 4 | 1650 x 750 | 74.1667 MHz | 59.933 Hz | 960 x 720, columns 160 to 1119 |
| `4:3 480p 59.94 Hz` | NTSC | 720x480p, 4:3 | 2 | 858 x 525 | 27.000 MHz | 59.940 Hz | 720 x 480, the whole frame |
| `5:4 480p 59.94 Hz` | NTSC | 720x480p, 4:3 | 2 | 858 x 525 | 27.000 MHz | 59.940 Hz | 720 x 451, rows 15 to 465 |

"VIC" is the video identification code of CTA-861 that the AVI InfoFrame
carries, and "4:3" or "16:9" in the HDMI signal column is the aspect ratio that
the InfoFrame announces. With `Zoom-in` on, the picture fills the whole frame
in every mode.

The 720p mode of NTSC runs at 74.1667 MHz instead of the nominal 74.176 MHz
(74.25 MHz / 1.001): the HDMI MMCM cannot make the nominal clock, and 124 ppm
are well within what HDMI allows.

These are the rates with `Off` and `Flicker-free`. With `Raw` every mode has a
twin with another pixel clock and, in 576p and 480p, one line more or less; see
[HDMI frame rates](hdmi-frame-sync.md).

The rectangle of the picture comes from `hdmi_hmin`, `hdmi_hmax`, `hdmi_vmin`
and `hdmi_vmax` in `digital_pipeline.vhd`, a long chain of constants per mode.
In 720p the picture is 4:3 inside a 16:9 frame, so it gets black bars on both
sides (`(1280 - 960) / 2 = 160`):

```
   0       160                                         1119      1279
   +--------+---------------------------------------------+---------+  row 0
   |        |                                             |         |
   | black  |              C64 picture                    |  black  |
   |  bar   |              960 x 720 (4:3)                |   bar   |
   |        |                                             |         |
   +--------+---------------------------------------------+---------+  row 719
```

## Why the modes are called 16:9, 4:3 and 5:4

The names say for which display a mode is made, not which pixel grid it sends.
720 x 576 is a 5:4 grid, and 720 x 480 is even 3:2. Both are TV formats with
pixels that are not square, and the HDMI signal tells the display that the
picture is 4:3.

What a display does with the frame depends on the display. A TV takes the 4:3
from the InfoFrame, and a 4:3 monitor fills its panel: both show the frame as
4:3, so the C64 picture may fill the whole frame. Many monitors with 1280 x 1024
pixels are 5:4 and fill their panel, too: they show the frame as 5:4, with
square pixels. On them, a picture that fills the frame looks too high. So the
`5:4` mode makes the picture 4:3 in square pixels itself: `720 x 3 / 4 = 540`
lines, with black bars above and below.

```
   "4:3 576p": the picture fills 720 x 576     "5:4 576p": picture 720 x 541, bars
   +--------------------------------+          +--------------------------------+
   |                                |          |################################| rows 0-17
   |                                |          |                                |
   |          C64 picture           |          |          C64 picture           |
   |                                |          |                                |
   |                                |          |################################| rows 559-575
   +--------------------------------+          +--------------------------------+
   a TV or 4:3 display shows the frame         a 5:4 display shows the frame as
   as 4:3: the picture is 4:3                  5:4: the picture is 4:3
```

In NTSC the same idea gives `480 x 15 / 16 = 450` lines for the 5:4 mode: a 5:4
display shows a 720 x 480 frame as 5:4, too. The code uses `V * 15 / 16` for
480p and `H * 3 / 4` for 576p; both come to 15/16 of the frame height.

The names were chosen on the MEGA65 Discord, for users and not for programmers:
the "5:4" mode sends a 4:3 picture, and the "4:3" mode fills a 5:4 grid. In both
standards the C64 picture is shown as 4:3, as MiSTer's "Original" aspect does.

## How a display mode is selected

The menu has one radio group of display modes for PAL and one for NTSC, and one
group `HDMI Frame Sync` for each. `qnice_video_mode_o` in `mega65.vhd` turns
the bits of the menu into one member of `video_mode_type`
(`M2M/vhdl/av_pipeline/video_modes_pkg.vhd`):

```
   Model = NTSC?  ---+
   Raw selected? ----+--> qnice_video_mode_o --> framework.vhd: mode record, CLK_SEL
   display mode -----+                       \--> av_pipeline: 4-bit code into the
                                                   video and HDMI clock domains
```

There are 16 codes: the ten standard modes (four of them, 720p at 60 Hz,
640 x 480, an older 720 x 480 and 800 x 600, are not reachable from our menu)
and six raw twins. `framework.vhd` gives the vector of all mode records
(`VIDEO_MODE_VECTOR`) to `av_pipeline`, and a second chain of its own
(`video_mode`) picks the record whose `CLK_SEL` sets the pixel clock. Both 576p
modes use the record `C_HDMI_576p_50`, both 480p modes `C_HDMI_720x480p_5994`:
they send the same signal and differ only in the rectangle of the picture.

The video pipeline learns the machine standard only from this code:
`video_mode_is_ntsc` is true for the six NTSC codes, and `mega65.vhd` chooses
an NTSC code exactly when the machine runs in NTSC. `av_pipeline.vhd` uses this
for the crop window of zoom-in and for the size of the on-screen menu. If you
add a mode, keep this rule. The standard changes only together with the reset
of the C64 on a mode change, so a plain `xpm_cdc_array_single` is enough to
carry it into the video clock domain. A change of the machine mode therefore
always changes the HDMI mode, too, and the display shows a black screen for a
moment.

The position of a member in `video_mode_type`, its 4-bit code
(`video_mode_to_slv`) and its index in `VIDEO_MODE_VECTOR` are the same number.
New modes are appended at the end, so that the codes of the existing ones do
not move. All 16 codes are taken. A new mode therefore needs a fifth bit in
`video_mode_to_slv` and in the port and the crossings of `av_pipeline.vhd`, and
it has to be added in every place that maps a code to a record:
`VIDEO_MODE_VECTOR` and `video_mode` in `framework.vhd`, `hdmi_video_mode`, the
rectangle chains and the assertions in `digital_pipeline.vhd`.

## Zoom-in

`Zoom-in` makes the C64 screen bigger by throwing most of the border away. It
works on HDMI only. `crop.vhd` lets through 348 x 208 pixels: the 320 x 200
screen with 14 pixels of border left and right and 4 above and below.

```
   from the core: 382 x 270 (PAL)             to the scaler: 348 x 208
   +--------------------------------------+
   |          35 lines of border          |
   |    +----------------------------+    |   +----+----------------------------+----+
   | 33 |                            | 29 |   | 14 |                            | 14 |
   |    |       320 x 200 screen     |    |   |    |       320 x 200 screen     |    |
   |    |                            |    |   |    |                            |    |
   |    +----------------------------+    |   +----+----------------------------+----+
   |          35 lines of border          |        4 lines above and below
   +--------------------------------------+
```

The module does not cut anything itself. It counts pixels and lines from the
edges of the blanking signals and raises `hblank` and `vblank` outside of the
window. ascal measures its input from the blanking, so it sees a smaller
picture, and `digital_pipeline.vhd` sets the rectangle to the whole frame when
zoom-in is on. The position of the screen inside the visible area differs
between PAL (`LEFT_BORDER_IN_PAL` 33, `TOP_BORDER_IN_PAL` 35) and NTSC (44 and
26), because the NTSC line is 16 dots longer and the visible area starts at
another raster line. Depending on the phase of the pixel clock enable against
the pixels of the VIC-II, the window can start one pixel earlier, in both
standards. MiSTer has no such zoom; its vertical crop is a different feature.

Two side effects:

* The picture is stretched to the frame, not scaled with its aspect ratio. In
  720p, 348 x 208 pixels become 1280 x 720, which is 12.8 % too wide; in the
  4:3 and 5:4 modes it is too narrow.
* After zoom-in is switched on or off, ascal needs two or three frames to
  adapt to the new input size. They look wrong.

## HDMI filters

The submenu `Filter: %s` decides how ascal computes an output pixel from the
input pixels. Some choices use an interpolator that is built into ascal, the
others use its polyphase filter with tables of coefficients that we load:

| Menu item | ascal mode | Horizontal table | Vertical table | Tables stored in |
|---|---|---|---|---|
| `No Filter` | `M2M$ASCAL_NEAREST` | | | |
| `Sharp Bilinear` | `M2M$ASCAL_SBILINEAR` | | | |
| `Bicubic` | `M2M$ASCAL_BICUBIC` | | | |
| `Smooth` | `M2M$ASCAL_POLYPHASE` | `GS_Sharpness_050` | the same | filter BRAM, slot 0 |
| `Lanczos` | `M2M$ASCAL_POLYPHASE` | `lanczos2_12` | the same | Shell ROM |
| `Scanlines` (default) | `M2M$ASCAL_POLYPHASE` | `lanczos2_12` | `Scan_Br_110_80` | Shell ROM |
| `CRT (S-Video)` | `M2M$ASCAL_POLYPHASE` | `CRT_Sim_SVideo_H` | `Scan_Br_110_80` | BRAM slot 2, Shell ROM |
| `CRT (Composite)` | `M2M$ASCAL_POLYPHASE` | `CRT_Sim_Composite_H` | `Scan_Br_110_80` | BRAM slot 1, Shell ROM |

`No Filter` gives pixels of uneven width, because the scale factors are not
integers (382 pixels become 960 in 720p). `Scanlines` is the look of the earlier
versions of the core ("CRT emulation").

### How a polyphase filter works

An output pixel usually falls somewhere between two input pixels. ascal takes
the four input pixels around it and adds them up with four weights. Which
weights it takes depends on where the output pixel falls, in steps of
1/64 (the "phase"):

```
   input pixels   p0          p1          p2          p3
                  |-----------|------x----|-----------|
                                     ^
                  the output pixel lies 0.4 of the way from p1 to p2: phase 25 of 64

   output = (c0 x p0 + c1 x p1 + c2 x p2 + c3 x p3) / 256     c0..c3 = row 25 of the table
```

A table has 64 rows of four signed 10-bit numbers, 256 words. There is one
table for the horizontal and one for the vertical direction. A weight of 256 is
1.0, so a row whose weights add up to 256 keeps the brightness. A vertical table
whose rows add up to less than 256 between two input lines darkens the output
lines there: these are the scanlines. `Scan_Br_110_80` lifts the other rows
above 256 to make up for the darker ones. The tables come from the filter
collection of MiSTer; `M2M/video_filters/README.md` explains the conversion and
why the CRT modes use `Scan_Br_110_80` as their vertical table.

### How the filters are loaded

The Shell writes the mode register `M2M$ASCAL_MODE` and the polyphase RAM of
ascal (QNICE device `M2M$ASCAL_PPHASE`, horizontal table at offset
`M2M$ASCAL_PP_HORIZ`, vertical at `M2M$ASCAL_PP_VERT`). Three moments:

1. At start-up `ASCAL_INIT` (`M2M/rom/gencfg.asm`) calls `LOAD_ASCAL_FLT`
   (`M2M/rom/filters.asm`), which loads `LANCZOS2_12` and `SCAN_BR_110_80`.
   Because `ASCAL_USAGE` in `config.vhd` is 1 (`AUSE_CUSTOM`), the framework
   leaves the mode register alone after that.
2. `PREP_START` in `CORE/m2m-rom/m2m-rom.asm` runs after the config file was
   read, right after the C64 left its reset. It calls `LOAD_HDMI_FILTER`,
   which applies the saved choice.
3. When the user selects another filter, `OSM_SEL_POST` calls
   `LOAD_HDMI_FILTER` again (the check for `C64_OPTM_G_HDMI_FILTER`). The new
   filter is visible from the next frame on.

`LOAD_HDMI_FILTER` walks through `HDMI_FLT_TABLE`, one row per menu item: menu
bit, mode word, horizontal table, vertical table, and where the horizontal
table is. It writes the mode word, and for the polyphase modes it copies the
two tables. If no filter bit is set at all, it falls back to `Scanlines`.

The Shell ROM has only 28672 words, so the three tables that only this core
uses are not in it. `make_rom.sh` converts them from `M2M/video_filters/*.asm`
into `CORE/vhdl/video_filters.rom`, and `CORE/vhdl/video_filters.vhd` makes a
read-only block RAM of it, QNICE device `C_DEV_C64_VFILTERS` (`0x010A`). The
order of the slots is a contract between `make_rom.sh` and the `C64_FLT_*`
constants in `m2m-rom.asm`. Only one QNICE device can be selected at a time, so
`_LHF_STREAM` copies such a table word by word and switches the device between
reading and writing. `LANCZOS2_12` and `SCAN_BR_110_80` stay in the Shell ROM,
because `LOAD_ASCAL_FLT` of the framework needs them.

To add a filter: convert it with `convert.py`; add the menu line in
`config.vhd` and its `C_MENU_HDMI_FLT_*` constant in `mega65.vhd` (`make_rom.sh`
turns it into `C64_OSM_HDMI_FLT_*` for the firmware; the new line moves every
later `C_MENU_*` bit, see [The on-screen menu](menu.md)); put the table into the
Shell ROM (`#include`) or into the filter BRAM (`VFILTER_SRC` in `make_rom.sh`
plus a `C64_FLT_*` slot constant); add a row to `HDMI_FLT_TABLE` and raise the
option count in `LOAD_HDMI_FILTER`.

## The on-screen menu in both outputs

The Shell draws the menu into a video RAM of characters and attributes. The
canvas is 720 x 540 pixels (`VGA_DX`, `VGA_DY` in `globals.vhd`), with a font of
16 x 16 pixels that makes 45 x 33 characters. The options menu is a box of
27 x 31 characters at the right edge of the canvas; the help pages and the file
browser use the whole canvas.

There are two copies of the video RAM in `av_pipeline.vhd`, `i_osm_vram_vga`
and `i_osm_vram_hdmi`, one for each output, because each one is read in the
clock domain of its output. QNICE writes both at the same time and reads back
from the VGA copy. Each output has its own `video_overlay.vhd` with `vga_osm.vhd`
inside:

* `vga_recover_counters.vhd` counts columns and rows of the picture from the
  edges of its data enable and sync signals. So the overlay needs no knowledge
  of the mode.
* `vga_osm.vhd` turns column and row into an address of the video RAM and a
  pixel of the font, and says whether the menu covers this pixel.
* `video_overlay.vhd` delays the picture by the same number of clock cycles and
  replaces the pixels under the menu.

On VGA the overlay counts with `video_ce_ovl_o` of `main.vhd`: in every clock
cycle at 31 kHz and in every second one at 15 kHz, which makes two character
pixels per C64 pixel in both cases. In the 15 kHz modes the overlay takes every
second row of the canvas (`vga_cfg_r15kHz_i`), because the lines are not
doubled.

On HDMI the menu is drawn behind the scaler, one character pixel per HDMI
pixel. The canvas is moved to the right edge of the frame (`hdmi_shift =
H_PIXELS - 720` in `digital_pipeline.vhd`) and starts at the top row. In 720p
it covers columns 560 to 1279, so the options menu lies over the right part of
the picture and the right bar:

```
   0       160                     848                     1119    1279
   +--------+-----------------------+------------------------:-------+  row 0
   |        |                       |  options menu          :       |
   |        |      C64 picture      |  27 x 31 characters    :       |
   |        |                       |  432 x 496 pixels      :       |
   |        |                       +------------------------:-------+  row 495
   |        |                                                |       |
   |        |                                                |       |
   +--------+------------------------------------------------+-------+  row 719
                 canvas of the menu: columns 560 to 1279, rows 0 to 539
```

`Advanced Settings > OSM: %s` scales the menu down to 89, 80, ... 50 % (`8 /
(8 + s)` for the scaling index `s` from 0 to 8, computed in `vga_osm.vhd`).

In NTSC some outputs have fewer than 540 rows: VGA has 500 (250 at 15 kHz), 480p
has 480. So `av_pipeline.vhd` shows the menu at 89 % or smaller (scaling index
at least 1, `osm_scaling`) on VGA in NTSC and in both 480p modes, and
`digital_pipeline.vhd` moves the menu 24 rows up in 480p (`hdmi_osm_vshift`).
The shift is needed because the scaling shrinks the main screen towards row 264
of the canvas, which lies below the middle of a 480-line frame. The submenu
still shows the setting of the user. 720p and all PAL outputs are not changed.

## Where to find it in the code

| What | Where |
|---|---|
| Pixel clock enable, `video_sync` | `main.vhd`: `video_ce_proc`, `video_sync_inst` |
| Blanking positions of PAL and NTSC | `CORE/C64_MiSTerMEGA65/rtl/video_sync.vhd` |
| Display mode, VGA mode, zoom, DVI, OSM scaling from the menu | `mega65.vhd`: `qnice_video_mode_o` and the lines after it |
| Mode codes, mode records, `video_mode_is_ntsc` | `M2M/vhdl/av_pipeline/video_modes_pkg.vhd` |
| Code to record, HDMI pixel clock | `framework.vhd`: `VIDEO_MODE_VECTOR`, `video_mode`, `i_video_out_clock` |
| Both pipelines, crossing of the settings, video RAMs, OSM size in NTSC | `M2M/vhdl/av_pipeline/av_pipeline.vhd` |
| VGA | `analog_pipeline.vhd`; `M2M/vhdl/controllers/MiSTer/video_mixer.sv`, `scandoubler.v`, `csync.sv` |
| Zoom-in | `crop.vhd` |
| Rectangle of the picture, OSM shift, ascal instance | `digital_pipeline.vhd`: `hdmi_hmin` to `hdmi_vmax`, `hdmi_shift`, `hdmi_osm_vshift`, `i_ascal` |
| Scaler | `ascal.vhd` (upstream file, do not change it without need) |
| Menu overlay | `video_overlay.vhd`, `vga_osm.vhd`, `vga_recover_counters.vhd` |
| HDMI encoder | `M2M/vhdl/controllers/HDMI/vga_to_hdmi.vhd`, `serialiser_10to1_selectio.vhd` |
| HDMI pixel clock | `M2M/vhdl/controllers/HDMI/video_out_clock.vhd` |
| Filters | `LOAD_HDMI_FILTER`, `HDMI_FLT_TABLE` in `CORE/m2m-rom/m2m-rom.asm`; `M2M/rom/filters.asm`; `CORE/vhdl/video_filters.vhd`; `M2M/video_filters/` |
| Menu items | `CORE/vhdl/config.vhd`, the `C_MENU_HDMI_*` and `C_MENU_VGA_*` constants in `mega65.vhd` |

## How to test a change

All benches print `RESULT: PASS` at the end. They run with GHDL; `tb_hdmi_raw`
takes nvc if it is installed.

| Bench | What it checks | Time |
|---|---|---|
| `CORE/vhdl/test/tb_ntsc/run.sh video` | the real VIC-II with `video_sync.vhd`: lines, dots, visible area and frame rate of PAL and NTSC | seconds |
| `CORE/vhdl/test/tb_ntsc/run_w2.sh modes` | the mode codes and records of `video_modes_pkg.vhd` | seconds |
| `CORE/vhdl/test/tb_ntsc/run_w2.sh window` | the real `av_pipeline.vhd` in all 16 modes, zoom-in off and on: rectangle of the picture, mode record, OSM shift and scaling, crop window | about a minute |
| `CORE/vhdl/test/tb_ntsc/run_w2.sh crop` | the real VIC-II, `video_sync.vhd` and `crop.vhd`: the zoom-in window in PAL and NTSC | about a minute |
| `CORE/vhdl/test/tb_ntsc/run_w2.sh osm` | the real `video_overlay.vhd`: which rows of the menu are visible on the NTSC outputs | seconds |
| `CORE/vhdl/test/tb_hdmi_raw_clock/old_modes_diff.sh` | the ten standard modes give the same signals as before the raw modes were added | about 30 s |
| `CORE/vhdl/test/tb_hdmi_raw/run.sh quick` | the real `ascal.vhd` with `crop.vhd`, also in a standard mode: every HDMI frame shows one C64 frame; run it after a change of `ascal.vhd`, `crop.vhd` or `digital_pipeline.vhd` | 2 minutes with nvc |

`run_w2.sh` without an argument runs all its parts. For a change of the menu
run `M2M/rom/tests/menu_test.py verify` (see [The on-screen menu](menu.md)); a
change of the filter tables or of `LOAD_HDMI_FILTER` needs `make_rom.sh` and a
look on real hardware.

No bench looks at a picture of the scaler with a filter, and none drives a real
VDAC. On the hardware, check every display mode of both machine modes on HDMI,
the three VGA modes on a monitor and, if you have one, on a CRT, the menu and
the file browser in 480p, and zoom-in.

## Known limits

* Zoom-in fills the frame without keeping the aspect ratio (see
  [Zoom-in](#zoom-in)).
* The 5:4 modes are one line higher than calculated and not centered by one
  line (rows 18 to 558 of 576, 15 to 465 of 480).
* The menu has one canvas for both outputs. On HDMI it is pushed to the right
  edge (`hdmi_shift`, marked as deprecated in the code) instead of being placed
  for the HDMI frame.
* No 1080p: it needs 1485 Mbit/s per TMDS lane, more than the SelectIO outputs
  of the FPGA can serialize.
* No 640 x 480. Such a mode would need another placement of the menu, because
  `hdmi_shift` would become negative.
* VGA has no scanline or HQ2X option; `video_mixer` is instantiated with
  `hq2x => '0'`.
