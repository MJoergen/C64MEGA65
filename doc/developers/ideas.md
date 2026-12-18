# Ideas and known limits

This page collects what is not built yet. For each idea it says what we know,
what we would do and why it is not done yet, so that whoever takes one of them
up does not start from zero. At the end are the known limits that concern more
than one chapter; the limits of a single subsystem are in the "Known limits"
section of its chapter.

Some of these ideas wait for a decision of the maintainers, so please ask on
GitHub before you start one. Where an older study has more details, the entry
ends with a `git show` line: commit `f4179b06` is the last one that has these
files.

## Contents

* [Video](#video): zoom and aspect ratio on HDMI, Raw in 720p, VRR, triple
  buffering, scanlines on VGA
* [Cartridges and memory](#cartridges-and-memory): the VIC-II half, a late
  /DMA, a symmetric PHI2, bus mastering and CP/M, the Kernal of the TeensyROM,
  the end of the REU memory, free memory on R4 to R6, turbo registers
* [VIC-II and clocks](#vic-ii-and-clocks): Fix 2, old NTSC and PAL-N, an exact
  core clock
* [Drives](#drives): G64, error bytes, a parallel cable, read-only images, a
  shorter write-back, the internal 1581
* [Input](#input): Socket instead of Port, an Atari ST mouse
* [Firmware](#firmware): the general stack, ROM words, small defects
* [Known limits that concern more than one chapter](#known-limits-that-concern-more-than-one-chapter):
  resets and unsaved disk data, R3 and its HyperRAM, circuits we do not know

The features of MiSTer's C64 core that we do not have (tape, T64, GeoRAM, the
Sound Expander, custom SID filters, the user port, ...) are listed in
[What we changed in the MiSTer core](mister-core.md#mister-features-that-the-core-does-not-have).
The wishes of the users are in [ROADMAP.md](../../ROADMAP.md) and in the open
issues on GitHub; this page is about the technical side.

## Video

### Zoom and aspect ratio on HDMI

[Issue #160](https://github.com/MJoergen/C64MEGA65/issues/160), step 2: it is
on the roadmap for after V6.

**Today.** The core delivers 382 x 270 pixels in PAL, the screen with a part of
the border ([Video](video.md)). Without zoom-in they are shown as 4:3, so one
C64 pixel is `(4/3) / (382/270) = 180/191 = 0.942` times as wide as it is high.
A real PAL C64 on a TV has about 0.937, and MiSTer shows the C64 as 4:3, too.
A crop of W x H pixels has the right shape at `W x 180/191 : H`.

`Zoom-in` crops 348 x 208 pixels (`crop.vhd`: the screen with 14 pixels of
border left and right and 4 above and below), which should be shown at 1.577:1.
But `digital_pipeline.vhd` stretches them over the whole frame: 12.8 % too wide
in 720p, 15.4 % too narrow in `4:3 576p` and 20.7 % too narrow in `5:4 576p` on
a 5:4 display. In NTSC the 404 x 250 pixels are shown as 4:3 as well, a pixel
is 0.825 as wide as high, and zoom-in is 28.8 % too wide in 720p.

Integer scaling in both directions, the right shape and a filled screen never
go together. With integer factors, the right shape needs the horizontal and the
vertical factor in the ratio 180:191, which no small numbers give. Filling the
1280 pixels of 720p with the right shape at a vertical scale of 3 needs 453
pixels per line (there are 382); at a scale of 4 it needs a crop of 180 lines
(the screen has 200).

**The candidates.** 240 and 216 lines are MiSTer's vertical crops for 720p and
1080p displays (`vcrop` in `c64.sv`). PAL, all rectangles centered; in 576p
the pixels of the frame are not square, which the numbers include:

| Preset | Crop | 720p | Scale in 720p, vertical / horizontal | `4:3 576p` | `5:4 576p` |
|---|---|---|---|---|---|
| Full picture (zoom-in off) | 382 x 270 | 960 x 720 | 2.667 / 2.513 | 720 x 576 | 720 x 540 |
| Zoom-in today, stretched | 348 x 208 | 1280 x 720 | 3.462 / 3.678 | 720 x 576 | 720 x 576 |
| Today's crop, right shape | 348 x 208 | 1135 x 720 | 3.462 / 3.261 | 720 x 487 | 720 x 457 |
| 240 lines, right shape (3:2) | 382 x 240 | 1080 x 720 | 3.000 / 2.827 | 720 x 512 | 720 x 480 |
| 240 lines, square pixels | 382 x 240 | 1146 x 720 | 3.000 / 3.000 | 720 x 483 | 720 x 452 |
| 216 lines, right shape (5:3) | 382 x 216 | 1200 x 720 | 3.333 / 3.141 | 720 x 461 | 720 x 432 |
| 216 lines, square pixels | 382 x 216 | 1273 x 720 | 3.333 / 3.332 | 720 x 434 | 720 x 407 |

```text
                        <---------------- the 720p frame, 1280 pixels ----------------->
Zoom-in today           [============================ 1280 ============================]
216 lines, right shape    [========================== 1200 ==========================]
240 lines, 3 x 3           [======================== 1146 =========================]
240 lines, right shape       [======================= 1080 =======================]
Full picture                    [==================== 960 =====================]
```

In 576p the crops of 240 and 216 lines with the right shape only add bars
above and below: the 320 pixels of the screen stay 603 pixels wide. Zoom is
useful in 720p only.

**What we would build.** A submenu `HDMI Picture` instead of the switch
`Zoom-in`, with `Full picture`, `Zoom: pixel-perfect 3x` (240 lines, square
pixels, 6.1 % wider than on a TV), `Zoom: aspect-correct` (240 lines, right
shape: MiSTer's vertical crop with "V-Integer"), `Zoom: maximum` (216 lines,
right shape) and `Zoom: V5 classic` (today's zoom-in). Of these,
`aspect-correct` is the best compromise: uneven line doubling spoils scanline
and CRT filters, so the vertical scale is the one that should be an integer,
while a horizontal factor of 2.827 through a polyphase filter is hard to see.

1. `crop.vhd`: a 2-bit selector and four windows per standard instead of one.
2. `digital_pipeline.vhd`: a rectangle per preset and display mode. Upstream
   M2M, branch `develop`, commits `627446d` ("Add core-configurable HDMI output
   fitting") and `ff1f248` ("Add selectable HDMI cropped-view sizes"), computes
   such rectangles at elaboration time from the wanted shape, the non-square
   pixels of 576p and 480p included. Its four slots share one shape, ours need
   one shape per slot. Mind its guard that leaves out the selector when all
   four sizes are full: if only the shapes differ, every slot falls back to
   slot 0 without a warning.
3. ascal takes `hmin`, `hmax`, `vmin` and `vmax` into its output clock domain
   without a synchronizer (`<ASYNC>` in `ascal.vhd`), so register the rectangle
   in the vertical blanking of the HDMI side. Two or three wrong frames after a
   change are normal for ascal ([Zoom-in](video.md#zoom-in)).
4. `mega65.vhd` and `config.vhd`, as in
   [How to add a menu item](menu.md#how-to-add-a-menu-item). The firmware does
   not change.
5. On the way, fix the 5:4 modes: their branches of `hdmi_vmax` lack the `- 1`
   of all other branches, so the picture is one line higher than intended (541
   instead of 540 lines in 576p) and one line off center.

**Open decisions.** The default: `aspect-correct`, or `Full picture`. Whether
`V5 classic` stays: it is the only preset with the wrong shape, but people like
it for games with hi-res characters. Hiding the zoom presets in 576p and 480p:
not with `OPTM_DEP`, which hides the line and leaves the item selected; gate
the setting in `mega65.vhd` instead. NTSC: with only 250 lines it needs its own
crop table, and the decision whether its pixels keep the shape of today (0.825,
as in MiSTer, which shows both standards as 4:3) or get the 0.75 of an NTSC
TV.

1080p is not possible: it needs 1485 Mbit/s per TMDS lane, more than the data
sheet allows for the SelectIO outputs of our Artix-7.

Old study: `git show f4179b06:doc/ideas_for_issue_160.md` (its PAL geometry is
right; what it says about NTSC and about merging M2M is outdated).

### HDMI Raw in 720p without stretched lines

In 720p the `Raw` modes keep the standard totals, and the HDMI MMCM cannot make
the pixel clock that gives the C64's frame rate with them: it runs at
74.444 MHz in PAL (133 ppm too fast) and 74.0625 MHz in NTSC (374 ppm). So the
genlock adds 197 (PAL) or 463 (NTSC) pixel clocks to 16 lines of the back porch
in every frame ([The genlock](hdmi-frame-sync.md#the-genlock)), and a display
that minds these longer lines shows no picture.

The clock is that coarse because `video_out_clock.vhd` makes the serializer
clock (5x) on the fractional output of its MMCM and the pixel clock on an
integer output. With the pixel clock on the fractional output, one MMCM comes
within a few ppm (PAL: D 5, M 53.5, O 14.375 give 74.434783 MHz for the wanted
74.434572 MHz, +2.8 ppm; NTSC: 3.8 ppm). A second MMCM makes the serializer
clock from it, so that both stay in phase. The genlock would then add about 4
pixel clocks per frame instead of 197. Not done: nobody knows yet whether the
stretched lines bother any display
([What a display may dislike](hdmi-frame-sync.md#what-a-display-may-dislike)),
and it costs one more MMCM (the design uses 6 of the 10 of the FPGA) and new DRP
tables.

Old study: `git show f4179b06:doc/dev-hdmi-raw/research/R1-mister.md`, section 10.

### Variable refresh rate from upstream ascal

The `ascal.vhd` of [MiSTer's template](https://github.com/MiSTer-devel/Template_MiSTer)
is newer than ours and has two more inputs, `vrr` and `vrrmax`. When a frame of
the core ends while the output is in its vertical front porch, the output jumps
to the start of its vsync. So the HDMI frame follows the C64 frame without a
genlock, a whole number of lines long, alternating between two lengths, which
the display has to accept. Porting it is small: the two ports, a pulse at the
end of an input frame, a counter of output lines and the jump. On displays with
VRR it could replace the genlock. MiSTer announces VRR to the display with an
SPD InfoFrame (AMD FreeSync). Our `vga_to_hdmi.vhd` sends only the AVI and the
audio InfoFrame, so that packet would be new. Not done: the genlock also works
on displays without VRR.

Old study: `git show f4179b06:doc/dev-hdmi-raw/research/R3-ascal.md`, section 5.

### Triple buffering on R4 to R6

With three frame buffers (bit 3 of ascal's `mode`) the phase between C64 and
HDMI would not matter: the reader always takes the last complete frame. The
price is one to two frames: in PAL 720p a line reaches the HDMI output 18 to
40 ms after the C64 has made it, against about 2 ms in `Raw`. A buffer takes
2 MB, so on R3 three would need 6 of the 8 MB of HyperRAM, where the region of
M2M has 3 MB. On R4 to R6 the SDRAM has room. `Flicker-free` cannot work with
it, because `hdmi_flicker_free.vhd` measures the distance of writer and reader
in one buffer. Not done: the delay is the opposite of what `Raw` was built for.

### Scanlines and HQ2X on VGA

[Issue #250](https://github.com/MJoergen/C64MEGA65/issues/250). The analog path
already contains MiSTer's scandoubler with HQ2X: `analog_pipeline.vhd`
instantiates `video_mixer`, whose `scandoubler.v` always passes the pixels
through `hq2x.sv`, and `hq2x => '0'` turns the blending into an identity.
Switching it on costs a few hundred LUTs and no block RAM, and our clock (4
times the pixel rate) is enough for it. But HQ2X reads the dithering of C64
graphics as diagonal lines. What 31 kHz users ask for most are scanlines, and
`scanlines.v` is the one module of MiSTer's video family that M2M does not
have. The study proposes: scanlines of 25 to 100 %, hybrid scanlines that dim
dark pixels more than bright ones (as the OSSC does), HQ2X off by default
together with MiSTer's HQ2x-160 for multicolor graphics, and a two-tap
horizontal blend for the look of a PAL TV. None of it needs a frame buffer or a
new clock. Not started; the issue is open as research, and the study is a
comment in it.

## Cartridges and memory

### Earlier sample of the VIC-II half

[Issue #270](https://github.com/MJoergen/C64MEGA65/issues/270). In Ultimax mode
the core takes the byte of a VIC-II fetch from the cartridge at edge 15, about
507 ns (PAL) or 489 ns (NTSC) after PHI2 fell
([One C64 cycle in 32 ticks](expansion-port.md#one-c64-cycle-in-32-ticks)). A
ROM keeps driving it. A TeensyROM stops about 400 ns after PHI2 fell (its own
constant of 370 ns counts from the moment it notices the edge), 100 ns before a
real C64 takes the byte, and relies on the released lines keeping their level.
On the MEGA65 a pull-up of 4.7 kOhm works against the weak bus hold of the level
shifters, and a released `0` can turn into a `1` after about 100 ns (by the data
sheets after 35 ns). Today the byte has to survive 102 ns (PAL) or 83 ns (NTSC).
No failure is known; this is insurance for Ultimax games from a TeensyROM, a
Kung Fu Flash or a SideKick64.

```text
edge                31 0     2                                13    15    17
PHI2                \_____________________________________________________/~~~~~
address             =========X=== VIC-II address =========================
TeensyROM data      ======================================| released
sample                                                        ^     ^
                                                             13     15 today
```

| Sample at edge | Released byte has to survive, PAL / NTSC | Time for a ROM from the valid address, PAL / NTSC |
|---|---|---|
| 15 (today) | 102 / 83 ns | 385 to 399 / 370 to 384 ns |
| 14 | about 71 / 53 ns | 354 to 368 / 340 to 354 ns |
| 13 | about 39 / 22 ns | 322 to 336 / 309 to 323 ns |
| 12 | 7 ns / none | 290 to 304 / 279 to 293 ns |

A real C64 gives a ROM 252 to 322 ns in NTSC and about 264 to 335 ns in PAL
(MOS 6567 specification). With edge 13 no ROM gets less; with edge 12 the
300 ns grades of the MOS 2332 and 2364 could fail. So edge 13.

The change in `main.vhd`: in `cart_input_pipeline_proc`, copy `cart_in_d_q`
into a hold register while `cart_phi_low_cnt` is 13, which gives the pin
sample of edge 13. In `cpu_data_in_proc`, branch of the hardware cartridge,
take the hold register instead of `cart_in_data` while `core_umax_romh` is
`'1'` and `cart_phi_low_cnt` is 15 or less. CPU reads, DMA and simulated
cartridges stay as they are, and `tb_vicdma` and `tb_cartport` pass (tried with
edge 12). It needs a hardware round of its own with Ultimax cartridges and
Ultimax games from the three microcontroller cartridges.

Old study: `git show f4179b06:doc/dev-cartport-timing/README.md`; the
substitution for the bench is
`git show f4179b06:doc/dev-cartport-timing/sim/tools/mk_vicdma_variant.py`.

### A /DMA late in the cycle

[Issue #274](https://github.com/MJoergen/C64MEGA65/issues/274). The core takes
the /DMA of a hardware cartridge at `CYCLE_EXT1` and `CYCLE_EXT5`, which at the
pin means up to about tick 9. If a cartridge pulls /DMA later, the CPU
completes its access of that cycle, and a read of the cartridge area gets `$00`
([Known limits](expansion-port.md#known-limits) of the Expansion Port chapter).
A real C64 takes AEC and RDY from the CPU at once. A MOS 8726 pulls /DMA early
enough; a master that takes the bus at any moment is at risk. No failure is
known from hardware.

The proposal is a third point at `CYCLE_VIC2` (tick 14), in time for the grant
at the edge that ends `CYCLE_VIC3`. In `fpga64_sid_iec.vhd` the process with the
comment "2 points to register DMA request before CPU cycles" gets a branch after
the one for `CYCLE_EXT1` and `CYCLE_EXT5`:

```vhdl
      elsif sysCycle = CYCLE_VIC2 and dma_req = '1' and dma_active = '0' then
         dma_active <= '1';
         turbo_m    <= "000";   -- no turbo slots in this cycle
      end if;
```

A /DMA that arrives in the PHI2-low half after tick 9 then gets the CPU half of
the same cycle, and in turbo mode none of the up to four CPU accesses of that
half runs. Two benches show the problem today: `tb_cartquiet` with
`RUNS=q3r3`, and the variants `a10` and `a14` of `tb_recirq/run.sh variants`.
With the branch, the CPU completes no read after a /DMA at tick 10 or 13 in
simulation, and the REC of `a10` and `a14` gets all its accesses. A /DMA that
reaches the pin from tick 14 on is not covered; that would need a hold of the
read, as RDY does on a 6510.

Before it can go in: `dma_req` also carries the simulated REU and, in "Simulate
cartridge" mode, the bank wait and the loading of a `.crt` (`core_dma_v` in
`handle_cores_expansion_port_signals_proc`). Either the third point is limited
to the hardware /DMA, or `tb_turbo`, `tb_crt_cacher` and the REU benches show
that it does not hurt the others. A separate small fix belongs to the same
corner: at the end of the hand-over the FPGA drives the data bus for one tick
after it released R/W, because `cart_data_oe_o` follows `cart_in_rw_q`, which
still shows the FPGA's own level. Keeping `cart_data_oe_o` low for one more
tick would cure it (not simulated).

Old study: `git show f4179b06:doc/dev-merge-reu1764/STATUS.md`, section 5, and
the patch `git show f4179b06:doc/dev-merge-reu1764/late_dma_tick14.diff`.

### A symmetric PHI2

Our PHI2 is low for 18 ticks and high for 14; a real C64 has about 50 %.
Letting PHI2 fall two ticks later gives 50 % and more margin to cartridges that
time their access from the falling edge (Kung Fu Flash 1 and 2) and to the
VIC-II half. "PHI2 first", PHI2 rising one tick before the address, is the
order of a real C64. Both change what every cartridge sees and what the genuine
REUs were tested with, so they need the whole cartridge regression on hardware.
Not done because no cartridge is known that needs them.

Old study: `git show f4179b06:doc/dev-kff2/STATUS.md`, section "Plan B".

### Full bus mastering and the CP/M cartridge

[Issue #238](https://github.com/MJoergen/C64MEGA65/issues/238). A cartridge can
borrow the bus through /DMA, but two things are missing for one that wants to
be the CPU of the C64.

**The control lines.** /GAME, /EXROM, /IRQ and /NMI are inputs only
(`cart_game_oe_o` and its three neighbors are `'0'` in `main.vhd`, with a
`@TODO`). On a real C64 /IRQ and /NMI are open-collector lines that the
cartridge shares with the CIAs, the VIC-II and the Restore key, so it sees the
interrupts of the C64. A CPU replacement like the SuperCPU needs that. R5 and
R6 could pull /IRQ low while the VIC-II or CIA 1 request an interrupt, and /NMI
for CIA 2 and the Restore key; R3 and R4 cannot drive these lines
([The four boards](architecture.md#the-four-boards)).

**The CP/M cartridge.** The Z80 card of Dirk Wouters, a remake of Commodore's
CP/M cartridge, works on real C64s and on the Ultimate 64, not on our core:
after `RUN` the loader clears the screen, and the asterisks that should show
the loading never come. The Z80 prints the first one by handing the bus back to
the 6510, so the hand-over to the Z80 or its first accesses fail. As in
Commodore's original, a write to `$DE00` with bit 0 cleared switches the Z80
on, and the card holds /DMA low for as long as the Z80 runs: an REU grabs the
bus for a burst, this card keeps it. The cause is not known.

The card was last tried early in the work on
[issue #259](https://github.com/MJoergen/C64MEGA65/issues/259), on an R6, with
the same result. The hand-over at the start of a DMA changed after that, so the
first step is a retest with a current core. Then we would model the card from
its published schematic (codeberg.org/diwou/Z80-Card_for_Commodore_C64) in a
bench next to `tb_vicdma` and `tb_recirq`, and look first where our port
differs from a real C64: the sample of a DMA access (edge 28), a
[late /DMA](#a-dma-late-in-the-cycle), the data bus right after the hand-over.

### Kernal replacement of the TeensyROM

The TeensyROM serves Kernal reads by pulling /GAME low in the middle of a
cycle. To find out whether the Kernal is banked in, its default test pulls A14
low against the C64's address driver and watches /ROMH. Behind the transceivers
of the MEGA65 the C64 never sees that, so the TeensyROM always concludes "RAM".
Its second test, made for the C128, steals one DMA cycle and reads `$A000` with
/GAME and /EXROM low; our core answers it correctly in simulation. What we
would do: ask the author of the TeensyROM for a setting, or a fallback to the
DMA test when the A14 test reads "RAM" right after a reset. The EasyFlash 3 uses
the A14 method in its hardware and has no alternative.

Old study: `git show f4179b06:doc/dev-cartport-timing/reports/kernal_summary.md`.

### The end of the REU memory

[Issue #214](https://github.com/MJoergen/C64MEGA65/issues/214) and
[issue #218](https://github.com/MJoergen/C64MEGA65/issues/218). The freezer of
the Final Cartridge III keeps its state at the top of the REU. An access to the
last bytes makes the path to the HyperRAM touch a few words behind them: a read
miss of `avm_cache` fetches 8 words, and `hyperram_errata.vhd` turns a write of
one word into a burst of two. At the end of the 8 MB they would wrap around to
address 0, the frame buffer of ascal on R3. That is the theory, and the 8 kB
guard behind the REU cured the failure. All other regions except the one of M2M
got a guard, too ([HyperRAM](architecture.md#hyperram)). The theory is not
proven: only R3 boards failed, and issue #218 suspects the constraints (clock
domain crossings or I/O timing) instead.

The clean fix is an REU path that knows its 512 kB: no read-ahead beyond the
end, and the dummy word of a write in front of the last word instead of behind
it (`hyperram_errata.vhd` could do that at any boundary). Assertions in the
benches would check that no burst leaves its region. Then the guards could go,
8 kB each. Not done: the guard is cheap and works, and issue #218 is open.

Old study: `git show f4179b06:doc/issue_214_simreu_hyperram.md`.

### Free memory on R4 to R6

On R4, R5 and R6 the frame buffer of ascal is in the SDRAM: the 3 MB of the M2M
region of the HyperRAM stay empty, and ascal uses 2 of the 64 MB of SDRAM. That
is room for a bigger REU (`reu.v` knows 2 MB and 16 MB), larger `.crt` files and
triple buffering. The cost: the HyperRAM map and `C_CRT_MAX_SIZE`, which the
firmware gets at build time, would depend on the board, and the SDRAM would
need an arbiter for a second master. Not started.

### Turbo registers of other machines

The core has MiSTer's turbo modes, C128 (`$D030`) and Smart, at 2x, 3x or 4x
([Turbo modes](turbo.md)). Software for other fast C64s does not find them: the
Ultimate 64 sets its speed through `$D031` (bits 0 to 3 speed, bit 7 badlines
off), the Turbo Chameleon through `$D0F3`. A `$D031` that maps 2, 3 and 4 MHz
onto our modes would need one register next to `$D030`; more than 4x and
"badlines off" are not in MiSTer's design. We decided against it for now
([issue #242](https://github.com/MJoergen/C64MEGA65/issues/242)).

Old study: `git show f4179b06:doc/dev-turbo/RESEARCH.md`, section 9.

## VIC-II and clocks

### Fix 2 of Videodr0me

Videodr0me, the author of [Fix 1](vic-ii.md#fix-1-of-videodr0me), published a
second, bigger change: commit `b507c8a` of github.com/Videodr0me/C64_MiSTer,
"Fix VIC-II mode changes, display timing and raster IRQs". It changes
`video_vicII_656x.vhd`, adds a port in `fpga64_sid_iec.vhd`, and models five
mechanisms the way VICE does:

| Group | With Fix 2 |
|---|---|
| Raster interrupt | the flag is set at every change of the compare from "no match" to "match", also twice in one line; today at most once per line |
| DEN and badlines | DEN counts once per cycle in line 48 and in the first cycle of line 49, instead of in every clock of line 48 |
| Vertical border | the top of the window is checked once per cycle; under the vertical border the background color shows instead of the idle pattern |
| Fetch after a mode change | the graphics fetch right after a write to BMM or ECM uses the old mode (8565) or a mix of both (6569) |
| Pixel generator | the pixel at which a write to ECM, BMM or MCM takes effect depends on the chip; MCM restarts the multicolor pairing |

Ordinary programs see little of it. In simulation a picture without register
writes was identical apart from a few pixels at the left edge of the first
display line in two modes, and every raster interrupt of today comes with Fix 2
in the same clock. In his simulation VICE's `dentest` programs pass 21 of 21
instead of 17, and mid-line mode splits match VICE's reference picture of an
8565 to the pixel.

Against it: one proven regression. A program that switches DEN on in the middle
of raster line 48 while line 48 is a badline (YSCROLL 0) gets the badline one
cycle late, and the whole frame moves by one character. Fix 2 samples DEN at
`rasterX(2 downto 0) = "111"`; at `"101"` the regression is gone in simulation,
but the correction has to come from him, because our file stays identical to
his. Our core is hard-wired to `variant` `"10"`, MiSTer's default is the 656x,
and with Fix 2 the variant decides three more things: we would run a branch
that MiSTer users with default settings do not test. Nobody has published a
test of Fix 2.

We would take it in an alpha of its own when the hardware test of Fix 1 is
done, the DEN regression is fixed upstream, VICE's VIC-II test programs have run
in a simulation of our core (today's file against Fix 2, `variant` `"10"`), and
we have decided about the variant: accept that mid-line mode splits then follow
the timing of a C64C, or make the variant selectable
([issue #120](https://github.com/MJoergen/C64MEGA65/issues/120) keeps it fixed).
`CORE/vhdl/test/tb_vic_timing/run.sh diff` compares a new file clock by clock
with ours.

Old study: `git show f4179b06:doc/dev-vic/FIX2-ASSESSMENT.md`.

### Old NTSC, PAL-N and machine presets

The VIC-II model can also be the first NTSC chip, the 6567R56A (`mode6567old`,
64 cycles x 262 lines), and the PAL-N 6572 of the Drean C64 (`mode6572`, 65
cycles x 312 lines); both inputs are `'0'` in `fpga64_sid_iec.vhd`
([Variants](vic-ii.md#variants-that-the-model-has-and-the-core-does-not-use)).
Old NTSC needs no new clock, but its 61.0 Hz is no HDMI rate, and
`Flicker-free` would have to slow the C64 down by 1.7 %: a case for a raw mode.
PAL-N runs the CPU at 1.023 MHz with 50.47 frames per second; it needs its own
core clock of 32.75 MHz and a flicker-free twin. Everything that follows the
machine mode today is in
[What changes when you select NTSC](vic-ii.md#what-changes-when-you-select-ntsc).

The `variant` input (NMOS or HMOS) stays fixed, as decided in issue #120. If it
ever becomes a setting, presets would serve users better than single switches,
because real machines came as sets: a bread-bin C64 has a 656x VIC-II, a 6526
CIA and a 6581 SID, a C64C an 8565, an 8521 and an 8580.

Old study: `git show f4179b06:doc/vic_ii_variants.md`.

### An exact core clock

A C64 at exactly 50.000 frames per second needs a core clock of
`50 x 628,992 = 31.4496 MHz`, which one MMCM cannot make exactly from 100 MHz
(the best single setting is 4 ppm off); that is why `Flicker-free` switches
between two clocks
([HDMI frame rates](hdmi-frame-sync.md#flicker-free-the-c64-follows-the-hdmi-picture)).
Two cascaded MMCMs can, because 31.4496 = 100 x 0.504 x 0.624:

| MMCM | M | D | O | VCO | Output |
|---|---|---|---|---|---|
| first | 47.25 | 5 | 18.75 | 945 MHz | 50.4 MHz |
| second | 19.5 | 1 | 31.25 | 982.8 MHz | 31.4496 MHz |

These are the settings of the header of `clk.vhd`. 720p50 and 576p50 come from
the same crystal and run at exactly 50.000 Hz, so the distance between writer
and reader would never drift: `Flicker-free` would set it once with the
original clock (which can take up to 8 s) and then stay on one clock. NTSC is
harder, because 480p runs at 59.940 Hz and 720p at 59.933 Hz. An exact pair
exists for 480p (100 MHz x 6 / 2.5 = 240 MHz, then x 32.875 / 7 / 34.375 =
32.789610 MHz), 720p would need another one. Bending the flicker-free clock
with the fine phase shift of the MMCM, the other way that the header of
`clk.vhd` describes, does not work with the fractional settings of
`i_clk_c64_slow`. Not done: more MMCMs (the design uses 6 of the 10) for a
small gain, because the C64 runs on the flicker-free clock nearly all the time
already.

## Drives

### G64 and real GCR

A G64 image holds the raw GCR bits of each track, so copy protections that
depend on them work. MiSTer's engine for it, `c1541_direct_gcr.sv`, is
commented out in our `c1541_drv.sv`: it needs `iecdrv_bitmem` (commented out in
`iecdrv_misc.sv`), and the crossings between the QNICE clock, on which the image
data arrives, and the core clock (for example `track_len` to `buff_addr`) were
never done. `c1541_track.sv` already moves tracks of 8 kB. To do: finish
`iecdrv_bitmem` and the crossings, take over upstream's later G64 fixes
(wraparound, weak bits), let `PREP_LOAD_IMAGE` accept `.G64` (signature
"GCR-1541" and a maximum size; 84 half tracks are about 667 kB and fit into the
800 kB buffer of a drive), and write GCR tracks back. Not done: the crossings
are real work, and nobody has started.

Old study: `git show f4179b06:doc/path-to-d81.md`, section 12.

### Disk images with error bytes

A D64 can carry one error byte per sector at its end (175,531 or 197,376
bytes), a D81 too (822,400 bytes). `PREP_LOAD_IMAGE` accepts only 174,848,
196,608 and 819,200 bytes, on purpose: `fdc1772.v` derives the geometry from the
size, and 822,400 bytes would give 11 sectors per track. The cheap way: load
only the data part, report its size to the drive, and let `FLUSH_CACHE` write
back the size of the cache instead of the size of the file. The errors would
still be ignored; reporting them to a program would need a way to spoil the
header or the checksum of a marked sector in the drive models.

Old study: `git show f4179b06:doc/path-to-d81.md`, section 6.

### A parallel cable for DolphinDOS

DolphinDOS loads about 20 times faster through a parallel cable between the
user port and the VIA of the 1541. Both ends are inside our FPGA, so the cable
is wiring. MiSTer's `c64.sv` connects it while a drive is busy: `pb_o` and
`pc2_n_o` of CIA 2 go to `par_data_i` and `par_stb_i` of the drive, `par_data_o`
and `par_stb_o` come back as `pb_i` and `flag2_n_i`. Our `main.vhd` ties these
ports off and sets `PARPORT => 0`. The ROMs are in the submodule
(`dol_C64.mif`, `c1541_dolphin.mif`) and would be loaded like JiffyDOS
([Custom DOS ROMs](drives.md#custom-dos-roms)). It is on the roadmap and not
started.

### Read-only disk images

`HANDLE_MOUNTING` always passes 0 ("read/write") to `VD_STROBE_IM`, so the
read-only attribute of a file on the SD card is ignored: the drive accepts
writes, and the write-back goes into the file, because the FAT32 library does
not look at the attribute when it writes. Both drive models have an input
`img_readonly`, and the directory entries of the FAT32 library carry the
attribute (`FAT32$DE_ATTRIB`). Passing it on would give the DOS a clean
`26, WRITE PROTECT ON`.

Old study: `git show f4179b06:doc/path-to-d81.md`, section 8.4.

### A shorter write-back

`FLUSH_CACHE` writes the whole image back, 819,200 bytes for a D81, even when
one sector changed
([Following a SAVE](drives.md#following-a-save-the-write-back-cache)). One dirty
bit per track or per 4 kB window in `vdrives.vhd` would let it skip the clean
parts. That also shortens the time in which a hard reset or a power-off leaves a
file that is partly new and partly old.

### The internal 1581: open points

The internal 1581 works ([The 1581 Book](the-1581-book.md)). Not measured, not
done, or found by reading the code:

* **Precompensation on the inner cylinders.** The DOS precompensates only on
  cylinders 1 to 43, but the smallest sync margins in our flux captures are on
  44 to 79, where it would add 0.07 to 0.14 half-cells. `WR_CTRL` = 2 switches
  it on for a trial without a build
  ([The two switches](1581-diagnostics.md#the-two-switches)).
* **Index pulses while the head steps.** That the mechanisms of the MEGA65 hide
  them is an inference
  ([the trap](the-1581-book.md#trap-index-pulses-that-pause-while-the-head-steps));
  `IDX_GAP_MAX_MS` after a power cycle and a `UI` would show it.
* **A weak sync byte on a real drive.** Write the captured track of the format
  that stopped with error 20 back with a Greaseweazle and read it in a 1581.
* **The electrical side of the boards:** buffers, pull-ups, the levels of the
  floppy lines while the FPGA is configured, and whether WGATE and WDATA go
  inactive when the clock stops. Never written down.
* **The FIFO crossings** between QNICE clock and core clock rely on the false
  path in `CORE.xdc` (that is why `RD_COPY` spaces its pushes). A
  `set_bus_skew` on the Gray-coded pointers, as for the paddle values, would let
  Vivado check them.
* **Read Track** finishes at once without data; it would need a detector for
  the C2 mark of the index field.
* **Maverick V4.0** does not copy, also with the D81 image drive. That points to
  the image path of `fdc1772.v` and deserves an issue of its own.
* **No bench** covers the switching between the drives and the internal 1581
  (selector in `c1581_multi.sv`, `phys_switch_seq_proc`).
* **A possible defect** (read from the code, not simulated): `RD_STREAM` in
  `physical_1581_controller.vhd` ignores `id_valid` and `data_start`. If the
  decoder drops a data field without `data_end` (a loss of lock right after the
  data mark), the data field of the next sector could be streamed and reported
  as `RES_OK` for the requested sector. A bench scenario would settle it.
* **The status line** says `Busy` for the internal 1581 also while only the
  other drive, the one with the disk image, is busy or holds unsaved data:
  `P1581_CLASSIFY` masks with `P1581_IMGBSY_ANY` instead of the bit of its own
  drive.
* **Both drives set to Internal 1581**, which only a broken or old config file
  can do: the lower drive gets the mechanism (`phys_1581_oh_gen`), but
  `iec_drv_reset_gen` decodes the raw mode bits and releases the other drive
  from reset, too. It then runs as a 1541 without a disk or with the image type
  it had before.

Old study: `git show f4179b06:doc/dev-fdd/ISSUE257-PART-E.md`, sections 8 and 9,
and, for the electrical side, section 12.3 of `git show
f4179b06:doc/issue_90_internal_mega65_drive_as_1581.md`.

## Input

### Socket instead of Port in the menu

In the submenus `Mouse` and `Paddles`, `Port 1` and `Port 2` mean the sockets of
the MEGA65, and the settings travel with the device when the ports are flipped
([Flip joystick ports](keyboard-and-joysticks.md#flip-joystick-ports-and-the-settings-per-socket)).
[Issue #266](https://github.com/MJoergen/C64MEGA65/issues/266) came from a user
who read them as C64 ports. `Socket 1:` and `Socket 2:` move no menu bit and add
about 16 words to the peak of the menu heap (`Socket 1: Atari CX30`, the
longest, has 21 of the 25 characters). The FAQ and the user documentation
(issues #39 and #40 of `Kugelblitz360/C64MEGA65DOCS`) would have to follow.

### An Atari ST mouse

An Atari ST mouse sends the same quadrature signals as an Amiga mouse on other
pins: X on pins 1 and 2, Y on pins 3 and 4, the right button on pin 9 as on
the Amiga. A setting `Atari ST` for the socket that reorders the four inputs in
front of the decoder of `amiga_mouse.vhd` would be enough.

## Firmware

### A check of the general stack

Nothing checks how deep the general stack of the Shell goes
([The general stack](firmware.md#the-general-stack)): the deepest known chain
uses about 720 of its 768 words, and every new menu line costs two more. Only
the full-system simulation of the Shell shows the lowest stack pointer of a
scenario. Two ways to make it visible: a static analysis like
`bankdepth_test.py` that adds up what each routine of a call chain puts on the
stack (`OPTM_RUN` and `OPTM_SHOW` one word per menu line, the FAT32 code of the
Monitor about 290 words of local data), or a guard word at the end of the stack
that the main loop checks, with a fatal error as for the file browser stack.

### Firmware ROM words that could be saved

The firmware ROM has room today (`make_rom.sh` prints the budget). Two blocks
could move into the string ROM: the 14 status texts `P1581_OSM8_*` and
`P1581_OSM9_*` (336 words) if `OPTM_LIVE_TEXT` accepted handles, and the
messages `SC_S_*` of the keyboard shortcuts (141 words) if `SC$MSG_ADD` learned
handles as `LOG_STR` did. Together they take 477 words; moved, each string
leaves one word behind, its handle
([The string ROM](firmware.md#the-string-rom)).

### Small defects in the firmware

Known, harmless so far, and not fixed:

* `LOG_STR` (`M2M/rom/tools.asm`) treats a backslash followed by any character
  as a line break: it compares the backslash itself with `n`.
* `SCR$PRINTSTR` prints a CR or a backslash that is not followed by LF or `n`
  together with the next character without moving the cursor, reads past the
  end of a string that ends this way, and does not clip at the end of the 4k
  window.
* Without an SD card the boot log says `LOADING ROM #...: FAILED` for each ROM
  that is loaded automatically, instead of `LOG_STR_RNOMNT` (seen in
  simulation only).
* `ERR_F_CR_A_CNT` is never used: the check of the number of automatic ROMs
  uses `ERR_F_CR_M_CNT`.
* In `M2M/vhdl/QNICE/sdmux.vhd` the state `s_reset_controller` goes to `s_idle`
  in both branches; its 100 ms counter does nothing.

## Known limits that concern more than one chapter

### Resets and unsaved disk data

While a virtual drive holds data that is not on the SD card yet, `main.vhd`
drops a soft reset of the C64 (`prevent_reset`), because a reset in the middle
of a write would corrupt the image
([Unsaved disk data blocks the reset](clocks-and-resets.md#unsaved-disk-data-blocks-the-reset)).
The sources of a reset behave differently:

| Reset | While a drive holds unsaved data |
|---|---|
| Short press of the reset button, /RESET of a cartridge (R5, R6) | dropped; the user presses again when the drive LED is green |
| A menu setting that resets the C64 | the Shell waits in the window "Please wait" ([Warning windows](menu.md#warning-windows)) |
| Switch between PAL and NTSC | waits and comes when the data is saved (`mode_change_reset_proc`) |
| End of loading a `.crt` (`sw_cartridge_wrapper.vhd`) | dropped; usually the data is saved while the user is in the file browser |
| Loading a `.prg` (`prg_loader.vhd`) | goes through, because it is a hard reset, and the Shell does not wait: the unsaved data is lost and every disk image is unmounted |
| Long press of the reset button | goes through and restarts the Shell; a write-back in progress stops and leaves the image file partly new and partly old |

The short press also resets the HyperRAM side of the mount buffers while the
reset of the C64 is held back, and a reset during the copy of a written track
(`HANDLE_DRV_WR`) is not held back at all ([Known limits](drives.md#known-limits)
of the drives chapter).

The SD card is not guarded either. Read from the code, not traced to the end
and not tested: the file browser lets the user switch cards with F1 and F3, and
a card can be pulled, while a drive holds unsaved data. Nothing checks for
that. `FLUSH_CACHE` then writes through the file handle of the drive
(`HNDL_VD_FILES`) to whatever card is active, or stops with `ERR_FATAL_WRITE`.
The config file has such a guard (`ROSM_INTEGRITY`). The disk images have none.

What we would do: remember a dropped soft reset and carry it out when the data
is saved, as `mode_change_reset_proc` does. That also covers the reset after a
`.crt`. Let the Shell wait before it loads a `.prg` or switches the card, as
the warning windows wait before a setting that resets the C64. Give a hard
reset a short grace period in which a running write-back may finish, so that
the long press stays the emergency exit but tears less often. Find out whether
the reset of the HyperRAM side can hurt a write-back, and protect
`HANDLE_DRV_WR` like the write-back. A write-back that can never tear would
need a second file, and the Shell cannot create files.
[A shorter write-back](#a-shorter-write-back) at least shortens the time at
risk.

Old study: `git show f4179b06:doc/mh_dev_drives.md`, section 6, and
`git show f4179b06:doc/mh_dev_drives_codex_findings.md`.

### R3: one HyperRAM for everything

On R3 and R3A the frame buffer of the HDMI scaler, the simulated REU, the bank
cache of the simulated cartridges, the disk images and QNICE share one HyperRAM
controller. A bank switch that misses the cache takes about 100 to 115 PHI2
cycles instead of about 90
([Cache misses and raster effects](simulated-cartridges.md#cache-misses-and-raster-effects)),
and the warning before the simulated REU together with a simulated cartridge
(`WARN_REU_CRT`) adds on these boards: "REU, cartridge and HDMI share the
HyperRAM. Minor glitches can happen." R4 to R6 keep the frame buffer in the
SDRAM.

### Circuits that we do not know

The schematics of R4 and R5 are not public. Where a chapter needs the circuit,
for example the drivers and the rise time of the joystick lines, it assumes
that R4 and R5 are built like R6. On all boards we do not know the level of the
pins while the FPGA is being configured; it matters for the open-drain drivers
of the joystick lines and for the write gate of the floppy drive.
