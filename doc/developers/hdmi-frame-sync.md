# HDMI frame rates: Off, Flicker-free and Raw

A C64 does not produce 50 frames per second, and an HDMI display wants exactly
50. This chapter tells what goes wrong because of that, and the three answers
of the menu `HDMI Frame Sync`: `Off`, `Flicker-free` and `Raw`. It ends with
the reference tables of all modes and clocks.

Read [Video](video.md) first: it explains the scaler and the display modes. The
core clocks and the multiplexer that switches between them are in
[Clocks and resets](clocks-and-resets.md).

* [A frame rate that does not fit](#a-frame-rate-that-does-not-fit)
* [Two picture machines and one frame buffer](#two-picture-machines-and-one-frame-buffer)
* [Off: the tear line](#off-the-tear-line)
* [Flicker-free: the C64 follows the HDMI picture](#flicker-free-the-c64-follows-the-hdmi-picture)
* [Why Flicker-free is not for VGA](#why-flicker-free-is-not-for-vga)
* [Raw: the HDMI picture follows the C64](#raw-the-hdmi-picture-follows-the-c64)
* [The genlock](#the-genlock)
* [After a change: the pull-in](#after-a-change-the-pull-in)
* [The audio clock](#the-audio-clock)
* [The HDMI pixel clock](#the-hdmi-pixel-clock)
* [What a display may dislike](#what-a-display-may-dislike)
* [Reference tables](#reference-tables)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## A frame rate that does not fit

A PAL C64 has 312 lines of 63 cycles, and each cycle is 32 ticks of the core
clock. At 31.527778 MHz that gives

    31 527 778 Hz / (63 x 312 x 32) = 50.124 frames per second

The HDMI mode 720p50 has 750 lines of 1980 pixels at 74.25 MHz:

    74 250 000 Hz / (1980 x 750) = 50.000 frames per second

The C64 is 0.124 frames per second faster. After 8 seconds it has made one
frame more than the display has shown. In NTSC it is the other way round: the
C64 makes 59.826 frames per second, the HDMI modes run at 59.94, so the C64 is
one frame behind after about 9 seconds.

A real C64 on a CRT has no such problem, because the CRT follows the signal. An
HDMI display expects one of a small set of standard timings. Many accept a rate
that is a little off, some do not
(see [Raw](#raw-the-hdmi-picture-follows-the-c64)).

MiSTer can bend the HDMI clock while it runs: its low-latency mode retunes the
fractional PLL of the Intel FPGA in small steps
(`CORE/C64_MiSTerMEGA65/sys/pll_hdmi_adj.vhd`, driven by `o_lltune` of ascal).
Our MMCMs can only be reprogrammed through the DRP port while they are held in
reset, and then the HDMI clock stops until the MMCM has locked again. So we have
to find other ways.

## Two picture machines and one frame buffer

On the HDMI side two machines work on the same picture (see
[Video](video.md)): the scaler `ascal.vhd` writes every line of the C64 into a
frame buffer as it comes, and its other half reads the lines out again with the
timing of the HDMI mode. There is only one frame buffer. The reader shows what
the writer has put there a moment ago:

```
   frame buffer (one C64 picture, 270 lines in PAL)

   line   0 +-------------------------------------+
            |  frame n+1, written a moment ago    |
            |.....................................| <-- reader (HDMI), 50.000 Hz
            |  frame n+1, not yet shown           |
            |.....................................| <-- writer (C64),  50.124 Hz
            |  still frame n                      |
            |                                     |
   line 269 +-------------------------------------+
```

From a "helicopter perspective", ascal acts as a FIFO whose filling level is the
distance between the line that the C64 writes and the line that the HDMI side
shows. Whenever the FIFO runs empty or overflows, we see a tear. As long as the
writer runs a little ahead of the reader, every HDMI frame shows one C64 frame,
and the HDMI picture is only a few milliseconds behind the C64.

With three frame buffers the two sides could run at any speed: the reader would
always take the last complete frame. But that costs one to two frames of delay,
it repeats or drops a whole frame every 8 seconds anyway, and on R3 the frame
buffer shares the HyperRAM with the core, where the third buffer would land in
the memory of the simulated cartridges. So we use one buffer and make sure that
the two sides run at the same speed.

## Off: the tear line

With `Off` nobody does anything. The writer is 0.25 % faster than the reader
(PAL), so the distance between them grows slowly, and every 8 seconds the
writer laps the reader. During that moment the reader passes the writer inside
the picture: one HDMI frame shows the upper part of one C64 frame and the lower
part of the next one. The line where they meet is the tear line. It wanders
through the picture for less than a second and is gone for the next 7 seconds.
A scrolling text jumps when it passes.

```
   distance writer ahead of reader
   one frame  +          /|          /|          /|
              |        /  |        /  |        /  |
              |      /    |      /    |      /    |
              |    /      |    /      |    /      |
          0   +--/--------+--/--------+--/--------+-->  time
              0          8 s        16 s        24 s
                         ^           ^           ^
                         tear line   tear line   tear line
```

In NTSC the writer is the slower one, but the result is the same: a tear line
every 8.8 seconds in 480p and every 9.4 seconds in 720p.

`Off` is the setting for a VGA user who wants the exact speed of a real C64 and
does not care about HDMI.

## Flicker-free: the C64 follows the HDMI picture

If the C64 ran at exactly 50.000 frames per second, there would be no tear. That
needs a core clock of `50 x 63 x 312 x 32 = 31.4496 MHz`, which the MMCMs
cannot make from the 100 MHz oscillator of the MEGA65. They can make two clocks
close to it, one on each side of 50 Hz:

| Standard | Original clock | Frame rate | Flicker-free clock | Frame rate | HDMI |
|---|---|---|---|---|---|
| PAL | 31.527778 MHz | 50.124 Hz | 31.448993 MHz | 49.999 Hz | 50.000 Hz |
| NTSC | 32.727273 MHz | 59.826 Hz | 32.789700 MHz | 59.940 Hz | 59.940 Hz (480p), 59.933 Hz (720p) |

All four clocks run all the time, and a glitch-free multiplexer selects one of
them ([Clocks and resets](clocks-and-resets.md)). `Flicker-free` switches
between the two clocks of the active standard so that the C64 makes 50.000
frames per second on average. It watches the distance between writer and
reader and keeps it between two limits.

### Measuring the distance

`M2M/vhdl/hdmi_flicker_free.vhd` listens to the memory accesses of the scaler.
It remembers the address of the last write (the C64 side) and of the last read
(the HDMI side). When the reader starts a new frame, it reads address 0; at this
moment the address of the last write is the distance by which the writer is
ahead, in 16-bit words of the frame buffer. A PAL line takes 576 words (9 bursts
of 128 bytes), an NTSC line 640 (with zoom-in 576 as well). So the thresholds
below are 7.1 and 14.2 lines in PAL and 6.4 and 12.8 in NTSC.

### Choosing the clock

Two thresholds turn the distance into two signals:

| Distance | Signal | Meaning |
|---|---|---|
| below `G_THRESHOLD_LOW` (`0x1000` words, about 7 PAL lines) | `low_o` | the C64 is too slow, the writer is too close |
| above `G_THRESHOLD_HIGH` (`0x2000` words, about 14 PAL lines) | `high_o` | the C64 is too fast |
| in between | neither | keep the clock |

The two signals reach `mega65.vhd` as `hr_low_i` and `hr_high_i`, in the clock
domain of the HyperRAM (100 MHz). There the process that drives
`hr_core_speed` selects the clock: bit 1 is the standard, bit 0 says which of
its two clocks runs.

| Standard | `low_o`: writer too close | `high_o`: writer too far ahead |
|---|---|---|
| PAL | `00`, original clock, 50.124 Hz | `01`, flicker-free clock, 49.999 Hz |
| NTSC | `11`, flicker-free clock, 59.940 Hz | `10`, original clock, 59.826 Hz |

The rule is the same in both standards: too close means the faster clock, too
far ahead the slower one. Only the meaning of bit 0 is reversed, because the
flicker-free clock is the slower one in PAL and the faster one in NTSC. With
`Off` or `Raw` the process keeps bit 0 at `'0'`, the original clock.

### An example in PAL

This is what happens from the moment the writer is 14 lines ahead:

1. `high_o`: the core runs at 49.999 Hz. It loses 0.001 frames per second
   against the HDMI side, which is 0.3 lines per second. After about 23 seconds
   the writer is only 7 lines ahead.
2. `low_o`: the core runs at 50.124 Hz and gains 39 lines per second. After
   0.2 seconds it is 14 lines ahead again.

```
   lines ahead
     14 +    |\__                     |\__                     |\__
        |    |   ``--..__             |   ``--..__             |   ``--..__
        |    |           ``--..__     |           ``--..__     |           ``--..
      7 +----+                   ``--.+                   ``--.+
        +--------------------------------------------------------------------> time
             |<-- 23 s at 49.999 Hz ->|
             up in 0.2 s at 50.124 Hz
```

So the C64 runs on the flicker-free clock 99.2 % of the time. In NTSC the
flicker-free clock is very close to 59.94 Hz: the core needs the original clock
for 0.2 seconds about every two and a half minutes in 480p and every three
seconds in 720p (whose 59.933 Hz is a little further away).

On HDMI the result is a picture without tear and with a delay of about half a
millisecond to one at the top of the picture and up to three at the bottom (PAL
720p). The price: the whole C64 runs 0.25 % slower in PAL and 0.19 % faster in
NTSC than a real one, also the SID. The CIA time-of-day clocks, the simulated
drives and the GEOS real-time clock take their timing from the same core clock
and change their speed with it, so the C64 and its drives keep the speed ratio
of a real machine
([issue #2](https://github.com/MJoergen/C64MEGA65/issues/2)). Over ten minutes
the time-of-day clock loses about 1.5 seconds in PAL.

`Flicker-free` is the default.

## Why Flicker-free is not for VGA

The VGA output carries the timing of the C64 directly (see [Video](video.md)).
With `Flicker-free` its frame rate jumps between 50.124 and 49.999 Hz, about
every 24 seconds in PAL. In NTSC it jumps every two and a half minutes with
480p on HDMI, but every three seconds with 720p. A display that follows the
signal, like a CRT, does not care. Some VGA monitors show a flicker at each
switch. Therefore the help page tells VGA users to take `Off` or `Raw`: both
keep the core on its original clock.

## Raw: the HDMI picture follows the C64

`Raw 50.1 Hz` (PAL) and `Raw 59.8 Hz` (NTSC) turn the idea around: the C64 runs
at its own speed, and the HDMI output runs at the frame rate of the C64. Many
displays accept a frame rate that is a little off the standard, some do not
(see [What a display may dislike](#what-a-display-may-dislike)).

In 576p and 480p one line more or less does the job. A PAL C64 line takes
63.94 µs, and a 576p line at 27.023810 MHz takes half of that, so 624 HDMI
lines (one less than the standard 625) last as long as the 312 lines of a C64
frame. In NTSC the standard 27 MHz already fits: 858 pixel clocks are half an
NTSC C64 line, and 526 lines (one more than 525) last as long as 263 C64 lines.
The original Ultimate 64 sends the same two timings (GideonZ/1541ultimate,
`software/u64/hdmi_scan.cc`).

In 720p there is no such timing. The pixel clock that would give 50.124 Hz with
the standard totals is 74.4346 MHz, and the HDMI MMCM cannot make it. The
genlock can only make frames longer, so the clock has to be above it; the
nearest one the MMCM can make is 74.444444 MHz, which makes the HDMI frame 197
pixel clocks shorter than a C64 frame. Without help the HDMI side would gain
one frame every 150 seconds. In NTSC 720p the nearest clock above is
74.0625 MHz, and the HDMI frame is 463 pixel clocks too short.

| Raw mode | Totals | Pixel clock | HDMI frame vs C64 frame |
|---|---|---|---|
| PAL 720p | 1980 x 750 | 74.444444 MHz | 196.97 pixel clocks shorter |
| PAL 576p | 864 x 624 | 27.023810 MHz | equal |
| NTSC 720p | 1650 x 750 | 74.062500 MHz | 462.92 pixel clocks shorter |
| NTSC 480p | 858 x 526 | 27.000000 MHz | equal |

Equal frame rates are not enough, though. With one frame buffer the reader also
has to stay behind the writer at a suitable distance, and that distance is
random after the start. Both jobs, filling up the missing pixel clocks and
setting the distance, are done by the genlock.

The raw modes are six more members of `video_mode_type`, one twin per display
mode, with the records `C_HDMI_720p_50_RAW`, `C_HDMI_576p_50_RAW`,
`C_HDMI_720p_5994_RAW` and `C_HDMI_720x480p_5994_RAW` in `video_modes_pkg.vhd`.
They keep the sync widths, the polarities and the VIC of the mode they come
from (the 576p twin has one line less in the front porch, the 480p twin one
more in the back porch). `mega65.vhd` does two things when `Raw` of the active
machine mode is selected:

* `main_hdmi_ff` is the bit of `Flicker-free` and not the bit of `Raw`, so the
  core stays on the original clock.
* `qnice_video_mode_o` selects the raw twin of the selected display mode.

The Shell changes the bits of a radio group one at a time. From `Raw` to
`Flicker-free` the group passes through "both set", where `Raw` wins in both
places, and from `Flicker-free` to `Raw` through "none set", which is `Off`. So
each output changes only once.

Before `Raw` is switched on, the Shell shows a warning window
([The on-screen menu](menu.md), section "Warning windows"). If the Raw items
move, `CORE/m2m-rom/warnings_c64.asm` has to follow.

## The genlock

`M2M/vhdl/av_pipeline/hdmi_genlock.vhd` runs in the HDMI clock domain and is
only enabled in the raw modes. It has one knob: the line length that the scaler
gets on its input `htotal`. With it, it makes up to 16 lines of the vertical
back porch longer. All other lines, and every line with picture, keep their
standard length.

### The reference pulse

`digital_pipeline.vhd` marks the moment at which the C64 starts a picture: the
first visible pixel after a rising edge of the vsync of the core, the same event
at which the scaler starts to write a new picture. Process `p_video_ref` raises
a register at this moment and clears it with the next vsync; `xpm_cdc_single`
carries it into the HDMI clock domain, and its rising edge becomes the one-clock
pulse `ref_i` of the genlock. The register needs no reset, it finds its way with
the next vsync. (The falling edge of `vblank` alone does not work: with zoom-in,
`crop.vhd` blanks the left and right border through it, so it falls in every
line.)

### Measurement and decision

A counter counts the pixel clocks since the last `ref_i`. When the HDMI picture
starts (the first `de_i` after a falling edge of `vs_i`), its value is the
distance `d`: so many pixel clocks after the C64, the HDMI side starts its
picture. A measurement counts only if a new `ref_i` came since the previous one;
without a reference the counter would show the distance to an older picture of
the C64. The counter stops at `2**22 - 1` instead of wrapping around.

```
   C64       ref                                 ref
   picture   v                                   v
   --------  [######## C64 frame n ########]..   [######## C64 frame n+1 ...
                 |<----- d ----->|
   HDMI                          [####### HDMI frame ########]....[stretch]..
   picture                       ^ picture start               vertical back porch
```

Once per frame, at the measurement, the genlock decides how many extra pixel
clocks `k` the next vertical back porch gets. The target is 2.0 ms
(`target_i = 2 x CLK_KHZ` pixel clocks):

| Measured distance `d` | Stretch `k` of the next back porch |
|---|---|
| no new reference since the last measurement | the stretch of the last frame while locked, else 0 |
| up to the target | `target - d`, at most 4080 |
| more than the target, but less than 2.5 ms more | 0 |
| further away | 4080 |

A frame without stretch is shorter than a C64 frame by the surplus of the mode
(197 or 463 pixel clocks in 720p, nothing in 576p and 480p). So `d` falls by the
surplus in every frame and rises by `k`.

* In 720p `k` settles at the two integers around the surplus (196 and 197 in
  PAL): the genlock adds what the HDMI frame is missing, and `d` stays one
  surplus below the target (197 or 463 pixel clocks, a few microseconds).
* In 576p and 480p `k` becomes 0 as soon as `d` has reached the target. From then
  on the signal is the static timing of the record.
* Inside the band (up to 2.5 ms later than the target) nothing is stretched. The
  reader is then further behind than needed, but far away from a tear. In 720p
  `d` glides back to the target by itself, in 576p and 480p it stays.
* Above the band the genlock stretches by the maximum until the HDMI picture has
  fallen back around the whole frame and comes to the target from below. It can
  only make frames longer, never shorter.

### The stretch lines

The stretch of a frame goes into the 16 lines that begin with the line in which
the vsync of the scaler ends. Of `k` extra pixel clocks the first `k mod 16`
lines get `k / 16 + 1`, the others `k / 16`. One line gets at most 255 extra
pixel clocks, so a frame at most 4080.

```
   HDMI frame, PAL 720p raw: 750 lines of 1980 pixel clocks
   line   0 +--------------------------------------------------+
            |                                                  |
            |  picture: 720 lines, standard length             |
            |                                                  |
        719 +--------------------------------------------------+
        720 |  front porch 5 lines, vsync 5 lines              |
        730 |  16 stretch lines: 1980 + k/16 (+1) each         |>>>>
        745 |                                                  |>>>>
        746 |  rest of the back porch                          |
        749 +--------------------------------------------------+
```

The stretch lines lie in the vertical back porch and end before the scaler
fetches the first lines of the next picture (three lines before it). An
assertion in `digital_pipeline.vhd` demands a back porch of at least 20 lines
for every raw record. The scaler takes `htotal` in every clock cycle and uses it
only to end a line, so a longer line gets its extra pixels at the end of the
horizontal back porch. The genlock sets the length of a line when its hsync
begins, more than 100 clock cycles before the line ends.

In the standard modes the multiplexer `hdmi_ascal_htotal` in
`digital_pipeline.vhd` gives the scaler the length of the record, whatever the
genlock does.

The control law knows nothing about the mode. It only assumes that the target
plus the band (4.5 ms) is much shorter than a frame of the C64.

### Why 2.0 ms

The reader must be behind the writer in every line of the picture, and less than
a frame behind. Input and output do not sweep the picture at the same speed: in
PAL 720p the HDMI side needs 19.2 ms for the 720 lines of its picture, the C64
side 17.3 ms for its 270 lines, so the distance grows from the top to the
bottom. In 480p it shrinks. With a start distance of 2.0 ms:

| Mode | Reader behind writer at the top | at the bottom |
|---|---|---|
| PAL 720p | 1.9 ms | 3.7 ms |
| PAL 576p 4:3 | 1.9 ms | 3.0 ms |
| PAL 576p 5:4 | 2.5 ms | 2.5 ms |
| NTSC 720p | 1.9 ms | 2.0 ms |
| NTSC 480p 4:3 | 1.9 ms | 1.2 ms |
| NTSC 480p 5:4 | 2.4 ms | 0.8 ms |

The smallest value, 0.8 ms, is still twelve lines of the C64. `Flicker-free`
works with 7 to 14 lines at the top, MiSTer's low-latency mode with 4
(`CORE/C64_MiSTerMEGA65/sys/pll_hdmi_adj.vhd`, process `Delay`).

### Lock and flywheel

`locked_o` rises after 8 measurements in a row between 1024 pixel clocks below
the target and the end of the band (only the benches use it). While locked, a
missing reference keeps the stretch of the last frame, so the HDMI frame keeps
its length: a flywheel. Without the lock a missing reference means no stretch.

In the steady state the kept stretch is the surplus, and the picture does not
move during an outage. Right after a small jump of the C64's phase the last
stretch is a catch-up stretch of up to 1024 pixel clocks plus the surplus, and
the HDMI picture then moves by its difference to the surplus in every frame of
the outage. A long outage in that moment ends beyond the band and costs a
pull-in. We know of nothing that stops the C64's references in such a moment.

## After a change: the pull-in

The genlock forgets everything when the HDMI side is reset, which happens
while `video_out_clock.vhd` reprograms the MMCM for a new pixel clock, and while
it is disabled in a standard mode. So it starts from scratch when the user
switches to `Raw`, switches between 720p and 576p or 480p while `Raw` is on, or
changes between PAL and NTSC (the C64 is reset and starts at a random phase).
Between the 4:3 and the 5:4 mode the signal stays the same and the picture keeps
its place. Many displays also need a second or two to sync to a new frame rate.

Then the genlock pulls the picture to its place. From the worst phase (just
above the band) it takes until the genlock is locked:

| Mode | Longest pull-in |
|---|---|
| PAL 720p | 6.8 s (343 frames) |
| NTSC 720p | 5.0 s (299 frames) |
| PAL 576p | 2.5 s (124 frames) |
| NTSC 480p | 1.7 s (102 frames) |

During the pull-in the 16 stretch lines are 255 pixel clocks longer, the frame
rate is 0.3 to 0.9 % lower, and for less than a second the reader passes the
writer and a tear line wanders through the picture.

Zoom-in changes the phase, too: the reference is the first visible pixel, and
with zoom-in the visible picture starts 31 lines (PAL) or 22 lines (NTSC)
later. Switching zoom-in off moves the C64 picture 2.0 ms (PAL) or 1.4 ms (NTSC)
earlier. That lands in the band, so nothing is stretched: in 720p the distance
glides back to the target within 15 s (PAL) or 4 s (NTSC) without a tear, in
576p and 480p the picture stays a bit later. Switching zoom-in on moves the
C64 picture later, below the target, and the genlock is back within a second.
The band is so wide for this reason: with a narrow one, every zoom-in switch
would cost a pull-in with a tear line.

## The audio clock

HDMI carries the sound in packets between the lines. The display has to
regenerate the audio sample clock from the pixel clock, and the source tells it
how:

    128 x 48 kHz = pixel clock x N / CTS

We use N = 6144 for 48 kHz, so CTS is the pixel clock in kHz. The audio clock
regeneration packets go out once per millisecond, and each one carries a CTS.
The CTS on average has to be exact: if it is off, the regenerated clock drifts
away from the samples that arrive, and the display clicks or mutes from time to
time.

`CLK_KHZ` of the mode record is the CTS. The standard modes have an integer
number of kHz, or close to it. The raw clocks do not, so the records carry the
rest as a fraction `CTS_FRAC_N / CTS_FRAC_D`, and `p_pcm_acr` in
`digital_pipeline.vhd` sends `CLK_KHZ + 1` in that fraction of the packets:

| Raw record | Pixel clock | `CLK_KHZ` | Fraction | CTS |
|---|---|---|---|---|
| `C_HDMI_720p_50_RAW` | 74444.444 kHz | 74444 | 4 / 9 | 74445 in 4 of 9 packets |
| `C_HDMI_576p_50_RAW` | 27023.810 kHz | 27023 | 17 / 21 | 27024 in 17 of 21 packets |
| `C_HDMI_720p_5994_RAW` | 74062.5 kHz | 74062 | 1 / 2 | 74063 in every second packet |
| `C_HDMI_720x480p_5994_RAW` | 27000 kHz | 27000 | 0 / 1 | always 27000 |

An accumulator adds `CTS_FRAC_N` for every packet; when it reaches
`CTS_FRAC_D`, the packet gets the extra 1. It steps half a packet period before
`vga_to_hdmi.vhd` takes the CTS into a packet, so the value is stable around
that moment. The two numbers come from the HDMI clock domain but change only
with the mode, and an accumulator value that is out of range after a change is
cleared. All standard modes have `CTS_FRAC_N = 0` and send a constant CTS.

## The HDMI pixel clock

`M2M/vhdl/controllers/HDMI/video_out_clock.vhd` (by Adam Barnes, adapted by us)
makes the pixel clock and the serializer clock (five times faster) with one
MMCM. The mode record selects one of its tables with the 4-bit `CLK_SEL`. A
table is a list of DRP writes (XAPP888 of Xilinx). When `CLK_SEL` changes, a
state machine resets the MMCM, writes the table and waits for the lock. In the
meantime a `BUFGMUX_CTRL` switches the pixel clock to 50 MHz from the
oscillator, so the logic behind it never sees a broken clock; the reset of the
HDMI side stays active until the MMCM has locked.

The first eight tables (`0000` to `0111`) are in the function `cfg_tbl`, the
three raw tables (`1000` to `1010`) in `cfg_tbl_raw`; bit 8 of the table address
selects the function. The codes `1011` to `1111` load the table of `0010`.
`CORE/vhdl/test/tb_hdmi_raw_clock/mmcm_tables.py` regenerates every table from
its parameters (`check` compares all of them with the file, `gen` makes a new
one).

Vivado times the HDMI clock domain with the static attributes of the MMCM,
which are those of 74.25 MHz. The fastest clock in use is 74.444 MHz, 35 ps
shorter. `M2M/common.xdc` therefore puts `set_clock_uncertainty -setup 0.100`
on `hdmi_clk`, which covers it with a margin for the jitter of the other
settings.

The framework measures the pixel clock that runs: QNICE device
`M2M$SYS_HDMI` (`0x0011`), registers 3 (low word) and 4 (high bits), in Hz.

## What a display may dislike

We do not know which displays take the raw modes. What a display can mind: the
frame rate itself (50.12 Hz and 59.83 Hz are not standard rates); the 624 and
526 lines of 576p and 480p, which are not the CTA timings of the VIC that the
signal carries; in 720p the 16 stretch lines, which are 12 or 13 (PAL) or 28
or 29 (NTSC) pixel clocks longer than the others in every frame, and up to 255
longer during a pull-in. If a display shows `Raw` in 576p or 480p but not in
720p, it probably minds the stretched lines, or the pixel clock, which is
0.26 % above the standard in PAL 720p (0.09 % in 576p).

## Reference tables

**The HDMI modes** (totals = H total x V total in pixel clocks):

| Machine | Display mode | Standard totals | Pixel clock | Frame rate | Raw totals | Raw pixel clock | Raw frame rate |
|---|---|---|---|---|---|---|---|
| PAL | 16:9 720p | 1980 x 750 | 74.250 MHz | 50.000 Hz | 1980 x 750 + 197 per frame | 74.444 MHz | 50.124 Hz |
| PAL | 4:3 and 5:4 576p | 864 x 625 | 27.000 MHz | 50.000 Hz | 864 x 624 | 27.024 MHz | 50.124 Hz |
| NTSC | 16:9 720p | 1650 x 750 | 74.167 MHz | 59.933 Hz | 1650 x 750 + 463 per frame | 74.0625 MHz | 59.826 Hz |
| NTSC | 4:3 and 5:4 480p | 858 x 525 | 27.000 MHz | 59.940 Hz | 858 x 526 | 27.000 MHz | 59.826 Hz |

**The tables of the HDMI MMCM** that our modes use (100 MHz reference):

| `CLK_SEL` | Pixel clock | `CLKFBOUT_MULT_F` | `DIVCLK_DIVIDE` | `CLKOUT0_DIVIDE_F` | `CLKOUT1_DIVIDE` | VCO |
|---|---|---|---|---|---|---|
| `0001` | 27.000 MHz | 47.250 | 5 | 7 | 35 | 945.0 MHz |
| `0010` | 74.250 MHz | 37.125 | 5 | 2 | 10 | 742.5 MHz |
| `0110` | 74.1667 MHz | 22.250 | 3 | 2 | 10 | 741.7 MHz |
| `1000` | 74.4444 MHz | 33.500 | 3 | 3 | 15 | 1116.7 MHz |
| `1001` | 27.0238 MHz | 28.375 | 3 | 7 | 35 | 945.8 MHz |
| `1010` | 74.0625 MHz | 29.625 | 4 | 2 | 10 | 740.6 MHz |

## Where to find it in the code

| What | Where |
|---|---|
| Menu items of `HDMI Frame Sync` | `CORE/vhdl/config.vhd`; `C_MENU_HDMI_FF`, `C_MENU_HDMI_RAW` and their `_NTSC` twins in `mega65.vhd` |
| Flicker-free on or off | `main_hdmi_ff` in `mega65.vhd`, crossed into the HyperRAM clock domain by `i_cdc_main2hr` |
| Clock selection | the process that drives `hr_core_speed` in `mega65.vhd`; `CORE/vhdl/clk.vhd` |
| Distance measurement of Flicker-free | `M2M/vhdl/hdmi_flicker_free.vhd`, instance `i_hdmi_flicker_free` in `av_pipeline.vhd` |
| Raw twin of a display mode | `qnice_video_mode_o` in `mega65.vhd`; `video_mode_is_raw` and the `*_RAW` records in `video_modes_pkg.vhd` |
| Reference pulse, genlock instance, `htotal` multiplexer, CTS | `digital_pipeline.vhd`: `p_video_ref`, `i_video2hdmi_ref`, `i_hdmi_genlock`, `hdmi_ascal_htotal`, `p_pcm_acr` |
| Genlock | `M2M/vhdl/av_pipeline/hdmi_genlock.vhd` |
| Pixel clock tables | `M2M/vhdl/controllers/HDMI/video_out_clock.vhd`, `CORE/vhdl/test/tb_hdmi_raw_clock/mmcm_tables.py` |
| Timing constraint of the HDMI clock | `M2M/common.xdc` |

## How to test a change

The benches are in `CORE/vhdl/test/`; each prints `RESULT: PASS` at the end.
Use the quick sets while you work and the complete ones once at the end.

| Bench | What it checks | Time |
|---|---|---|
| `tb_hdmi_raw_menu/run.sh` | the two decoders in `mega65.vhd`: every combination of the 13 menu bits involved, against the decoders before the raw modes | 20 s |
| `tb_hdmi_raw_clock/run.sh` | `drp`: the DRP writes of `video_out_clock.vhd` for every `CLK_SEL`; `cts` and `packet`: the CTS in every packet of all 16 modes | a few minutes |
| `tb_hdmi_raw_clock/mmcm_tables.py check` | all tables of `video_out_clock.vhd` against their parameters | seconds |
| `tb_hdmi_raw_wiring/run.sh` | the real `digital_pipeline.vhd` with the real genlock and a cycle-exact model of the output timing of the scaler: reference pulse, multiplexer, mode changes, one-cycle raw codes | 10 minutes |
| `tb_hdmi_genlock/run.sh quick` | the genlock against a cycle-exact model of the scaler in all four raw timings, from many start phases and through disturbances | 5 minutes |
| `tb_hdmi_genlock/run.sh all` | the same with all instances, a cross-check of the model, `ghdl --synth` and broken copies of the genlock that the bench has to reject | 40 minutes |
| `tb_hdmi_raw/run.sh quick` | the real `ascal.vhd` with `crop.vhd` and the genlock: every HDMI frame shows exactly one C64 frame, no tear; distances between writer and reader | 2 minutes with nvc |
| `tb_hdmi_raw/run.sh full` | all six raw modes, zoom-in on, off and toggled | 40 minutes with nvc |
| `tb_ntsc/run_w1.sh` | the core clocks and the process that drives `hr_core_speed` | minutes |

`tb_hdmi_raw` uses nvc if it is installed and GHDL otherwise; nvc is about ten
times faster here. A change of the genlock needs `tb_hdmi_genlock` and
`tb_hdmi_raw`; a change of the wiring in `digital_pipeline.vhd` needs
`tb_hdmi_raw_wiring`; a change of a mode record or a clock table needs
`mmcm_tables.py check`, `tb_hdmi_raw_clock` and the benches of the modes in
[Video](video.md) (`old_modes_diff.sh`, `tb_ntsc/run_w2.sh window`). No bench
runs the closed loop of `Flicker-free`: `tb_ntsc/run_w1.sh speed` checks the
clock selection for given `low` and `high`, and `tb_hdmi_raw/run.sh extra`
puts the writer of a standard NTSC 480p mode at the two thresholds.

On the hardware, look at a horizontal scroller for a few minutes (a tear line
or a jump means the two sides are not locked), listen for clicks in the sound,
and try every display mode with `Raw` on more than one display. The pixel clock
that runs can be read from `M2M$SYS_HDMI`.

## Known limits

* **NTSC 480p with `Flicker-free`: the lower part of the picture can come one
  frame late.** In 480p the HDMI side sweeps the picture faster than the C64
  writes it, so the distance shrinks towards the bottom, and `Flicker-free`
  keeps the writer only 6 to 13 lines ahead at the top. `tb_hdmi_raw/run.sh
  extra` shows it: in `4:3 480p 59.94 Hz` the lowest third of the picture comes
  from the previous C64 frame while the writer is near the lower threshold, in
  `5:4 480p 59.94 Hz` the lower half always does. On a moving picture this is a
  tear line. `Raw` does not have the problem; thresholds that depend on the mode
  would fix it.
* The thresholds of `Flicker-free` are the same for all modes; the `@TODO`
  next to them in `av_pipeline.vhd` asks for better values.
* In 720p the genlock has to stretch lines in every frame, because the HDMI
  MMCM cannot make the exact pixel clock. A second MMCM for the serializer clock
  would allow the fractional output for the pixel clock and an error of a few
  ppm.
* After zoom-in is switched off in 576p or 480p, the HDMI picture stays up to
  2.5 ms later than needed until the next pull-in.
* Which displays accept the raw modes is not known. MiSTer and BMC64 keep a
  standard 50/60 Hz mode as the safe default, and so do we.
