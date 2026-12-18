# What we changed in the MiSTer core

The C64 inside this core is the [MiSTer C64 core](https://github.com/MiSTer-devel/C64_MiSTer).
This chapter answers the question of
[issue #245](https://github.com/MJoergen/C64MEGA65/issues/245): what are the
main differences between our core and MiSTer's, and why? Each section is
short and links to the chapter with the details. At the end you find what we
do not use of MiSTer, which MiSTer features the core does not have, and how to
take over changes from upstream.

Read [Architecture](architecture.md) first: it shows where the MiSTer core sits
in our design.

## Contents

* [Overview](#overview)
* [Where the MiSTer core lives](#where-the-mister-core-lives)
* [The differences one by one](#the-differences-one-by-one)
* [What we do not use](#what-we-do-not-use)
* [MiSTer features that the core does not have](#mister-features-that-the-core-does-not-have)
* [Taking over changes from upstream](#taking-over-changes-from-upstream)

## Overview

| Topic | MiSTer | C64MEGA65 | Why | Details |
|---|---|---|---|---|
| Core clock | 31.527954 MHz (PAL), 32.727264 MHz (NTSC) from a PLL | 31.527778 MHz, 32.727273 MHz from MMCMs, each with a flicker-free twin | The Xilinx MMCM cannot hit every frequency | [Clock speed](#clock-speed) |
| Keyboard | PS/2 through `fpga64_keyboard.vhd` | MEGA65 keyboard directly into CIA 1 | The MEGA65 has a real keyboard | [Keyboard](#keyboard) |
| PHI2, dot clock, BA | internal only | outputs of `fpga64_sid_iec` | Hardware cartridges need them | [PHI2, dot clock and BA](#phi2-dot-clock-and-ba) |
| PLA | MiSTer's decoder | fixed after "The C64 PLA Dissected", Ultimax holes for IDE64 | Hardware cartridges, IDE64 | [PLA](#pla) |
| RAM under the CPU port | CPU's byte | VIC-II's byte | Like a real C64 | [RAM under the CPU port](#ram-under-the-cpu-port) |
| VIC-II | MiSTer master | plus Videodr0me's "Fix 1", variant fixed to old HMOS | NTSC sprite timing | [VIC-II](#vic-ii) |
| Turbo | C128 and Smart | plus: only RAM and ROM run fast, clean cycles for hardware cartridges | Cartridges and I/O need 1 MHz | [Turbo](#turbo) |
| DMA | for the simulated REU | also for hardware cartridges, plus grace cycles | Genuine REUs | [DMA from cartridges](#dma-from-cartridges) |
| Simulated cartridges | `cartridge.v`, ROM in SDRAM | `cartridge.vhd`, file in HyperRAM, bank cache in block RAM | HyperRAM is too slow to run from | [Simulated cartridges](#simulated-cartridges) |
| Simulated REU | `reu.v` in SDRAM, up to 16 MB | `reu.v` in HyperRAM, 512 kB | Memory map of the MEGA65 | [Simulated REU](#simulated-reu) |
| Drives | 1541 (D64, G64), 1581 | 1541 (D64), 1581 with many fixes, internal 1581 | Clock domain crossings, Vivado | [Disk drives](#disk-drives) |
| Custom ROMs | loaded by the ARM | written by QNICE into RAMs with two clocks | No ARM on the MEGA65 | [Custom ROMs](#custom-roms) |
| IEC SRQ | not connected; /FLAG gets the tape | SRQ reaches CIA 1 | Modern IEC devices | [IEC: SRQ and the hardware port](#iec-srq-and-the-hardware-port) |
| T65, 6510 | T65 | interrupt fixes, port names for Vivado | Freezers, IDE64, Vivado | [CPU](#cpu) |
| CIA, SID | MiSTer's | a few fixes from newer MiSTer versions, no custom SID filters | | [CIA and SID](#cia-and-sid) |
| RAM at power-on | "Clear RAM on Reset" | the pattern of VICE | Q-Bert | [RAM at power-on](#ram-at-power-on) |
| ROM files | Quartus `.mif` | `.mif.hex`, read with `textio` | Vivado | [ROM files](#rom-files) |

## Where the MiSTer core lives

The MiSTer core is the submodule `CORE/C64_MiSTerMEGA65`, our fork
[MJoergen/C64_MiSTerMEGA65](https://github.com/MJoergen/C64_MiSTerMEGA65). Its
README names three branches, and none of them may be deleted, even when they
are fully merged:

```
master       mirror of MiSTer's master; the only change is the README
C64MEGA65    our stable changes; releases of C64MEGA65 point here
develop      our work in progress; .gitmodules of the parent tracks it
```

The README also gives the rule: keep the changes to the upstream core to the
bare minimum. We change the MiSTer files where the MEGA65 needs it and leave
everything else alone, including the coding style, so that upstream changes
can still be taken over. Our own code lives in `CORE/vhdl/`, outside of the
submodule.

The point where we left MiSTer is commit `189d354` (February 2022), the merge
base of `master` and `develop`. This shows all our changes, including the fixes
that we took over from upstream later:

```
cd CORE/C64_MiSTerMEGA65
git diff 189d354 origin/develop -- rtl
```

The headers of `fpga64_sid_iec.vhd` and `fpga64_buslogic.vhd` list the MEGA65
changes of these two files (`fpga64_buslogic.vhd` with dates).

Of the whole MiSTer core we synthesize 33 files: `fpga64_sid_iec.vhd` with
`cpu_6510.vhd` and the T65, `fpga64_buslogic.vhd`, `dprom.vhd`, `spram.vhd`,
`fpga64_rgbcolor.vhd`, `video_vicII_656x.vhd`, `video_sync.vhd`, `mos6526.v`,
the SID folder, `reu.v`, `rtcF83.sv` and the drives in `iec_drive/`. The four
`.xpr` files list them.

## The differences one by one

### Clock speed

The Intel FPGA (platform for MiSTer) is able to synthesize clock frequencies
with an accuracy of around 1 Hz. This is not possible on the Xilinx FPGA used
by the MEGA65.

For instance, the official C64 clock speed (in PAL mode) is 0.985248 MHz. On
MiSTer the PLL generates a clock with 31.527954 MHz, which after a clock divider
by 32 leads to a C64 clock of 0.985249 MHz. So MiSTer achieves practically
perfect accuracy of clock speed. Our MMCM makes 31.527778 MHz, which leads to
0.985243 MHz. So from a practical point of view, this is still very close. In
NTSC we use 32.727273 MHz, which is exactly the 14.31818 MHz crystal of a real
NTSC C64 times 16 / 7 (MiSTer: 32.727264 MHz).

The C64 core needs to know its clock: the time-of-day clocks of the CIAs count
it down to 50 or 60 Hz. MiSTer has the two frequencies hard-coded in
`fpga64_sid_iec.vhd`. We added the input `clk32_speed`, and `mega65.vhd` feeds
the exact integer from `globals.vhd` (`CORE_CLK_SPEED_PAL`,
`CORE_CLK_SPEED_NTSC`). While the core runs on a flicker-free clock (next
section), it still gets the value of the original clock. Reason: the C64 and
the 16 MHz enable of the drives (`iec_drive_ce_proc` in `main.vhd`) then speed
up and slow down together. A drive that keeps its exact speed while the C64
runs 0.25% slower changes the ratio between the two, and some software does not
like that ([issue #2](https://github.com/MJoergen/C64MEGA65/issues/2)).

Details: [Clocks and resets](clocks-and-resets.md).

### HDMI frame rate

This is no change inside the MiSTer core, but it is the reason why we have
four core clocks. The C64 has a frame rate of 985248 / 312 / 63 = 50.125 Hz.
HDMI displays want exactly 50 Hz (59.94 Hz in NTSC). The scaler `ascal.vhd`
writes the core's picture into a frame buffer and the HDMI side reads it.

From a "helicopter-perspective", the `ascal.vhd` module acts as a regular FIFO,
where the filling level is determined by the difference between the current
scan line generated by the core, and the current scan line displayed on the
HDMI. Whenever there is a FIFO underrun or overflow, then visual screen tearing
occurs.

A clock that gives exactly 50 Hz would be 50 x 63 x 312 x 32 = 31.449600 MHz,
which the MMCM cannot make either. So each standard has a second clock that is a
little too slow (PAL, 49.999 Hz) or a little too fast (NTSC), and the core
switches between the two to keep the FIFO level in a window. The average is
exactly the HDMI rate. The menu item `HDMI Frame Sync` switches this off, or
selects the raw modes, in which the HDMI output runs at the C64's own rate.

Details: [HDMI frame rates: Off, Flicker-free and Raw](hdmi-frame-sync.md).

### Keyboard

MiSTer uses a PS/2 keyboard and then translates the PS/2 keystrokes into
signals for the C64's CIA. This is done in `fpga64_keyboard.vhd`, which
`fpga64_sid_iec.vhd` instantiates.

Since the MEGA65 has a built-in keyboard, we removed that instance and the
ports that belonged to it (`ps2_key`, `joyA`, `joyB`, `freeze_key`, `mod_key`,
`tape_play`, `kbd_reset`), and routed the ports A and B of CIA 1 out of
`fpga64_sid_iec` (`cia1_pa_i`, `cia1_pa_o`, `cia1_pb_i`, `cia1_pb_o`). Our own
`CORE/vhdl/keyboard.vhd` can then directly and latency-free generate the
appropriate signals for the C64's CIA. The joysticks reach CIA 1 the same way.

Details: [Keyboard, joysticks, paddles and mice](keyboard-and-joysticks.md).

### PHI2, dot clock and BA

For supporting hardware cartridges, one needs to output a correct PHI2 signal
to the Expansion Port. MiSTer did not offer a PHI2 signal. We added it to
`fpga64_sid_iec`, which steps through 32 states per C64 cycle (`sysCycle`,
`CYCLE_EXT0` is tick 0, `CYCLE_CPUF` tick 31). The PHI2 register is set in
`CYCLE_CPU0` and cleared in `CYCLE_CPUE`, so PHI2 rises at the edge into tick 17
and falls at the edge into tick 31
([issue #204](https://github.com/MJoergen/C64MEGA65/issues/204)). The exact
timing of this PHI2 signal is very important (and fragile), because it directly
translates into a hardware signal used by the various hardware cartridges.

Two more outputs serve the port: `dotclk` (the pixel enable of the VIC-II, a
pulse of one tick, which `main.vhd` turns into a square wave for the port) and
`ba`.

Details: [Hardware cartridges on the Expansion Port](expansion-port.md).

### PLA

The MiSTer C64 core architecture does not "literally" implement a PLA chip but
bundles the PLA together with the ROMs and other logic in a VHDL entity called
`fpga64_buslogic`. We bugfixed and enhanced `fpga64_buslogic` and
`fpga64_sid_iec` so that the simulated PLA behaves according to the logic
formulas of skoe's "The C64 PLA Dissected":

* In Ultimax mode a write to `$E000`-`$FFFF` selects ROMH, as on a real C64.
  The EasyFlash 1CR needs this.
* Outside of Ultimax mode a write to `$8000`-`$BFFF` never selects the
  cartridge.
* The ROM selects depend on AEC (who owns the bus), as in the real PLA.
* The RAM does not answer while the cartridge's ROML or ROMH is selected
  (`ramCE`).
* In Ultimax mode the areas that the PLA leaves unmapped (`$1000`-`$7FFF`,
  `$A000`-`$CFFF`) select neither the RAM nor ROMH. The new output `UMAXnomap`
  reports them, and `main.vhd` takes the byte from the cartridge. The IDE64
  needs this ([issue #176](https://github.com/MJoergen/C64MEGA65/issues/176)).

If a hardware cartridge "almost works", the bug is usually here.

Details: [PLA and memory map](pla.md).

### RAM under the CPU port

A 6510 does not drive the data bus when it writes its own port at
`$0000`/`$0001`, so the RAM cell underneath gets whatever the bus still holds
from the first half of the cycle: the byte that the VIC-II fetched. MiSTer
stores the CPU's byte. We store the VIC-II's byte (`ramDout` gets `lastVicDi`),
which is what programs check that refuse to run on an emulator
([issue #272](https://github.com/MJoergen/C64MEGA65/issues/272)). Pull request
241 of MiSTer has the same line.

Details: [PLA and memory map](pla.md).

### VIC-II

`video_vicII_656x.vhd` is MiSTer's master plus Videodr0me's "Fix 1"
(commit `10063c5` of his fork,
[issue #260](https://github.com/MJoergen/C64MEGA65/issues/260)): in NTSC the
sprite fetches and their BA windows sit in the cycles of a real 6567R8, and BA
also falls for a sprite 0 whose DMA starts at the second check. Videodr0me is
the upstream author of this file, so it stays identical to his version. If you
find something, report it to him instead of changing our copy.

The VIC-II can emulate three silicon variants (NMOS, HMOS, old HMOS), which
differ in how a write to a color register shows up within a cycle.
`fpga64_sid_iec.vhd` hard-codes `variant => "10"` (old HMOS), because that is
what the big regression run of paich64 used
([MiSTer issue #160](https://github.com/MiSTer-devel/C64_MiSTer/issues/160)).
There is no menu item for it on purpose
([issue #120](https://github.com/MJoergen/C64MEGA65/issues/120)).
`video_sync.vhd` ends the horizontal blank one pixel later and starts it one
pixel earlier (`dot_count` 107 and 489 instead of 106 and 490), from the same
work on MiSTer issue #160.

Details: [The VIC-II, PAL and NTSC](vic-ii.md).

### Turbo

MiSTer has the turbo modes C128 and Smart. We kept them and added rules for
what may run fast:

* Only accesses to RAM, the ROMs and the ROM of a simulated cartridge run fast
  (`cs_turbo_eligible_o` of `fpga64_buslogic.vhd`). I/O and hardware
  cartridges always get a 1 MHz cycle.
* A write to `$FF00` is never fast, because it is the trigger of the REU.
* A fast CPU access that has to wait for its 1 MHz cycle waits with R/W high
  at the Expansion Port (`cpu_deferred`), so that a hardware cartridge never
  sees a write that has not happened yet.
* Smart mode switches turbo off while there is traffic on the IEC bus; our
  detector is in `main.vhd` (`turbo_smart_iec_detector_proc`). Caps Lock
  switches to Smart 4x ([issue #261](https://github.com/MJoergen/C64MEGA65/issues/261)).

Details: [Turbo modes](turbo.md),
[issue #87](https://github.com/MJoergen/C64MEGA65/issues/87).

### DMA from cartridges

MiSTer's `fpga64_sid_iec` has a DMA interface for its REU (`dma_req`,
`dma_addr`, `dma_din`, `dma_dout`, `dma_we`). We use the same interface for
hardware cartridges that pull /DMA, such as genuine Commodore REUs, the
1541 Ultimate or the TeensyROM. For the MOS 8726 inside a genuine REU we added
the input `dma_grace`: after a served cartridge access it gives the CPU half of
up to three more cycles to the DMA master, in which a real C64 still answers
the bus although BA is already low
([issue #259](https://github.com/MJoergen/C64MEGA65/issues/259)).

Details: [Hardware cartridges on the Expansion Port](expansion-port.md),
section "DMA cartridges and the VIC-II".

### Simulated cartridges

On the MiSTer platform, the simulated cartridges (`*.crt`) are loaded into
SDRAM, and the C64 CPU executes code directly from there. On the MEGA65 the
HyperRAM is shared between the core and the framework (on R3 also with the
`ascal.vhd` VGA-to-HDMI converter). The HyperRAM can be busy for extended
periods of time. This leads to a latency of more than 500 ns, which is the half
clock cycle the C64 CPU has the bus; the worst case is around 1500 ns. So it
is not possible for the C64 CPU to execute code directly from the HyperRAM, in
the same way the MiSTer does.

Instead, we read the current ROM bank into a local BRAM cache. In all the
existing cartridge types, the switching of banks happens during a read or write
access to `$DExx` or `$DFxx`. If such a bank switching requires updating the
local BRAM cache, then the CPU is momentarily paused (using the DMA signal)
while the BRAM is filled: about 90 PHI2 cycles for the two 8 kB halves of an
EasyFlash bank. Some cartridges switch banks many times per frame, therefore
the cache holds 32 banks of each half.

While the above is not completely cycle accurate, in almost all cases the extra
delays caused by bank loading occur only during game initialization or when
changing levels. In practice, the player does not notice.

Another difference is that MiSTer decodes the file on the fly and only stores
the actual ROM bank contents in SDRAM. We store the complete CRT file
(including all headers) in HyperRAM and parse it there. MiSTer's `cartridge.v`
is not used: `CORE/vhdl/cartridge.vhd` replaces it with our own list of
cartridge types.

Details: [Simulated cartridges: from the .crt file to the C64](simulated-cartridges.md).

### Simulated REU

We use MiSTer's `reu.v`, but its memory is a region of 512 kB in the HyperRAM
instead of SDRAM, reached through `reu_mapper.vhd` and a small read-ahead cache
(`avm_cache`). The REU is always a 1750 with 512 kB (`reu_cfg` is `"01"`);
MiSTer also offers 2 MB and 16 MB. Changes in `reu.v`:

* The new output `ram_cs`, and the RAM address appears one clock earlier, so
  that `reu_mapper.vhd` can start the HyperRAM access in time.
* Writing one byte of an address or length register reloads the whole working
  register ([issue #180](https://github.com/MJoergen/C64MEGA65/issues/180), the
  same change as pull request 202 of MiSTer).

Details: [The simulated REU](simulated-reu.md).

### Disk drives

The drives are one instance of MiSTer's `iec_drive` with two drives
(`DRIVES => 2`), drive 8 and drive 9. MiSTer's ARM fills the drive buffers on
`clk_sys`; on the MEGA65 that is the QNICE clock, and QNICE works on the falling
edge. So the buffers became memories with two clocks (`dualport_2clk_ram` with
`FALLING_A`), and several signals got proper synchronizers. Other changes:

* The G64 engine (`c1541_direct_gcr`) is commented out because of its clock
  domain crossings. The core mounts `.d64` and `.d81`, no `.g64`.
* The 1581 works: its request logic for the SD card runs on `clk_sys` with
  toggle handshakes and a FIFO with two clocks, its Write Sector follows the
  real WD1772 ([issue #248](https://github.com/MJoergen/C64MEGA65/issues/248)),
  and its power LED is an output for the error blink of the drive LED
  ([issue #257](https://github.com/MJoergen/C64MEGA65/issues/257)).
* Vivado creates an undriven net where Quartus binds a signal that is declared
  after a `generate` block. In `fdc1772.v` this made the D81 fail with
  error 74; the shared signals are now declared above the block.
* The drive type latch (`dtype`) runs on the drive clock, and an unmount sets
  it back to 1541.

Details: [Disk drives and the IEC bus](drives.md).

### The internal 1581

The MEGA65's own floppy drive can be drive 8 or 9 as a 1581. MiSTer has
nothing like it. `iec_drive.sv` got the vector `physical_mode` (one bit per
drive) and a bundle of `phys_*` ports, and `fdc1772.v` got a physical mode
(`phys_mode`): Read Sector, Read Address, Write Sector and Write Track go to the
controller in `CORE/vhdl/physical_1581/` instead of to the disk image, and the
steps of the head are paced by the step rate of the command
([issue #90](https://github.com/MJoergen/C64MEGA65/issues/90),
[#244](https://github.com/MJoergen/C64MEGA65/issues/244),
[#257](https://github.com/MJoergen/C64MEGA65/issues/257)).

Details: [The 1581 Book](the-1581-book.md).

### Custom ROMs

On MiSTer the ARM loads custom ROMs. On the MEGA65 QNICE does it, so the custom
Kernal in `fpga64_buslogic.vhd` is a RAM with two clocks (`custom_kernal`), and
QNICE writes and reads it through the ports `c64rom_*`, which got their own
clock (`c64rom_clk_i`) and a read port. The input `bios` selects the
custom Kernal, the standard one, the one of the C64 Games System or the
Japanese one. The DOS ROMs of the drives are RAMs with two clocks as well
(`iecdrv_mem_rom`), preloaded with the standard DOS, and the Shell loads
JiffyDOS into them.

Details: [Disk drives and the IEC bus](drives.md).

### IEC: SRQ and the hardware port

On a real C64 the cassette read line and the SRQ line of the IEC bus share one
trace into the /FLAG pin of CIA 1. We do not emulate a datasette, so we route
the SRQ line of the MEGA65's IEC port to `cass_read`. IEC devices that use SRQ,
such as Meatloaf, then work
([issue #219](https://github.com/MJoergen/C64MEGA65/issues/219)). The lines of
the hardware IEC port are ANDed into the bus between the C64 and the simulated
drives in `main.vhd`.

Details: [Disk drives and the IEC bus](drives.md).

### CPU

The T65 got lower-case port names, and `DI` and `DO` became `din` and `dout`.
Reason: Vivado cannot bind upper-case VHDL ports from SystemVerilog, and `do`
is a keyword there. The interrupt logic is the one of gyurco's T65
(mist-devel). `NMI_ack` comes late enough that a simulated freezer cartridge
can switch to Ultimax mode
([issue #217](https://github.com/MJoergen/C64MEGA65/issues/217)), and the
BRK/NMI hijack of a real 6502 still works, which the IDE64 may depend on.

`cpu_6510.vhd` resets the input value of its I/O port to `"00111111"`, so that
the two bits that a 6510 does not have read as 0 and `$01` reads `$37` after
the Kernal has set up the port, as on a real C64. MiSTer has the same fix
(pull request #132 there).

### CIA and SID

`mos6526.v` has three fixes that we took over from MiSTer by hand: the outputs
`pa_oe` and `pb_oe` (CIA 2 port B), timers that reset to `$FFFF` (Arctic
Shipwreck) and an interrupt flag that wins over its clear (Arkanoid). The SID
got one fix from MiSTer (a non-blocking assignment in `sid_envelope.sv`) and
some changes for Vivado. We do not use MiSTer's custom SID filters:
`sid_filter` is `"11"` and `sid_cfg` is `"0000"`.

Details: [Audio](audio.md).

### RAM at power-on

The C64 RAM is not part of the MiSTer core in either port: MiSTer keeps it in
SDRAM, we keep it in a block RAM in `mega65.vhd`. MiSTer can clear it on reset
with blocks of `$00` and `$FF`. We load the power-on pattern of VICE
(`CORE/ram_init.hex`, made by `ram_init.py`) at configuration time, because the
game Q-Bert failed with a RAM that is all zeros
([discussion on CSDb](https://csdb.dk/forums/?roomid=11&topicid=116800&showallposts=1)).

### ROM files

Quartus reads `.mif` files through an attribute, Vivado does not. `dprom.vhd`
reads the ROM images with VHDL `textio` from `.mif.hex` files (`read_romfile`),
which `rtl/roms/convert_mif_to_hex.sh` makes from the originals. The drive ROMs
in `iec_drive/` are converted the same way.

### Changes for Vivado only

Many small edits make the Verilog files acceptable for Vivado without changing
what they do: `output reg`, names for `always` blocks, declarations before use.
`iecdrv_via6522.vhd` works around a bug of Vivado with aliases.

## What we do not use

The MEGA65 has no ARM, no SDRAM on R3 and its own video and audio path, so a big
part of the MiSTer core stays outside of the build:

| File or folder | What it is in MiSTer | Why we do not need it |
|---|---|---|
| `c64.sv` | the top of the MiSTer core | `main.vhd` and `mega65.vhd` take its place |
| `sys/` | MiSTer's framework: scaler, OSD, HPS interface | M2M does this |
| `rtl/sdram.v` | SDRAM controller | RAM in block RAM, REU and cartridges in HyperRAM |
| `rtl/pll.vhd`, `rtl/pll.v`, `rtl/pll/` | clocks | `CORE/vhdl/clk.vhd` |
| `rtl/fpga64_keyboard.vhd` | PS/2 keyboard | `CORE/vhdl/keyboard.vhd` |
| `rtl/cartridge.v` | simulated cartridges | `CORE/vhdl/cartridge.vhd` |
| `rtl/c1351.v` | USB or PS/2 mouse as a 1351 | a real 1351 at the joystick port; Amiga mice in M2M |
| `rtl/c1530.vhd` | datasette | no tape support |
| `rtl/opl3/` | Sound Expander (OPL2) | not supported |
| `rtl/iec_drive/c1541_direct_gcr.sv` | G64 images | not supported |
| `dol_C64.mif.hex`, `c1541_dolphin.mif.hex` | DolphinDOS | no parallel cable |

## MiSTer features that the core does not have

| Feature | State in our core |
|---|---|
| Tape: datasette, `.tap` files, tape sound | not supported; the cassette port only carries the GEOS real-time clock |
| `.g64` and `.t64` images | not supported |
| Loading `.reu` files | not supported |
| REU with 2 MB or 16 MB | only 512 kB |
| GeoRAM | not supported as a simulated cartridge |
| Sound Expander (OPL2), DigiMax | not supported |
| Custom SID filters | not supported |
| 1541 parallel cable (DolphinDOS) | not supported (`PARPORT => 0`) |
| User port: RS232, UP9600, UART | not supported: the inputs of the user port are tied high |
| Fire 2 and 3 of a USB pad on the pot lines | not needed: the pot lines are the real pins of the joystick ports |
| "Release Keys on Reset", "Clear RAM on Reset", "Reset & Run PRG", "Pause When OSD is Open" | not in our menu; a `.prg` loaded from the menu always runs by itself |
| Selection of the VIC-II variant | hard-coded, see [VIC-II](#vic-ii) |

Some things work the other way round: real devices in the MEGA65's ports
replace simulated ones (the Expansion Port, the IEC port, the joystick ports
with paddles and mice).

## Taking over changes from upstream

The fork tracks MiSTer in two steps. `master` follows MiSTer's master with
merges. `develop` does not: upstream fixes are ported to it one by one, by
hand, and the commit message names the upstream commit, for example
"Merged MiSTer's commit https://github.com/MiSTer-devel/C64_MiSTer/commit/711dffb...".
A plain merge of `master` into `develop` would bring conflicts in every file
that we changed.

Before you hunt for a bug in the MiSTer part, look at what MiSTer changed in the
file since we left (fetch MiSTer as in step 1 below):
`git log --oneline 189d354..upstream/master -- rtl/<file>`. Compare it with
`git log origin/develop -- rtl/<file>`, where our ports name the upstream
commit. The fix may already exist.

To take over a change:

1. In the submodule, add MiSTer as the remote `upstream`
   (`git remote add upstream https://github.com/MiSTer-devel/C64_MiSTer`), fetch
   it and bring `master` up to date.
2. `git checkout develop` (the submodule is checked out as a bare commit) and
   port the change: `git cherry-pick` if it applies, by hand if not. Name the
   upstream commit in the message.
3. Check that the file still has all of our changes (the header blocks of
   `fpga64_sid_iec.vhd` and `fpga64_buslogic.vhd` list them, and
   `git diff 189d354 HEAD -- <file>` shows them).
4. Run the benches of the subject ([Testing without hardware](testing.md)). For
   the VIC-II, `CORE/vhdl/test/tb_vic_timing/run.sh diff <file>` compares a new
   file with ours clock by clock.
5. Commit and push in the submodule, then commit the new submodule pointer in
   C64MEGA65. The branch `C64MEGA65` follows at the next release.

Special cases:

* `video_vicII_656x.vhd` must stay identical to Videodr0me's file. Take his new
  versions as they are, or MiSTer's once it has merged his fixes.
* Our changes in `rtl/iec_drive/` are large (the 1581 and the internal drive).
  An upstream change there needs a careful port and the drive benches.
* Fixes of ours that MiSTer could use (the PLA, the RAM under the CPU port) can
  go upstream as pull requests.
