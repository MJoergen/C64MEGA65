# Clocks and resets

This chapter explains which clocks the core uses and why they have the
frequencies they have, how the core clock switches between PAL, NTSC and the
flicker-free variants, and what happens when the C64 is reset: by the reset
button, by the Shell, by a cartridge, by a switch between PAL and NTSC, and at
power-on. Read [Architecture](architecture.md) first; it shows the layers that
a reset passes through on its way to the C64.

## Contents

* [The clocks of the core](#the-clocks-of-the-core)
* [One clock for the whole C64](#one-clock-for-the-whole-c64)
* [Why these frequencies](#why-these-frequencies)
* [Four MMCMs and a clock multiplexer](#four-mmcms-and-a-clock-multiplexer)
* [Who selects the clock](#who-selects-the-clock)
* [Timing constraints](#timing-constraints)
* [Counters that need the clock speed](#counters-that-need-the-clock-speed)
* [Resets: the big picture](#resets-the-big-picture)
* [The reset button: short and long press](#the-reset-button-short-and-long-press)
* [Resets from the Shell](#resets-from-the-shell)
* [Soft and hard reset in main.vhd](#soft-and-hard-reset-in-mainvhd)
* [The CBM80 trick](#the-cbm80-trick)
* [Unsaved disk data blocks the reset](#unsaved-disk-data-blocks-the-reset)
* [Cartridges and /RESET](#cartridges-and-reset)
* [Loading a .crt or a .prg](#loading-a-crt-or-a-prg)
* [Switching between PAL and NTSC](#switching-between-pal-and-ntsc)
* [Power-on](#power-on)
* [Who resets what](#who-resets-what)
* [Rules for changes](#rules-for-changes)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## The clocks of the core

Everything starts at the 100 MHz oscillator of the MEGA65 board. Three places
in the design turn it into the clocks that the logic runs on:

```
                       +--> M2M/vhdl/clk_m2m.vhd    PLL:  qnice_clk 50 MHz, hr_clk 100 MHz
                       |                                  and its copies (also for the SDRAM),
                       |                                  eth_clk 50 MHz
100 MHz oscillator ----+                            MMCM: audio_clk 12.288 MHz
(clk_i)                |
                       +--> video_out_clock.vhd     MMCM: hdmi_clk, tmds_clk
                       |                            (reprogrammed for each HDMI mode)
                       |
                       +--> CORE/vhdl/clk.vhd       4 MMCMs and 3 BUFGCTRL: main_clk,
                                                    the core clock, 31.45 to 32.79 MHz
```

[Architecture](architecture.md), section "Clock domains", says what runs on
which clock and how signals cross between them. The video clock of the core is
the core clock (`video_clk_o <= main_clk_o` in `mega65.vhd`), and the HDMI
clocks belong to [HDMI frame rates](hdmi-frame-sync.md). This chapter is about
the core clock.

## One clock for the whole C64

The MiSTer C64 core runs the whole machine on one clock, `clk32`, at 32 times
the CPU clock of the C64. In `main.vhd` it is called `clk_main_i`. We call one
period of it a tick. 32 ticks make one C64 cycle of about 1 µs.

Nothing inside the C64 has a clock of its own. `fpga64_sid_iec.vhd` counts the
32 ticks of a cycle in its state machine `sysCycle` (`CYCLE_EXT0` to
`CYCLE_CPUF`) and derives clock enables from it: two data enables per cycle for
the VIC-II, eight pixel enables per cycle (so a C64 cycle is 8 pixels wide), one
enable per cycle for the CPU (more in turbo mode) and the SID, two for the CIAs.
`main.vhd` adds a pixel clock enable for the video output (`video_ce_o`, every
fourth tick, 7.88 MHz in PAL) and a 16 MHz enable for the simulated drives.
How the 32 ticks are split between the VIC-II and the CPU is shown in
[The VIC-II, PAL and NTSC](vic-ii.md).

So if `clk_main_i` runs 0.25 % slower, the whole C64 runs 0.25 % slower: CPU,
VIC-II, SID pitch, CIA timers. The core uses this to follow the frame rate of
the HDMI output.

## Why these frequencies

A real C64 takes its clocks from the crystal for the color TV signal:

| | PAL C64 (VIC-II 6569) | NTSC C64 (VIC-II 6567R8) |
|---|---|---|
| Crystal | 17.734475 MHz (4 x PAL color carrier) | 14.31818 MHz (4 x NTSC color carrier) |
| Dot clock | crystal x 4 / 9 = 7.881989 MHz | crystal x 4 / 7 = 8.181818 MHz |
| CPU clock | dot clock / 8 = 985.248 kHz | dot clock / 8 = 1022.727 kHz |
| `clk32` = 32 x CPU clock | 31.527956 MHz | 32.727273 MHz |
| Frame | 63 cycles x 312 lines x 32 = 628,992 ticks | 65 cycles x 263 lines x 32 = 547,040 ticks |
| Frame rate | 50.1246 Hz | 59.8261 Hz |

The Intel FPGA of MiSTer can make clocks with an accuracy of about 1 Hz. The
Xilinx Artix-7 of the MEGA65 cannot. An MMCM multiplies the 100 MHz by `M` and
divides by `D` (the result, the VCO, has to be between 600 and 1200 MHz), then
divides again by `O`. `M` and `O` go in steps of 1/8, `D` is an integer. For PAL
the best we can do is

    100 MHz x 56.75 / 6 / 30 = 31.527778 MHz

which is 5.6 ppm slower than a real PAL C64, well inside the tolerance of a
real crystal. For NTSC we are lucky: the NTSC color crystal is 315/22 MHz, so
`clk32` is 360/11 MHz, and `100 MHz x 36 / 5 / 22` is exactly that, with integer
dividers only.

Then there is HDMI. Our HDMI modes run at 50.000 Hz (PAL) or 59.94 Hz (NTSC), a
real C64 does not. A C64 at 50.000 Hz would need a core clock of
`50 x 628,992 = 31.4496 MHz`, and no single MMCM makes that. So each standard
gets a second clock that lies just on the other side of the HDMI frame rate,
and the core switches between the two so that it produces the HDMI frame rate
on average ([HDMI frame rates](hdmi-frame-sync.md) explains the servo):

| `core_speed_i` | MMCM in `clk.vhd` | M / D / O | VCO | Core clock | Frame rate | Against a real C64 |
|---|---|---|---|---|---|---|
| `00` PAL original | `i_clk_c64_orig` | 56.75 / 6 / 30 | 945.8 MHz | 31.527778 MHz | 50.124291 Hz | -5.6 ppm |
| `01` PAL flicker-free | `i_clk_c64_slow` | 60.5 / 9 / 21.375 | 672.2 MHz | 31.448993 MHz | 49.999035 Hz | -0.25 % |
| `10` NTSC original | `i_clk_c64_ntsc` | 36 / 5 / 22 | 720.0 MHz | 32.727273 MHz | 59.826105 Hz | 0 |
| `11` NTSC flicker-free | `i_clk_c64_ntsc_ff` | 47.75 / 5 / 29.125 | 955.0 MHz | 32.789700 MHz | 59.940223 Hz | +0.19 % |

In PAL the flicker-free clock is the slower one (it has to be below 50 Hz). In
NTSC it is the faster one: it has to be above both NTSC HDMI rates, 59.940060 Hz
of 480p and 59.932660 Hz of 720p (whose pixel clock is 74.1667 MHz instead of
74.1758 MHz). Each flicker-free clock is the legal MMCM output that is closest
to its HDMI rate, so the core runs on it nearly all the time and needs the
original clock only for short corrections.
`CORE/vhdl/test/common/ntsc_clocks.py` searches all legal MMCM settings; with
`--final` it prints only this table.

## Four MMCMs and a clock multiplexer

`clk.vhd` runs four MMCMs all the time and selects one of them with a tree of
two levels of glitch-free clock multiplexers (`BUFGCTRL`, instantiated as
`bufgmux_ctrl`):

```
i_clk_c64_orig    --I0--+
  31.528 MHz            +-- bufgmux_pal_inst ---I0--+
i_clk_c64_slow    --I1--+   S = core_speed_i(0)     |
  31.449 MHz                                        +-- bufgmux_mode_inst --> BUFG --> main_clk
                                                    |   S = core_speed_i(1)
i_clk_c64_ntsc    --I0--+                           |
  32.727 MHz            +-- bufgmux_ntsc_inst --I1--+
i_clk_c64_ntsc_ff --I1--+   S = core_speed_i(0)
  32.790 MHz
```

Bit 0 of `core_speed_i` selects the original or the flicker-free clock of each
standard, bit 1 selects the standard. A `BUFGCTRL` switches without a glitch (no
shortened pulse on its output) only if both of its input clocks are running: it
waits until the old clock is low, then until the new clock is low, and only
then hands over. That is why all four MMCMs run all the time, even when the
user never selects NTSC. MiSTer instead reprograms one PLL when the standard
changes and holds the core in reset for the milliseconds that the PLL needs to
lock again. That would be fine for a PAL/NTSC switch, but not for the
flicker-free switching, which happens while the C64 runs.

No MMCM is ever reset or reprogrammed at run time. `main_rst_o` is high until
all four have locked (`i_xpm_cdc_async_rst_main`, six flip-flops in the core
clock domain) and never again afterwards. With the audio MMCM and the HDMI
MMCM the design uses six of the ten MMCMs of the FPGA.

## Who selects the clock

The select bits come from the process in `mega65.vhd` that drives
`hr_core_speed`. It runs in the HyperRAM clock domain, because the feedback of
the HDMI side, `hr_low_i` and `hr_high_i` from `hdmi_flicker_free.vhd`, lives
there:

```
                      main clock domain               hr_clk domain
menu "Model"      --> c64_ntsc      --+   cdc_stable    +--> hr_ntsc ----+
menu "HDMI Frame  --> main_hdmi_ff  --+-(i_cdc_main2hr)-+--> hr_hdmi_ff -+--> hr_core_speed
      Sync"                                                              |    (2 bits)
hdmi_flicker_free.vhd: "core too slow" hr_low_i, "too fast" hr_high_i ---+         |
                                                                                   v
                                                                  clk.vhd: core_speed_i
```

Bit 1 follows the standard. Bit 0 is set and cleared by the feedback: too slow
selects the faster clock of the standard, too fast the slower one. In PAL the
faster clock is the original one, in NTSC the flicker-free one, so the meaning
of bit 0 is reversed between the two standards. Get this wrong and the core
runs away from the HDMI rate instead of following it.
[HDMI frame rates](hdmi-frame-sync.md), section "Flicker-free: the C64 follows
the HDMI picture", has the table and the numbers. `main_hdmi_ff` is 1 only
while the user selected `Flicker-free` (and not `Raw`) in the `HDMI Frame Sync`
group of the active standard; with `Off` or `Raw` bit 0 stays 0 and the core
runs on the original clock. The select inputs of a `BUFGCTRL` may be
asynchronous to its clocks; the primitive synchronizes them itself.

## Timing constraints

All four clocks drive the same logic through the same clock tree, so Vivado
only needs to time the fastest one. `CORE/CORE.xdc` forces both select bits to 1
with `set_case_analysis` on the two flip-flops `hr_core_speed_reg[0]` and
`hr_core_speed_reg[1]`. Then only `i_clk_c64_ntsc_ff` reaches any flip-flop,
and `main_clk` is created on its `CLKOUT0` pin: 30.497 ns. No clock groups and
no false paths between the four clocks are needed.

This has two consequences for anybody who touches the code. First,
`hr_core_speed` has to stay one 2-bit signal that is assigned in one clocked
process, and it carries `dont_touch`, so that synthesis neither merges nor
renames the two flip-flops. Second, the name `main_clk` has to stay: other
constraints in `CORE.xdc` and `signoff_gates.tcl` use it. The rule for
`cdc_stable` in `M2M/common.xdc` (`[get_generated_clocks]`) needs `main_clk` to
be a generated clock. `CORE/signoff_gates.tcl` checks the two pins, the source
pin and the period after every build. More on the build checks:
[Timing closure](timing-closure.md).

## Counters that need the clock speed

Three parts of the C64 side make a time base of their own from the core clock,
so they have to know how fast it runs:

* the time-of-day clocks (TOD) of the two CIAs, which count 50 Hz (PAL) or
  60 Hz (NTSC), like the power line frequency that a real C64 feeds into them,
* the 16 MHz clock enable of the simulated 1541 and 1581 drives
  (`iec_drive_ce_proc` in `main.vhd`),
* the GEOS real-time clock (`rtcF83.sv`), which counts the drive enable.

`mega65.vhd` gives the speed to `main.vhd` as `clk_main_speed_i`:
`CORE_CLK_SPEED_PAL = 31_527_778` or `CORE_CLK_SPEED_NTSC = 32_727_273` (from
`globals.vhd`), the integer frequencies of the two original clocks. The TOD
divider in `fpga64_sid_iec.vhd` gets it as `clk32_speed`:

```
every tick:  sum := sum + 100            (NTSC: + 120)
             if sum >= clk32_speed then  sum := sum - clk32_speed,  toggle todclk

31,527,778 ticks per second  ->  100 toggles per second  ->  todclk = 50 Hz
```

The drive enable works the same way with `+ 16,000,000`; [Disk drives](drives.md),
section "The clock of the drives", follows it tick by tick. Such a fractional
counter is exact only if the modulus is the real frequency of the clock. There
are two ways to make it drift.

The modulus does not match the clock. Upstream MiSTer has its own clock
hard-coded in the TOD divider (31,527,954). On our 31,527,778 Hz clock that
would make the TOD clock 5.6 ppm slow, about half a second per day. This is why
our version of `fpga64_sid_iec.vhd` has `clk32_speed` as an input.

The core runs on the flicker-free clock. Then the clock is 0.25 % slow (PAL) or
0.19 % fast (NTSC), but `clk_main_speed_i` keeps the value of the original
clock, and this is on purpose. A C64 and its 1541 have separate crystals, and
fast loaders count cycles on both sides, so the ratio of the two speeds has to
stay that of a real machine
([issue #2](https://github.com/MJoergen/C64MEGA65/issues/2)). With the real
flicker-free speed as the modulus, the drives would stay at exact 1 MHz while
the C64 runs slower. So the drives, the TOD clocks and the GEOS clock move
together with the C64. The price: with `Flicker-free` the TOD clock loses about
1.5 s per 10 minutes in PAL and gains about 1.1 s in NTSC. Measure TOD accuracy
with `Off` or `Raw`.

The drive enable has no reset, like `drive_ce` in MiSTer's `c64.sv`, so the GEOS
clock keeps time while the C64 is held in reset.

The joystick debouncer and the keyboard scanner in `framework.vhd` use
`CORE_CLK_SPEED`, the PAL value, in both standards. In NTSC they run 3.8 %
faster, and neither of them cares.

## Resets: the big picture

A real C64 has one reset line. In the core a reset passes through three
layers, and on its way it picks up meaning: is it allowed now, or would it
destroy a disk image that is still being saved; does a cartridge start, or does
the C64 leave it; does the cartridge in the Expansion Port see the reset.

```
reset button --> reset_manager.vhd (100 MHz) <-- prevent_reset of main.vhd
                   |                  |
                   | long press       | short and long press
                   v                  v
              reset_m2m_n        reset_core_n          QNICE: bit 0 of M2M$CSR
                   |                  |                       |
clk.vhd: main_rst -+                  +-----------------------+
                   |                  |     (OR in the board top)
                   v                  v
        main_reset_m2m_i       main_reset_core_i --> also cart_soft_reset_i
                   |                  |
.prg loader -------+                  +--------------- .crt start
                   |                  |                          (OR in mega65.vhd)
                   v                  v
             reset_hard_i       reset_soft_i
                   |                  |
                   +--------+---------+
                            v
                  main.vhd: hard_reset_proc  <-- mode_reset (PAL/NTSC switch)
                            |                <-- cart_reset_counter (EF3 on R3/R4)
                            |                <-- prevent_reset (unsaved disk data)
                  reset_core_int_n, hard_reset_n
                            |
                  combined_reset_proc        <-- /RESET of the cartridge (R5/R6)
                            |
                       reset_core_n --> C64, drives, REU, keyboard, IEC port, ...
```

On their way through the framework the two rails of the reset manager also
reset other parts: `reset_m2m_n` resets QNICE, audio, Ethernet and the HDMI
output clock, and both rails reset the HyperRAM and the SDRAM side
(`clk_m2m.vhd`, `framework.vhd`).

We use two words for the kinds of reset. A soft reset restarts the C64 as a
reset button does on a real C64: cartridges start again. A hard reset also
leaves cartridges and programs that protect themselves against a reset: the
Kernal does not start them. The user gets a soft reset with a short press of
the reset button and a hard reset with a long press.

## The reset button: short and long press

`M2M/vhdl/reset_manager.vhd` runs on the 100 MHz board clock. It debounces the
button for 20 ms and then:

* pulls `reset_core_n_o` low at once,
* also pulls `reset_m2m_n_o` low when the button is held for 1.5 s
  (`M2M_RST_TRIGGER`),
* keeps both low for another 50 ms after the release (`RST_DURATION`).

A long press therefore always starts as a short one, unless a drive holds
unsaved data (below). While the long press is active, `mega65.vhd` turns the
power LED blue.

A short press reaches the C64 as `reset_soft_i` (through a two flip-flop
synchronizer in `framework.vhd` and the board top). It also resets the
HyperRAM and SDRAM domains: `clk_m2m.vhd` derives `hr_rst` from
`reset_core_n`, and the SDRAM controller runs on `hr_clk` with `hr_rst`. The
reason is in a comment there: an Avalon master and its slave both keep the
state of a burst, so one side must not be reset in the middle of a burst while
the other side goes on. The HyperRAM controller, the scaler ascal and the
HyperRAM side of the core are therefore reset together. QNICE, the menu, the
HDMI output and the audio keep running.

While a simulated drive holds unsaved data, the reset manager ignores a short
press as a whole. `main.vhd` drops the reset of the C64 then (see
[Unsaved disk data blocks the reset](#unsaved-disk-data-blocks-the-reset)), and
a reset of the HyperRAM side alone would hit the running C64: a simulated
cartridge would be parsed again under it, and while the button is held the
Shell could not read the disk images that it has to write back. So `main.vhd`
gives `prevent_reset` out as `prevent_reset_o`. In `framework.vhd`,
`i_main2sys` (an `xpm_cdc_single` that registers the signal in the core clock
domain first) carries it to the input `hold_core_reset_i` of the reset manager.
The reset manager decides once per press, with the value at the clock edge
before the debounced press begins:

* `'0'`: the press works as described above, also if a drive starts to save
  while the button is held.
* `'1'`: `reset_core_n_o` stays high, whatever the input does while the button
  is held. If the press reaches 1.5 s, both rails fall together.

A press that begins within the 50 ms after a release continues the earlier one
and keeps its decision. The long press never depends on the input, so a stuck
input cannot lock the user out. For the user: a press that begins while the
drive LED is yellow does nothing, also if the LED turns green while the button
is still held.

A long press reaches everything. `qnice_rst` restarts QNICE, and the Shell
starts from the beginning, like at power-on: it reads the config file again and
holds the C64 in reset until it is done. The HDMI output clock, the audio
domain and Ethernet are reset as well. In the core domain the long press
arrives as `reset_hard_i`. When the Shell has started, it mounts and loads the
remembered files again ([The on-screen menu](menu.md), section "Remembered
files").

The timeline of a long press (not to scale):

```
                press                   release
                |                       |
button          [=======================]
rail core       [=======================][50 ms]
rail m2m              [=================][50 ms]
                |1.5 s|                           QNICE restarts
Shell (CSR)           [=============================================] SD wait, config
reset_soft_i    [===================================================]
reset_hard_i          [=========================]
hard_reset_n          [=============================================][100,000 ticks]
C64                     in reset                                     | runs -->
```

## Resets from the Shell

The Shell resets the C64 with bit 0 of its control and status register
`M2M$CSR` (`0xFFE0`), called `M2M$CSR_RESET`. The bit crosses into the core
clock domain in `framework.vhd` (`main_qnice_reset_o`), and the board tops OR
it into `main_reset_core_i`, the soft reset rail. So the Shell can only make
a soft reset of the C64. HyperRAM, the scaler and HDMI are not touched, and the
picture stays stable while the C64 restarts.

Do not move this bit onto the m2m rail. There it would become `reset_hard_i`:
every reset of the Shell would hide the cartridge, also a simulated one, and
unmount all disk images.

The helper `RESET_CORE` in `CORE/m2m-rom/m2m-rom.asm` sets the bit, runs a delay
loop of 64 rounds and clears the bit again. A bare set and clear would be only
a few QNICE cycles long, and after the synchronizer it could be shorter than
the 32 ticks that a soft reset needs (see the next section).

Who resets the C64 through this bit:

* the Shell at start-up: the register starts with `CSR_DEFAULT = x"0839"`
  (`M2M/vhdl/QNICE/qnice.vhd`), whose bit 0 holds the C64 in reset until the
  Shell releases it (see [Power-on](#power-on)),
* `OSM_SEL_POST`, after the user changed the Kernal, the mode of the
  Expansion Port, the simulated REU or the simulated RR-Net,
* `OSM_SEL_PRE`, before a `.crt` is loaded while the hardware slot is active:
  it switches to "Simulate cartridge" and resets the C64, so that it does not
  run against a cartridge that just disappeared,
* `UNLOAD_CRTROM`, when the user unloads a `.crt` with Space.

Opening the menu, changing the HDMI filter or the turbo mode do not reset the
C64. A switch between PAL and NTSC does, but main.vhd makes that reset itself
(see [Switching between PAL and NTSC](#switching-between-pal-and-ntsc)).

## Soft and hard reset in main.vhd

`main.vhd` gets the reset requests of the picture above and turns them into the
signals that the C64 side uses:

| Signal inside `main.vhd` | Meaning |
|---|---|
| `reset_core_n` | the reset for everything on the C64 side; protected against data loss |
| `reset_core_int_n` | the same without the reset that a cartridge sends; goes out to the cartridge |
| `hard_reset_n` | the hard reset window; only for the three users listed below |
| `cart_soft_reset` | soft reset for the simulated cartridge; makes it start again |
| `prevent_reset` | a simulated drive has unsaved data |

`hard_reset_proc` decides:

| Request | `prevent_reset` | `reset_core_int_n` | `hard_reset_n` |
|---|---|---|---|
| soft (`reset_soft_i`, `mode_reset`, `cart_reset_counter`) | 0 | 0: the C64 resets | unchanged |
| soft | 1 | 1: the reset is dropped | unchanged |
| hard (`reset_hard_i`) | 0 or 1 | 0: the C64 resets | 0, counter loaded with 100,000 |
| none | 0 or 1 | 1 | 1 after the counter ran out |

`combined_reset_proc` then adds the cartridge: `reset_core_n` is low while
`reset_core_int_n` is low, or while the cartridge pulls /RESET and
`prevent_reset` is 0.

Why the 32 ticks? `fpga64_sid_iec.vhd` samples `reset_n` once per C64 cycle,
in the last tick (`CYCLE_CPUF`), into its internal `reset`, which resets the
CPU, the VIC-II, the CIAs and the SID. A pulse shorter than 32 ticks can fall
between two samples and get lost. The sources of `reset_soft_i` all keep the
32 ticks: the reset manager (milliseconds), `RESET_CORE` (the delay loop) and
the cartridge wrapper (66 ticks). The same holds for `reset_hard_i`, and
`prg_loader.vhd` just makes it: 51 QNICE cycles are 1.02 µs, 32.1 ticks at the
slowest core clock. We assume that a cartridge that pulls /RESET holds it long
enough, because it is made for the minimum reset time of a real C64.

The hard reset has a second part. `hard_reset_n` goes low with
`reset_hard_i`, and it stays low until 100,000 ticks after the last reset
request is gone (`C_HARD_RST_DELAY`, 3.2 ms in PAL, 3.1 ms in NTSC). The counter
does not run while any reset request is active. So when the C64 starts again,
it runs for 3 ms while `hard_reset_n` is still low. The next section explains
what this window is good for.

`hard_reset_n` has three users:

* `cpu_data_in_proc`: hides the cartridge from the Kernal, and
  `handle_cold_start_proc` notes the end of the first window for it, see
  [The CBM80 trick](#the-cbm80-trick),
* `cartridge_inst` (its `rst_i`): a simulated cartridge goes back to the neutral
  state ([Simulated cartridges](simulated-cartridges.md)),
* `vdrives_inst` (its `reset_hard_core_i`, through `drive_hard_reset_proc`):
  every simulated drive unmounts its disk image, also a drive whose menu
  setting "Unmount on reset" is off. The hard reset of the PRG loader is the
  exception: `drive_hard_reset_proc` keeps it away from this input, so for the
  drives it is an ordinary reset (see
  [Loading a .crt or a .prg](#loading-a-crt-or-a-prg)).

One more consumer listens to `reset_hard_i` itself: the GEOS real-time clock
(`rtcf83_inst`) is reset only by a hard reset.

## The CBM80 trick

When a real C64 resets, the Kernal starts at `$FCE2` and calls `$FD02` right
away. That routine compares the five bytes at `$8004` to `$8008` with the
signature `CBM80` (`$C3 $C2 $CD $38 $30`). If they match, a cartridge is
plugged in, and the Kernal jumps through the vector at `$8000` into the
cartridge. This is how cartridges start.

Programs that protect themselves against a reset use the same door: they
write the signature and their own start address into the RAM at `$8000`. A
soft reset keeps the door open, so cartridges and such programs start again. A
hard reset has to close it. On a real C64 a "hard reset" button pulls /EXROM
low together with /RESET and releases /EXROM a little later, so the RAM at
`$8000` to `$9FFF` is banked out while the Kernal looks for the signature (see
[Reset Button](https://www.c64-wiki.com/wiki/Reset_Button) in the C64 Wiki).
The MiSTer core has no way in for that, so we do it at the data bus. While
`hard_reset_n` is low, `cpu_data_in_proc` returns `$00` for every read of
`$8000` to `$8FFF`. This rule comes first in the process, before the hardware
cartridge, the simulated cartridge and the RAM, so it hides all three:

```
reset_hard_i   [====]
C64 in reset   [====]
hard_reset_n   [====================================]
                    |<------- 100,000 ticks ------->|
Kernal              $FCE2 -> $FD02: reads $8004..$8008 = $00 $00 $00 $00 $00
                                    -> no cartridge -> normal start, BASIC
```

The Kernal reaches `$FD02` within a few dozen cycles, long before the window
closes.

The trick only works for cartridges that start through `CBM80`, in the 8K and
16K mode. A hardware cartridge that comes out of the reset in Ultimax mode, an
EasyFlash for example, gives the CPU the reset vector at `$FFFC` itself and
starts after a hard reset, too.

There is one exception. When the core starts for the first time after
power-on, a cartridge in the Expansion Port has to start, although the start
of the clocks is a hard reset (see [Power-on](#power-on)). So the mask also needs
`cold_start_done = '1'`. `handle_cold_start_proc` sets it at the end of the
first hard reset window, and it stays set until the FPGA is configured again.

## Unsaved disk data blocks the reset

The simulated drives cache the disk image, and the Shell writes changed data
back to the SD card a little later (see [Disk drives](drives.md)). A reset in
the middle of this would destroy the image: the drive forgets what it still has
to save. So `main.vhd` sets `prevent_reset` while any drive reports
`cache_dirty`, and while it is set:

* soft resets are dropped, not delayed (the reset button, the Shell, the start
  of a `.crt`, the EF3 workaround),
* a cartridge that pulls /RESET does not reset the C64,
* the simulated cartridge does not get `cart_soft_reset`,
* the drive LED is yellow.

The reset manager knows the rule, too: it ignores a short press that begins
while a drive holds unsaved data, so that it does not reset the HyperRAM side,
from which the Shell writes the disk images back (see
[The reset button: short and long press](#the-reset-button-short-and-long-press)).
Holding the button longer does not help either, unless it becomes a long press
(see below). The user has to wait until the drive LED is green and press again.

The Shell knows the rule: before a menu setting resets the C64, and before it
loads a `.crt` or a `.prg`, a window waits until the drives have saved their
data ([The on-screen menu](menu.md), section "Warning windows").

Two resets still get through. The long press of the reset button is the
emergency exit: a hard reset overrides `prevent_reset`, and `vdrives.vhd`
clears the dirty flags of the drives that it unmounts, so the data that was not
saved yet is lost and the disk image can be damaged. Loading a `.prg` is a hard
reset as well, and that is why the Shell waits for the drives before it loads
the file. And the reset of a PAL/NTSC switch is delayed until the data is saved
instead of being dropped (see
[Switching between PAL and NTSC](#switching-between-pal-and-ntsc)).

## Cartridges and /RESET

On R5 and R6 boards the /RESET line of the Expansion Port works in both
directions. A cartridge that pulls it low resets the C64 through
`combined_reset_proc`, in every mode of the Expansion Port: a soft reset that
is dropped while `prevent_reset` is set and that does not restart a simulated
cartridge. In "Use hardware slot" mode the core drives /RESET low when it
resets the C64 itself, from `reset_core_int_n` and not from `reset_core_n`, so
that the reset of the cartridge does not come back to it. R3, R3A and R4 cannot
sense /RESET (`cart_reset_i` is tied to `'1'`). For the EasyFlash 3 `main.vhd`
recognizes the write before its reset and makes the reset itself
(`cart_reset_counter`). Details: [Hardware cartridges](expansion-port.md).

## Loading a .crt or a .prg

When the parser has accepted a `.crt`, `sw_cartridge_wrapper.vhd` resets the
C64 so that the Kernal finds the new cartridge: 66 ticks, longer while the bank
cache still waits for the first bank. `mega65.vhd` ORs this reset into
`reset_soft_i` but not into `cart_soft_reset_i`, because a second
initialization would undo the start configuration that the parser has just set
up.

Loading a `.prg` is a hard reset: `prg_loader.vhd` raises `core_reset_o`, which
`mega65.vhd` ORs into `reset_hard_i`. So a cartridge does not start (a
simulated one stays loaded and starts again with the next soft reset). For the
drives this hard reset is an ordinary reset, and "Unmount on reset" decides
([issue #275](https://github.com/MJoergen/C64MEGA65/issues/275)): `main.vhd`
has the input `drive_hard_reset_i` for the hard resets that unmount every disk
image, `mega65.vhd` connects the long press and the start of the clocks to it,
but not the PRG loader, and `drive_hard_reset_proc` gives `hard_reset_n` to
`vdrives_inst` only for a hard reset in which this input took part.

Neither load goes together with unsaved disk data: `main.vhd` would drop the
soft reset of the `.crt`, and the hard reset of the `.prg` would throw away the
data of a drive that it unmounts. So the Shell waits until the drives have
saved their data, right after the user has picked the file
(`HANDLE_MOUNTING` in `M2M/rom/shell.asm`). From there to the reset no code of
the Shell may call `HANDLE_IO`, or a drive could report unsaved data again.
Details of both:
[Simulated cartridges](simulated-cartridges.md), sections "Resets" and
"Loading a .prg file", and [Disk drives](drives.md), section "Drive modes and
resets".

## Switching between PAL and NTSC

The Kernal decides only once whether it runs on a PAL or an NTSC machine,
during its reset routine (see [The VIC-II, PAL and NTSC](vic-ii.md)). So every
switch has to reset the C64, or the Kernal keeps the jiffy timer and the RS-232
rates of the wrong standard. MiSTer gets this reset for free: it holds the core
in reset while its PLL locks to the new frequency. Our MMCMs never stop, so
`main.vhd` makes the reset itself in `mode_change_reset_proc`:

1. `ntsc_d` is the value of `c64_ntsc_i` one tick ago. Every difference sets
   `mode_rst_pending`.
2. As soon as `prevent_reset` is 0, the counter starts and `mode_reset` is high
   for `C_MODE_RST_LEN` = 1024 ticks (about 32 µs).
3. If a drive starts to save data while the pulse runs, the pulse stops and the
   reset is pending again. A complete pulse follows when the data is saved.
   Several switches during that time lead to one reset.

`mode_reset` enters `hard_reset_proc` next to `reset_soft_i` and also drives
`cart_soft_reset`. It is a soft reset: cartridges start again, a hardware
cartridge sees /RESET, the simulated drives are reset. It is the only soft reset
that is never dropped, because a lost one would leave the Kernal in the wrong
standard.

One change of the menu bit sets off all of this, within a few microseconds:

```
Shell writes the menu bit (QNICE clock)
 |
 +--> framework synchronizer --> main clock: c64_ntsc changes
 |     |  same tick: VIC-II mode, clk_main_speed_i, video_sync
 |     |  two ticks later: mode_reset for 1024 ticks
 |     +--> i_cdc_main2hr --> hr_core_speed(1): the BUFGCTRL tree switches to the
 |                            clocks of the new standard, inside the reset
 +--> QNICE clock: qnice_video_mode_o selects the HDMI mode of the new standard,
      video_out_clock reprograms its MMCM (the display goes dark for a moment)

after the reset: the Kernal starts, counts the raster lines and stores the result
```

What else changes with the standard is listed in
[The VIC-II, PAL and NTSC](vic-ii.md), section "What changes when you select
NTSC".

## Power-on

At power-on the C64 is held in reset for more than two seconds while the Shell
prepares everything:

```
                FPGA configured
                |  MMCMs locked                                   RP_SYSTEM_START
                |  |  Shell starts                                |
                v  v  v                                           v
main_rst        [==]
Shell (CSR)        [==============================================]
                     init, SD wait, config file, ROMs
hard_reset_n    [=================================================][100,000]
C64                                                                | runs ------------------>
```

1. The four core MMCMs lock. Until then `main_rst` is high, and the board tops
   OR it into `main_reset_m2m_i`: the C64 side starts with a hard reset,
   `hard_reset_n` is low, which keeps both simulated drives unmounted.
   `cold_start_done` is still 0, so the `$8000` mask is off. The reset manager
   also holds both of its rails low for about 70 ms, because its debouncer
   starts at "pressed", so QNICE starts in reset, too.
2. QNICE starts with `CSR_DEFAULT`: bit 0 is set, the C64 is in reset. The
   comment above `CSR_DEFAULT` gives the reason: some cores do not like a reset
   that flickers on and off while the firmware starts.
3. The Shell (`START_SHELL` in `M2M/rom/shell.asm`) notes the time and sets up
   its libraries. `HELP_MENU_INIT` waits until 2 s after the start of the Shell
   (`WAIT_FOR_SD`, `SD_WAIT`), a workaround that lets more SD cards mount. Then
   it reads the config file and writes the menu state. If the file says NTSC,
   `c64_ntsc_i` changes now, the mode-change reset falls into the reset that
   the Shell holds anyway, and the first start of the Kernal is already NTSC.
4. `CRTROM_AUTOLOAD` loads the ROMs that are loaded automatically (JiffyDOS).
5. `RP_SYSTEM_START` (`M2M/rom/gencfg.asm`) waits `RESET_COUNTER` (100) loops and
   clears bit 0: the C64 starts. 100,000 ticks later `hard_reset_n` rises, and
   `cold_start_done` becomes 1. A cartridge in the Expansion Port has started
   normally, because the mask was off.
6. `PREP_START` in `CORE/m2m-rom/m2m-rom.asm` loads the HDMI filter and checks
   the JiffyDOS ROMs. The C64 already runs at this point (see
   [Known limits](#known-limits) for what this means for JiffyDOS).
7. `START_CONNECT` waits 333 ms and connects keyboard and joysticks. In this
   core they are connected anyway (bits 3 to 5 of `CSR_DEFAULT`), and the wait
   only matters for a welcome screen, which the C64 core does not show.
8. `RMB$RESTORE` mounts the remembered disk images and loads the remembered
   `.crt`, if there are any. Not earlier: while the C64 is in reset,
   `vdrives.vhd` ignores the mount, and a cartridge would not start
   ([The on-screen menu](menu.md), section "Remembered files").

The drive enable and the GEOS real-time clock run during all of this; they do
not depend on the reset (see
[Counters that need the clock speed](#counters-that-need-the-clock-speed)).

## Who resets what

| | Short press (1) | Long press | Shell | Cartridge /RESET (R5, R6) | PAL/NTSC switch | `.crt` start (7) | `.prg` load (7) | Power-on |
|---|---|---|---|---|---|---|---|---|
| C64 (`reset_core_n`) | yes | yes | yes (1) | yes (1) | yes (2) | yes (1) | yes | yes |
| Cartridge hidden (`$8000` mask) | - | yes | - | - | - | - | yes | - (3) |
| Simulated cartridge | starts again | ends (8) | starts again | keeps its state | starts again | starts the new one | not started, stays loaded | - (8) |
| /RESET to a hardware cartridge (4) | yes | yes | yes | - | yes | - | yes | yes |
| Simulated drives | reset (5) | unmounted (8) | reset (5) | reset (5) | reset (5) | reset (5) | reset (5) | unmounted (8) |
| REU, keyboard adapter, /RESET of the IEC port (6) | yes | yes | yes | yes | yes | yes | yes | yes |
| GEOS real-time clock | - | yes | - | - | - | - | yes | yes |
| HyperRAM, SDRAM, ascal | yes | yes | - | - | - | - | - | yes |
| QNICE, Shell, menu | - | restart | - | - | - | - | - | start |
| HDMI output clock, audio | - | yes | - | - | - | - | - | yes |

(1) Dropped while a simulated drive has unsaved data. (2) Delayed until the data
is saved. (3) The first start after power-on must start a cartridge
(`cold_start_done`). (4) Only in "Use hardware slot" mode. (5) A drive whose
setting "Unmount on reset" is on (the default) unmounts its disk image. (6) The
IEC port only while the hardware IEC port is switched on. (7) The Shell loads
the file only when the drives have saved their data. (8) A remembered disk
image or `.crt` comes back when the Shell has started (see [The on-screen
menu](menu.md), section "Remembered files").

## Rules for changes

* Never use `reset_soft_i` or `reset_hard_i` directly in `main.vhd`. Use
  `reset_core_n`; it is the reset that knows about unsaved disk data. The
  exceptions are `hard_reset_proc`, which makes `reset_core_n`,
  `handle_cartridge_triggered_resets_proc` (it would reset its own counter
  through `reset_core_n`) and the GEOS real-time clock. `drive_hard_reset_i`
  is for `drive_hard_reset_proc` only.
* `hard_reset_n` is not a general reset. It has its three users and no more.
* A new source of `reset_soft_i` or `reset_hard_i` has to hold it for at least
  32 ticks.
* A new reset that must not get lost while a drive saves data has to wait for
  `prevent_reset = '0'` itself, like `mode_change_reset_proc`.
* Keep `M2M$CSR_RESET` on the soft reset rail (`main_reset_core_i`).
* Change `M2M$CSR` with the masks (`OR M2M$CSR_RESET`, `AND M2M$CSR_UN_RESET`).
  A write replaces the whole register, which also switches the keyboard, the
  joysticks and the on-screen menu.
* Drive the /RESET of the Expansion Port from `reset_core_int_n`, never from
  `reset_core_n`.
* A counter that measures time in the core clock domain uses
  `clk_main_speed_i`, never a flicker-free speed. `CORE_CLK_SPEED` is fine only
  where 3.8 % do not matter.
* Keep `hr_core_speed` one 2-bit signal in one clocked process, keep its
  `dont_touch`, and keep the names `main_clk` and `i_clk_c64_ntsc_ff`. A new core
  clock has to run all the time, like the four that exist.

## Where to find it in the code

| File | What |
|---|---|
| `CORE/vhdl/clk.vhd` | the four core MMCMs, the `BUFGCTRL` tree, `main_rst_o` |
| `CORE/vhdl/mega65.vhd` | `c64_ntsc`, `c64_clock_speed`, `main_hdmi_ff`; the `hr_core_speed` process; `i_cdc_main2hr`; the reset port map of `i_main` |
| `CORE/vhdl/globals.vhd` | `CORE_CLK_SPEED_PAL`, `CORE_CLK_SPEED_NTSC`, `CORE_CLK_SPEED` |
| `CORE/vhdl/main.vhd` | `hard_reset_proc`, `drive_hard_reset_proc`, `mode_change_reset_proc`, `combined_reset_proc`, `handle_cold_start_proc`, `cpu_data_in_proc`, `prevent_reset`, `iec_drive_ce_proc`, `rtcf83_inst` |
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` | `sysCycle`, the clock enables, the sampling of `reset_n`, the TOD divider (`clk32_speed`) |
| `CORE/CORE.xdc`, `CORE/signoff_gates.tcl` | `main_clk`, case analysis on `hr_core_speed_reg` |
| `M2M/vhdl/clk_m2m.vhd` | QNICE, HyperRAM, SDRAM, Ethernet and audio clocks and their resets |
| `M2M/vhdl/reset_manager.vhd` | short and long press, `hold_core_reset_i` |
| `M2M/vhdl/framework.vhd` | the synchronizers of the reset rails, of `M2M$CSR` and of `prevent_reset` (`i_main2sys`) |
| `M2M/vhdl/top_mega65-r6.vhd` (and r3, r4, r5) | the OR of the rails, `cart_reset_i` |
| `M2M/vhdl/QNICE/qnice.vhd` | `CSR_DEFAULT` |
| `M2M/rom/shell.asm`, `M2M/rom/gencfg.asm`, `M2M/rom/options.asm` | `START_SHELL`, `RP_SYSTEM_START`, `HELP_MENU_INIT`; `HANDLE_MOUNTING`: the wait before a `.crt` or a `.prg` is loaded |
| `CORE/m2m-rom/m2m-rom.asm` | `RESET_CORE`, `OSM_SEL_PRE`, `OSM_SEL_POST`, `PREP_START` |
| `CORE/vhdl/sw_cartridge_wrapper.vhd`, `CORE/vhdl/prg_loader.vhd` | the resets of `.crt` and `.prg` loading |

## How to test a change

There is no bench for the whole reset tree. The benches check its parts:

| Bench | What it checks |
|---|---|
| `CORE/vhdl/test/tb_ntsc/run.sh dividers` | TOD divider and drive enable at both moduli: exact 50/60 Hz and 16 MHz only with the real clock |
| `CORE/vhdl/test/tb_ntsc/run_w1.sh` | `generics`: `clk.vhd` against `ntsc_clocks.py --final`; `speed`: the `hr_core_speed` process, including a wrong polarity that must fail; `clk`: `clk.vhd` with models of the MMCMs |
| `CORE/vhdl/test/tb_ntsc/run_w3.sh` | `mode_change_reset_proc`, `hard_reset_proc` and `cart_soft_reset` with write-backs before, during and after a switch, power-on in PAL and in NTSC |
| `CORE/vhdl/test/tb_cartquiet/run.sh`, `tb_ef3reset/run.sh` | the Expansion Port in reset and the EasyFlash 3 reset (`tb_ef3reset` needs `EF3_SRC`) |
| `M2M/rom/tests/warnings_test.py`, `crt_unload_test.py`, `load_wait_test.py` | the resets that the Shell makes, and its wait for the drives before a setting resets the C64 and before a `.crt` or a `.prg` is loaded |
| `CORE/vhdl/test/tb_drive_reset/run.sh` | `hard_reset_proc`, `drive_hard_reset_proc` and `combined_reset_proc` with the real `vdrives.vhd`: the long press unmounts every disk image, the PRG loader only those of a drive with "Unmount on reset" on, and a drive that keeps its image keeps its unsaved data |
| `CORE/vhdl/test/tb_reset_manager/run.sh` | the reset manager against the one without `hold_core_reset_i`: short and long press, a press that begins with unsaved data, the power-on reset; the path of `prevent_reset` from `main.vhd` through `framework.vhd` |

The benches in `tb_ntsc` and the benches of the Expansion Port copy processes
out of `main.vhd` and compare the copies with the file. A change of a reset
process therefore needs the copy in the bench, too. See
[Testing without hardware](testing.md).

A change of `clk.vhd` or of the constraints needs a Vivado build: all four
MMCMs lock, the `BUFGCTRL` tree is placed without warnings,
`signoff_gates.tcl` passes and the timing is met at 30.497 ns. The same holds
for a new crossing between the clock domains, such as `i_main2sys`:
`report_cdc` lists it as a synchronizer and no path between `main_clk` and
`clk` fails.

On the hardware: with a cartridge plugged in that starts through `CBM80`, a
short press must start it again and a long press must end in BASIC. After a
PAL/NTSC switch, `PRINT PEEK(678)` shows 1 in PAL and 0 in NTSC. Save a file
to a disk image and press the button while the drive LED is yellow: nothing
happens, a running simulated cartridge goes on, the picture stays, and the
file is complete on the SD card afterwards. A long press still restarts
everything.

## Known limits

* The reset manager and `main.vhd` see the unsaved data in two clock domains,
  up to about 0.2 µs apart. A short press whose debounced start falls into the
  moment when the drive LED turns yellow can still reset the HyperRAM side
  while `main.vhd` drops the reset of the C64. A press at the moment when the
  LED turns green can be ignored. Read from the code, not simulated.
* Soft resets during a write-back are dropped, not delayed. The Shell waits on
  its own before it resets; the user has to press the button again.
* JiffyDOS without its ROM file gives a black screen. This is intended:
  JiffyDOS is not part of the core, the warning window of the Kernal setting
  says so when `/c64/jd-c64.bin` is missing, and the FAQ has an entry for it.
  What happens inside: `PREP_START` switches the menu to the standard Kernal
  while the C64 already runs, and `fpga64_buslogic.vhd` takes a new Kernal only
  during a reset. So the C64 keeps the custom Kernal, which is empty without
  the file, until the next reset (read from the code, not simulated). If only
  the two drive ROMs are missing, the C64 runs JiffyDOS until the next reset
  although the menu says Standard.
* With `Flicker-free` the whole C64 runs 0.25 % slow (PAL) or 0.19 % fast
  (NTSC), the TOD clock included.
