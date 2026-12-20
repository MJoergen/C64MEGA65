# Architecture: a map of the core

This is the chapter to read first. It shows how the C64 core for the MEGA65 is
put together: which parts simulate which chips, how the layers of the design
talk to each other, where the files are, which clocks and memories there are,
and which rules you have to know before you change anything. The other
chapters go deep into one subject each; the [last section](#where-to-read-next)
says which one to open.

You should know VHDL and have an idea of what a C64 is. You do not need to know
the MiSTer platform or the MEGA65 framework M2M: this chapter explains both as
far as you need them.

## Contents

* [What the core simulates](#what-the-core-simulates)
* [The layers](#the-layers)
* [What travels between the layers](#what-travels-between-the-layers)
* [Repository layout](#repository-layout)
* [Clock domains](#clock-domains)
* [QNICE devices](#qnice-devices)
* [Memory](#memory)
* [The four boards](#the-four-boards)
* [Our copy of M2M](#our-copy-of-m2m)
* [The two submodules](#the-two-submodules)
* [Rules you have to know](#rules-you-have-to-know)
* [Where to read next](#where-to-read-next)

## What the core simulates

The core is a Commodore 64, PAL or NTSC, with the peripherals that people
plugged into a C64. The C64 itself comes from the
[MiSTer C64 core](https://github.com/MiSTer-devel/C64_MiSTer), which goes back
to Peter Wendrich's FPGA64. We keep it in the submodule
`CORE/C64_MiSTerMEGA65` and changed it where the MEGA65 needed it
([What we changed in the MiSTer core](mister-core.md)). Everything around it was
written for the MEGA65.

| Part | What it is | Comes from | Where |
|---|---|---|---|
| CPU | 6510 (the T65 core plus the I/O port at `$0000`/`$0001`) | MiSTer | `rtl/cpu_6510.vhd`, `rtl/t65/` |
| Video | VIC-II 6569 (PAL) or 6567R8 (NTSC) | MiSTer, with Videodr0me's "Fix 1" | `rtl/video_vicII_656x.vhd` |
| Sound | two SIDs, 6581 or 8580 each, second SID at a selectable address | MiSTer | `rtl/sid/` |
| I/O | CIA 1 and CIA 2, 6526 or 8521 | MiSTer | `rtl/mos6526.v` |
| PLA, ROMs | address decoder, BASIC, character ROM, Kernal (standard, GS, Japanese, custom) | MiSTer, PLA fixed by us | `rtl/fpga64_buslogic.vhd` |
| RAM | 64 kB, filled with the power-on pattern of VICE | us | `CORE/vhdl/mega65.vhd`, `CORE/ram_init.hex` |
| Keyboard | MEGA65 keyboard as the C64 key matrix at CIA 1 | us | `CORE/vhdl/keyboard.vhd` |
| Joystick ports | joysticks, paddles, 1351 and Amiga mice, both directions | us (in M2M) | `M2M/vhdl/debouncer.vhd`, `amiga_mouse.vhd` |
| Disk drives | drive 8 and 9, each a 1541 (`.d64`) or a 1581 (`.d81`) | MiSTer, with our 1581 fixes | `rtl/iec_drive/` |
| Internal 1581 | the MEGA65's 3.5" floppy drive as a 1581 | us | `CORE/vhdl/physical_1581/` |
| IEC port | real drives and printers at the MEGA65's serial port | us | `CORE/vhdl/main.vhd` |
| Hardware cartridges | the MEGA65's Expansion Port, including DMA cartridges | us | `CORE/vhdl/main.vhd` |
| Simulated cartridges | `.crt` files from the SD card | us (`cartridge.vhd` replaces MiSTer's `cartridge.v`) | `CORE/vhdl/sw_cartridge_wrapper.vhd` and friends |
| Simulated REU | Commodore 1750 with 512 kB | MiSTer's `reu.v`, memory path by us | `rtl/reu.v`, `CORE/vhdl/reu_mapper.vhd` |
| RR-Net | Ethernet cartridge, CS8900A | us | `CORE/vhdl/rrnet.vhd` |
| Real-time clock | PCF8583 at the cassette port, for GEOS | MiSTer | `rtl/rtcF83.sv` |

(`rtl/` is `CORE/C64_MiSTerMEGA65/rtl/`.)

The whole C64 runs from one clock of about 32 MHz, the **core clock**. The
C64's 1 MHz is made with clock enables: one C64 cycle is 32 ticks of the core
clock, the first half belongs to the VIC-II, the second half to the CPU. The
pixel clock enable of the video output is a quarter of the core clock. There
are four core clocks (PAL and NTSC, each with a slightly different twin for
HDMI); [Clocks and resets](clocks-and-resets.md) explains why.

## The layers

The design is a set of nested boxes. The outer boxes know the board, the inner
boxes know the C64:

```
M2M/vhdl/top_mega65-r6.vhd        board top, one per board revision (R3, R4, R5, R6)
 |
 +-- framework.vhd  (M2M)         QNICE CPU running the Shell firmware: menu, file
 |                                browser, SD cards and FAT32; keyboard scanner,
 |                                joystick ports and paddles, reset manager,
 |                                HyperRAM controller, SDRAM controller (R4 to R6),
 |                                av_pipeline: ascal scaler (HDMI) and analog path (VGA),
 |                                audio output, Ethernet, RTC
 |
 +-- MEGA65_Core = CORE/vhdl/mega65.vhd
      |  clk.vhd                  the four core clocks and their glitch-free multiplexer
      |  C64 RAM                  64 kB block RAM, second port for QNICE
      |  QNICE device decoder     the core devices 0x0100 to 0x010B
      |  sw_cartridge_wrapper     .crt files: parser, bank cache, cartridge RAM
      |  mount_buf_wrapper (2x)   the disk images of drive 8 and 9 in HyperRAM
      |  prg_loader               .prg files straight into the C64 RAM
      |  avm_arbit_general        HyperRAM arbiter of the core
      |  menu decoding            C_MENU_* bits into settings, flicker-free servo
      |
      +-- main.vhd                everything that runs on the core clock
           |  keyboard.vhd        MEGA65 keys into CIA 1, joystick lines
           |  cartridge port      hardware cartridges, DMA, cpu_data_in_proc
           |  cartridge.vhd       bank switching of simulated cartridges
           |  reu, reu_mapper     simulated REU and its way to the HyperRAM
           |  rrnet.vhd           simulated RR-Net
           |  vdrives.vhd (M2M)   MiSTer's mount interface, served by the Shell
           |  iec_drive           simulated 1541 and 1581 (MiSTer)
           |  physical_1581/      the internal floppy drive as a 1581
           |  rtcF83              real-time clock for GEOS (MiSTer)
           |  audio processing, video clock enable, reset logic
           |
           +-- fpga64_sid_iec.vhd the C64 itself (MiSTer): 6510, VIC-II, two SIDs,
                                  two CIAs, PLA and ROMs, color RAM
```

The board top instantiates `framework.vhd` and `MEGA65_Core` side by side and
wires them together. The entity `MEGA65_Core` is the contract between the two
halves: its ports are grouped by clock domain (QNICE, HyperRAM, video, core),
and nearly all of them belong to one of the interfaces of the next section.

The split has a history. M2M was a framework for porting MiSTer cores, so
`CORE/` was meant to know the C64 and nothing about the board, and `M2M/` to
know the board and nothing about the C64. Today both halves are our code (see
[Our copy of M2M](#our-copy-of-m2m)), and we cross the line when that gives the
better solution: the joystick ports in `M2M/vhdl/debouncer.vhd`, for example,
know that a C64 pulls its joystick lines low.

`mega65.vhd` is mostly glue. It decodes the menu, instantiates the clock
generator, the C64 RAM and the loaders, and connects QNICE to the memories of
the core. `main.vhd` contains everything that needs the C64's timing, and the
C64 itself is one instance inside it.

## What travels between the layers

A handful of interfaces carry nearly all of the traffic.

```
     framework.vhd                                           MEGA65_Core
  +-----------------+                                  +---------------------+
  | QNICE + Shell   |--- menu state, 512 bits -------->| C_MENU_* decoding   |
  |                 |--- device bus: id, address ----->| core devices        |
  |                 |<-- data, wait -------------------|                     |
  | keyboard scan   |--- key number, pressed --------->| keyboard.vhd        |
  | joystick ports  |<-- lines in both directions ---->| CIA 1               |
  | reset manager   |--- core reset, full reset ------>| reset logic         |
  |                 |<-- unsaved disk data ------------| prevent_reset       |
  | av_pipeline     |<-- RGB, syncs, blanks, ce -------| VIC-II output       |
  |                 |--- hr_high, hr_low ------------->| core clock select   |
  | audio output    |<-- 16 bit left and right --------| SIDs, mixer         |
  | HyperRAM ctrl   |<-- Avalon bus: address, burst ---| core arbiter        |
  +-----------------+                                  +---------------------+
```

**The menu state.** Every line of the on-screen menu owns one bit of a 512-bit
vector. The Shell keeps it in 32 registers of 16 bits (`M2M$CFM_ADDR` selects
the register, `M2M$CFM_DATA` holds it), the framework hands it to the core as
`qnice_osm_control_i` in the QNICE clock domain and as `main_osm_control_i` in
the core clock domain, and `mega65.vhd` turns the bits into settings with the
`C_MENU_*` constants. Example: the user selects "8580" in the SID submenu. That
line has the flat index 109, so the Shell sets bit 13 of register 6
(6 x 16 + 13 = 109). In `mega65.vhd`,
`main_osm_control_i(C_MENU_MONO_8580)` turns `sid_setup` into `"11"`, which
reaches the SIDs in `fpga64_sid_iec.vhd` through `c64_sid_ver_i` of `main.vhd`.
Settings that act outside of the core clock domain, such as the HDMI mode, are
decoded from `qnice_osm_control_i`. The menu itself is defined in
`CORE/vhdl/config.vhd`; [The on-screen menu](menu.md) has the details.

**The QNICE device bus.** QNICE reaches every memory and register of the core
through a window of 4096 words at `0x7000` in its own address space. Register
`0xFFF4` (`M2M$RAMROM_DEV`) selects a device, register `0xFFF5`
(`M2M$RAMROM_4KWIN`) a 4k window inside it, and the core sees a 16-bit device
id plus a 28-bit address (window times 4096 plus offset). Example: to write
`$41` into the C64 RAM at `$C000`, the Shell selects device `0x0100`
(`C_DEV_C64_RAM`), window 12 and writes to `0x7000`. `core_specific_devices` in
`mega65.vhd` sees device `0x0100` with the address `0x000C000` and writes the
second port of the C64 RAM. A device that needs more time answers with
`qnice_dev_wait_o`. The list of devices is in [QNICE devices](#qnice-devices).

**The Avalon bus to the HyperRAM.** Everything that keeps data in the HyperRAM
talks the Avalon memory-mapped protocol: 16-bit words, word addresses, bursts
(`burstcount`), `waitrequest` and `readdatavalid`. The simulated REU, the
simulated cartridges and the disk images of the two drives meet in the core's
arbiter in `mega65.vhd` and leave the core as `hr_core_*`. See
[Memory](#memory).

**The C64's own buses.** Inside `main.vhd` the MiSTer core talks to the rest of
the world through three groups of ports: the RAM bus (`ramaddr`, `ramdin`,
`ramdout`, `ramwe`), the cartridge port signals (`roml`, `romh`, `ioe`, `iof`,
`game`, `exrom`, `io_rom`, `io_ext`, `io_data`, `ba`, `phi2`, `dotclk`) and a DMA
interface (`dma_req`, `dma_addr`, `dma_dout`, `dma_din`, `dma_we`). The process
`cpu_data_in_proc` in `main.vhd` decides which byte the CPU reads: the RAM, the
bank cache of a simulated cartridge, a hardware cartridge, the ROM of the
RR-Net MK3, or the `$00` that hides a cartridge during a hard reset. Reading it
is the fastest way to understand how cartridges work in this core; see
[Hardware cartridges on the Expansion Port](expansion-port.md) and
[Simulated cartridges](simulated-cartridges.md).

**Video and audio.** The core delivers RGB with 8 bits per color, syncs, blanks
and a pixel clock enable (`video_ce_o`) on the core clock, and signed 16-bit
audio. The framework scales the picture for HDMI and VGA and puts the sound on
HDMI and the 3.5 mm jack. In the other direction `hr_high_i` and `hr_low_i`
tell the core whether its picture runs ahead of the HDMI picture or behind it;
the process that drives `hr_core_speed` in `mega65.vhd` switches the core clock
between the original clock and its flicker-free twin
([HDMI frame rates](hdmi-frame-sync.md)).

**The mount interface of the drives.** The simulated drives of MiSTer expect
an ARM processor that reads disk images from an SD card. They ask for a block
with `sd_lba`, `sd_rd` or `sd_wr` and get the bytes through `sd_buff_*`.
`M2M/vhdl/vdrives.vhd` offers this interface to `iec_drive` and turns it into
registers of the device `0x0101` (`C_DEV_C64_VDRIVES`), which the Shell polls:
it copies the sectors between the mount buffer in HyperRAM and the drive. See
[Disk drives and the IEC bus](drives.md).

**Resets.** The framework delivers two resets: the short press of the reset
button resets the core, a press of 1.5 s or more (`M2M_RST_TRIGGER` in
`reset_manager.vhd`) resets everything. While a simulated drive holds unsaved
data, the reset manager ignores a short press (`prevent_reset_o` of `main.vhd`).
The Shell can reset the C64 as well (`M2M$CSR_RESET`). `main.vhd` turns all of
them into a soft and a hard reset of the C64 and protects them against data
loss; see
[Rules you have to know](#rules-you-have-to-know) and
[Clocks and resets](clocks-and-resets.md).

## Repository layout

```
README.md, FAQ.md, VERSIONS.md, ROADMAP.md     for users
AGENTS.md                                       brief for coding agents
make_release.py                                 builds the .cor files of a release
CORE/                                           the C64 core
  CORE-R3.xpr .. CORE-R6.xpr                    Vivado projects, one per board
  CORE.xdc                                      timing constraints of the core
  build_all.sh, build_bitstream.tcl,            command line builds, re-roll,
  reroll_bitstream.tcl, signoff_gates.tcl       sign-off checks
  release.toml, release_hooks.py                rules for make_release.py
  ram_init.py, ram_init.hex                     power-on pattern of the C64 RAM
  rn-mk3.bin, rn-mk3.bin.hex                    standard ROM of the RR-Net MK3
  vhdl/                                         our VHDL (see below)
  vhdl/test/                                    test benches, one folder each
  m2m-rom/                                      firmware of the core: callbacks of
                                                the Shell, make_rom.sh
  C64_MiSTerMEGA65/                             submodule: the MiSTer C64 core
M2M/                                            our copy of the MiSTer2MEGA65 template
  vhdl/                                         framework, board tops, video, memory,
                                                controllers, QNICE wrapper
  rom/                                          the Shell (QNICE assembler)
  rom/tests/                                    tests of the firmware
  tools/                                        config file, string ROM, helpers
  MEGA65-R3.xdc .. MEGA65-R6.xdc, common.xdc    pins and timing of the boards
  QNICE/                                        submodule: QNICE-FPGA
doc/                                            user pages and this documentation
tests/                                          test programs for the hardware, test
                                                logs of the releases
bin/                                            old releases
```

The files of `CORE/vhdl/`:

| File | What it does |
|---|---|
| `mega65.vhd` | Entity `MEGA65_Core`: menu decoding, clocks, C64 RAM, QNICE devices, loaders, HyperRAM arbiter |
| `main.vhd` | Everything on the core clock: the MiSTer core, keyboard, cartridge port, REU, drives, audio, resets |
| `clk.vhd` | Four MMCMs for the core clocks and the `BUFGCTRL` tree that selects one |
| `config.vhd` | The menu, the help pages, the welcome screen, `CORE_VERSION` |
| `globals.vhd` | Clock speeds, device ids, HyperRAM map, virtual drives, ROMs that the Shell loads |
| `keyboard.vhd` | MEGA65 keyboard to the C64 key matrix, joystick lines into CIA 1 |
| `prg_loader.vhd` | Writes a `.prg` file into the C64 RAM and starts it |
| `sw_cartridge_wrapper.vhd`, `sw_cartridge_csr.vhd`, `crt_loader.vhd`, `crt_parser.vhd`, `crt_cacher.vhd` | Simulated cartridges: from the `.crt` file in HyperRAM to the bank cache in block RAM |
| `cartridge.vhd` | Bank switching of the simulated cartridge types |
| `cartridge_heuristics.vhd` | Detects an EasyFlash 3 on boards that cannot sense the cartridge's /RESET |
| `reu_mapper.vhd` | Connects MiSTer's REU to the HyperRAM |
| `rrnet.vhd` | The simulated RR-Net |
| `mount_buf_wrapper.vhd` | Window of QNICE into the disk image of one drive in HyperRAM |
| `c1581_error_led.vhd` | Turns the error blink of a 1581 into the drive LED |
| `video_filters.vhd`, `video_filters.rom` | Three HDMI filter sets of the core, kept in block RAM instead of the Shell ROM |
| `physical_1581/` | The internal floppy drive as a 1581 |

## Clock domains

| Clock | Frequency | Made by | Used by |
|---|---|---|---|
| `clk_i` | 100 MHz | crystal of the board | reset manager, input of all MMCMs |
| core clock: `main_clk_o` in `mega65.vhd`, `main_clk` in the board top and `CORE.xdc`, `clk_main_i` in `main.vhd`, `clk32` in the MiSTer core | PAL 31.528 MHz (flicker-free 31.449 MHz), NTSC 32.727 MHz (flicker-free 32.790 MHz) | `CORE/vhdl/clk.vhd` | the C64, the simulated drives, all of `main.vhd`, keyboard and joystick ports, the video output of the core (`video_clk_o` is the core clock) |
| `qnice_clk` | 50 MHz | `M2M/vhdl/clk_m2m.vhd` | QNICE and the Shell, all QNICE devices, the buffers of the simulated drives (`clk_sys` of `iec_drive`), the controller of the internal 1581, paddle measurement |
| `hr_clk` | 100 MHz | `clk_m2m.vhd` | HyperRAM controller, all arbiters, SDRAM controller (R4 to R6), the memory side of ascal and of the `.crt` loader, `hr_core_speed` |
| `hdmi_clk` (and `tmds_clk`, five times faster) | 25.2 to 74.44 MHz, depends on the HDMI mode | `M2M/vhdl/controllers/HDMI/video_out_clock.vhd`, reconfigured at run time | output side of ascal, HDMI genlock, HDMI encoder |
| `audio_clk` | 12.288 MHz | `clk_m2m.vhd` | audio output |
| `eth_clk` | 50 MHz | `clk_m2m.vhd` | Ethernet PHY |

Signals cross between these domains in four ways:

* **One bit, one synchronizer.** The menu state, the control register of the
  Shell and the RTC cross from QNICE to the core in one `xpm_cdc_array_single`
  of 839 bits (`i_qnice2main` in `framework.vhd`). The Shell changes the bits
  of a radio group one at a time, and every bit is synchronized on its own. So
  every decoder of a radio group, in both clock domains, sees moments with no
  bit or with two bits set and has to live with that: the volume and the
  stereo mix in `mega65.vhd` hold their value while no bit is set.
* **Whole words that change rarely** cross with `cdc_stable`, which takes a
  new value only when two samples in a row agree: audio samples, the paddle
  values, the flicker-free switch and the PAL/NTSC bit (to `hr_clk`).
* **Avalon traffic** crosses with `avm_fifo` (QNICE to HyperRAM, core to
  HyperRAM).
* **Memories with two clocks.** The C64 RAM, the custom Kernal, the drive ROMs
  and the ROM of the RR-Net MK3 have one port on the core clock and one on the
  QNICE clock. The drive buffers in `iec_drive` work the same way, with
  synchronizers that we added to the MiSTer code between the two halves.

`CORE.xdc` declares the QNICE clock and the core clock a false path in both
directions, so Vivado checks none of the paths between them. A signal that
crosses without one of these four ways passes every timing report and fails
on the hardware now and then.

The core clock is timed only once, at its fastest frequency (NTSC
flicker-free). [Clocks and resets](clocks-and-resets.md) explains the clocks,
the crossings and the resets in detail.

## QNICE devices

Device ids below `0x0100` belong to the framework and are decoded in
`qnice_ramrom_devices` of `M2M/vhdl/qnice_wrapper.vhd`. The others belong to the
core: `globals.vhd` defines them and `core_specific_devices` in `mega65.vhd`
decodes them.

| Id | Name | What it is |
|---|---|---|
| `0x0000` | `M2M$VRAM_DATA` | characters of the on-screen menu |
| `0x0001` | `M2M$VRAM_ATTR` | colors of the on-screen menu |
| `0x0002` | `M2M$CONFIG` | the data of `config.vhd`: menu, help pages, settings of the Shell |
| `0x0003` | `M2M$ASCAL_PPHASE` | coefficients of the HDMI filter (write only) |
| `0x0004` | `M2M$HYPERRAM` | the HyperRAM, word by word (the C64 core does not use it) |
| `0x0005` | `C_DEV_I2C` | I2C devices of the board |
| `0x0006` | `C_DEV_RTC` | the real-time clock of the board |
| `0x0007` | `M2M$STRROM` | the string ROM of the firmware |
| `0x00FF` | `M2M$SYS_INFO` | read-only facts: drives, ROMs, video timing, board name |
| `0x0100` | `C_DEV_C64_RAM` | the 64 kB of the C64 |
| `0x0101` | `C_DEV_C64_VDRIVES` | `vdrives.vhd`: registers of the mount interface |
| `0x0102` | `C_DEV_C64_MOUNT` | disk image of drive 8 (in HyperRAM) |
| `0x0103` | `C_DEV_C64_CRT` | `.crt` loader: control registers and the file (in HyperRAM) |
| `0x0104` | `C_DEV_C64_PRG` | `.prg` loader |
| `0x0105` | `C_DEV_C64_KERNAL_C64` | custom Kernal (JiffyDOS) |
| `0x0106` | `C_DEV_C64_KERNAL_C1541` | custom DOS of the simulated 1541 |
| `0x0107` | `C_DEV_C64_KERNAL_C1581` | custom DOS of the simulated 1581 |
| `0x0108` | `C_DEV_C64_PHYS1581` | diagnostic registers of the internal 1581 |
| `0x0109` | `C_DEV_C64_MOUNT2` | disk image of drive 9 (in HyperRAM) |
| `0x010A` | `C_DEV_C64_VFILTERS` | HDMI filter coefficients of the core (read only) |
| `0x010B` | `C_DEV_C64_RRNET_MK3` | ROM of the RR-Net MK3 |

Two devices share the C64 RAM: `0x0100` gives QNICE direct access, `0x0104`
puts the `.prg` loader in front of it. At start-up the Shell fills the ROM
devices `0x0105`, `0x0106`, `0x0107` and `0x010B` from the files that
`globals.vhd` names (`/c64/jd-c64.bin`, `/c64/jd-c1541.bin`,
`/c64/jd-c1581.bin`, `/c64/rn-mk3.bin`); all of them are optional. The 1541
and the 1581 DOS share one address bus into `iec_drive`, and bit 15 selects the
drive type.

Devices without wait states (RAM, ROMs, filters, diagnostics) have to answer
within half a QNICE clock cycle, because QNICE reads and writes on the falling
edge of its clock (see [Rules you have to know](#rules-you-have-to-know)).
Devices behind the HyperRAM (`0x0102`, `0x0103`, `0x0109`) and the `.prg` loader
use `qnice_dev_wait_o`.

## Memory

### Block RAM

The C64 RAM is a block RAM of 64 kB in `mega65.vhd` (`c64_ram`). Port A belongs
to the C64 and works on the rising edge of the core clock, port B belongs to
QNICE and works on the falling edge of the QNICE clock. At power-on it holds the
pattern that VICE uses (`CORE/ram_init.hex`, made by `ram_init.py`), because
some programs depend on it: Q-Bert does not start when the RAM is all zeros.

The other big users of block RAM are the bank cache of the simulated
cartridges (32 banks of 8 kB for ROML and as many for ROMH, two times 64
RAMB36), the ROMs inside the MiSTer core, the buffers of the drives and the
video RAM of the on-screen menu.

### HyperRAM

Every board has 8 MB of HyperRAM. The map is the same on all boards and lives
in `globals.vhd`, in units of 8 kB:

```
 byte address   unit       size     constant           used by
 0x000000      0x000      3 MB     C_HMAP_M2M          ascal frame buffer (R3 only, 2 MB)
 0x300000      0x180      2.9 MB   C_HMAP_CRT          .crt file of the simulated cartridge
 0x5E8000      0x2F4      8 kB     C_HMAP_CRT_GUARD    guard
 0x5EA000      0x2F5      800 kB   C_HMAP_VD0          disk image of drive 8 (one D81)
 0x6B2000      0x359      8 kB     C_HMAP_VD0_GUARD    guard
 0x6B4000      0x35A      800 kB   C_HMAP_VD1          disk image of drive 9 (one D81)
 0x77C000      0x3BE      8 kB     C_HMAP_VD1_GUARD    guard
 0x77E000      0x3BF      512 kB   C_HMAP_REU          memory of the simulated REU
 0x7FE000      0x3FF      8 kB     C_HMAP_REU_GUARD    guard
 0x800000      0x400               C_HMAP_SIZE         end
```

The size of the cartridge region is the largest `.crt` file the core accepts:
`C_CRT_MAX_SIZE` (3,047,424 bytes) is computed from the map, `make_rom.sh`
exports it to the firmware, and `PREP_LOAD_IMAGE` in
`CORE/m2m-rom/m2m-rom.asm` rejects larger files. An assertion in `mega65.vhd`
stops the synthesis if the frame buffer of ascal ever grows beyond the M2M
region.

Every region except the M2M region (which has 1 MB to spare) is followed by a
guard of 8 kB that nobody uses. The guard above the REU came with
[issue #214](https://github.com/MJoergen/C64MEGA65/issues/214): a program may
use the last byte of the REU (the Final Cartridge III freezer does). Our
explanation is that the REU path then reads and writes a few words beyond it,
because `avm_cache` fetches 8 words at once and the HyperRAM controller turns a
write of one word into a burst of two (`G_ERRATA_ISSI_D_FIX`). Without the
guard these words would wrap around to address 0. This is not proven, and
[issue #218](https://github.com/MJoergen/C64MEGA65/issues/218) is still open.
Until it is answered, every region keeps its guard.

### SDRAM

The boards R4, R5 and R6 have SDRAM as well. Only ascal uses it, for its frame
buffer: on these boards the HDMI scaler does not compete with the C64 for the
HyperRAM. R3 has no SDRAM, so there the frame buffer is in the first 2 MB of
the HyperRAM. The C64 does not need to know: the map is the same everywhere,
and on R4 to R6 the M2M region stays empty.

### Who gets the HyperRAM

The HyperRAM has one controller and many users. Arbiters decide who gets the
next burst. Each `avm_arbit` decides between two masters in round-robin
fashion: when one of them has finished a transaction, the other one gets its
turn. `avm_arbit_general` builds a tree of such pairs for three or four
masters.

On R3:

```
 CORE (mega65.vhd)                                       M2M (framework.vhd)

 reu.v -> reu_mapper -> avm_cache -> avm_fifo ---+
         (core clock)                 (to hr_clk)|
                                                 |  +---------+
 QNICE -> sw_cartridge_wrapper (.crt) -----------+->| core    |
                                                 |  | arbiter |--+
 QNICE -> mount_buf_wrapper (drive 8) -----------+  | 4 to 1  |  |   +---------+
                                                 |  +---------+  +-->|         |
 QNICE -> mount_buf_wrapper (drive 9) -----------+                   | arbiter |--> HyperRAM
                                                                     | 3 to 1  |
 QNICE (device 0x0004) -> avm_fifo --------------------------------->|         |
 ascal (HDMI frame buffer) ----------------------------------------->|         |
                                                                     +---------+
```

On R4, R5 and R6:

```
 CORE (mega65.vhd)                                       M2M (framework.vhd)

 REU, .crt, drive 8, drive 9 --> core arbiter 4 to 1 --+
                                                       |   +---------+
                                                       +-->| arbiter |--> HyperRAM
 QNICE (device 0x0004) -> avm_fifo ----------------------->| 2 to 1  |
                                                           +---------+
 ascal (HDMI frame buffer) ------------------------------------------------> SDRAM
```

In the core arbiter the REU and the `.crt` loader form one pair and the two
mount buffers the other one. The mount buffers move data only while the Shell
mounts, reads or saves a disk, so they hardly ever compete with the REU. In the
3-to-1 arbiter of R3 the core and the framework's QNICE form a pair, and ascal
gets every second turn while it wants the memory: on R3 the C64 waits longer
for the HyperRAM than on the newer boards.

Inside `sw_cartridge_wrapper` there are two more arbiters: one between QNICE,
which writes the `.crt` file into the HyperRAM, and the loader, and one inside
the loader between the parser and the bank cache (`crt_loader.vhd`).

Why the simulated cartridges need a bank cache in block RAM at all, although the
whole file is in the HyperRAM: the C64 reads a ROM byte within half a cycle,
about 500 ns, and the HyperRAM can be busy for much longer than that.
[Simulated cartridges](simulated-cartridges.md) tells the story; the REU path
is in [The simulated REU](simulated-reu.md).

## The four boards

| | R3, R3A | R4 | R5, R6 |
|---|---|---|---|
| SDRAM | no | yes | yes |
| HDMI frame buffer | HyperRAM | SDRAM | SDRAM |
| Reset button | through the MAX10 (`max10.vhdl`) | `reset_button_i` | `reset_button_i` |
| Audio jack | PDM from `pcm_to_pdm.vhdl` | DAC (`audio.vhd`) | DAC (`audio.vhd`) |
| Joystick lines driven by the C64 | no drivers | open-drain drivers | open-drain drivers |
| Cartridge /RESET, /GAME, /EXROM, /NMI, /IRQ | one direction only | one direction only | both directions |

Each board has its own top (`M2M/vhdl/top_mega65-r3.vhd` to `-r6.vhd`), its own
pin file (`M2M/MEGA65-R3.xdc` to `-R6.xdc`) and its own Vivado project. The tops
of R5 and R6 differ only in their names. `framework.vhd` and `MEGA65_Core` get
the board as the generic `G_BOARD` (`"MEGA65_R3"` to `"MEGA65_R6"`). The four
`.xpr` files list the same sources apart from the board top, the pin file, the
MAX10 link and the PDM audio (`max10.vhdl`, `pcm_to_pdm.vhdl`, R3 only), and
`audio.vhd`, `sdram.vhd` and `axi_fifo_small.vhd` (not on R3).
[Hardware cartridges on the Expansion Port](expansion-port.md) explains what
the cartridge lines of the boards mean for the core.

## Our copy of M2M

[MiSTer2MEGA65](https://github.com/sy2002/MiSTer2MEGA65) (M2M) started as a
framework for porting MiSTer cores to the MEGA65, and C64MEGA65 was its first
user. For a long time we merged new M2M versions into `M2M/`. Today M2M is a
template: every core copies it and then changes it as it needs (a decision of
MJoergen and sy2002). So everything below `M2M/`, except the submodule
`M2M/QNICE`, is our code. We change it whenever that gives the better C64 core,
there is no compatibility with other cores to protect and nothing has to be
ported back. If a fix is useful for other M2M cores, mention it to the
maintainers; they carry it over by hand.

Do not merge a newer M2M release into `M2M/`. It would undo many of the changes
below, and not all of them are marked in the code.

What we changed or added in our copy (the list is not complete; `git log -- M2M`
has the rest):

* **Memory.** The SDRAM of R4 to R6 holds the HDMI frame buffer, the HyperRAM
  is left to the core (`sdram_gen` in `framework.vhd`).
* **Menu and Shell.** Up to 512 menu items; invisible settings in the config
  file; nested submenus; menu lines that depend on other lines
  (`M2M/rom/optm_deps.asm`); live text in menu lines; keyboard shortcuts
  F9 to F14 (`shortcuts.asm`); warning windows before settings with side effects
  (`warnings.asm`); key repeat in real time and one-line scrolling in the file
  browser; faster loading of big directories; the callbacks `HANDLE_CORE_IO` and
  `UNLOAD_CRTROM`; message strings in a string ROM (device `0x0007`).
* **QNICE.** 64 register banks instead of 32 (`SHADOW_REGFILE_SIZE` in
  `M2M/vhdl/QNICE/qnice_globals.vhd`).
* **Video.** NTSC HDMI modes at 59.94 Hz; the raw modes at the C64's frame rate
  with the genlock `hdmi_genlock.vhd` and a 4-bit pixel clock selector in
  `video_out_clock.vhd`; HDMI filters loaded by the firmware (polyphase
  coefficients, `M2M/rom/filters.asm`).
* **Joystick ports.** The C64 drives the joystick lines (`debouncer.vhd` and the
  board tops), Amiga mice (`amiga_mouse.vhd`), Atari paddles
  (`controllers/M65/mouse_input.vhdl`), right click with the MEGA key.
* **Keyboard.** Caps Lock state and the MEGA key for the core (`m2m_keyb.vhd`).
* **Board tops.** The pins of the internal floppy drive, including the write
  pins, go to `MEGA65_Core`; Ethernet for the RR-Net
  (`controllers/ethernet/`).
* **Constraints.** `M2M/common.xdc` has a clock uncertainty on `hdmi_clk` for the
  raw modes; the constraints of the core are in `CORE/CORE.xdc`.

The [AExp core](https://github.com/sy2002/AExp) (Amiga 500) uses the same
template and took over several of these changes. This repository also carries
the tags of M2M (`M2M-V0.9`, `V0.9.x`, `V1.0.0`, `V2.0.x`). They are template
releases; the releases of the C64 core are `V1` to `V5.1` and `V5.2-release`.

## The two submodules

| Path | Repository | What we track |
|---|---|---|
| `CORE/C64_MiSTerMEGA65` | [MJoergen/C64_MiSTerMEGA65](https://github.com/MJoergen/C64_MiSTerMEGA65), our fork of the MiSTer C64 core | branch `develop` (set in `.gitmodules`) |
| `M2M/QNICE` | [sy2002/QNICE-FPGA](https://github.com/sy2002/QNICE-FPGA), the QNICE CPU, its assembler, emulator and the Monitor | a commit of the branch `dev-V1.61` |

The fork of the MiSTer core has three branches that must never be deleted, even
when they are fully merged: `master` is a mirror of MiSTer's master, `C64MEGA65`
holds our stable changes, `develop` the work in progress. Releases use a commit
of `C64MEGA65`. How to work with them and how to take
over changes from MiSTer is in
[What we changed in the MiSTer core](mister-core.md#taking-over-changes-from-upstream).

QNICE is the 16-bit CPU that runs the Shell. The submodule brings the CPU's
VHDL, the assembler `qasm`, the emulator and the Monitor, QNICE's small
operating system. Since the Shell ROM contains the FAT32 and SD card libraries
of the Monitor, a change in `M2M/QNICE/monitor/` changes the bitstream. The
binaries of the tool chain are not in git; build them once
([Building the core](../developers.md)). Changes inside a submodule are
committed and pushed there first; then the parent repository commits the new
pointer.

## Rules you have to know

None of these rules is obvious from the code, and breaking one of them costs
days.

**The core is timed at its fastest clock.** `CORE/CORE.xdc` sets both bits of
`hr_core_speed` to `1` with `set_case_analysis`, so that only the NTSC
flicker-free clock (32.79 MHz, 30.497 ns) reaches the flip-flops, and calls it
`main_clk`. This covers the three slower clocks as well. The constraint names
the register `CORE/hr_core_speed_reg[0]` and `[1]`, the MMCM
`CORE/clk_gen/i_clk_c64_ntsc_ff` and some instances in the drives. If one of
them is renamed, the constraint silently matches nothing. That is why
`hr_core_speed` carries `dont_touch` and why `CORE/signoff_gates.tcl` checks
after every command-line build (not in the GUI) that these objects exist; a
renamed instance makes the build fail with `SIGNOFF-FAILED`. Update both files
when you change such a name. [Timing closure](timing-closure.md) has the
details.

**QNICE works on the falling edge.** QNICE reads and writes memory and devices
at the falling edge of its 50 MHz clock. Every memory that QNICE accesses
without a wait state uses the falling edge on its QNICE port (`FALLING_B => true`
in `c64_ram`), which leaves 10 ns for the path from the CPU to the memory.

**Never use `reset_soft_i` or `reset_hard_i` in `main.vhd` directly.** Use
`reset_core_n`: it is low during every soft and hard reset. While a virtual
drive holds unsaved data (`prevent_reset`), soft resets are ignored, because
they would lose the data. A hard reset still gets through, and the reset after a
PAL/NTSC change waits until the data is saved. `hard_reset_n` is only for the
few places that the `RESET SEMANTICS` comment in `main.vhd` names. A pulse on
`reset_soft_i` must be at least 32 core clock cycles long. A soft reset starts
cartridges, a hard reset leaves them. [Clocks and resets](clocks-and-resets.md)
explains all reset sources.

**A menu line is a bit.** The bit of a menu item is its line number in
`OPTM_ITEMS`. Insert a line, and every `C_MENU_*` constant behind it in
`mega65.vhd` moves, and so do the names that `make_rom.sh` exports to the
firmware. `python3 M2M/rom/tests/menu_test.py verify` checks the constants
against its model of the menu. Decoders of radio groups must survive the
moment in which no bit or two bits are set (see [Clock domains](#clock-domains)).
[The on-screen menu](menu.md) has the recipe for a new item.

**`cart_en_o` is always `'1'`.** Due to a bug in the R5/R6 boards, joystick port
B does not work when the level shifters of the cartridge port are disabled. So
the port stays enabled, even without a cartridge. And `/GAME`, `/EXROM`, `/NMI`
and `/IRQ` are inputs on all boards: the core senses them, but never drives them
(`cart_game_oe_o` and friends are `'0'`).

**HDMI mode and machine standard go together.** The video pipeline learns
whether the C64 runs PAL or NTSC only from the HDMI mode: `qnice_video_mode_o`
is one of the `*_5994` and `*_5994_RAW` modes if and only if the machine is
NTSC. Its decoder in `mega65.vhd` makes sure of that by looking at the machine
bit of the menu, and each standard has its own group of display modes, so that
it remembers its own mode.

**Benches cut pieces out of `main.vhd`.** Several test benches of the cartridge
port build their unit under test from named processes of `main.vhd` and tie
everything else to a default. A new signal between the C64 and the port has to
be added to their lists, or they test a port that does not exist.
[Testing without hardware](testing.md) explains how they work.

**Keep the four Vivado projects in sync.** A new source file goes into all four
`.xpr` files in the same commit (see [The four boards](#the-four-boards) for the
differences that are allowed).

**`video_vicII_656x.vhd` stays identical to Videodr0me's file.** Report
findings to him instead of changing it ([The VIC-II](vic-ii.md)).

**The firmware has fixed budgets.** The Shell ROM ends at `0x7000`, where the
device window starts (28,672 words); the string ROM has 16,384 characters; the
QNICE has 64 register banks and the deepest call chain of the Shell already
uses 41 of them. `make_rom.sh` and `bankdepth_test.py` check this. See
[The Shell](firmware.md).

## Where to read next

| Chapter | Read it when you work on |
|---|---|
| [What we changed in the MiSTer core](mister-core.md) | anything inside `CORE/C64_MiSTerMEGA65`, or an update from upstream |
| [Clocks and resets](clocks-and-resets.md) | clocks, PAL and NTSC, the CIA clock, resets |
| [The VIC-II, PAL and NTSC](vic-ii.md) | VIC-II timing, BA, sprites, the NTSC switch |
| [Video](video.md) | the way of the picture to HDMI and VGA, display modes, filters |
| [HDMI frame rates](hdmi-frame-sync.md) | tear lines, flicker-free, the raw modes, the genlock |
| [PLA and memory map](pla.md) | `fpga64_buslogic.vhd`, Ultimax, the map modes |
| [Hardware cartridges on the Expansion Port](expansion-port.md) | cartridges in the port, DMA, genuine REUs |
| [Simulated cartridges](simulated-cartridges.md) | `.crt` files, bank switching, freezers, `.prg` loading |
| [The simulated REU](simulated-reu.md) | `reu.v`, `reu_mapper.vhd` |
| [RR-Net](rr-net.md) | networking |
| [Turbo modes](turbo.md) | C128 and Smart turbo, Caps Lock |
| [Disk drives and the IEC bus](drives.md) | drives 8 and 9, mounting, saving, the IEC port |
| [The 1581 Book](the-1581-book.md) | the internal floppy drive as a 1581 |
| [The diagnostic device of the internal 1581](1581-diagnostics.md) | a hardware report about the internal 1581 |
| [Keyboard, joysticks, paddles and mice](keyboard-and-joysticks.md) | input devices |
| [Audio](audio.md) | sound, volume, stereo mix |
| [The Shell](firmware.md) | the QNICE firmware |
| [The on-screen menu](menu.md) | menu items, settings, the config file |
| [Timing closure](timing-closure.md) | a build that misses timing |
| [Testing without hardware](testing.md) | benches and tests |
| [Ideas and known limits](ideas.md) | before you start something big |

How to build the core, make a `.cor` file and use the debug console is in
[the entry page of the developer documentation](../developers.md).
